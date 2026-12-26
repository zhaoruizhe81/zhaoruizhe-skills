import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from openpyxl import load_workbook

from ensp_forge.compiler.config import compile_sections, gateway_label
from ensp_forge.compiler.xlsx import write
from ensp_forge.spec.lint import lint
from ensp_forge.spec.model import Planning, SpecError, SubIfSpec
from ensp_forge.spec.validate import errors, validate


AR_PORT = 'GigabitEthernet0/0/0'
SW_PORT = 'GigabitEthernet0/0/1'
TAGS = [10, 20, 30, 40, 50, 99]


def split_plan():
    vids = [*TAGS, 100]
    return Planning.parse({
        'name': 'Split', 'static_exit': True,
        'vlans': [{'id': v, 'name': f'V{v}', 'transit': v == 100} for v in vids],
        'sites': [{'code': 'HQ', 'ipv6_prefix': '2001:db8::/48',
                   'vlans': {str(v): f'10.0.{v}.0/24' for v in TAGS}}],
        'devices': [
            {'name': 'AR', 'model': 'AR2220', 'ipv6': True, 'site': 'HQ',
             'ports': [{'port': AR_PORT, 'type': 'routed', 'ip': '192.0.2.1/30'}],
             'subinterfaces': [{'port': AR_PORT, 'vlan': v, 'site': 'HQ', 'ipv6_only': True}
                               for v in TAGS]},
            {'name': 'Core', 'model': 'S5700', 'ipv6': False, 'site': 'HQ', 'vlans': vids,
             'ports': [{'port': SW_PORT, 'type': 'trunk', 'pvid': 100, 'allow': vids}],
             'dhcp_enable': True,
             'svis': [{'vlan': v, 'site': 'HQ', 'dhcp': True} for v in TAGS]
                     + [{'vlan': 100, 'ip': '192.0.2.2/30'}]},
        ],
        'links': [{'a': 'AR', 'a_port': AR_PORT, 'b': 'Core', 'b_port': SW_PORT}],
    })


class TestIPv6Only(unittest.TestCase):
    def test_split_stack_with_routed_parent(self):
        p = split_plan()
        self.assertEqual(errors(validate(p)), [])
        self.assertEqual(lint(p), [])
        for online in (True, False):
            sections = {s.header: s.commands for s in compile_sections(p, p.device('AR'), online=online)}
            self.assertIn('ip address 192.0.2.1 255.255.255.252', sections[f'interface {AR_PORT}'])
            for v in TAGS:
                self.assertEqual(sections[f'interface {AR_PORT}.{v}'], [
                    f'dot1q termination vid {v}', 'ipv6 enable', f'ipv6 address 2001:db8:0:{v:x}::1/64'])
        trunk = p.device('Core').ports[0]
        trunk.allow.remove(20)
        trunk.pvid = 10
        issues = ' '.join(map(str, lint(p)))
        self.assertIn('未放通子接口 VLAN [20]', issues)
        self.assertIn('PVID 10', issues)

    def test_workbook_uses_actual_gateway(self):
        p = split_plan()
        core = p.device('Core')
        core.svis[0].ip = '10.0.10.1/24'
        with TemporaryDirectory() as tmp:
            book = load_workbook(write(p, Path(tmp) / 'split.xlsx'))
            ar = book['设备清单']['E2'].value
            self.assertIn(f'{AR_PORT}.99 2001:db8:0:63::1/64', ar)
            self.assertNotIn('10.0.', ar)
            self.assertEqual(book['IP-VLAN 规划']['G5'].value, '10.0.10.1')
            self.assertIn('10.0.10.1', book['IP-VLAN 规划']['H5'].value)
            book.close()
        core.svis.pop(0)
        self.assertEqual(gateway_label(p, 'HQ', 10), '—')

    def test_explicit_address_without_site_and_legacy_default(self):
        p = split_plan()
        ar = p.device('AR')
        fields = {'port': AR_PORT, 'vlan': 10, 'ipv6': '2001:db8:0:a::2/64'}
        ar.subinterfaces[0] = SubIfSpec.parse(dict(fields, ipv6_only=True), 'sub')
        self.assertEqual(errors(validate(p)), [])
        self.assertEqual(lint(p), [])
        sections = compile_sections(p, ar, online=True)
        self.assertTrue(any('ipv6 address 2001:db8:0:a::2/64' in s.commands for s in sections))
        ar.subinterfaces[0] = SubIfSpec.parse(dict(fields, site='HQ'), 'sub')
        self.assertFalse(ar.subinterfaces[0].ipv6_only)
        self.assertIn('10.0.10.254', str(errors(validate(p))))

    def test_invalid_mode(self):
        for extra in ({'ip': '10.0.10.1/24'}, {'dhcp': True}, {'option43': '10.0.10.2'},
                      {'dhcp_exclude': ['10.0.10.3']}, {'ipv6_only': 1}, {'site': None}):
            with self.subTest(extra=extra), self.assertRaisesRegex(SpecError, 'ipv6_only'):
                SubIfSpec.parse({'port': AR_PORT, 'vlan': 10, 'site': 'HQ', 'ipv6_only': True, **extra}, 'sub')
        p = split_plan()
        ar = p.device('AR')
        ar.ipv6 = False
        self.assertIn('ipv6_only', str(errors(validate(p))))
        ar.ipv6 = True
        p.device('Core').ipv6 = True
        self.assertIn('2001:db8:0:a::1', str(errors(validate(p))))
        p.site('HQ').ipv6_prefix = ''
        self.assertIn('ipv6_prefix', str(errors(validate(p))))
        with self.assertRaisesRegex(SpecError, 'ipv6_prefix'):
            compile_sections(p, ar, online=False)
