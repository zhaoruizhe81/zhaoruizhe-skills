"""离线验收回归。表格列序取自 references/vrp-quirks.md。"""

import unittest
from pathlib import Path
from unittest.mock import patch
from vrp_samples import display, ping_output

from ensp_forge.driver import acceptance as acc
from ensp_forge.driver.topology import TopoEntry
from ensp_forge.spec import loader


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/a1_chain_restaurant.json"


class TestReport(unittest.TestCase):
    def setUp(self):
        self.manual = acc.Check("截图", "PC", "ping", manual=True)
        self.ping = acc.Check("连通", "AR", "ping -c 5 192.0.2.1")
        self.entry = TopoEntry("AR", "AR2220", 2001, "1")
        self.sessions = self.enter_patch("ConsoleSession")
        self.devices = self.enter_patch("reachable_devices")
        self.devices.return_value = []

    def enter_patch(self, name):
        mock = patch.object(acc, name)
        self.addCleanup(mock.stop)
        return mock.start()

    def test_empty_and_manual_only(self):
        self.assertFalse(acc.run_checks("mock", []).all_ok)
        report = acc.run_checks("mock", [self.manual])
        self.assertFalse(report.all_ok)
        self.assertEqual(report.passed, 0)
        self.assertEqual(report.to_dict()["cases"][0]["status"], "MANUAL")
        self.assertNotIn("PASS", report.text())
        self.sessions.assert_not_called()

    def test_missing_every_device(self):
        checks = acc.derive_checks(loader.load(str(EXAMPLE)))
        report = acc.run_checks("mock", checks)
        data = report.to_dict()
        self.assertFalse(data["all_ok"])
        self.assertEqual(data["total"], len(checks))
        self.assertEqual(data["manual"], 3)
        self.assertEqual(data["auto_total"], len(checks) - 3)
        self.assertTrue(all(c["status"] == "FAIL" and c["output"]
                            for c in data["cases"] if not c["manual"]))
        self.sessions.assert_not_called()

    def test_partial_topology_and_one_session(self):
        self.devices.return_value = [self.entry]
        console = self.sessions.return_value.__enter__.return_value
        console.read_until.side_effect = [ping_output('AR', '192.0.2.1', 1), "display saved-configuration\nsysname AR\n<AR>"]
        saved = acc.Check("保存", "AR", "display saved-configuration", "sysname", "sysname AR")
        missing = acc.Check("缺失", "SW", "ping 192.0.2.1")
        report = acc.run_checks("mock", [self.manual, self.ping, missing, saved])
        self.assertEqual((report.passed, report.auto_total), (2, 3))
        self.assertFalse(report.all_ok)
        self.sessions.assert_called_once()
        self.assertEqual([c.args[0] for c in console.send_line.call_args_list],
                         [self.ping.command, saved.command])

    def test_display_reuses_output_but_ping_runs_each_time(self):
        self.devices.return_value = [self.entry]
        console = self.sessions.return_value.__enter__.return_value
        command = 'display acl 3000'
        output = command+'\r\nAdvanced ACL 3000, 1 rules\r\n rule 5 permit ip\r\n<AR>'
        console.read_until.side_effect = [output, ping_output('AR', '192.0.2.1', 1), '100% packet loss']
        missing = acc.Check('A', 'AR', command, 'acl_rule', 'rule 10 deny ip')
        present = acc.Check('B', 'AR', command, 'acl_rule', 'rule 5 permit ip')
        report = acc.run_checks('mock', [missing, self.ping, present, self.ping])
        self.assertEqual([r.ok for r in report.results], [False, True, True, False])
        self.assertEqual([r.detail for r in report.results[:2]], [output, output])
        self.assertEqual([c.args[0] for c in console.send_line.call_args_list],
                         [command, self.ping.command, self.ping.command])
        self.assertEqual(console.ensure_user_view.call_count, 3)

    def test_display_retries_after_failed_read(self):
        self.devices.return_value = [self.entry]
        console = self.sessions.return_value.__enter__.return_value
        console.read_until.side_effect = [TimeoutError(), '', 'Error: Wrong parameter', 'display saved-configuration\nsysname AR\n<AR>']
        check = acc.Check('保存', 'AR', 'display saved-configuration', 'sysname', 'sysname AR')
        report = acc.run_checks('mock', [check] * 5)
        self.assertEqual([r.ok for r in report.results], [False, False, False, True, True])
        self.assertEqual(console.send_line.call_count, 4)

    def test_dead_console_fails_all_without_per_rule_timeout(self):
        self.devices.return_value = [self.entry]
        console = self.sessions.return_value.__enter__.return_value
        console.ensure_user_view.side_effect = acc.ConsoleError('timeout')
        report = acc.run_checks('mock', [self.ping] * 48)
        self.assertEqual((report.passed, report.auto_total), (0, 48))
        self.assertEqual(console.ensure_user_view.call_count, 2)

    def test_display_cache_scoped_to_device_and_run(self):
        self.devices.return_value = [self.entry, TopoEntry('SW', 'S5700', 2002, '2')]
        console = self.sessions.return_value.__enter__.return_value
        console.read_until.side_effect = [f'display saved-configuration\nsysname {n}\n<{d}>'
                                          for n, d in [('AR','AR'),('SW','SW'),('Old','AR'),('SW','SW')]]
        checks = [acc.Check('保存', name, 'display saved-configuration', 'sysname', f'sysname {name}')
                  for name in ('AR', 'SW')]
        self.assertTrue(acc.run_checks('mock', checks, jobs=1).all_ok)
        self.assertEqual([r.ok for r in acc.run_checks('mock', checks, jobs=1).results], [False, True])
        self.assertEqual(console.send_line.call_count, 4)

    def test_manual_does_not_override_automatic_success(self):
        self.devices.return_value = [self.entry]
        self.sessions.return_value.__enter__.return_value.read_until.return_value = ping_output('AR', '192.0.2.1')
        report = acc.run_checks("mock", [self.manual, self.ping])
        self.assertTrue(report.all_ok)
        self.assertEqual((report.passed, report.auto_total), (1, 1))
        self.assertEqual([r.status for r in report.results], ["PASS", "MANUAL"])

    def test_ambiguous_topology(self):
        for other in (TopoEntry("AR", "AR2220", 2002, "2"), TopoEntry("SW", "S5700", 2001, "2")):
            self.devices.return_value = [self.entry, other]
            self.assertFalse(acc.run_checks("mock", [self.ping]).all_ok)
        self.sessions.assert_not_called()


class TestVrpOutput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checks = acc.derive_checks(loader.load(str(EXAMPLE)))

    def verify(self, check, good, *bad):
        if check.command.startswith('display ') and check.kind != 'station':
            def wrap(s):
                return s if s.startswith(check.command) else display(check, s)
            good, bad = wrap(good), [wrap(s) for s in bad]
        self.assertEqual(acc._eval(check, good), (True, good), check.name)
        for out in bad:
            with self.subTest(check=check.name, out=out):
                self.assertEqual(acc._eval(check, out), (False, out))

    def find(self, kind, device=None):
        return next(c for c in self.checks if c.kind == kind and not c.manual
                    and (device is None or c.device == device))

    def test_ping_statistics(self):
        check = self.find('ping')
        target = check.command.split()[-1]
        good = ping_output(check.device, target, 4, check.command.split()[-2])
        self.verify(check, good, good.replace(target, '192.0.2.1'), '0.00% packet loss',
                    good.replace('Reply from '+target, 'Reply from 192.0.2.1', 1),
                    good.replace('--- '+target, '--- 192.0.2.1'), good.replace('20.00%', '0.00%'),
                    good.replace('PING '+target, 'PING 192.0.2.1'), good.replace(target,'192.0.2.1',1),
                    "100.00% packet loss", "10.00% packet loss", "0 packet(s) received\n0.00% packet loss",
                    "1 packet(s) received\n100.00% packet loss", "100.00% packet loss\n0.00% packet loss",
                    "Error: Wrong parameter\n0.00% packet loss")

    def test_ipv6_target_checked_by_value(self):
        c = acc.Check('v6', 'AR', 'ping ipv6 -c 5 2001:db8::a', 'flow', 'allow')
        good = ping_output('AR', '2001:0DB8::A')
        self.verify(c, good, good.replace('::A', '::B'), good.replace('::A', '::B', 1))

    def test_sta_ping_matches_assigned_address(self):
        c = self.find('station')
        mac, vlan, _, ssid = c.expect.split(' ', 3)
        table = display(c, f'{mac} 0 {c.ap_names[0]} 0/1 2.4G - -/- - {vlan} 192.168.50.51 {ssid}')+'\n'
        good = table + ping_output(c.device,'192.168.50.51')
        self.verify(c, good, table + ping_output(c.device,'192.168.50.99'), table,
                    good.replace(' 0/1 ', ' 9/8 '), good.replace(' 0 HQ-AP1', ' 1 HQ-AP1'))

    def test_saved_name_and_telnet(self):
        self.verify(self.find("sysname", "HQ-AR1"), "  sysname  HQ-AR1\r\n<HQ-AR1>",
                    "sysname HQ-AR10", "sysname HQ-AR1-OLD", "undo sysname HQ-AR1",
                    "sysname HQ-AR1\nsysname Other", "sysname HQ-AR1\n<Other>")
        self.verify(self.find('sysname', 'HQ-AR1'),
                    'display saved-configuration | include sysname sysname HQ-AR1\r\n\r\n<HQ-AR1>\r\n<HQ-AR1>')
        self.verify(self.find("telnet"), " TELNET IPV4 server :Enable\r\n",
                    "TELNET IPV4 server :Disable\nTELNET IPV6 server :Enable", "Other :Enable",
                    "TELNET IPv4 server :Disable\nTELNET server :Enable",
                    "TELNET IPv4 server :Enable\nTELNET server port :0")

    def test_ap_table_and_vap(self):
        aps = [
            ("HQ-AP1", "00e0-fc4a-1b92", "10.0.0.1"),
            ("HQ-AP2", "00e0-fce9-00cd", "10.0.0.2"),
            ("BR1-AP", "00e0-fc59-16a0", "10.0.0.3"),
            ("BR2-AP", "00e0-fc04-2363", "10.0.0.4"),
            ("BR3-AP", "00e0-fc2d-46c0", "10.0.0.5"),
        ]
        rows = [f"{i} {mac} {name} kfc {ip} AP6050 nor 0 2H\n"
                for i, (name, mac, ip) in enumerate(aps)]
        table = "nor : normal\n" + "".join(rows)
        only_hq = "nor : normal\n" + "".join(rows[:2])
        self.verify(self.find("ap"), table, "nor : normal", only_hq,
                    table.replace(aps[0][1], '00e0-aaaa-bbbb'), table + rows[0], table.replace(' kfc ', ' old '),
                    "".join(rows[:4] + [rows[4].replace("nor", "fault")]),
                    "".join(rows[:4] + [rows[4].replace("BR3-AP", "BR3-AP20")]))
        vaps = [f"{i} {name} {radio} 1 00e0-fc00-{i:03d}{radio} ON WPA2-PSK 0 KFC-WiFi\n"
                for i, (name, mac, _) in enumerate(aps) for radio in (0, 1)]
        all_vaps = "".join(vaps)
        self.verify(self.find("vap"), all_vaps, "".join(vaps[:2]),
                    all_vaps.replace('WPA2-PSK', 'Open'),
                    all_vaps.replace('fc00-0001', 'fc00-0000'),
                    ''.join(vaps[::2]), ''.join(vaps[:-1]), all_vaps + vaps[0],
                    all_vaps.replace(' 1 1 ', ' 1 2 '),
                    all_vaps.replace(' 1 1 ', ' 0 1 '),
                    all_vaps.replace(vaps[1], vaps[1].replace('ON', 'OFF')),
                    all_vaps.replace('4 BR3-AP', '3 BR3-AP'),
                    all_vaps.replace("KFC-WiFi", "KFC-WiFi-Guest"))

    def test_nat_requires_same_row_even_without_server(self):
        plan = loader.load(str(EXAMPLE))
        plan.devices = [d for d in plan.devices if d.model != "Server"]
        checks = acc.derive_checks(plan)
        nat = next(c for c in checks if c.command == "display nat outbound")
        row = "GigabitEthernet0/0/1  3999  100.1.1.2  easyip"
        self.verify(nat, row, row.replace("/1 ", "/10 "), row.replace("easyip", "pat"),
                    row.replace("3999", "2001") + "\n" + row.replace("/1 ", "/2 "))
        acl = next(c for c in checks if c.command == "display acl 3999")
        rule = f"Advanced ACL 3999, {len(acl.required)} rules\n" + '\n'.join(acl.required)
        self.assertTrue(acc._eval(acl, display(acl, rule))[0])
        for bad in (rule.replace('deny', 'permit'),
                    rule.replace('192.168.10.0 0.0.0.255', '192.168.0.0 0.0.255.255')):
            ok, detail = acc._eval(acl, display(acl, bad))
            self.assertFalse(ok)
            self.assertIn('第 1 条冲突', detail)

    def test_acl_rule_and_interface(self):
        check = next(c for c in self.checks if c.expect == "rule 100 permit ip")
        rule = "Advanced ACL 3000, 3 rules\r\n rule 100 permit ip"
        self.verify(check, rule + " (12 matches)", rule + " source 192.0.2.1 0",
                    rule.replace("3000", "3001"))

    def test_acl_rule_ignores_cursor_back_pagination(self):
        rule = "rule 235 permit ip source 192.168.240.0 0.0.0.255"
        check = next(c for c in self.checks if c.expect == rule)
        header = "Advanced ACL 3999, 48 rules\r\n"
        residue = "  \x1b[42D" + " " * 42 + "\x1b[42D "
        clean = f" {rule} \r\n"
        self.verify(check, header + clean + " (7 matches)")
        self.verify(check, header + residue + clean)
        for prefix in ("\x1b[42D", "\x1b[10D", "\x1b[D", "\x1b[42D\x1b[42D"):
            self.verify(check, header + f"  {prefix}    {prefix} {rule}")
        wrong = (
            rule.replace("235", "230"), rule.replace("235", "2350"),
            rule.replace("permit", "deny"), rule.replace("permit", "undo permit"),
            rule + " extra", rule.replace("0.0.0.255", "0.0.0.254"),
            rule.replace(" ", ""), rule.replace("permit", "per\x1b[42Dmit"),
            rule + "\n" + header.replace("3999", "2001"),
        )
        for bad in wrong:
            for out in (header + residue + f" {bad}", header + f" {bad}\n"):
                out = display(check, out)
                self.assertEqual(acc._eval(check, out), (False, out))
        other = "Basic ACL 2001, 1 rules\r\n" + residue + f" {rule}"
        self.assertFalse(acc._matches(check, other))

    def test_acl_interface(self):
        binding = self.find("acl_apply", "HQ-Core")
        port = "GigabitEthernet0/0/2"
        self.assertEqual(binding.command, f"display current-configuration interface {port}")
        line = " traffic-filter inbound acl 3000"
        cfg = f"#\ninterface {port}\n{line}\n#"
        self.verify(binding, cfg, line, cfg.replace("3000", "30001"), cfg.replace("inbound", "outbound"),
                    cfg.replace(port, "GigabitEthernet0/0/20"),
                    f"interface {port}\n#\ninterface GigabitEthernet0/0/1\n{line}\n#",
                    f"#\n{line}\n#\ninterface {port}\n#",
                    f"interface {port}\n#\n{line}\n#")
        spaced = acc.Check("绑定", "SW", "display current-configuration interface Vlanif 30",
                           "acl_apply", binding.expect)
        vlan_cfg = f"#\ninterface Vlanif30\n{line}\n#"
        self.verify(spaced, vlan_cfg, vlan_cfg.replace("Vlanif30", "Vlanif 300"),
                    f"#\n{line}\n#\ninterface Vlanif30\n#")

    def test_dhcp_requires_both_counters(self):
        offer, ack = ' Dhcp Offer  : 6\r\n', ' DHCP Ack : 3\r\n'
        self.verify(self.find('dhcp'), offer + ack, offer, ack, offer + ack.replace('3', '0'),
                    offer.replace('6', '0') + ack, offer + ack + ack, 'Not' + offer + ack)

    def test_ospf_each_planned_link(self):
        header = 'OSPF Process 1 with Router ID 2.2.2.2\n'
        core = '0.0.0.0 GigabitEthernet0/0/0 1.1.1.1 Full\n'
        isp = '0.0.0.0 GE0/0/1 5.5.5.5 Full\n'
        both = header + core + isp
        self.verify(self.find('ospf', 'HQ-AR1'), both, header + core, header + isp,
                    both.replace('5.5.5.5', '3.3.3.3'), both.replace('GE0/0/1', 'GE0/0/0'),
                    both.replace('Full', '2-Way', 1), both.replace('2.2.2.2', '3.3.3.3'),
                    both.replace('0.0.0.0', '0.0.0.1'), both.replace('Process 1', 'Process 2'))

    def test_ospf_across_switches_and_shared_lan(self):
        ac = 'OSPF Process 1 with Router ID 7.7.7.7\n0.0.0.0 Vlanif99 1.1.1.1 Full'
        self.verify(self.find('ospf', 'HQ-AC'), ac, ac.replace('99', '50'))
        rows = ('OSPF Process 1 with Router ID 3.3.3.3\n0.0.0.0 GE0/0/1 4.4.4.4 2-Way\n0.0.0.0 GE0/0/1 5.5.5.5 Full\n'
                '0.0.0.0 GE0/0/1 6.6.6.6 Full')
        self.verify(self.find('ospf', 'BR1-AR1'), rows, rows.replace('Full', '2-Way', 1),
                    rows.split('\n', 1)[1], rows.replace('2-Way', 'Init'))
        p = loader.load(str(EXAMPLE))
        p.links = [link for link in p.links if 'HQ-AC' not in (link.a, link.b)]
        check = next(c for c in acc.derive_checks(p) if c.kind == 'ospf' and c.device == 'HQ-AC')
        self.assertFalse(acc._matches(check, ac))

    def test_ipv6_binding_and_prefix(self):
        p = loader.load(str(EXAMPLE.with_name('offline_smoke.json')))
        checks = acc.derive_checks(p)
        brief = next(c for c in checks if c.kind == 'ipv6')
        rows = ('Vlanif10 up up\r\n[IPv6 Address] 2001:DB8:77:A::1\r\n'
                'Vlanif20 up up 2001:DB8:77:14::1')
        self.verify(brief, rows, rows.replace('::1', '::1/48'), rows.replace('up up', 'down down'),
                    rows.replace('Vlanif10', 'Vlanif20'), rows.replace('A::1', 'A::10'))
        prefix = next(c for c in checks if c.kind == 'ipv6_prefix' and c.command.endswith('Vlanif10'))
        cfg = '#\r\ninterface Vlanif10\r\n ipv6 address 2001:DB8:77:A::1/64\r\n#\r\nreturn'
        self.verify(prefix, cfg, cfg.replace('/64', '/48'), cfg.replace('/64', ''),
                    cfg.replace('Vlanif10', 'Vlanif20'), cfg.replace(' ipv6', '#\n ipv6'))
        sub = next(c for c in self.checks if c.kind == 'ipv6_prefix' and c.device == 'BR1-AR1')
        cfg = f'interface GigabitEthernet0/0/0.10\n ipv6 address {sub.expect.replace("/", " ")}'
        self.verify(sub, cfg, cfg.replace('.10', '.20'))
