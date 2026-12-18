"""离线规划校验回归，覆盖解析错误、编译阻断和作业提示。"""

import unittest
from pathlib import Path

from ensp_forge.spec import loader
from ensp_forge.spec.model import Planning, SpecError
from ensp_forge.spec.validate import errors, validate


def check(*devices, **site):
    plan = Planning.parse({
        "name": "地址校验", "static_exit": True,
        "sites": [{"code": "HQ", "vlans": {"1": "10.0.0.0/24"},
                   "ipv6_prefix": "2001:db8::/48", **site}],
        "devices": [{"name": "Core", "model": "S5700", "ipv6": True,
                     "svis": [{"vlan": 1, "site": "HQ"}]}, *devices],
    })
    return [str(issue) for issue in errors(validate(plan))]


def pc(name="PC1", **terminal):
    return {"name": name, "model": "PC", "site": "HQ", "terminal": terminal}


def router(**fields):
    return {"name": "AR", "model": "AR2220", "ipv6": True, **fields}


PORT = "GigabitEthernet0/0/0"
SMOKE = Path(__file__).resolve().parents[1] / "examples" / "smoke.json"


class TestAclBindings(unittest.TestCase):
    def binding_errors(self, model, interface, direction="inbound", **fields):
        device = {
            "name": "Gateway", "model": model,
            "acls": [{"number": 3000, "rules": ["rule 5 permit ip"]}],
            "acl_applies": [{"acl": 3000, "interface": interface, "direction": direction}],
            **fields,
        }
        if "subinterfaces" not in fields:
            device.update(vlans=[10], svis=[{"vlan": 10, "ip": "10.0.10.1/24"}])
        plan = Planning.parse({"name": "ACL 绑定", "static_exit": True,
                               "vlans": [{"id": 10, "name": "LAN"}], "devices": [device]})
        return errors(validate(plan))

    def test_s5700_vlanif_is_blocked_with_physical_ingress_guidance(self):
        for interface, direction in (("Vlanif10", "inbound"), ("VLANIF 10", "outbound")):
            with self.subTest(interface=interface):
                issues = self.binding_errors("S5700", interface, direction)
                self.assertEqual(len(issues), 1)
                self.assertEqual(issues[0].where, "Gateway")
                for text in ("S5700", interface, "3000", "全局", "物理入口"):
                    self.assertIn(text, issues[0].message)

    def test_nonexistent_physical_port_fails_for_its_model(self):
        for model, port in (("S5700", "GigabitEthernet0/0/25"), ("S5700", PORT),
                            ("AR2220", "GigabitEthernet0/0/3"), ("S3700", "Ethernet0/0/23"),
                            ("S5700", "GE0/0/25"), ("AR2220", "GigabitEthernet0/0/3.10")):
            with self.subTest(model=model, port=port):
                issues = self.binding_errors(model, port)
                self.assertTrue(any(port in i.message and "ACL" in i.message for i in issues))

    def test_existing_physical_and_other_models_logical_interfaces(self):
        for model, port in (("S5700", "GigabitEthernet0/0/2"), ("S3700", "Ethernet0/0/22"),
                            ("S3700", "Vlanif10"), ("AR2220", PORT), ("S3700", "Eth0/0/1"),
                            ("S5700", "gigabitethernet 0/0/24")):
            with self.subTest(model=model, port=port):
                self.assertEqual(self.binding_errors(model, port), [])
        self.assertEqual(self.binding_errors("AR2220", f"{PORT}.10", subinterfaces=[
            {"port": PORT, "vlan": 10, "ip": "10.0.10.1/24"},
        ]), [])


class TestRequirements(unittest.TestCase):
    def test_smoke_without_acl_does_not_warn_about_unused_acl(self):
        issues = validate(loader.load(SMOKE))
        self.assertEqual(errors(issues), [])
        self.assertFalse(any("定义了 ACL" in i.message for i in issues))

    def test_defined_but_unapplied_acl_still_warns(self):
        plan = Planning.parse({"name": "ACL", "static_exit": True, "devices": [router(
            ports=[{"port": PORT, "type": "routed", "ip": "10.0.0.1/24"}],
            acls=[{"number": 3000, "rules": ["rule 5 permit ip"]}],
        )]})
        self.assertTrue(any(i.level == "warning" and "定义了 ACL" in i.message
                            for i in validate(plan)))

    def test_subinterfaces_supply_routing_and_dhcp(self):
        plan = Planning.parse({"name": "单臂路由", "static_exit": True, "devices": [router(
            dhcp_enable=True, subinterfaces=[
                {"port": PORT, "vlan": vid, "ip": f"10.0.{vid}.1/24", "dhcp": True}
                for vid in (10, 20)
            ],
        )]})
        issues = validate(plan)
        self.assertEqual(errors(issues), [])
        self.assertFalse(any("网段开 DHCP" in i.message for i in issues))
        plan.devices[0].subinterfaces[1].dhcp = False
        self.assertTrue(any("只有 1 个网段开 DHCP" in i.message for i in validate(plan)))

    def test_static_exit_requires_a_boolean(self):
        for value in ("false", "true", "", 0, 1, None, [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(SpecError, "static_exit"):
                Planning.parse({"name": "教学题", "static_exit": value})
        for fields in ({}, {"static_exit": False}):
            with self.subTest(fields=fields):
                plan = Planning.parse({"name": "普通规划", **fields})
                self.assertTrue(any("没有任何 ACL" in i.message for i in errors(validate(plan))))


class TestDeviceFilenames(unittest.TestCase):
    def test_reject_paths_and_invalid_windows_names(self):
        for name in ("../escape", "/absolute", r"..\escape", r"C:\absolute", r"\\host\share",
                     "a/b", r"a\b", "C:relative", ".", "..", "edge.", "edge ", "bad\x00name",
                     "bad\nname", "bad\x1fname", "con", "NUL.txt", "PRN", "aUx", "COM1",
                     "lpt9.cfg", "CoM¹", "LPT²", "CONOUT$", "NUL .file",
                     *(f"a{ch}b" for ch in '<>:"|?*')):
            with self.subTest(name=name):
                issues = check({"name": name, "model": "AR2220"})
                self.assertIn("设备名", " ".join(issues))

    def test_case_insensitive_collision_identifies_both_devices(self):
        issues = check({"name": "cORE", "model": "AR2220"})
        self.assertTrue(any("Core" in issue and "cORE" in issue for issue in issues))

    def test_accept_chinese_and_legal_punctuation(self):
        for name in ("总部-核心_1.2（东）", "分店 [B] + #3@楼顶", "CON-R1", "COM10", "AUX站"):
            with self.subTest(name=name):
                self.assertEqual(check({"name": name, "model": "AR2220"}), [])


class TestAddressValidation(unittest.TestCase):
    def test_ipv6_fields_reject_ipv4(self):
        wrong = "10.0.0.9/24"
        for device in (pc(ipv6=wrong),
                       router(svis=[{"vlan": 1, "ip": "10.0.0.2/24", "ipv6": wrong}]),
                       router(subinterfaces=[{"port": PORT, "vlan": 1,
                                              "ip": "10.0.0.2/24", "ipv6": wrong}])):
            with self.subTest(device=device):
                self.assertIn("ipv6", " ".join(check(device)).lower())
        self.assertIn("ipv6_prefix", " ".join(check(ipv6_prefix=wrong)))

    def test_ipv4_fields_reject_ipv6(self):
        wrong = "2001:db8::5/64"
        for device in (pc(dhcp=False, ip=wrong), router(loopback=wrong),
                       router(ports=[{"port": PORT, "type": "routed", "ip": wrong}]),
                       router(svis=[{"vlan": 1, "ip": wrong}]),
                       router(subinterfaces=[{"port": PORT, "vlan": 1, "ip": wrong}])):
            with self.subTest(device=device):
                self.assertIn(wrong, " ".join(check(device)))

    def test_static_gateway_must_be_another_usable_host(self):
        for gateway in ("10.0.1.1", "10.0.0.9", "10.0.0.0", "10.0.0.255"):
            with self.subTest(gateway=gateway):
                issues = check(pc(dhcp=False, ip="10.0.0.9/24", gateway=gateway))
                self.assertIn("terminal.gateway", " ".join(issues))
        for gateway in ("2001:db8:0:2::1", "2001:db8:0:1::9"):
            with self.subTest(gateway=gateway):
                issues = check(pc(ipv6="2001:db8:0:1::9/64", ipv6_gateway=gateway))
                self.assertIn("terminal.ipv6_gateway", " ".join(issues))

    def test_inferred_gateway_is_checked_against_terminal_mask(self):
        for ip in ("10.0.0.254/24", "10.0.0.2/25"):
            with self.subTest(ip=ip):
                self.assertIn("terminal.gateway", " ".join(check(pc(dhcp=False, ip=ip))))
        self.assertEqual(check(pc(dhcp=False, ip="10.0.0.2/24"), gateway_host="1"), [])
        self.assertIn("gateway_host", " ".join(check(gateway_host=-1)))
        with self.assertRaisesRegex(SpecError, "gateway_host"):
            check(gateway_host=None)

    def test_derived_svi_conflicts_with_other_owners_even_with_different_masks(self):
        for device in (pc(dhcp=False, ip="10.0.0.254/24", gateway="10.0.0.1"),
                       router(ports=[{"port": PORT, "type": "routed", "ip": "10.0.0.254/30"}]),
                       router(subinterfaces=[{"port": PORT, "vlan": 1, "site": "HQ"}]),
                       router(loopback="10.0.0.254/32")):
            with self.subTest(device=device):
                self.assertTrue(any("10.0.0.254" in issue and "Core" in issue
                                    and device["name"] in issue for issue in check(device)))

    def test_duplicate_terminals_and_equivalent_ipv6_spellings(self):
        issues = check(pc(dhcp=False, ip="10.0.0.8/24"), pc("PC2", dhcp=False, ip="10.0.0.8/24"))
        self.assertTrue(any("PC1" in issue and "PC2" in issue for issue in issues))
        issues = check(pc(ipv6="2001:0db8:0:1:0:0:0:1/64"))
        self.assertTrue(any("Core" in issue and "PC1" in issue for issue in issues))

    def test_shared_gateway_and_point_to_point_endpoints_are_valid(self):
        self.assertEqual(check(
            pc(dhcp=False, ip="10.0.0.2/24", gateway="10.0.0.254",
               ipv6="2001:db8:0:1::2/64", ipv6_gateway="fe80::1"),
            pc("PC2", dhcp=False, ip="10.0.0.3/24", gateway="10.0.0.254"),
            pc("PC3", dhcp=False, ip="192.0.2.0/31", gateway="192.0.2.1"),
            router(ports=[{"port": PORT, "type": "routed", "ip": "192.0.2.1/31"}],
                   loopback="192.0.2.2/32"),
        ), [])

    def test_dhcp_and_link_local_addresses_are_not_global_reservations(self):
        self.assertEqual(check(
            pc(dhcp=True, ip="10.0.0.254/24", ipv6="fe80::1/64"),
            pc("PC2", dhcp=False, ip="192.0.2.9/24", gateway="0.0.0.0", ipv6="fe80::1/64"),
            pc("PC3", dhcpv6=True, ipv6="2001:db8:0:1::1/64"),
        ), [])

    def test_invalid_inputs_report_errors_without_aborting_other_checks(self):
        issues = check(pc(dhcp=False, ip=123, gateway="bad", ipv6=[1]),
                       router(subinterfaces=[{"port": PORT, "vlan": 2, "site": "HQ"}]),
                       vlans={"1": "invalid"}, ipv6_prefix="invalid")
        for label in ("terminal.ip ", "terminal.gateway", "terminal.ipv6", "AR", "ipv6_prefix"):
            self.assertIn(label, " ".join(issues))
