import unittest
from pathlib import Path

from ensp_forge.compiler.config import compile_device
from ensp_forge.compiler.startup import compile_startup
from ensp_forge.driver.acceptance import _matches, derive_checks
from ensp_forge.spec.loader import load
from ensp_forge.spec.model import SpecError


PORT = 'GigabitEthernet0/0/0.30'
BIND = 'traffic-filter inbound ipv6 acl 3001'
DENY = 'rule 5 deny ipv6 source 2001:DB8:1:1E::/64 destination 2001:DB8:1:A::/64'


class IPv6ACL(unittest.TestCase):
    def setUp(self):
        self.plan = load(Path(__file__).resolve().parents[1] / 'examples/a1_chain_restaurant.json')
        self.core = self.plan.device('HQ-AR1')

    def test_router_subinterface(self):
        for cfg in (compile_device(self.plan, self.core).text,
                    compile_startup(self.plan, self.core).decode()):
            lines = [s.strip() for s in cfg.splitlines()]
            acl = lines.index('acl ipv6 number 3001')
            port = lines.index('interface ' + PORT)
            self.assertLess(acl, port)
            self.assertEqual(lines[acl+1:acl+4], [
                'rule 5 deny ipv6 source 2001:db8:1:1e:: 64 destination 2001:db8:1:a:: 64',
                'rule 10 deny ipv6 source 2001:db8:1:1e:: 64 destination 2001:db8:1:28:: 64',
                'rule 100 permit ipv6'])
            self.assertEqual(lines.count(BIND), 1)
            self.assertGreater(lines.index(BIND), port)
            block = lines[port+1:lines.index(BIND)]
            self.assertIn('ipv6 nd ns multicast-enable', block)
            self.assertFalse(any(s in ('quit', '#') or s.startswith('interface ') for s in block))

    def test_rule_evidence(self):
        checks = [c for c in derive_checks(self.plan) if c.command == 'display acl ipv6 3001']
        self.assertEqual(len(checks), 3)
        out = f'Advanced IPv6 ACL 3001, 2 rules\r\n {DENY}\r\n rule 100 permit ipv6'
        self.assertFalse(any(_matches(c, out) for c in checks))
        cctv = DENY.replace('rule 5', 'rule 10').replace(':A::', ':28::')
        full = out.replace('2 rules', '3 rules').replace('rule 100', f'{cctv} (2 matches)\n rule 100')
        self.assertTrue(all(_matches(c, full) for c in checks))
        self.assertTrue(_matches(checks[0], full.replace(DENY, '\x1b[42D   ' + DENY)))
        for bad in (full.replace('3 rules', '4 rules'), full.replace('3 rules', '4 rules\n rule 1 permit ipv6'),
                    full.replace(DENY, 'rule 6 permit ipv6')):
            self.assertFalse(any(_matches(c, bad) for c in checks))
        for wrong in ('Advanced IPv6 ACL 3002', 'Advanced ACL 3001', 'display acl ipv6 3001'):
            self.assertFalse(_matches(checks[0], full.replace('Advanced IPv6 ACL 3001', wrong)))
        for bad in (full.replace('/64', '/65'), full.replace('deny', 'permit'),
                    full.replace(':A::', ':B::'), full + '\n' + DENY):
            self.assertFalse(_matches(checks[0], bad))

    def test_binding_and_manual_evidence(self):
        checks = derive_checks(self.plan)
        check, = [c for c in checks if c.expect == BIND]
        out = f'interface {PORT}\n traffic-filter inbound acl 3000\n {BIND}\n#'
        self.assertTrue(_matches(check, out))
        for bad in (out.replace(PORT, 'GigabitEthernet0/0/1'), out.replace('ipv6 ', ''),
                    out.replace('inbound', 'outbound'), out.replace(BIND, '#\n' + BIND)):
            self.assertFalse(_matches(check, bad))
        self.assertTrue(any(c.manual and 'IPv6 ACL 3001' in c.name for c in checks))

    def test_reject_invalid_rules_and_bindings_in_both_modes(self):
        acl = self.core.ipv6_acls[0]
        ap = self.core.ipv6_acl_applies[0]
        for obj, attr, bad in [(acl, 'rules', ['rule 5 permit ip']),
                               (acl, 'rules', ['rule 1 deny ipv6 source 2001:db8:: 129']),
                               (acl, 'rules', ['rule 1 deny ipv6', 'rule 1 permit ipv6']),
                               (ap, 'acl', 3000), (ap, 'interface', 'Vlanif30'),
                               (ap, 'direction', 'both'), (self.core, 'ipv6', False)]:
            old = getattr(obj, attr)
            setattr(obj, attr, bad)
            for compile_cfg in (compile_device, compile_startup):
                with self.subTest(attr=attr, bad=bad, compiler=compile_cfg.__name__):
                    with self.assertRaises(SpecError):
                        compile_cfg(self.plan, self.core)
            setattr(obj, attr, old)
