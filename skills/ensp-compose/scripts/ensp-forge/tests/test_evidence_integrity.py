"""Regression pairs for live evidence, incremental checks and offline replay."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ensp_forge import artifacts, native
from ensp_forge.compiler.project import build
from ensp_forge.compiler.startup import compile_startup, pack_startup
from ensp_forge.driver import acceptance as ac
from ensp_forge.driver.selection import changed, identity, resume
from ensp_forge.simulation import Simulator
from ensp_forge.spec.loader import load
from ensp_forge.spec.validate import errors, validate
from vrp_samples import display, ping_output


EX = Path(__file__).resolve().parents[1] / 'examples'


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = load(EX/'pc_smoke.json')
        self.topo = build(self.plan, self.root/'lab', offline=True).topo

    def test_wrong_command_or_device_rejected_everywhere(self):
        c = next(c for c in ac.derive_checks(self.plan) if c.kind == 'ipv4')
        good = display(c, c.expect + ' up up')
        for raw in (good, good.replace('<LabSW>', '<Other>'), good.replace(c.command, 'display version'),
                    good.split('\n',1)[1], good + '\ndisplay version\n<LabSW>', good.replace(c.command,c.command+' extra')):
            with self.subTest(raw=raw), patch.object(ac, 'ConsoleSession') as session:
                session.return_value.__enter__.return_value.read_until.return_value = raw
                live = ac.run_checks(self.topo, [c])
                self.assertEqual(live.all_ok, raw == good)
                report = dict(live.to_dict(), project_id=identity(self.plan,self.topo))
                report['cases'][0]['status'] = 'PASS'
                self.assertEqual(bool(resume([c],report,report['project_id'])[1]), raw == good)
                diff = artifacts.compare(self.plan,self.topo,runtime=report,require_runtime=True)
                self.assertEqual(any(r['field']==c.name for r in diff['differences']), raw != good)

    def test_probe_source_and_packet_accounting(self):
        c = next(c for c in ac.derive_checks(self.plan) if ' -a ' in c.command)
        src, dst = c.command.split()[-2:]
        raw = ping_output(c.device, dst, 4, src)
        self.assertTrue(ac._eval(c, raw)[0])
        for bad in (raw.replace(src, dst), raw.replace(f'-a {src} ', ''), raw.replace('-c 5','-c 4'),
                    raw.replace('Sequence=3','Sequence=2'), raw.replace('Sequence=5','Sequence=6'),
                    raw.replace('Request time out',''), raw.replace('bytes=56','bytes=32',1),raw.split('\n',1)[1]):
            self.assertFalse(ac._eval(c,bad)[0], bad)
        loss = ping_output(c.device, dst, 0, src)
        self.assertTrue(ac.deny_result(c,loss,True)[0])
        self.assertTrue(ac.deny_result(c,loss.replace('Request time out','',1),True)[1])

    def test_local_pc_is_not_a_probe_or_control(self):
        p = self.plan
        p.flows[1].control = 'LabB'
        p.flows[2].destination = '10.77.20.10'
        self.assertEqual(len(errors(validate(p))), 2)
        engine = Simulator(p)
        for name, dest in [('LabB','10.77.20.10'), ('LabA','LabA'), ('LabA','2001:db8:77:a::10')]:
            self.assertEqual(engine.trace(name, dest, 6 if ':' in dest else 4)['failure']['kind'], 'self_probe')

    def test_invalid_and_duplicate_pc_mac_cannot_ship(self):
        original = self.topo.read_text()
        devices = artifacts._read(self.topo)['devices']
        a, b = [devices[n]['settings']['simpc_mac'] for n in ('LabA','LabB')]
        for mac in (a, a.lower().replace('-',':'), '00-00-00-00-00-00', '01-22-33-44-55-66','zzzz'):
            self.topo.write_text(original.replace(b,mac))
            self.assertFalse(artifacts.compare(self.plan,self.topo,strict=True)['ok'])
            with self.assertRaises(ValueError):
                artifacts.package(self.plan,self.topo,self.root/'broken.zip')
            with self.assertRaises(ValueError):
                native.recover(artifacts._read(self.topo), [])
        self.topo.write_text(original.replace(b,'02-22-33-44-55-66'))
        self.assertTrue(artifacts.compare(self.plan,self.topo,strict=True)['ok'])

    def test_remote_site_and_uncovered_sta(self):
        p = load(EX/'a1_chain_restaurant.json')
        sta = deepcopy(p.device('HQ-STA'))
        sta.name,sta.site = 'BR1-STA','BR1'
        p.devices.append(sta)
        c, = [c for c in ac.derive_checks(p) if c.kind=='station' and c.name.startswith('BR1-STA')]
        self.assertEqual((c.device,c.ap_names), ('HQ-AC', ('BR1-AP',)))
        mac,vlan,cidr,ssid = c.expect.split()
        self.assertEqual(cidr, '192.168.150.254/24')
        address = '192.168.150.123'
        raw = display(c, f'{mac} 2 BR1-AP 1/1 5G - -/- - {vlan} {address} {ssid}')+'\n'+ping_output(c.device,address)
        self.assertTrue(ac._eval(c,raw)[0])
        for bad in (raw.replace('2 BR1-AP','0 HQ-AP1'),raw.replace('2 BR1-AP','1 BR1-AP'),
                    raw.replace('1/1','9/8'), raw.replace('150.123','50.123')):
            self.assertFalse(ac._eval(c,bad)[0])
        sta.site = 'NO-AP'
        self.assertIn(sta.name,str(ac.uncovered_items(p)))

    def test_implicit_ap_list_is_used_in_saved_configuration(self):
        p = load(EX/'sta_smoke.json')
        ac_device = p.device('LabAC')
        ac_device.wlan.aps = None
        checks = [c for c in ac.derive_checks(p) if c.kind in ('sysname', 'ap', 'vap', 'station')]
        self.assertEqual([c.ap_names for c in checks], [('LabAP',)] * 4)
        ac_device.wlan.aps = []
        self.assertEqual(p.ap_names(ac_device), ())
        self.assertIn('LabSTA', str(ac.uncovered_items(p)))

    def test_wireless_is_one_resume_group(self):
        p = load(EX/'sta_smoke.json')
        checks = [c for c in ac.derive_checks(p) if c.kind in ('ap','vap','station')]
        ap,vap,sta = checks
        responses = [display(ap,'0 00e0-fcfd-08cd LabAP lab 10.77.99.189 AP6050DN nor 1 2M'),
                     display(vap,'0 LabAP 0 1 00E0-FCFD-08CD ON WPA2-PSK 0 Forge-Lab\n'
                                 '0 LabAP 1 1 00E0-FCFD-08DD ON WPA2-PSK 1 Forge-Lab'),
                     display(sta,'5489-985b-ca17 0 LabAP 1/1 5G 11a 0/0 - 50 10.77.50.51 Forge-Lab')
                     +'\n'+ping_output('LabAC','10.77.50.51')]
        report = ac.AcceptanceReport([ac.CheckResult(c,True,raw) for c,raw in zip(checks,responses)])
        record = dict(report.to_dict(),project_id='id')
        self.assertEqual(resume(checks,record,'id')[0], [])
        topo = build(p,self.root/'wireless',offline=True).topo
        self.assertTrue(artifacts.compare(p,topo,runtime=record,diff=True)['ok'])
        for i, before, after in ((0,'nor 1','nor 0'), (1,'PSK 1','PSK 0'),
                                 (2,'1/1 5G','0/1 5G'), (2,'1/1 5G','0/1 2.4G')):
            invalid = deepcopy(record)
            invalid['cases'][i]['output'] = responses[i].replace(before,after)
            self.assertEqual(resume(checks,invalid,'id'), (checks,[]))
            self.assertFalse(artifacts.compare(p,topo,runtime=invalid,diff=True)['ok'])
            with patch.object(ac,'ConsoleSession') as session:
                conn = session.return_value.__enter__.return_value
                conn.read_until.side_effect = [ac.display_snapshot(c.command,r['output'])
                                               for c,r in zip(checks,invalid['cases'])]
                self.assertFalse(ac.run_checks(topo,checks).all_ok)
                self.assertEqual(conn.send_line.call_count,3)
        for c, raw, before, after in ((vap, responses[1], 'LabAP', 'other'),
                                      (vap, responses[1], '0 1 00E0', '0 2 00E0'),
                                      (sta, responses[2], 'ca17', 'ca18')):
            line = raw.splitlines()[1]
            conflict = raw.replace(line, line + '\n' + line.replace(before, after))
            self.assertFalse(ac._eval(c, conflict)[0])
        for i, raw in enumerate(responses):
            invalid = deepcopy(record)
            invalid['cases'][i]['output'] = raw.replace('LabAP','other')
            self.assertEqual(resume(checks,invalid,'id'), (checks,[]))

    def test_each_dhcp_interface_has_its_own_proof(self):
        p = load(EX/'a1_chain_restaurant.json')
        cases = [c for c in ac.derive_checks(p) if c.device=='BR1-AR1' and c.kind=='dhcp_interface']
        self.assertEqual(len(cases), 6)
        c, = [c for c in cases if c.command.endswith('.99')]
        port = c.command.split()[-1]
        good = display(c, f'#\ninterface {port}\n{c.expect}\n#\nreturn')
        self.assertTrue(ac._eval(c,good)[0])
        for bad in (good.replace('dhcp select interface',''),good.replace('99.5','99.6'),
                    good.replace('return', f'interface {port}\n#\nreturn'),
                    good.replace('return', 'interface Vlanif20\n#\nreturn'),
                    good.replace('interface '+port+'\n','interface GE0/0/0.98\n'),good.replace('199.11','199.12')):
            self.assertFalse(ac._eval(c,bad)[0])
        p.device('BR1-AR1').subinterfaces[0].dhcp = False
        self.assertEqual(len([c for c in ac.derive_checks(p) if c.device=='BR1-AR1' and c.kind=='dhcp_interface']),5)

    def test_s5700_merges_adjacent_dhcp_exclusions(self):
        p = load(EX/'a1_chain_restaurant.json')
        c, = [c for c in ac.derive_checks(p) if c.device == 'HQ-Core' and c.kind == 'dhcp_interface'
              and c.command.endswith(' Vlanif99')]
        raw = display(c, '#\ninterface Vlanif99\n ip address 192.168.99.254 255.255.255.0\n'
                         ' dhcp select interface\n dhcp server excluded-ip-address 192.168.99.5\n'
                         ' dhcp server excluded-ip-address 192.168.99.11 192.168.99.12\n#\nreturn')
        self.assertTrue(ac._eval(c, raw)[0])
        for span in ('', '192.168.99.11', '192.168.99.11 192.168.99.13', '192.168.99.5 192.168.99.12',
                     '192.168.99.12 192.168.99.11', 'invalid', '192.168.99.11 extra 192.168.99.12'):
            with self.subTest(span=span):
                self.assertFalse(ac._eval(c, raw.replace('192.168.99.11 192.168.99.12', span))[0])

    def test_dhcp_split_ranges_preserve_gaps_and_option43(self):
        prefix = 'dhcp server excluded-ip-address '
        option = 'dhcp server option 43 sub-option 3 ascii 192.168.99.5'
        c = ac.Check('DHCP', 'Core', 'display current-configuration interface Vlanif99',
                     'dhcp_interface', f'dhcp select interface\n{option}\n{prefix}10.0.0.254 10.0.1.2')
        split = f'{prefix}10.0.1.1 10.0.1.2\n{prefix}10.0.0.254 10.0.1.0'
        raw = display(c, f'#\ninterface Vlanif99\ndhcp select interface\n{split}\n{option}\n#\nreturn')
        self.assertTrue(ac._eval(c, raw)[0])
        for bad in (raw.replace('10.0.1.0', '10.0.0.255'), raw.replace(option, ''),
                    raw.replace(option, option + '\n' + option), raw.replace('99.5', '99.6'),
                    raw.replace('dhcp select interface', 'dhcp select global')):
            self.assertFalse(ac._eval(c, bad)[0])

    def test_sta_uses_local_interface_and_rejects_reserved_addresses(self):
        p = load(EX/'a1_chain_restaurant.json')
        svi = p.device('HQ-AC').svis[0]
        svi.ip = '192.168.50.102/24'
        svi.dhcp_exclude = ['192.168.50.10 192.168.50.20']
        p.device('HQ-Acc1').loopback = '192.168.50.30/32'
        c, = [c for c in ac.derive_checks(p) if c.kind=='station']
        self.assertIn(svi.ip,c.expect)
        mac,vlan,_,ssid = c.expect.split()
        for suffix in (10,15,20,21,30,102):
            addr = f'192.168.50.{suffix}'
            out = display(c,f'{mac} 0 HQ-AP1 0/1 2.4G - -/- - {vlan} {addr} {ssid}')
            self.assertEqual(ac._eval(c,out+'\n'+ping_output(c.device,addr))[0],suffix==21)

    def test_wlan_validation_and_independent_startup_recovery(self):
        plan = load(EX/'sta_smoke.json')
        topo = build(plan,self.root/'sta',offline=True).topo
        image = next(topo.parent.glob('*/vrpcfg.zip'))
        original = compile_startup(plan,plan.device('LabAC'))
        key = plan.device('LabAC').wlan.password.encode()
        for field, value in [('vlan',1234),('security','nonsense'),('auth_mode','unknown'),
                             ('password','xx'),('password','a'*64),('password','bad\nsecret'),('capwap_source_vlan',42)]:
            p = deepcopy(plan)
            d = p.device('LabAC')
            setattr(d.wlan,field,value)
            issues = errors(validate(p))
            self.assertTrue(issues, field)
            if field=='password':
                self.assertNotIn(value,str(issues))
            with self.assertRaises(ValueError):
                build(p,self.root/'invalid',offline=True)
            if field in ('security','password','vlan'):
                token = {'security':b'wpa2 psk', 'password':key, 'vlan':b'service-vlan vlan-id 50'}[field]
                replacement = (f'service-vlan vlan-id {value}' if field=='vlan' else value).encode()
                image.write_bytes(pack_startup(original.replace(token,replacement)))
                with self.assertRaises(ValueError):
                    native.recover(artifacts._read(topo),[])
                self.assertFalse(artifacts.compare(p,topo,strict=True)['ok'])
                with self.assertRaises(ValueError):
                    artifacts.package(p,topo,self.root/'bad.zip')
                self.assertFalse((self.root/'bad.zip').exists())
        p = load(EX/'a1_chain_restaurant.json')
        p.site('BR1').vlans.pop('50')
        self.assertTrue(any('AP 站点 BR1' in x.message for x in errors(validate(p))))

    def test_saved_pc_lease_and_server_identity(self):
        original = self.topo.read_text()
        for ip, mask, gateway, valid in [('0.0.0.0','0.0.0.0','0.0.0.0',True),
                ('10.77.10.251','255.255.255.0','10.77.10.254',True),
                ('999.1.1.1','255.255.255.0','10.77.10.254',False),
                ('10.77.10.251','255.1.2.3','10.77.10.254',False),
                ('10.77.10.251','255.255.255.0','garbage',False),
                ('10.77.10.251','255.255.255.0','10.77.20.254',False),
                ('0.0.0.0','255.255.255.0','0.0.0.0',False)]:
            text = original
            for field, value in zip(('ip','mask','gateway'),(ip,mask,gateway)):
                text = text.replace(f'-simpc_{field} 0.0.0.0',f'-simpc_{field} {value}')
            self.topo.write_text(text)
            for strict in (False,True):
                self.assertEqual(artifacts.compare(self.plan,self.topo,strict=strict)['ok'],valid)
            if not valid:
                with self.assertRaises(ValueError):
                    artifacts.package(self.plan,self.topo,self.root/'lease.zip')
        topo = build(load(EX/'compose_smoke.json'),self.root/'server',offline=True).topo
        card = next(topo.parent.glob('*/PC.xml'))
        original = card.read_text(encoding='utf-16')
        mac = artifacts._read(topo)['devices']['LabServer']['settings']['eth']
        for bad in ('00-00-00-00-00-00','02-12-34-56-78-90'):
            card.write_text(original.replace(mac,bad),encoding='utf-16')
            with self.assertRaisesRegex(ValueError,'PC.xml'):
                native.recover(artifacts._read(topo),[])

    def test_incremental_route_presence_and_removal(self):
        old = load(EX/'a1_chain_restaurant.json')
        for field,value in (('next_hop','192.168.99.5'),('preference',80)):
            p = deepcopy(old)
            setattr(p.device('HQ-Acc1').routes[0], field, value)
            cases = changed(old,p,ac.derive_checks(p))
            added, = [c for c in cases if c.kind=='route_added']
            removed, = [c for c in cases if c.kind=='removed']
            for c in (added,removed):
                raw = display(c, '#\nsysname HQ-Acc1\n#\nset authentication password cipher SECRET\n#\n{}\n#\nreturn')
                for line, ok in [(added.expect[3:],True),(removed.expect[3:],False),('',c is removed)]:
                    result, out = ac._eval(c,raw.format(line))
                    self.assertEqual(result,ok)
                    self.assertNotIn('SECRET',out)
                self.assertFalse(ac._eval(c,raw.format(added.expect[3:]).replace('return',''))[0])
        base = deepcopy(old)
        base.device('HQ-Acc1').routes.clear()
        checks = changed(base,old,ac.derive_checks(old))
        self.assertEqual([c.kind for c in checks if c.command=='display current-configuration'],['route_added'])

    def test_removed_default_route_requires_complete_config(self):
        old = load(EX/'a1_chain_restaurant.json')
        p = deepcopy(old)
        p.device('HQ-Acc1').routes.clear()
        c, = [c for c in changed(old,p,ac.derive_checks(p)) if c.kind=='removed']
        def check(line):
            return ac._eval(c,display(c, f'#\nsysname HQ-Acc1\n#\n{line}\n#\nreturn'))[0]
        self.assertTrue(check(''))
        self.assertTrue(check('ip route-static 0.0.0.0 0 192.168.99.253'))
        self.assertFalse(check('ip route-static 0.0.0.0 0.0.0.0 192.168.99.254'))
        self.assertFalse(check('ip route-static 0.0.0.0 0 192.168.99.254 preference 60'))
        self.assertFalse(check('ip route-static unknown'))
