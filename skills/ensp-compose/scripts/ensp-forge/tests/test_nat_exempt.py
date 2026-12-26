import unittest
from pathlib import Path

from ensp_forge.compiler.config import compile_device, compile_sections, nat_acl_rules
from ensp_forge.driver.acceptance import _matches, derive_checks
from ensp_forge.spec.loader import load
from ensp_forge.spec.model import AclSpec, NAT_ACL_BASE
from ensp_forge.spec.validate import errors, validate


class NatExemption(unittest.TestCase):
    def setUp(self):
        self.plan = load(Path(__file__).resolve().parents[1] / 'examples/a1_chain_restaurant.json')
        self.routers = [d for d in self.plan.devices if d.nat]

    def test_a1_internal_destinations_precede_all_business_sources(self):
        self.assertTrue(3000 <= NAT_ACL_BASE <= 3999)
        self.assertEqual(len(self.routers), 4)
        transit = {v.id for v in self.plan.vlans if v.transit}
        business = {cidr.split('/')[0] + ' 0.0.0.255' for site in self.plan.sites
                    for vid, cidr in site.vlans.items() if int(vid) not in transit}
        self.assertEqual(len(business), 24)
        checks = derive_checks(self.plan)
        for router in self.routers:
            with self.subTest(router=router.name):
                cfg = compile_device(self.plan, router).text
                self.assertIn(f'nat outbound {NAT_ACL_BASE}', cfg)
                section = cfg.split(f'acl number {NAT_ACL_BASE}\n')[1].split('quit')[0]
                rules = [s.strip() for s in section.splitlines() if s.strip().startswith('rule ')]
                offline = next(s for s in compile_sections(self.plan, router, online=False)
                               if s.header == f'acl number {NAT_ACL_BASE}')
                self.assertEqual(offline.commands, rules)
                self.assertEqual([int(s.split()[1]) for s in rules], list(range(5, 241, 5)))
                self.assertEqual({s.split(' ', 2)[2] for s in rules[:24]},
                                 {'deny ip destination ' + net for net in business})
                self.assertEqual({s.split(' ', 2)[2] for s in rules[24:]},
                                 {'permit ip source ' + net for net in business})
                acl = [c for c in checks if c.device == router.name and
                       c.command == f'display acl {NAT_ACL_BASE}']
                self.assertCountEqual([c.expect for c in acl], rules)
                output = f'Advanced ACL {NAT_ACL_BASE}, 48 rules\n' + '\n'.join(rules)
                self.assertTrue(all(_matches(c, output) for c in acl))
                self.assertFalse(all(_matches(c, output.replace('deny', 'permit')) for c in acl))

    def test_merge_exact_neighbors_only(self):
        self.plan.sites = self.plan.sites[:1]
        transit = next(v.id for v in self.plan.vlans if v.transit)
        self.plan.sites[0].vlans = {'10': '10.0.0.0/24', '20': '10.0.1.0/24',
                                    '30': '10.0.3.0/24', str(transit): '10.0.2.0/30'}
        self.assertEqual(nat_acl_rules(self.plan), [
            'rule 5 deny ip destination 10.0.0.0 0.0.1.255',
            'rule 10 deny ip destination 10.0.3.0 0.0.0.255',
            'rule 15 permit ip source 10.0.0.0 0.0.1.255',
            'rule 20 permit ip source 10.0.3.0 0.0.0.255',
        ])

    def test_explicit_basic_and_advanced_rules_are_preserved(self):
        router = self.routers[0]
        for number, rule in [(2000, 'rule 10 permit source 10.0.0.0 0.0.0.255'),
                             (NAT_ACL_BASE, 'rule 10 permit ip source 10.0.0.0 0.0.0.255')]:
            with self.subTest(number=number):
                router.acls = [AclSpec(number, [rule])]
                router.nat[0].acl = number
                self.assertFalse(errors(validate(self.plan)))
                cfg = compile_device(self.plan, router).text
                self.assertIn(f'nat outbound {number}', cfg)
                section = cfg.split(f'acl number {number}\n')[1].split('quit')[0]
                self.assertEqual([s.strip() for s in section.splitlines() if s.strip().startswith('rule ')], [rule])
                self.assertEqual([c.expect for c in derive_checks(self.plan)
                                  if c.device == router.name and c.kind == 'acl_rule'], [rule])
