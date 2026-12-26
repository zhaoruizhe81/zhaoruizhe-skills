"""PC windows are simulated here. The parser uses eNSP 1.2.00.510 transcripts."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ensp_forge import artifacts, cli
from ensp_forge.compiler.project import build
from ensp_forge.driver import acceptance as acc, endpoints, terminal
from ensp_forge.driver.selection import changed, resume
from ensp_forge.spec.loader import load


PLAN = Path(__file__).resolve().parents[1] / 'examples/pc_smoke.json'
IP = '''PC>ipconfig

Link local IPv6 address...........: fe80::5689:98ff:fe58:60d6
IPv6 address......................: 2001:db8:77:a::10 / 64
IPv6 gateway......................: 2001:db8:77:a::1
IPv4 address......................: 10.77.10.252
Subnet mask.......................: 255.255.255.0
Gateway...........................: 10.77.10.254
Physical address..................: 54-89-98-58-60-D6
DNS server........................:

PC>'''


def ping(target, received=5):
    hop = 'hop limit' if ':' in target else 'ttl'
    replies = [f'From {target}: bytes=32 seq={n} {hop}=254 time=31 ms' if n > 5-received
               else 'Request timeout!' for n in range(1,6)]
    return '\n'.join([f'PC>ping {target}', '', f'Ping {target}: 32 data bytes, Press Ctrl_C to break',
                      *replies, '', f'--- {target} ping statistics ---', '  5 packet(s) transmitted',
                      f'  {received} packet(s) received', f'  {100-20*received}.00% packet loss', '', 'PC>'])


def vrp_control(target):
    from vrp_samples import ping_output
    return ping_output('LabSW', target, 1)


class FakePC:
    def __init__(self, transcript=IP):
        self.transcript = transcript
        self.buffer = 'Welcome to use PC Simulator!\n\n' + ping('10.77.10.1')
        self.entries = [(dict(name='LabA', pid=1, mode='dhcp', mac='54-89-98-58-60-D6'), 17)]
        self.sent = []

    def pcs(self):
        return self.entries

    def pid(self, hwnd):
        return 1

    def text(self, hwnd):
        return self.buffer

    def type_line(self, hwnd, cmd, pid):
        self.sent.append((hwnd, cmd, pid))
        self.buffer += self.transcript[3:]


class Terminal(unittest.TestCase):
    def test_new_reply_and_exact_identity(self):
        win = FakePC()
        self.assertEqual(terminal.execute(win, 'LabA', 'ipconfig'), IP)
        self.assertEqual(win.sent, [(17,'ipconfig',1)])
        for name in ('Lab', 'laba', 'LabB'):
            with self.assertRaises(ValueError):
                terminal.locate(win, name)
        win.entries.append((dict(win.entries[0][0], pid=2), 18))
        with self.assertRaises(ValueError):
            terminal.locate(win, 'LabA')
        self.assertEqual(terminal.locate(win, 'LabA', 2)[1], 18)

    def test_block_busy_unrelated_and_unsupported_input(self):
        win = FakePC()
        for cmd in ('ping 10.0.0.1\nquit', 'ipconfig /release', 'ping host', 'ping ff02::1', 'ping ::'):
            with self.assertRaises(ValueError):
                terminal.execute(win, 'LabA', cmd)
        with self.assertRaises(ValueError):
            terminal.execute(win, 'LabA', 'ipconfig', mac='AA-BB-CC-DD-EE-FF')
        win.entries[0][0]['mode'] = 'static'
        with self.assertRaises(ValueError):
            terminal.execute(win, 'LabA', 'ipconfig /renew')
        win.buffer += 'user typing'
        with self.assertRaises(ValueError):
            terminal.execute(win, 'LabA', 'ipconfig')
        self.assertFalse(win.sent)

    def test_stale_timeout_and_interleaving(self):
        win = FakePC('PC>')
        with patch.object(terminal.time, 'monotonic', side_effect=[0,1]), self.assertRaises(TimeoutError):
            terminal.execute(win, 'LabA', 'ipconfig', timeout=.5)
        for text in [IP + IP, ping('10.77.10.1'), IP.replace('60-D6', '60-D5')]:
            with self.assertRaises(ValueError):
                terminal.execute(FakePC(text), 'LabA', 'ipconfig')

    def test_ping_dual_stack_partial_loss_and_invalid_evidence(self):
        for target in ('10.77.20.10','2001:db8:77:a::10'):
            for n, outcome in [(0,'lost'), (4,'partial'), (5,'complete')]:
                self.assertEqual(terminal.parse_ping(ping(target,n),target)['outcome'], outcome)
            text = ping(target)
            for bad in (text[:-3], text+text, text.replace('seq=2','seq=1'), text.replace('0.00%','100.00%'),
                        text.replace('From '+target,'From 10.1.1.1'), text.replace('--- '+target,'--- 10.1.1.2'),
                        text.replace('5 packet(s) received','4 packet(s) received')):
                with self.assertRaises(ValueError):
                    terminal.parse_ping(bad, target)

    def test_json_commands(self):
        for argv, raw, code in [(['list'],IP,0), (['inspect','LabA'],IP,0),
                (['exec','LabA','ipconfig'],IP,0), (['ping','LabA','10.77.20.10'],ping('10.77.20.10',0),11)]:
            out = StringIO()
            with patch.object(terminal, 'transport', return_value=FakePC(raw)), redirect_stdout(out):
                self.assertEqual(cli.main(['terminal', *argv, '--json']), code)
            self.assertEqual(json.loads(out.getvalue())['ok'], code == 0)


class EndpointChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.plan = load(PLAN)
        self.path = build(self.plan, Path(tmp.name)/'lab', offline=True).topo
        self.devices = artifacts._read(self.path)['devices']
        self.checks = acc.derive_checks(self.plan, endpoints=self.devices)
        self.ip = next(c for c in self.checks if c.kind == 'pc_ip' and c.device == 'LabA')
        self.deny = next(c for c in self.checks if c.kind == 'flow' and c.expect == 'deny')
        self.control = next(c for c in self.checks if c.kind == 'control')

    def test_lease_changes_must_stay_in_pool(self):
        self.assertTrue(endpoints.address_ok(self.ip, IP.replace('.252','.251')))
        for bad in [IP.replace('.252','.254'), IP.replace('.252','.255'), IP.replace('10.77.10.252','0.0.0.0'),
                    IP.replace('10.77.10.252','10.77.20.252'), IP.replace('60-D6','60-D5'),
                    IP.replace('/ 64','/ 80'), IP.replace('255.255.255.0','255.255.0.0')]:
            self.assertFalse(endpoints.evaluate(self.ip,bad))
        spec = json.loads(self.ip.expect)
        spec['excluded'] = ['10.77.10.250 10.77.10.253']
        self.ip.expect = json.dumps(spec)
        self.assertFalse(endpoints.address_ok(self.ip,IP))

    def test_no_address_no_ping(self):
        win = FakePC(IP.replace('10.77.10.252', '0.0.0.0'))
        with patch.object(terminal,'transport',return_value=win):
            report = acc.run_checks(self.path, [self.deny, self.ip])
        self.assertFalse(report.all_ok)
        self.assertEqual(win.sent, [(17,'ipconfig',1)])
        self.assertFalse(any(r.ok for r in report.results))

    def test_colliding_leases_invalidate_both_sources_before_ping_and_on_replay(self):
        p = self.plan
        sw = p.device('LabSW')
        pc, link, port = deepcopy((p.device('LabA'), p.links[0], sw.ports[0]))
        pc.name = link.b = 'LabC'
        pc.pos = (200, 550)
        pc.terminal.ipv6 = '2001:db8:77:a::11/64'
        port.port = link.a_port = 'GigabitEthernet0/0/3'
        p.devices.append(pc)
        p.links.append(link)
        sw.ports.append(port)
        p.flows[1].control = pc.name
        path = build(p, self.path.parent.parent/'three', offline=True).topo
        devs = artifacts._read(path)['devices']
        checks = [c for c in acc.derive_checks(p, endpoints=devs) if c.device in ('LabA','LabC') and c.pc]
        a = IP.replace('.252', '.251')
        b = a.replace('::10 /','::11 /').replace('54-89-98-58-60-D6',devs['LabC']['settings']['simpc_mac'])
        with patch.object(terminal,'transport'), patch.object(terminal,'execute',side_effect=[a,b]) as execute:
            live = acc.run_checks(path,checks)
        self.assertEqual([call.args[2] for call in execute.call_args_list], ['ipconfig','ipconfig'])
        self.assertFalse(any(r.ok for r in live.results))
        self.assertEqual(sum('同时使用' in r.note for r in live.results),2)
        rows = [acc.CheckResult(c,True, (a if c.device=='LabA' else b) if c.kind=='pc_ip' else
                               ping(c.command.split()[-1],0 if c.expect=='deny' else 5)) for c in checks]
        def failures():
            report = dict(acc.AcceptanceReport(rows).to_dict(),endpoints=True)
            diff = artifacts.compare(p,path,runtime=report,diff=True)
            return {r['field'] for r in diff['differences']} & {c.name for c in checks}
        self.assertEqual(failures(), {c.name for c in checks})
        next(r for r in rows if r.check.device=='LabC' and r.check.kind=='pc_ip').detail = b.replace('.251','.250')
        self.assertFalse(failures())

    def test_live_dhcp_self_probe_rejected_before_send_and_on_replay(self):
        flow = self.plan.flows[0]
        for ip in ('10.77.10.252','2001:db8:77:a::10','fe80::5689:98ff:fe58:60d6','::ffff:10.77.10.252'):
            flow.destination, flow.family = ip, 6 if ':' in ip else 4
            check = next(c for c in acc.derive_checks(self.plan, endpoints=self.devices)
                         if c.kind=='flow' and c.name.startswith('flows[0]'))
            win = FakePC()
            with patch.object(terminal,'transport',return_value=win):
                live = acc.run_checks(self.path, [check,self.ip])
            self.assertFalse(live.all_ok)
            self.assertEqual(win.sent, [(17,'ipconfig',1)])
            self.assertTrue(any('本机' in r.detail for r in live.results))
            body = ping(check.command.split()[-1],5)
            rows = [acc.CheckResult(self.ip,True,IP),acc.CheckResult(check,True,body)]
            report = dict(acc.AcceptanceReport(rows).to_dict(),endpoints=True)
            diff = artifacts.compare(self.plan,self.path,runtime=report,diff=True)
            self.assertIn(check.name, [d['field'] for d in diff['differences'] if d['status']=='different'])

    def test_self_control_cannot_confirm_deny(self):
        flow = self.plan.flows[1]
        flow.source, flow.destination, flow.control = 'LabB', '10.77.10.252', 'LabA'
        checks = acc.derive_checks(self.plan,endpoints=self.devices)
        control = next(c for c in checks if c.kind=='control')
        deny = next(c for c in checks if c.kind=='flow' and c.expect=='deny')
        ip_b = next(c for c in checks if c.kind=='pc_ip' and c.device=='LabB')
        b = json.loads(ip_b.expect)
        static = IP.replace('10.77.10.252','10.77.20.10').replace('10.77.10.254',b['gateway']).replace(
            '54-89-98-58-60-D6',b['mac']).replace('77:a:', '77:14:')
        self.assertTrue(endpoints.address_ok(ip_b,static))
        rows = [acc.CheckResult(c,True,out) for c,out in [(self.ip,IP),(ip_b,static),
                (control,ping(flow.destination,5)),(deny,ping(flow.destination,0))]]
        result = artifacts.compare(self.plan,self.path,runtime=dict(acc.AcceptanceReport(rows).to_dict(),endpoints=True),diff=True)
        states = {d['field']: d['status'] for d in result['differences']}
        self.assertEqual(states[control.name],'different')
        self.assertEqual(states[deny.name],'uncollected')

    def test_control_and_target_required(self):
        target = '10.77.20.10'
        raw = ping(target,0)
        self.assertTrue(endpoints.blocked(self.deny,raw,True)[0])
        self.assertTrue(endpoints.blocked(self.deny,raw,False)[1])
        self.assertFalse(endpoints.blocked(self.deny,ping(target,1),True)[0])
        self.assertFalse(endpoints.blocked(self.deny,ping('10.0.0.2',0),True)[0])
        control = vrp_control(target)
        self.assertTrue(acc._eval(self.control, control)[0])
        for bad in [control.replace('LabSW','Other'), control.replace(target,'10.0.0.2'),
                    control.replace('1 packet(s) received','5 packet(s) received'),
                    control.replace('80.00%', '0.00%'), control.replace('5 packet(s) transmitted','')]:
            self.assertFalse(acc._eval(self.control, bad)[0])

    def test_resume_refreshes_pc_and_control(self):
        cases = [self.ip, self.deny, self.control]
        report = acc.AcceptanceReport([acc.CheckResult(c,True,raw) for c,raw in zip(cases,[IP,ping('10.77.20.10',0),'0.00% packet loss'])])
        todo, kept = resume(cases,dict(report.to_dict(),project_id='example'),'example')
        self.assertFalse(kept)
        self.assertEqual(todo,cases)
        self.assertEqual(changed(self.plan,self.plan,self.checks,endpoints=self.devices),[])
        old = load(PLAN)
        old.flows.pop()
        selection = changed(old,self.plan,self.checks,endpoints=self.devices)
        self.assertEqual({(c.device,c.kind) for c in selection}, {('LabB','flow'),('LabB','pc_ip'),('LabA','pc_ip')})

    def test_default_mode_keeps_pc_flows_manual(self):
        checks = acc.derive_checks(self.plan)
        self.assertEqual(sum(c.manual and c.kind=='flow' for c in checks),4)
        self.assertFalse(any(c.pc for c in checks))
        self.assertEqual(sum(c.pc for c in self.checks),6)

    def test_offline_replay_requires_verified_source_and_valid_control(self):
        target = '10.77.20.10'
        control = vrp_control(target)
        rows = [acc.CheckResult(check, True, raw) for check, raw in
                [(self.ip, IP), (self.control, control), (self.deny, ping(target, 0))]]
        report = dict(acc.AcceptanceReport(rows).to_dict(), endpoints=True)

        def replay():
            result = artifacts.compare(self.plan, self.path, runtime=report, diff=True)
            return {item['field']: item['status'] for item in result['differences']}

        self.assertNotIn(self.deny.name, replay())
        for idx, bad in [(0, IP.replace('60-D6', '60-D5')), (1, control.replace('LabSW', 'Wrong')),
                         (2, ping(target, 1)), (2, ping('10.77.20.11', 0))]:
            with self.subTest(index=idx), patch.dict(report['cases'][idx], output=bad):
                self.assertIn(self.deny.name, replay())
        report['cases'].append(report['cases'][0])
        self.assertEqual(replay()[self.deny.name], 'uncollected')

    def test_diagnostic_does_not_pollute_failed_ping_transcript(self):
        raw = ping('10.77.20.10', 1)
        win = FakePC()
        with patch.object(terminal, 'transport', return_value=win), patch.object(
                terminal, 'execute', side_effect=[IP, raw]):
            report = acc.run_checks(self.path, [self.ip, self.deny])
        case = next(r for r in report.to_dict()['cases'] if r['kind'] == 'flow')
        self.assertEqual(case['status'], 'FAIL')
        self.assertEqual(case['output'], raw)
        self.assertIn('收到应答', case['note'])
