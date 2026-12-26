"""核心不变量测试。

重点盯三类「静默失败」：索引错位、锚点漂移、序列化结构错乱。
这三类在 eNSP 里都不报错，只表现为白屏或丢线，所以必须在这里拦住。
"""

from __future__ import annotations

import ipaddress
import json
import re
import unittest
from pathlib import Path

from ensp_forge.compiler import project
from ensp_forge.compiler.config import _internal_nets, compile_device
from ensp_forge.compiler.topo import build
from ensp_forge.lib.models import get_spec, index_of, port_of, ports_of
from ensp_forge.lib.serializer import (RenderOptions, Topo, TopoDevice, TopoLink,
                                       render)
from ensp_forge.spec import loader
from ensp_forge.spec.model import Planning, SpecError
from ensp_forge.spec.validate import errors, validate

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "a1_chain_restaurant.json"


class TestIndexMapping(unittest.TestCase):
    """扁平索引是整条链路上最容易错、错了最难查的一环。"""

    def test_ar2220_two_groups(self):
        # 第一组 1 个口从 0 起，第二组 2 个口从 1 起 —— 合并成 3 个口会让全线错一格
        self.assertEqual(index_of("AR2220", "GigabitEthernet0/0/0"), 0)
        self.assertEqual(index_of("AR2220", "GigabitEthernet0/0/1"), 1)
        self.assertEqual(index_of("AR2220", "GigabitEthernet0/0/2"), 2)
        self.assertIsNone(index_of("AR2220", "GigabitEthernet0/0/3"))

    def test_s3700_百兆在前千兆在后(self):
        self.assertEqual(index_of("S3700", "Ethernet0/0/1"), 0)
        self.assertEqual(index_of("S3700", "Ethernet0/0/22"), 21)
        self.assertEqual(index_of("S3700", "GigabitEthernet0/0/1"), 22)
        self.assertEqual(index_of("S3700", "GigabitEthernet0/0/2"), 23)

    def test_pc_文件里叫GE命令行叫Ethernet(self):
        self.assertEqual(get_spec("PC").groups[0].name, "GE")
        self.assertEqual(index_of("PC", "Ethernet0/0/1"), 0)

    def test_越界与陌生前缀(self):
        self.assertIsNone(index_of("S5700", "GigabitEthernet0/0/25"))
        self.assertIsNone(index_of("S5700", "GigabitEthernet0/0/0"))
        self.assertIsNone(index_of("AR2220", "Ethernet0/0/1"))

    def test_往返一致(self):
        for model in ("AR2220", "AR2240", "S5700", "S3700", "AR1220", "USG6000V"):
            for i, port in enumerate(ports_of(model)):
                self.assertEqual(index_of(model, port), i, f"{model} {port}")
                self.assertEqual(port_of(model, i), port)

    def test_端口数量(self):
        self.assertEqual(get_spec("S5700").port_count, 24)
        self.assertEqual(get_spec("S3700").port_count, 24)
        self.assertEqual(get_spec("AR2220").port_count, 3)
        self.assertEqual(get_spec("AR2240").port_count, 3)


class TestSerializer(unittest.TestCase):
    def _topo(self):
        t = Topo()
        t.devices.append(TopoDevice("R1", "AR2220", 100.0, 200.0))
        t.devices.append(TopoDevice("SW1", "S5700", 300.0, 200.0))
        t.links.append(TopoLink("R1", "GigabitEthernet0/0/0", "SW1", "GigabitEthernet0/0/1"))
        return t

    def test_子节点顺序(self):
        xml = render(self._topo())
        order = [xml.index(f"<{tag}") for tag in ("devices", "lines", "shapes", "txttips")]
        self.assertEqual(order, sorted(order))

    def test_派生字段(self):
        xml = render(self._topo())
        self.assertIn('edit_left="127"', xml)   # 100 + 27
        self.assertIn('edit_top="254"', xml)    # 200 + 54

    def test_锚点落在图标包围盒上(self):
        xml = render(self._topo())
        # 源在右边缘 (cx+70.2, cy+27)，目标在左边缘 (cx-16.2, cy+27)
        self.assertIn('srcBoundRect_X="170.200000"', xml)
        self.assertIn('srcBoundRect_Y="227.000000"', xml)
        self.assertIn('tarBoundRect_X="283.800000"', xml)
        self.assertIn('tarBoundRect_Y="227.000000"', xml)

    def test_扁平索引写入(self):
        xml = render(self._topo())
        self.assertIn('srcIndex="0"', xml)
        self.assertIn('tarIndex="0"', xml)

    def test_换行为CRLF且无BOM(self):
        text = render(self._topo(), RenderOptions(newline="\r\n"))
        self.assertIn("\r\n", text)
        self.assertFalse(text.startswith("\ufeff"))

    def test_接口分组逐字一致(self):
        xml = render(self._topo())
        self.assertIn('<interface sztype="Ethernet" interfacename="GE" count="1" />', xml)
        self.assertIn('<interface sztype="Ethernet" interfacename="GE" count="2" />', xml)

    def test_端口不存在直接报错(self):
        t = Topo()
        t.devices.append(TopoDevice("R1", "AR2220", 0, 0))
        t.devices.append(TopoDevice("SW1", "S5700", 100, 0))
        t.links.append(TopoLink("R1", "GigabitEthernet0/0/9", "SW1", "GigabitEthernet0/0/1"))
        with self.assertRaises(ValueError):
            render(t)


class TestSpec(unittest.TestCase):
    def test_示例可解析(self):
        p = loader.load(EXAMPLE)
        self.assertEqual(len(p.devices), 30)
        self.assertEqual(len(p.links), 28)
        self.assertEqual(len(p.vlans), 7)

    def test_未知字段报错(self):
        with self.assertRaises(SpecError):
            Planning.parse({"name": "x", "device": []})

    def test_未知机型报错(self):
        with self.assertRaises(KeyError):
            Planning.parse({"name": "x", "devices": [{"name": "A", "model": "AR9999"}]})

    def test_access没vlan报错(self):
        with self.assertRaises(SpecError):
            Planning.parse({"name": "x", "devices": [
                {"name": "A", "model": "S5700", "ports": [{"port": "GigabitEthernet0/0/1"}]}]})

    def test_站点网段重叠被拦截(self):
        data = {
            "name": "x",
            "sites": [
                {"code": "A", "vlans": {"10": "192.168.10.0/24"}},
                {"code": "B", "vlans": {"10": "192.168.10.128/25"}},
            ],
            "devices": [],
        }
        issues = validate(Planning.parse(data))
        self.assertTrue(any("重叠" in i.message for i in errors(issues)))

    def test_端口重复占用被拦截(self):
        p = loader.load(EXAMPLE)
        data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        data["links"].append(data["links"][0])
        issues = validate(Planning.parse(data))
        self.assertTrue(any("占用" in i.message or "重复" in i.message for i in errors(issues)))

    def test_示例规划零错误(self):
        p = loader.load(EXAMPLE)
        errs = errors(validate(p))
        self.assertEqual([str(e) for e in errs], [])


class TestConfig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = loader.load(EXAMPLE)

    def test_core有SVI和DHCP(self):
        cfg = compile_device(self.plan, self.plan.device("HQ-Core")).text
        self.assertIn("vlan batch 10 20 30 40 50 99 100", cfg)
        self.assertIn("interface Vlanif10", cfg)
        self.assertIn("ip address 192.168.10.254 255.255.255.0", cfg)
        self.assertIn("dhcp select interface", cfg)

    def test_trunk放通与pvid(self):
        cfg = compile_device(self.plan, self.plan.device("HQ-Core")).text
        self.assertIn("port link-type trunk", cfg)
        self.assertIn("port trunk allow-pass vlan 10 20 30 40 50 99", cfg)
        self.assertIn("port trunk pvid vlan 99", cfg)

    def test_ospf反掩码(self):
        cfg = compile_device(self.plan, self.plan.device("HQ-Core")).text
        self.assertIn("network 10.1.0.0 0.0.0.3", cfg)
        self.assertIn("network 192.168.10.0 0.0.0.255", cfg)

    def test_单臂路由子接口(self):
        cfg = compile_device(self.plan, self.plan.device("BR1-AR1")).text
        self.assertIn("interface GigabitEthernet0/0/0.10", cfg)
        self.assertIn("dot1q termination vid 10", cfg)
        self.assertIn("ip address 192.168.110.254 255.255.255.0", cfg)
        self.assertIn("arp broadcast enable", cfg)

    def test_nat只覆盖业务网段(self):
        cfg = compile_device(self.plan, self.plan.device("HQ-AR1")).text
        self.assertIn("nat outbound 3999", cfg)
        self.assertEqual(cfg.count("permit ip source"), 24)
        self.assertIn("permit ip source 192.168.10.0 0.0.0.255", cfg)
        self.assertNotIn("permit ip source 192.168.0.0 0.0.255.255", cfg)
        self.assertNotIn("permit ip source 10.1.0.0", cfg)

    def test_acl应用在办公网关(self):
        cfg = compile_device(self.plan, self.plan.device("HQ-Core")).text
        self.assertIn("traffic-filter inbound acl 3000", cfg)

    def test_出口路由器通告缺省(self):
        cfg = compile_device(self.plan, self.plan.device("HQ-AR1")).text
        self.assertIn("default-route-advertise always", cfg)

    def test_没有中文description(self):
        for d in self.plan.devices:
            if get_spec(d.model).category == "terminal":
                continue
            cfg = compile_device(self.plan, d).text
            for line in cfg.splitlines():
                if "description" in line:
                    self.assertTrue(line.isascii(), f"{d.name}: {line}")


class TestSupernet(unittest.TestCase):
    def test_完整相邻网段合并但保留空洞和排除互联段(self):
        p = loader.load(EXAMPLE)
        p.sites = p.sites[:1]
        p.sites[0].vlans = {'10': '192.168.0.0/24', '20': '192.168.1.0/24',
                            '30': '192.168.3.0/24', '100': '192.168.2.0/24'}
        self.assertEqual(list(map(str, _internal_nets(p))), ['192.168.0.0/23', '192.168.3.0/24'])


class TestProject(unittest.TestCase):
    def test_生成完整目录(self):
        p = loader.load(EXAMPLE)
        out = ROOT / "out" / "_test_build"
        res = project.build(p, out)
        self.assertTrue(res.topo.exists())
        self.assertEqual(len(res.configs), 13)
        self.assertTrue(res.readme.exists())
        topo_text = res.topo.read_text(encoding="utf-8")
        self.assertEqual(topo_text.count("<dev "), 30)
        import shutil
        shutil.rmtree(out, ignore_errors=True)


class TestSettings(unittest.TestCase):
    """终端 settings 写进 .topo 才会被 eNSP 读到；写错一处 PC 就停在 0.0.0.0。"""

    @classmethod
    def setUpClass(cls):
        cls.plan = loader.load(EXAMPLE)

    def _rendered(self):
        from ensp_forge.lib.serializer import render
        return render(build(self.plan))

    def test_PC开DHCP且带静态IPv6(self):
        xml = self._rendered()
        m = re.search(r'<dev [^>]*name="HQ-PC-Cashier"[^>]*>', xml)
        self.assertIsNotNone(m)
        self.assertIn("-simpc_dhcp_state 1", m.group(0))
        self.assertIn("-simpc_ipv6 2001:db8:1:a::100", m.group(0))   # VLAN 10 → 第 4 段 a
        self.assertIn("-simpc_prefix 64", m.group(0))
        self.assertIn("-simpc_gatewayv6 2001:db8:1:a::1", m.group(0))
        self.assertIn("-simpc_mac 54-89-98-", m.group(0))

    def test_Server静态IP(self):
        xml = self._rendered()
        m = re.search(r'<dev [^>]*name="Web-Server"[^>]*>', xml)
        self.assertIsNotNone(m)
        self.assertIn("-ipaddr 200.1.2.2", m.group(0))
        self.assertIn("-ipmask 255.255.255.0", m.group(0))
        self.assertIn("-gateway 200.1.2.254", m.group(0))

    def test_网络设备settings为空(self):
        xml = self._rendered()
        m = re.search(r'<dev [^>]*name="HQ-Core"[^>]*>', xml)
        self.assertIsNotNone(m)
        self.assertIn('settings=""', m.group(0))

    def test_AP只有MAC和SN(self):
        xml = self._rendered()
        m = re.search(r'<dev [^>]*name="BR1-AP"[^>]*>', xml)
        self.assertIn("-apMac 00-E0-FC-", m.group(0))
        self.assertIn("-apSN 2102354483", m.group(0))

    def test_dev_id确定性(self):
        a = build(self.plan)
        b = build(self.plan)
        self.assertEqual([d.dev_id for d in a.devices], [d.dev_id for d in b.devices])
        self.assertEqual(len({d.dev_id for d in a.devices}), 30)

    def test_AP不生成cfg(self):
        from ensp_forge.compiler.config import compile_all
        cfgs, notes = compile_all(self.plan)
        names = {c.device for c in cfgs}
        self.assertEqual(len(names), 13)
        self.assertFalse(any("AP" in n or "PC" in n or "Server" in n for n in names), names)

    def test_patch只改settings不改id(self):
        from ensp_forge.compiler.topo import patch_settings
        xml = self._rendered()
        # 模拟 eNSP 保存后 PC 全是 0.0.0.0 / dhcp_state 0 的旧工程
        old = re.sub(r'(<dev [^>]*name="HQ-PC-Cashier"[^>]*?)settings="[^"]*"',
                     r'\1settings=""', xml)
        self.assertNotEqual(old, xml)
        new, changed = patch_settings(old, self.plan)
        self.assertGreaterEqual(changed, 1)
        dev = re.search(r'<dev [^>]*name="HQ-PC-Cashier"[^>]*>', new).group(0)
        self.assertIn("-simpc_dhcp_state 1", dev)
        old_ids = re.findall(r'<dev id="([^"]+)"', old)
        new_ids = re.findall(r'<dev id="([^"]+)"', new)
        self.assertEqual(old_ids, new_ids)
        # 已是最新时幂等
        again, n2 = patch_settings(new, self.plan)
        self.assertEqual(n2, 0)
        self.assertEqual(again, new)

    def test_Server没给静态IP直接报错(self):
        data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        for d in data["devices"]:
            if d["name"] == "Web-Server":
                d.pop("terminal")
        with self.assertRaises(ValueError):
            build(Planning.parse(data))
        # validate 层也要拦住，不能等到 build 才炸
        errs = errors(validate(Planning.parse(data)))
        self.assertTrue(any("Server" in str(e) for e in errs), errs)

    def test_分店交换机上联不带pvid且网关指向AR子接口(self):
        cfg = compile_device(self.plan, self.plan.device("BR1-SW1")).text
        uplink = cfg.split("interface Ethernet0/0/1")[1].split("quit")[0]
        self.assertNotIn("pvid", uplink)
        self.assertIn("ip route-static 0.0.0.0 0.0.0.0 192.168.199.254", cfg)
        self.assertIn("ip address 192.168.199.254 255.255.255.0",
                      compile_device(self.plan, self.plan.device("BR1-AR1")).text)

    def test_核心与接入两侧pvid一致(self):
        for name, ports in (("HQ-Core", (1, 2)), ("HQ-Acc1", (1, 4)), ("HQ-Acc2", (1, 3, 4))):
            cfg = compile_device(self.plan, self.plan.device(name)).text
            prefix = 'GigabitEthernet' if name == 'HQ-Core' else 'Ethernet'
            for port in ports:
                section = cfg.split(f'interface {prefix}0/0/{port}\n')[1].split('quit')[0]
                self.assertIn('port trunk pvid vlan 99', section, (name, port))


if __name__ == "__main__":
    unittest.main(verbosity=2)
