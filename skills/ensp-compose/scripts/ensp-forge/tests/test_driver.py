"""driver 层的离线可测部分。

真机交互测不了，但脚本解析、配置匹配、拓扑读取、ping 输出判定
都是纯逻辑，必须覆盖 —— 这几处错了会在下发时表现为"整批失败"。
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ensp_forge.driver.acceptance import Check, _eval, derive_checks
from ensp_forge.driver.provision import _norm, find_config, parse_script
from ensp_forge.driver.topology import read_topo, reachable_devices
from ensp_forge.spec import loader

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "a1_chain_restaurant.json"


class TestParseScript(unittest.TestCase):
    def test_skips_comments_and_blanks(self):
        text = "!\n# 说明\nsystem-view\n\nsysname HQ\n  \n"
        self.assertEqual(parse_script(text), [(3, "system-view"), (5, "sysname HQ")])

    def test_keeps_original_line_numbers(self):
        text = "!\n!\ninterface Vlanif10\n"
        self.assertEqual(parse_script(text), [(3, "interface Vlanif10")])

    def test_empty(self):
        self.assertEqual(parse_script("!\n#\n\n"), [])


class TestFindConfig(unittest.TestCase):
    def test_slug_variants_match(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "HQ-Core.cfg"
            p.write_text("x", encoding="utf-8")
            self.assertEqual(find_config(Path(d), "HQ-Core"), p)
            self.assertEqual(find_config(Path(d), "hq_core"), p)
            self.assertEqual(find_config(Path(d), "HqCore"), p)

    def test_missing(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(find_config(Path(d), "Nope"))

    def test_norm_strips_punctuation(self):
        self.assertEqual(_norm("BR1-AR1"), "br1ar1")
        self.assertEqual(_norm("HQ Core  #1"), "hqcore1")


class TestReadTopo(unittest.TestCase):
    def test_handles_unicode_encoding_declaration(self):
        """XML 声明写 encoding=\"UNICODE\"，标准解析器会抛 LookupError，
        必须被 read_topo 吞掉。"""
        xml = (
            '<?xml version="1.0" encoding="UNICODE" ?>\r\n'
            '<topo version="1.2.00.390">\r\n'
            '  <devices>\r\n'
            '    <dev id="A" name="HQ-Core" model="S5700" com_port="2001" bootmode="0" />\r\n'
            '    <dev id="B" name="PC1" model="PC" com_port="0" bootmode="0" />\r\n'
            '  </devices>\r\n'
            '</topo>\r\n'
        )
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.topo"
            p.write_text(xml, encoding="utf-8", newline="")
            entries = read_topo(str(p))
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].name, "HQ-Core")
        self.assertEqual(entries[0].com_port, 2001)
        self.assertFalse(entries[1].reachable)

    def test_reachable_filters_zero_port(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.topo"
            p.write_text(
                '<?xml version="1.0" encoding="UNICODE" ?>\r\n<topo>'
                '<devices>'
                '<dev name="A" model="AR2220" com_port="2000" />'
                '<dev name="B" model="PC" com_port="0" />'
                '</devices></topo>', encoding="utf-8", newline="")
            self.assertEqual([e.name for e in reachable_devices(str(p))], ["A"])


class TestPingEval(unittest.TestCase):
    def setUp(self):
        self.c = Check("t", "d", "ping -c 5 1.1.1.1")

    def test_success(self):
        from vrp_samples import ping_output
        out = ping_output('d', '1.1.1.1')
        self.assertTrue(_eval(self.c, out)[0])

    def test_total_loss(self):
        out = "  --- 1.1.1.1 ping statistics ---\n    5 packet(s) transmitted\n    0 packet(s) received\n    100.00% packet loss"
        self.assertFalse(_eval(self.c, out)[0])

    def test_zero_received_despite_partial_marker(self):
        """只匹配 'packet(s) received' 会把 0 当成成功。"""
        out = "    3 packet(s) transmitted\n    0 packet(s) received"
        self.assertFalse(_eval(self.c, out)[0])

    def test_unreachable(self):
        self.assertFalse(_eval(self.c, "Request time out")[0])

    def test_contains_kind(self):
        c = Check("o", "d", "display ospf peer brief", kind="contains", expect="Full")
        self.assertTrue(_eval(c, "display ospf peer brief\n  1.1.1.1  Full\n<d>")[0])
        self.assertFalse(_eval(c, "display ospf peer brief\n  1.1.1.1  Init\n<d>")[0])


class TestDefaultRoute(unittest.TestCase):
    def test_default_route_uses_zero_mask(self):
        """VRP 的默认路由是 0.0.0.0 0.0.0.0。
        按 hostmask 算会得到 255.255.255.255 —— 那是 0.0.0.0/32，等于没配。"""
        from ensp_forge.compiler.config import compile_all

        p = loader.load(str(EXAMPLE))
        cfgs, _ = compile_all(p)
        joined = "\n".join(c.text for c in cfgs)
        self.assertNotIn("0.0.0.0 255.255.255.255", joined)
        self.assertIn("ip route-static 0.0.0.0 0.0.0.0", joined)


class TestDeriveChecks(unittest.TestCase):
    def test_example_yields_routable_cases(self):
        p = loader.load(str(EXAMPLE))
        checks = derive_checks(p)
        auto = [c for c in checks if not c.manual]
        self.assertGreaterEqual(len(auto), 5, "至少要能推出 5 条可自动执行的用例")

        names = " ".join(c.name for c in checks)
        self.assertIn("跨 VLAN", names)
        self.assertIn("OSPF", names)
        self.assertIn("ACL", names)

    def test_ospf_checks_target_real_devices(self):
        p = loader.load(str(EXAMPLE))
        devices = {d.name for d in p.devices}
        for c in derive_checks(p):
            if c.manual:
                continue
            self.assertIn(c.device, devices, f"{c.name} 指向不存在的设备")

    def test_every_auto_check_has_ping_or_display(self):
        p = loader.load(str(EXAMPLE))
        for c in derive_checks(p):
            if c.manual:
                continue
            self.assertTrue(
                c.command.startswith("ping") or c.command.startswith("display"),
                f"{c.name} 的命令不像能自动执行：{c.command}")


if __name__ == "__main__":
    unittest.main()
