"""新增诊断只核对离线规划，不要求连接 eNSP。"""

import unittest
from pathlib import Path

from ensp_forge.spec.lint import lint
from ensp_forge.spec.loader import load
from ensp_forge.spec.model import AclSpec, NatSpec, PortSpec, RouteSpec, LinkSpec, DeviceSpec
from ensp_forge.spec.validate import errors, validate


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
GE = 'GigabitEthernet0/0/'


def messages(issues):
    return '\n'.join(map(str, issues))


class TestLocalValidation(unittest.TestCase):
    def test_branch_ap_coverage(self):
        p = load(EXAMPLES / 'a1_chain_restaurant.json')
        ac = p.device('HQ-AC')
        self.assertFalse(lint(p))
        ac.wlan.aps = None
        self.assertEqual(len(lint(p)), 3)
        self.assertIn('BR3-AP', messages(lint(p)))
        ac.wlan.aps = ['HQ-AP1', 'HQ-AP1', 'HQ-Core']
        self.assertEqual(len(errors(lint(p))), 2)

    def test_local_vlan(self):
        p = load(EXAMPLES / 'switch_smoke.json')
        sw = p.device('LabSW')
        sw.svis.pop()
        sw.vlans.remove(20)
        sw.ports.append(PortSpec(GE+'3', 'trunk', allow=[10, 20], pvid=20))
        for field in ('access', 'allow', 'PVID'):
            self.assertIn(field, messages(errors(validate(p))))
        sw.ports[1].vlan = 1
        sw.ports[-1].allow = [1, 10]
        sw.ports[-1].pvid = 1
        self.assertFalse(errors(validate(p)))

    def test_acl_bad_rules(self):
        p = load(EXAMPLES / 'switch_smoke.json')
        acl = p.device('LabSW').acls[0]
        for bad in ('rule 05 deny ip', 'rule 70000 permit ip', 'rule 30 allow ip',
                    'rule permit', 'rule deny source any', 'rule permit ip source 10.0.0.1',
                    'rule deny ip destination 300.1.1.1 0', 'rule permit ip source 10.0.0.0 /24'):
            with self.subTest(rule=bad):
                acl.rules[1] = bad
                self.assertIn('ACL 3000', messages(errors(validate(p))))
        acl.rules[1] = 'rule permit tcp source any destination 10.0.0.1 0 destination-port eq 443'
        self.assertFalse(errors(validate(p)))
        p.device('LabSW').acls.append(AclSpec(2001, ['rule deny ip destination any']))
        self.assertIn('基本 ACL', messages(errors(validate(p))))


class TestLint(unittest.TestCase):
    def test_examples(self):
        for path in sorted(EXAMPLES.glob('*.json')):
            with self.subTest(path=path.name):
                p = load(path)
                self.assertFalse(errors(validate(p)))
                issues = lint(p)
                self.assertFalse(errors(issues))
                if path.name in ('smoke.json', 'switch_smoke.json', 'offline_smoke.json'):
                    self.assertEqual(issues, [])

    def test_trunk_and_dot1q(self):
        p = load(EXAMPLES / 'a1_chain_restaurant.json')
        trunk = p.device('HQ-Acc1').ports[0]
        trunk.pvid = 10
        trunk.allow.remove(10)
        branch = p.device('BR1-SW1').ports[0]
        branch.pvid = 99
        branch.allow.remove(20)
        result = messages(lint(p))
        for phrase in ('PVID 不一致', '未放通 PVID', '两端放通', 'dot1q', '未放通子接口 VLAN [20]'):
            self.assertIn(phrase, result)

    def test_terminal_access_and_routed(self):
        for file, name in [('switch_smoke', 'LabB'), ('smoke', 'LabPC'), ('a1_chain_restaurant', 'Web-Server')]:
            p = load(EXAMPLES / (file + '.json'))
            t = p.device(name).terminal
            t.ip, t.gateway = '172.18.1.2/24', '172.18.1.1'
            self.assertIn('接入网段', messages(lint(p)))
            self.assertFalse(errors(lint(p)))

    def test_static_route(self):
        p = load(EXAMPLES / 'smoke.json')
        r = p.device('LabR1')
        for hop in ('bad', '10.77.0.1', '10.77.0.3', '0.0.0.0'):
            r.routes = [RouteSpec('0.0.0.0/0', hop)]
            self.assertIn('下一跳', messages(errors(lint(p))))
        for hop in ('10.77.1.2', '172.20.1.1'):
            r.routes[0].next_hop = hop
            self.assertEqual([i.level for i in lint(p)], ['warning'])
        r.routes = [RouteSpec('0.0.0.0/0', '10.77.0.2'), RouteSpec('10.0.0.0/8', interface='NULL0')]
        self.assertEqual(lint(p), [])

    def test_ospf(self):
        p = load(EXAMPLES / 'smoke.json')
        o = p.device('LabR2').ospf
        o.process = 2
        area = o.areas[0]
        area.area, area.networks = '0', ['10.77.0.2/32']
        self.assertEqual(lint(p), [])
        o.router_id = '1.1.1.1'
        area.area = '1'
        area.networks.extend(['10.77.0.1/32', 'bad'])
        result = messages(lint(p))
        for phrase in ('重复', '区域不一致', '未匹配', '非法'):
            self.assertIn(phrase, result)
        area.networks = ['10.77.0.1/32']
        self.assertIn('只匹配直连链路一端', messages(lint(p)))

    def test_dhcp_exclusions(self):
        p = load(EXAMPLES / 'switch_smoke.json')
        g = p.device('LabSW').svis[1]
        g.dhcp = True
        self.assertIn('LabB', messages(lint(p)))
        for raw in ('10.77.20.10', '10.77.20.10 10.77.20.20'):
            g.dhcp_exclude = [raw]
            self.assertEqual(lint(p), [])
        g.dhcp_exclude = ['10.77.20.10 10.77.20.1']
        self.assertIn('dhcp_exclude', messages(errors(lint(p))))

    def test_nat_and_acl(self):
        p = load(EXAMPLES / 'smoke.json')
        r = p.device('LabR1')
        r.nat = [NatSpec(GE+'2')]
        result = messages(lint(p))
        for phrase in ('出口未见链路', 'IPv4', '自动 NAT ACL'):
            self.assertIn(phrase, result)
        r.nat = [NatSpec(GE+'0', acl=2001)]
        r.acls = [AclSpec(2001, ['rule 5 deny source any'])]
        self.assertNotIn('定义了 ACL', messages(validate(p)))
        self.assertIn('没有 permit', messages(lint(p)))
        r.acls[0].rules = ['rule 10 permit source 10.77.1.0 0.0.0.255']
        self.assertEqual(lint(p), [])

    def test_acl_order_uses_numbers(self):
        p = load(EXAMPLES / 'switch_smoke.json')
        acl = p.device('LabSW').acls[0]
        acl.rules.reverse()
        self.assertEqual(lint(p), [])
        acl.rules[0] = 'rule 1 permit ip'
        self.assertIn('后续规则不会命中', messages(lint(p)))
        acl.rules[0] = 'rule 1 permit tcp'
        self.assertEqual(lint(p), [])

    def test_per_vlan_cycle(self):
        p = load(EXAMPLES / 'switch_smoke.json')
        a = p.device('LabSW')
        b = DeviceSpec('Access', 'S5700', vlans=[10, 20])
        p.devices.append(b)
        for n, vid in [('3', 10), ('4', 20)]:
            for d in (a, b):
                d.ports.append(PortSpec(GE+n, 'trunk', allow=[vid]))
            p.links.append(LinkSpec(a.name, GE+n, b.name, GE+n))
        self.assertEqual(lint(p), [])
        for d in (a, b):
            d.ports[-1].allow.append(10)
        self.assertIn('二层环路', messages(lint(p)))
        self.assertFalse(errors(lint(p)))
