"""已保存的 eNSP 工程只允许改目标设备的 settings。"""

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from ensp_forge.compiler import topo
from ensp_forge.spec.model import DeviceSpec, Planning, SiteSpec, TerminalSpec


SAMPLE = (
    '<?xml version="1.0" encoding="UNICODE"?>\r\n<topo><devices>\r\n'
    '<dev name="SRV-DC" settings="-domain 0 -eth 54-89-98-AA-03-04 -ipaddr 10.100.0.10 '
    '-ipmask 255.255.0.0 -gateway 10.100.255.252 -ipv6addr 2000::2 -ipv6gateway 2000::1 '
    '-prefixlen 64 -ipv4dns 0.0.0.0 -ipv6dns 3000::1 -dnslist NULL"/>\r\n'
    '<dev name="PC-Office" settings=" -simpc_ip 0.0.0.0  -simpc_mask 0.0.0.0  '
    '-simpc_gateway 0.0.0.0  -simpc_mac 54-89-98-AA-01-02  -simpc_mc_dstip 0.0.0.0  '
    '-simpc_mc_dstmac 00-00-00-00-00-00  -simpc_dns1 0.0.0.0  -simpc_dns2 0.0.0.0  '
    '-simpc_ipv6 ::  -simpc_prefix 128  -simpc_gatewayv6 ::  -simpc_dhcp_state 1  '
    '-simpc_dhcpv6_state 0  -simpc_dns_auto_state 0  -simpc_igmp_version 1  '
    '-simpc_group_ip_start 0.0.0.0  -simpc_src_ip_start 0.0.0.0  -simpc_group_num 0  '
    '-simpc_group_step 0  -simpc_src_num 0  -simpc_src_step 0  -simpc_type MODE_IS_INCLUDE "/>\r\n'
    '<dev name="CORE1"/></devices></topo>\r\n'
)


class PatchSettingsTests(unittest.TestCase):
    def test_static_pc_gateway_without_site(self):
        pc = DeviceSpec("P", "PC", terminal=TerminalSpec(dhcp=False, ip="192.0.2.10/24"))
        plan = Planning("test", devices=[pc])
        original = ('<topo><devices><dev name="P" settings="-simpc_dhcp_state 1 '
                    '-simpc_gateway 192.0.2.1 -simpc_mac 54-89-98-11-22-33"/></devices></topo>')
        result, changed = topo.patch_settings(original, plan)
        self.assertEqual(changed, 1)
        self.assertIn("-simpc_ip 192.0.2.10  -simpc_mask 255.255.255.0  "
                      "-simpc_gateway 0.0.0.0  -simpc_mac 54-89-98-11-22-33", result)
        self.assertIn("-simpc_dhcp_state 0", result)
        self.assertEqual(topo.patch_settings(result, plan), (result, 0))
        self.assertIn("-simpc_gateway 0.0.0.0  ", topo.build(plan).devices[0].settings)

    def test_static_pc_gateway_precedence(self):
        site = SiteSpec("HQ", vlans={"10": "192.0.2.0/24"}, gateway_host=253)
        plan = Planning("test", sites=[site])
        for ip, explicit, expected in (
            ("192.0.2.10/24", None, "192.0.2.253"),
            ("192.0.2.10/24", "192.0.2.1", "192.0.2.1"),
            ("198.51.100.10/24", None, "0.0.0.0"),
        ):
            with self.subTest(ip=ip, explicit=explicit):
                terminal = TerminalSpec(dhcp=False, ip=ip, gateway=explicit)
                pc = DeviceSpec("P", "PC", site="HQ", terminal=terminal)
                self.assertIn(f"-simpc_gateway {expected}  ", topo.terminal_settings(plan, pc))

    def test_windows_saved_topology_exact_diff(self):
        # 保留 Windows 保存格式和重新分配的 MAC，不依赖本机收件箱。
        original = SAMPLE.encode()
        plan = Planning("实测", devices=[
            DeviceSpec("PC-Office", "PC", terminal=TerminalSpec(ipv6="2001:db8::2/64")),
            DeviceSpec("SRV-DC", "Server", terminal=TerminalSpec(
                dhcp=False, ip="10.100.0.99/16", gateway="10.100.255.252")),
            DeviceSpec("CORE1", "S5700"),
        ])
        expected = original.replace(b"-simpc_ipv6 ::  -simpc_prefix 128",
                                    b"-simpc_ipv6 2001:db8::2  -simpc_prefix 64", 1)
        expected = expected.replace(b"-ipaddr 10.100.0.10 ", b"-ipaddr 10.100.0.99 ", 1)
        result, changed = topo.patch_settings(original.decode(), plan)
        self.assertEqual(changed, 2)
        self.assertIn("-simpc_mac 54-89-98-AA-01-02", result)
        self.assertIn("-eth 54-89-98-AA-03-04", result)
        self.assertEqual(result.encode(), expected)
        self.assertEqual(topo.patch_settings(result, plan), (result, 0))

    def test_missing_settings_and_non_device_text(self):
        plan = Planning("test", devices=[DeviceSpec("P&中", "PC")])
        prefix = ('\ufeff<topo>\r\n<!-- <dev name="P&amp;中"/> -->'
                  '<devices><dev name="P&amp;中" model="S5700" settings="keep"/>')
        tag = "<dev id=\"U\" note=\"a > b settings='x'\" name = 'P&amp;中'"
        suffix = ('</devices><lines><line srcDeviceID="U" destDeviceID="V"/></lines>'
                  '<txttips><![CDATA[<dev name="P&amp;中"/>]]></txttips></topo>\r\n')
        for closing in ("/>", " />", ">\r\n</dev>"):
            with self.subTest(closing=closing):
                output, changed = topo.patch_settings(prefix + tag + closing + suffix, plan)
                self.assertEqual(changed, 1)
                settings = ET.fromstring(output).findall("devices/dev")[1].attrib["settings"]
                self.assertIn("-simpc_dhcp_state 1", settings)
                self.assertEqual(output, prefix + tag + f' settings="{settings}"' + closing + suffix)

    def test_saved_ap_identity_and_dhcp_lease(self):
        plan = Planning("test", devices=[DeviceSpec("A", "AP6050"), DeviceSpec("P", "PC")])
        ap = " -apMac 00-E0-FC-AA-BB-CC -apSN 210235448310296C075B"
        lease = "-simpc_ip 192.0.2.9  -simpc_mask 255.255.255.0  -simpc_gateway 192.0.2.1"
        original = (f"<topo><devices><dev name='A' settings='{ap}'/>"
                    f"<dev name='P' settings = '{lease} -simpc_dhcp_state 1 "
                    "-simpc_mac 54-89-98-01-02-03'/></devices></topo>")
        result, changed = topo.patch_settings(original, plan)
        self.assertEqual(changed, 1)
        self.assertIn(f"settings='{ap}'", result)
        self.assertIn(f"settings = ' {lease}  -simpc_mac 54-89-98-01-02-03", result)
        self.assertEqual(topo.patch_settings(result, plan), (result, 0))


class PatchFileTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.src = Path(directory.name).resolve() / "lab.topo"
        self.original = (b'\xef\xbb\xbf<?xml version="1.0" encoding="UNICODE" ?>\r\n'
                         b'<topo><devices><dev name="P" /></devices></topo>\r\n')
        self.src.write_bytes(self.original)
        self.plan = Planning("test", devices=[DeviceSpec("P", "PC")])

    def test_backups_and_noop(self):
        changed, backup = topo.patch_topo_file(self.src, self.plan)
        self.assertEqual((changed, backup), (1, self.src.with_name("lab.topo.bak")))
        self.assertEqual(backup.read_bytes(), self.original)
        first = self.src.read_bytes()
        self.assertEqual(first.split(b'<dev name')[0], self.original.split(b'<dev name')[0])
        self.plan.devices[0].terminal = TerminalSpec(dns="192.0.2.8")
        changed, second = topo.patch_topo_file(self.src, self.plan, self.src)
        self.assertEqual((changed, second), (1, self.src.with_name("lab.topo.bak.1")))
        self.assertEqual(second.read_bytes(), first)
        self.assertEqual(backup.read_bytes(), self.original)
        self.assertIn(b"-simpc_dns1 192.0.2.8", self.src.read_bytes())
        with patch("os.replace") as replace:
            self.assertEqual(topo.patch_topo_file(self.src, self.plan), (0, None))
            replace.assert_not_called()
        self.assertCountEqual(self.src.parent.iterdir(), [self.src, backup, second])

    def test_separate_output_requires_targets_and_unused_path(self):
        dst = self.src.with_name("copy.topo")
        with self.assertRaisesRegex(ValueError, '终端或 AP'):
            topo.patch_topo_file(self.src, Planning("empty"), dst)
        self.assertFalse(dst.exists())
        dst.write_bytes(self.original)
        with self.assertRaises(FileExistsError):
            topo.patch_topo_file(self.src, self.plan, dst)
        self.assertEqual(dst.read_bytes(), self.original)
        dst.unlink()
        self.assertEqual(topo.patch_topo_file(self.src, self.plan, dst), (1, None))
        self.assertIn(b"-simpc_dhcp_state 1", dst.read_bytes())
        self.assertEqual(self.src.read_bytes(), self.original)
        self.assertCountEqual(self.src.parent.iterdir(), [self.src, dst])

    def test_invalid_xml_never_reaches_disk(self):
        with patch.object(topo, "patch_settings", return_value=("<topo>", 1)):
            with self.assertRaisesRegex(ValueError, "XML"):
                topo.patch_topo_file(self.src, self.plan)
        self.assertEqual(self.src.read_bytes(), self.original)
        self.src.write_bytes(b"<topo>")
        with self.assertRaisesRegex(ValueError, "XML"):
            topo.patch_topo_file(self.src, self.plan)
        self.assertEqual(self.src.read_bytes(), b"<topo>")
        self.assertEqual(list(self.src.parent.iterdir()), [self.src])

    def test_replace_failure_preserves_source_and_backup(self):
        backup = self.src.with_name("lab.topo.bak")

        def fail_replace(tmp, dst):
            self.assertEqual(Path(tmp).parent, self.src.parent)
            self.assertEqual(Path(dst), self.src)
            self.assertEqual(backup.read_bytes(), self.original)
            self.assertIn(b"-simpc_dhcp_state 1", Path(tmp).read_bytes())
            raise PermissionError("busy")

        with patch("os.replace", side_effect=fail_replace), self.assertRaises(PermissionError):
            topo.patch_topo_file(self.src, self.plan)
        self.assertEqual(self.src.read_bytes(), self.original)
        self.assertCountEqual(self.src.parent.iterdir(), [self.src, backup])

    def test_backup_failure_aborts_replace_and_cleans_partial_files(self):
        with patch("os.fsync", side_effect=[None, OSError("disk full")]):
            with self.assertRaisesRegex(OSError, "disk full"):
                topo.patch_topo_file(self.src, self.plan)
        self.assertEqual(self.src.read_bytes(), self.original)
        self.assertEqual(list(self.src.parent.iterdir()), [self.src])
