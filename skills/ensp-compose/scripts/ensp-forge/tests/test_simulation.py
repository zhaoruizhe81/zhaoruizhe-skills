import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path

from ensp_forge import cli
from ensp_forge.simulation import Simulator, simulate
from ensp_forge.simulation.report import render
from ensp_forge.spec.lint import check_plan
from ensp_forge.spec.loader import load
from ensp_forge.spec.model import AclSpec, FlowSpec, LinkSpec, PortSpec, RouteSpec, SpecError, TerminalSpec
from ensp_forge.spec.validate import errors


ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples'
EVIDENCE = ROOT.parents[1] / 'evidence'
A1 = EX / 'a1_chain_restaurant.json'
MIX = EX / 'compose_smoke.json'
SW = EX / 'switch_smoke.json'
AR = EX / 'smoke.json'
GE = 'GigabitEthernet0/0/'
BR1, BR2 = 'BR1-PC-Cashier', 'BR2-PC-Cashier'


def pair():
    """两个交换机，一条 Trunk，左侧有地址池，两个终端同网段。"""
    p = load(SW)
    left, a, b = p.devices
    left.acls.clear()
    left.acl_applies.clear()
    left.ports[1] = PortSpec(GE + '2', 'trunk', allow=[10, 20])
    right = deepcopy(left)
    right.name = 'Edge'
    right.svis.clear()
    p.devices.append(right)
    a.terminal = TerminalSpec(False, '10.77.10.11/24')
    b.terminal = TerminalSpec(False, '10.77.10.12/24')
    left.svis[0].dhcp_exclude = ['10.77.10.11 10.77.10.12']
    p.links[1].a = right.name
    p.links[1].a_port = GE + '1'
    p.links.append(LinkSpec(left.name, GE + '2', right.name, GE + '2'))
    return p


def events(flow, kind, direction='forward'):
    return [e for e in flow[direction] if e['kind'] == kind]


def command(plan, *args):
    with redirect_stdout(io.StringIO()) as buf:
        rc = cli.main(['simulate', str(plan), *args, '--json'])
    return rc, json.loads(buf.getvalue())


class FabricTests(unittest.TestCase):
    def test_trunk_allowed_and_pruned(self):
        p = pair()
        self.assertFalse(errors(check_plan(p)[0]))
        path = Simulator(p).evaluate('LabA', 'LabB')
        self.assertEqual(path['status'], 'pass')
        for direction in ('forward', 'reverse'):
            self.assertEqual([w['tag'] for w in events(path, 'link', direction)], [None, 10, None])
        for dev in ('Edge', 'LabSW'):
            p = pair()
            p.device(dev).ports[1].allow.remove(10)
            flow = Simulator(p).evaluate('LabA', 'LabB', expect='deny', control='LabSW')
            self.assertEqual(flow['status'], 'fail')
            self.assertEqual(flow['failure']['device'], dev)
            self.assertEqual(flow['failure']['interface'], GE + '2')
            self.assertEqual(len(events(flow, 'link')), 1)

    def test_pvid_only_changes_untagged_traffic(self):
        p = pair()
        p.device('Edge').ports[1].pvid = 20
        self.assertEqual(Simulator(p).trace('LabA', 'LabB')['outcome'], 'allow')
        p.device('LabSW').ports[1].pvid = 10
        flow = Simulator(p).trace('LabA', 'LabB')
        self.assertIn('PVID', flow['failure']['reason'])
        self.assertEqual(events(flow, 'link')[-1]['peer_vlan'], 20)
        p.device('Edge').ports[1].pvid = 10
        self.assertIsNone(events(Simulator(p).trace('LabA', 'LabB'), 'link')[1]['tag'])

    def test_parallel_paths_pending(self):
        p = pair()
        for name in ('LabSW', 'Edge'):
            p.device(name).ports.append(PortSpec(GE + '3', 'trunk', allow=[10]))
        p.links.append(LinkSpec('LabSW', GE + '3', 'Edge', GE + '3'))
        self.assertEqual(Simulator(p).evaluate('LabA', 'LabB')['status'], 'pending')

    def test_lease_order_exclusions_and_exhaustion(self):
        p = pair()
        for name in ('LabA', 'LabB'):
            p.device(name).terminal = TerminalSpec()
        pool = p.device('LabSW').svis[0]
        pool.dhcp_exclude = ['10.77.10.248 10.77.10.253', '10.77.10.246']
        r = simulate(p, source='LabA', destination='LabB')
        self.assertTrue(r['ok'])
        self.assertEqual([l['address'] for l in r['leases'].values()], ['10.77.10.247/24', '10.77.10.245/24'])
        p.devices.reverse()
        self.assertEqual(simulate(p)['leases'], r['leases'])
        pool.dhcp_exclude = ['10.77.10.1 10.77.10.252']
        self.assertEqual(simulate(p)['leases']['LabB']['status'], 'exhausted')

    def test_dhcp_block_and_static_collision(self):
        p = pair()
        p.device('LabB').terminal = TerminalSpec()
        p.device('LabSW').svis[0].dhcp_exclude.clear()
        r = simulate(p, source='LabB', destination='10.77.10.11')
        self.assertEqual(r['conflicts'][0]['address'], '10.77.10.11')
        self.assertEqual(r['summary']['pending'], 1)
        p.device('Edge').ports[1].allow.remove(10)
        r = simulate(p, source='LabB', destination='LabA', expect='deny')
        self.assertEqual(r['leases']['LabB']['status'], 'no_service')
        self.assertEqual(r['flows'][0]['failure']['interface'], GE + '2')
        self.assertFalse(r['ok'])
        p.device('LabSW').dhcp_enable = False
        self.assertEqual(simulate(p)['leases']['LabB']['status'], 'no_service')


class RoutingTests(unittest.TestCase):
    def test_ospf_and_missing_return(self):
        p = load(AR)
        r = simulate(p, source='LabPC', destination='10.77.0.2')
        self.assertTrue(r['ok'])
        self.assertEqual(len(r['ospf']['adjacencies']), 1)
        route = events(r['flows'][0], 'route', 'reverse')[0]
        self.assertEqual(route['selection']['kind'], 'ospf')
        self.assertEqual((route['next_hop'], route['selection']['cost']), ('10.77.0.1', 2))
        p.device('LabR1').ospf.areas[0].networks.pop()
        flow = Simulator(p).evaluate('LabPC', '10.77.0.2', expect='deny', control='LabR1')
        self.assertEqual(flow['status'], 'fail')
        self.assertEqual(flow['failure']['direction'], 'reverse')
        self.assertEqual(flow['failure']['device'], 'LabR2')
        self.assertEqual(flow['forward'][-1]['kind'], 'delivered')

    def test_area_change_and_lost_link(self):
        p = load(AR)
        p.device('LabR2').ospf.areas[0].area = '1'
        r = simulate(p, source='LabR2', destination='LabPC')
        self.assertFalse(r['ospf']['adjacencies'])
        self.assertIn('区域', r['ospf']['notes'][0]['reason'])
        p = load(AR)
        p.links.pop(0)
        r = simulate(p)
        self.assertEqual(len(r['inactive']), 2)
        self.assertFalse(r['ospf']['adjacencies'])

    def test_lpm_preference_default_and_loop(self):
        p = load(AR)
        r1, r2, _ = p.devices
        r2.routes = [RouteSpec('0.0.0.0/0', '10.77.0.1'), RouteSpec('10.77.1.0/24', '10.77.0.1')]
        self.assertEqual(events(Simulator(p).trace('LabR2', 'LabPC'), 'route')[0]['selection']['kind'], 'ospf')
        r2.ospf = None
        self.assertEqual(events(Simulator(p).trace('LabR2', 'LabPC'), 'route')[0]['selection']['prefix'], '10.77.1.0/24')
        r2.routes.pop()
        self.assertEqual(events(Simulator(p).trace('LabR2', 'LabPC'), 'route')[0]['selection']['prefix'], '0.0.0.0/0')
        r1.routes = [RouteSpec('0.0.0.0/0', '10.77.0.2')]
        flow = Simulator(p).evaluate('LabPC', '203.0.113.1')
        self.assertEqual(flow['failure']['kind'], 'loop')
        self.assertEqual(flow['failure']['device'], 'LabR1')
        r1.routes.append(RouteSpec('0.0.0.0/0', '10.77.1.10'))
        flow = Simulator(p).evaluate('LabPC', '203.0.113.1')
        self.assertEqual(flow['status'], 'pending')
        self.assertIn('等价', flow['reason'])


class PolicyTests(unittest.TestCase):
    def test_first_match_and_independent_control(self):
        p = load(SW)
        engine = Simulator(p)
        flow = engine.evaluate('LabA', 'LabB', expect='deny', control='LabSW')
        self.assertEqual(flow['status'], 'pass')
        self.assertEqual(events(flow, 'acl')[0]['rule'], 5)
        for control in ('', 'LabA', 'LabB'):
            self.assertEqual(engine.evaluate('LabA', 'LabB', expect='deny', control=control)['status'], 'pending')
        p.devices[0].acls[0].rules.append('rule 1 permit ip')
        flow = Simulator(p).evaluate('LabA', 'LabB', expect='deny', control='LabSW')
        self.assertEqual((flow['status'], flow['outcome']), ('fail', 'allow'))
        self.assertEqual(events(flow, 'acl')[0]['rule'], 1)

    def test_protocol_ports_and_reverse_direction(self):
        p = load(SW)
        sw = p.devices[0]
        sw.acls[0].rules[0] = 'rule 5 deny tcp destination-port range 80 90'
        engine = Simulator(p)
        self.assertEqual(engine.evaluate('LabA', 'LabB')['status'], 'pending')
        self.assertEqual(engine.evaluate('LabA', 'LabB', protocol='icmp')['status'], 'pass')
        self.assertEqual(engine.evaluate('LabA', 'LabB', protocol='tcp')['status'], 'pending')
        for protocol, port, outcome in [('tcp', 80, 'deny'), ('tcp', 443, 'allow'), ('udp', 80, 'allow')]:
            self.assertEqual(engine.trace('LabA', 'LabB', protocol=protocol, destination_port=port)['outcome'], outcome)
        sw.acl_applies[0].direction = 'outbound'
        sw.acls[0].rules[0] = 'rule 5 deny tcp source-port eq 443'
        flow = Simulator(p).trace('LabA', 'LabB', protocol='tcp', destination_port=443)
        self.assertEqual(flow['failure']['direction'], 'reverse')

    def test_dual_stack_and_unassociated_sta(self):
        engine = Simulator(load(A1))
        for ver, dev, num in [(4, 'HQ-Core', 3000), (6, 'HQ-AR1', 3001)]:
            flow = engine.evaluate('HQ-PC-Office', 'HQ-PC-Cashier', family=ver, expect='deny', control='HQ-PC-Kitchen')
            self.assertEqual(flow['status'], 'pass')
            acl = events(flow, 'acl')[-1]
            self.assertEqual((acl['device'], acl['acl'], acl['rule']), (dev, num, 5))
            self.assertEqual(engine.trace('HQ-PC-Office', 'HQ-PC-Kitchen', family=ver)['outcome'], 'allow')
        self.assertEqual(engine.evaluate('HQ-STA', 'Web-Server')['status'], 'pending')

    def test_nat_exemption_removed_still_reachable(self):
        p = load(A1)
        engine = Simulator(p)
        site = engine.evaluate(BR1, BR2, expect='allow')
        self.assertEqual(site['status'], 'pass')
        self.assertEqual(events(site, 'nat')[0]['translated_source'], site['source_ip'])
        web = engine.evaluate(BR1, 'Web-Server', expect='allow')
        self.assertEqual(web['status'], 'pass')
        self.assertEqual(events(web, 'nat')[0]['translated_source'], '200.1.2.11')
        self.assertEqual(events(web, 'reverse_nat', 'reverse')[0]['translated_destination'], site['source_ip'])
        br = p.device('BR1-AR1')
        br.nat[0].acl = 3002
        br.acls.append(AclSpec(3002, ['rule 1 permit ip source 192.168.110.0 0.0.0.255']))
        site = Simulator(p).evaluate(BR1, BR2, expect='allow')
        self.assertEqual((site['status'], site['outcome']), ('fail', 'allow'))
        self.assertEqual(site['violations'][0]['device'], br.name)

    def test_uncertain_ipv6_filter_and_scope(self):
        p = load(SW)
        sw = p.device('LabSW')
        sw.ipv6_acls = [AclSpec(3000, ['rule 5 deny ipv6 destination 2001:db8:77:14:: 64'])]
        sw.ipv6_acl_applies = deepcopy(sw.acl_applies)
        engine = Simulator(p)
        flow = engine.evaluate('LabA', 'LabB', family=6, expect='deny', control='LabSW')
        self.assertEqual(flow['status'], 'pending')
        self.assertEqual(events(flow, 'acl')[0]['rule'], 5)
        self.assertIn('S5700', flow['reason'])
        for ip in ('fe80::1', 'fe80::1%3'):
            self.assertEqual(engine.evaluate('LabA', ip, family=6)['status'], 'pending')

    def test_uncertain_nat_readable(self):
        p = load(A1)
        br = p.device('BR1-AR1')
        br.nat[0].acl = 3002
        br.acls.append(AclSpec(3002, ['rule 5 permit tcp destination-port eq 443']))
        r = simulate(p, source=BR1, destination='Web-Server', protocol='tcp')
        self.assertEqual(r['summary']['pending'], 1)
        self.assertIn('ACL 3002 rule 5 unknown', render(r))


class ReportTests(unittest.TestCase):
    def test_cli_batch_query_and_empty(self):
        rc, r = command(MIX)
        self.assertEqual((rc, r['evidence'], r['summary']['pass']), (0, 'simulation', 2))
        self.assertEqual(command(AR)[0], 9)
        self.assertEqual(command(AR, '--from', 'LabPC')[0], 2)
        self.assertEqual(command(SW, '--from', 'LabA', '--to', 'LabB', '--expect', 'allow')[0], 9)
        self.assertEqual(command(SW, '--from', 'LabA', '--to', 'LabB', '--control', 'LabSW', '--expect', 'deny')[0], 0)
        self.assertEqual(command(SW, '--from', 'LabA', '--to', 'LabB', '--source-port', '1')[0], 2)

    def test_batch_ports_and_validation(self):
        p = json.loads(SW.read_text())
        p['devices'][0]['acls'][0]['rules'][0] = 'rule 5 deny tcp destination-port eq 80'
        flow = dict(source='LabA', destination='10.77.20.10', family=4, expect='allow', protocol='tcp')
        p['flows'] = [dict(flow, destination_port=443), flow, dict(flow, destination_port=80)]
        with self.assertRaises(SpecError):
            FlowSpec.parse(dict(flow, source_port=65536), 'flow')
        with tempfile.TemporaryDirectory() as td:
            file = Path(td) / 'test.json'
            file.write_text(json.dumps(p))
            rc, r = command(file)
            self.assertEqual((rc, r['summary']), (9, {'pass': 1, 'pending': 1, 'fail': 1}))
            p['flows'][0]['source'] = 'Missing'
            file.write_text(json.dumps(p))
            self.assertEqual(command(file)[0], 3)

    @unittest.skipUnless((EVIDENCE / 'compose/ready.json').exists(), '缺本地 ComposeQA 实测文件')
    def test_compose_observed_flows(self):
        cases = json.loads((EVIDENCE / 'compose/ready.json').read_text())['cases']
        observed = {(c['device'], c['command'].split()[-1]) for c in cases
                    if c.get('kind') == 'flow' and 'Reply from' in c['output']}
        report = simulate(load(MIX))
        self.assertEqual(len(observed), 2)
        self.assertEqual(observed, {(f['source'], f['destination']) for f in report['flows'] if f['outcome'] == 'allow'})

    @unittest.skipUnless((EVIDENCE / 'flight/ready.json').exists(), '缺本地 A1 OSPF 实测文件')
    def test_a1_observed_neighbors(self):
        p = load(A1)
        names = {d.ospf.router_id: d.name for d in p.devices if d.ospf}
        observed = set()
        for case in json.loads((EVIDENCE / 'flight/ready.json').read_text())['cases']:
            if case['command'] == 'display ospf peer brief':
                for line in case['output'].splitlines():
                    words = line.split()
                    if len(words) == 4 and words[-1] in ('Full', '2-Way'):
                        observed.add(frozenset((case['device'], names[words[2]])))
        self.assertEqual(len(observed), 9)
        self.assertEqual(observed, {frozenset((a['device'], a['peer'])) for a in simulate(p)['ospf']['adjacencies']})

    @unittest.skipUnless((EVIDENCE / 'flight/nat.pcap').exists(), '缺本地 A1 抓包')
    def test_a1_observed_packets(self):
        from tools.unwrap_pcap import read_pcap, l4
        actual = {l4(frame)[:4] for _, _, frame in read_pcap(EVIDENCE / 'flight/nat.pcap')}
        predicted = set()
        engine = Simulator(load(A1))
        for target in (BR2, 'Web-Server'):
            flow = engine.trace(BR1, target, protocol='icmp')
            self.assertEqual(flow['outcome'], 'allow')
            for ip in (flow['source_ip'], events(flow, 'nat')[0]['translated_source']):
                predicted.add(('icmp', ip, flow['destination_ip'], 8))
                predicted.add(('icmp', flow['destination_ip'], ip, 0))
        self.assertEqual(actual, predicted)

    @unittest.skipUnless((EVIDENCE / 'a1/branches.pcap').exists(), '缺本地跨站误转换抓包')
    def test_previous_branch_nat_session(self):
        from tools.unwrap_pcap import read_pcap, l4
        actual = {l4(frame)[:4] for _, _, frame in read_pcap(EVIDENCE / 'a1/branches.pcap')}
        p = load(A1)
        for d in p.devices:
            if d.nat:
                d.nat[0].acl = 2000
                d.acls.append(AclSpec(2000, ['rule 5 permit source 192.168.0.0 0.0.255.255']))
        flow = Simulator(p).evaluate(BR1, BR2, protocol='icmp', expect='allow')
        self.assertEqual((flow['status'], flow['outcome']), ('fail', 'allow'))
        src, dst = flow['source_ip'], flow['destination_ip']
        out = events(flow, 'nat')[0]['translated_source']
        reply = events(flow, 'session_reply', 'reverse')[0]['source']
        restored = events(flow, 'reverse_nat', 'reverse')[0]['translated_destination']
        self.assertEqual(actual, {('icmp', src, dst, 8), ('icmp', out, dst, 8),
                                  ('icmp', reply, out, 0), ('icmp', reply, restored, 0)})
