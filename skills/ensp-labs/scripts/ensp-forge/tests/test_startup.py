import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from ensp_forge.compiler.config import compile_all, compile_device
from ensp_forge.compiler.startup import ROUTER_MODELS, compile_startup, pack_startup
from ensp_forge.lib.models import ports_of
from ensp_forge.spec.loader import load
from ensp_forge.spec.model import NatSpec, RouteSpec, SpecError, SubIfSpec


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


class StartupTests(unittest.TestCase):
    def test_a1_same_commands_and_dependencies(self):
        p = load(EXAMPLES / 'a1_chain_restaurant.json')
        scripts, _ = compile_all(p)
        self.assertEqual(len(scripts), 13)
        for script in scripts:
            with self.subTest(device=script.device):
                online = [s.strip() for s in script.text.splitlines() if not s.startswith('#')]
                boot = compile_startup(p, p.device(script.device)).decode().splitlines()
                interactive = {'system-view', 'portswitch', 'undo shutdown', 'quit'}
                self.assertEqual([s for s in online if s not in interactive],
                                 [s.strip() for s in boot if s != '#'])
                self.assertEqual(online.count('system-view'), 1)
                self.assertIn('quit', online)
                if script.device == 'HQ-Acc1':
                    self.assertIn('portswitch', online)
                    self.assertIn('interface Vlanif99', boot)
                if script.device == 'WAN-SW':
                    self.assertNotIn('portswitch', online)
                    self.assertIn('interface Vlanif1', boot)
                if script.device == 'BR1-AR1':
                    self.assertLess(online.index('undo shutdown'), online.index('interface GigabitEthernet0/0/0.10'))
                if 'nat outbound 3999' in online:
                    self.assertLess(online.index('acl number 3999'), online.index('nat outbound 3999'))
                    self.assertNotIn('permit ip source 192.168.0.0 0.0.255.255', boot)

    def test_ac6005_nested_wlan(self):
        p = load(EXAMPLES / 'a1_chain_restaurant.json')
        d = p.device('HQ-AC')
        boot = compile_startup(p, d).decode().splitlines()
        self.assertLess(boot.index('interface Vlanif50'), boot.index('wlan'))
        self.assertIn(' capwap source interface vlanif 99', boot)
        self.assertIn('  ssid KFC-WiFi', boot)
        self.assertLess(boot.index(' vap-profile name kfc'), boot.index(' ap-group name kfc'))
        self.assertIn('  vap-profile kfc wlan 1 radio all', boot)
        self.assertIn('  ap-mac 00e0-fc4a-1b92', boot)
        self.assertIn('  ap-name HQ-AP1', boot)
        self.assertEqual(boot.count('  ap-group kfc'), 5)
        for site in ('BR1', 'BR2', 'BR3'):
            self.assertIn(f'  ap-name {site}-AP', boot)
        self.assertIn('  ssid KFC-WiFi\n quit\n vap-profile name kfc', compile_device(p, d).text)
        d.telnet = True
        with self.assertRaisesRegex(SpecError, 'Telnet'):
            compile_startup(p, d)

    def test_router_models_use_their_own_ports(self):
        p = load(EXAMPLES / 'smoke.json')
        d = p.device('LabR2')
        for model in ROUTER_MODELS:
            with self.subTest(model=model):
                d.model = model
                d.ports[0].port = ports_of(model)[0]
                boot = compile_startup(p, d).decode()
                self.assertIn(f'interface {d.ports[0].port}\r\n ip address 10.77.0.2 ', boot)

    def test_smoke_router_snapshot(self):
        p = load(EXAMPLES / 'smoke.json')
        cfg = compile_startup(p, p.device('LabR1'))
        self.assertEqual(cfg, (
            b'#\r\n sysname LabR1\r\n undo info-center enable\r\n'
            b'#\r\ninterface GigabitEthernet0/0/0\r\n ip address 10.77.0.1 255.255.255.252\r\n'
            b'#\r\ninterface GigabitEthernet0/0/1\r\n ip address 10.77.1.1 255.255.255.0\r\n'
            b'#\r\nospf 1 router-id 1.1.1.1\r\n area 0.0.0.0\r\n'
            b'  network 10.77.0.0 0.0.0.3\r\n  network 10.77.1.0 0.0.0.255\r\n'
            b'#\r\nreturn\r\n'))
        peer = compile_startup(p, p.device('LabR2'))
        self.assertIn(b'ospf 1 router-id 2.2.2.2', peer)
        self.assertNotIn(b'10.77.1.', peer)

    def test_switch_sections(self):
        p = load(EXAMPLES / 'switch_smoke.json')
        cfg = compile_startup(p, p.device('LabSW')).decode('utf-8')
        self.assertEqual(cfg, '\r\n'.join(cfg.splitlines()) + '\r\n')
        for cmd in ('system-view', 'quit', 'portswitch', '# 场景'):
            self.assertNotIn(cmd, cfg)
        sections = cfg.split('#\r\n')
        headers = [s.split('\r\n')[0] for s in sections]

        def block(header):
            self.assertEqual(headers.count(header), 1)
            return sections[headers.index(header)].splitlines()[1:]

        self.assertLess(headers.index('acl number 3000'), headers.index('interface GigabitEthernet0/0/1'))
        self.assertIn(' rule 100 permit ip', block('acl number 3000'))
        self.assertEqual(block('interface GigabitEthernet0/0/1'), [
            ' port link-type access', ' port default vlan 10', ' traffic-filter inbound acl 3000'])
        for cmd in (' vlan batch 10 20', ' ipv6', ' dhcp enable'):
            self.assertLess(headers.index(cmd), headers.index('interface Vlanif10'))
        vlan10 = block('interface Vlanif10')
        self.assertIn(' ip address 10.77.10.254 255.255.255.0', vlan10)
        self.assertIn(' ipv6 address 2001:db8:77:a::1/64', vlan10)
        self.assertIn(' dhcp select interface', vlan10)
        self.assertNotIn(' dhcp select interface', block('interface Vlanif20'))
        self.assertIn(' telnet server enable', headers)
        self.assertIn(' authentication-mode password', block('user-interface vty 0 4'))

    def test_router_nat_and_subinterface(self):
        p = load(EXAMPLES / 'smoke.json')
        p.sites[0].vlans['10'] = '192.168.10.0/24'
        d = p.device('LabR2')
        d.dhcp_enable = True
        d.subinterfaces = [SubIfSpec('GigabitEthernet0/0/1', 10, site='LAB', dhcp=True,
                                     option43='10.77.1.2')]
        d.nat = [NatSpec('GigabitEthernet0/0/0')]
        d.routes = [RouteSpec('0.0.0.0/0', next_hop='10.77.0.1')]
        cfg = compile_startup(p, d).decode()
        self.assertLess(cfg.index('acl number 3999'), cfg.index(' nat outbound 3999'))
        self.assertIn(' permit ip source 192.168.10.0 0.0.0.255', cfg)
        self.assertEqual(cfg.count('interface GigabitEthernet0/0/0\r\n'), 1)
        self.assertIn('interface GigabitEthernet0/0/1.10\r\n dot1q termination vid 10', cfg)
        self.assertIn(' dhcp select interface\r\n dhcp server option 43 sub-option 3 ascii 10.77.1.2', cfg)
        self.assertIn(' ip route-static 0.0.0.0 0.0.0.0 10.77.0.1', cfg)

    def test_unsupported_commands_fail_explicitly(self):
        p = load(EXAMPLES / 'switch_smoke.json')
        with self.assertRaisesRegex(SpecError, 'PC'):
            compile_startup(p, p.device('LabA'))
        d = p.device('LabSW')
        d.acls[0].rules.append('rule 15 unsupported')
        with self.assertRaisesRegex(SpecError, 'ACL 3000'):
            compile_startup(p, d)
        d.acls[0].rules.pop()
        d.ports[0].desc = 'uplink\r\nquit'
        with self.assertRaisesRegex(SpecError, '控制字符'):
            compile_startup(p, d)
        d.ports[0].type = 'routed'
        with self.assertRaisesRegex(SpecError, 'routed'):
            compile_startup(p, d)

    def test_zip_roundtrip(self):
        p = load(EXAMPLES / 'switch_smoke.json')
        cfg = compile_startup(p, p.device('LabSW'))
        data = pack_startup(cfg)
        self.assertEqual(data, pack_startup(cfg))
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(archive.namelist(), ['vrpcfg.cfg'])
            self.assertEqual(archive.getinfo('vrpcfg.cfg').compress_type, ZIP_DEFLATED)
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read('vrpcfg.cfg'), cfg)
