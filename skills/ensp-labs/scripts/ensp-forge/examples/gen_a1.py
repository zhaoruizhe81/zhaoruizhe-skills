"""生成 A1 连锁餐饮（1 总部 + 3 分店）的 planning.json。

手写 1200 行 JSON 必然错，这里用模板生成，改场景只改参数。

拓扑结构：
    Web-Server ── WAN-SW ── BR1/2/3-AR1 ── BRx-SW1 ── PC/AP
                     │
                    ISP ── HQ-AR1 ── HQ-Core ── HQ-Acc1/2 ── PC/AP/AC
"""

import json
from pathlib import Path

AC_IP = "192.168.99.5"          # CAPWAP 管理地址，业务走 VLAN 50

VLAN_DEFS = [
    (10, "收银", "前台收银", "POS 收银机与扫码枪", True),
    (20, "后厨", "后厨作业", "点餐屏 / 出餐叫号", False),
    (30, "办公", "店长办公", "办公电脑 / 打印机", False),
    (40, "监控", "安防监控", "NVR 与摄像头", True),
    (50, "无线", "顾客 WiFi", "员工与顾客无线接入", False),
    (99, "管理", "设备管理", "交换机 / AC 带外管理", False),
]

SITE_NETS = {
    "HQ":  {"10": 10,  "20": 20,  "30": 30,  "40": 40,  "50": 50,  "99": 99},
    "BR1": {"10": 110, "20": 120, "30": 130, "40": 140, "50": 150, "99": 199},
    "BR2": {"10": 160, "20": 170, "30": 180, "40": 190, "50": 195, "99": 196},
    "BR3": {"10": 210, "20": 220, "30": 230, "40": 240, "50": 250, "99": 209},
}

V6 = {"HQ": "2001:db8:1::/48", "BR1": "2001:db8:2::/48",
      "BR2": "2001:db8:3::/48", "BR3": "2001:db8:4::/48"}

SITE_NAMES = {"HQ": "呼兰学院路总店", "BR1": "中央大街分店",
              "BR2": "哈西万达分店", "BR3": "松北融创分店"}


def site_vlans(code):
    out = {str(v): f"192.168.{SITE_NETS[code][str(v)]}.0/24" for v, *_ in VLAN_DEFS}
    if code == "HQ":
        # VLAN 100 只承载 HQ-Core ↔ HQ-AR1 的 /30 互联，不是业务网段。
        # 登记进站点是为了让校验器认为它已定义；SVI 用显式 ip，不查这里。
        out["100"] = "10.1.0.0/30"
    return out


def v6_subnet(code, vlan):
    return f'{V6[code].split("::")[0]}:{vlan:x}::'


def pc_terminal(code, vlan):
    """终端 IPv4 走 DHCP；IPv6 静态，与 `_v6_gateway` 的 `<站点>:<vlan>::1/64` 同网段。

    `_v6_gateway` 用整数运算拼地址，第 4 段是 VLAN 号的**十六进制**（99 → 63），
    这里必须保持一致，否则 PC 的网关指向一个不存在的地址。
    """
    prefix = v6_subnet(code, vlan)
    return {"dhcp": True,
            "ipv6": f"{prefix}100/64",
            "ipv6_gateway": f"{prefix}1"}


def sites():
    return [
        {"code": c, "name": SITE_NAMES[c], "vlans": site_vlans(c),
         "gateway_host": 254, "ipv6_prefix": V6[c]}
        for c in ("HQ", "BR1", "BR2", "BR3")
    ]


# ───────────────────────── 总部 ─────────────────────────
def hq_devices():
    devs = []

    devs.append({
        "name": "HQ-AR1", "model": "AR2240", "role": "总部出口路由器", "site": "HQ",
        "pos": [380, 180],
        "ports": [
            {"port": "GigabitEthernet0/0/0", "type": "routed", "ip": "10.1.0.1/30",
             "desc": "to HQ-Core"},
            {"port": "GigabitEthernet0/0/1", "type": "routed", "ip": "100.1.1.2/30",
             "desc": "to ISP leased line"},
        ],
        "ospf": {"process": 1, "router_id": "2.2.2.2",
                 "default_route_advertise": True,
                 "areas": [{"area": "0.0.0.0",
                            "networks": ["10.1.0.0/30", "100.1.1.0/30"]}]},
        "nat": [{"interface": "GigabitEthernet0/0/1", "kind": "easy-ip"}],
        "ipv6": True,
        "subinterfaces": [{"port": "GigabitEthernet0/0/0", "vlan": v, "site": "HQ",
                           "ipv6_only": True} for v in (10, 20, 30, 40, 99)],
        "ipv6_acls": [{"number": 3001, "rules": [
            f"rule 5 deny ipv6 source {v6_subnet('HQ', 30)} 64 destination {v6_subnet('HQ', 10)} 64",
            f"rule 10 deny ipv6 source {v6_subnet('HQ', 30)} 64 destination {v6_subnet('HQ', 40)} 64",
            "rule 100 permit ipv6",
        ]}],
        "ipv6_acl_applies": [{"acl": 3001, "interface": "GigabitEthernet0/0/0.30", "direction": "inbound"}],
        "telnet": True,
    })

    devs.append({
        "name": "HQ-Core", "model": "S5700", "role": "总部核心三层交换机", "site": "HQ",
        "pos": [380, 300],
        "vlans": [10, 20, 30, 40, 50, 99, 100],
        "ports": [
            {"port": "GigabitEthernet0/0/1", "type": "trunk", "allow": [10, 20, 30, 40, 50, 99],
             "pvid": 99, "desc": "to HQ-Acc1"},
            {"port": "GigabitEthernet0/0/2", "type": "trunk", "allow": [10, 20, 30, 40, 50, 99],
             "pvid": 99, "desc": "to HQ-Acc2"},
            # S5700 是纯二层：物理口不能配 IP，必须划进 VLAN 再用 SVI 承载互联地址
            {"port": "GigabitEthernet0/0/24", "type": "trunk", "pvid": 100, "allow": [10,20,30,40,99,100],
             "desc": "to HQ-AR1"},
        ],
        "svis": [
            {"vlan": 10, "site": "HQ", "dhcp": True},
            {"vlan": 20, "site": "HQ", "dhcp": True},
            {"vlan": 30, "site": "HQ", "dhcp": True},
            {"vlan": 40, "site": "HQ", "dhcp": True},
            {"vlan": 99, "site": "HQ", "dhcp": True,
             "dhcp_exclude": ["192.168.99.5", "192.168.99.11", "192.168.99.12"]},
            {"vlan": 100, "ip": "10.1.0.2/30"},
        ],
        "ospf": {"process": 1, "router_id": "1.1.1.1",
                 "areas": [{"area": "0.0.0.0",
                            "networks": ["10.1.0.0/30", "192.168.10.0/24", "192.168.20.0/24",
                                         "192.168.30.0/24", "192.168.40.0/24",
                                         "192.168.99.0/24"]}]},
        "acls": [{"number": 3000, "rules": [
            "rule 5 deny ip source 192.168.30.0 0.0.0.255 destination 192.168.10.0 0.0.0.255",
            "rule 10 deny ip source 192.168.30.0 0.0.0.255 destination 192.168.40.0 0.0.0.255",
            "rule 100 permit ip",
        ]}],
        # 办公网经 HQ-Acc2 进入核心。此版 S5700 在 Vlanif 下会把规则挂到全局。
        "acl_applies": [{"acl": 3000, "interface": "GigabitEthernet0/0/2", "direction": "inbound"}],
        "dhcp_enable": True, "telnet": True, "ipv6": False,
    })

    devs.append({
        "name": "HQ-Acc1", "model": "S3700", "role": "总部接入交换机（收银/后厨/无线）", "site": "HQ",
        "pos": [260, 420],
        "vlans": [10, 20, 30, 40, 50, 99],
        "ports": [
            {"port": "Ethernet0/0/1", "type": "trunk", "allow": [10, 20, 30, 40, 50, 99],
             "pvid": 99, "desc": "to HQ-Core"},
            {"port": "Ethernet0/0/2", "type": "access", "vlan": 10, "desc": "POS"},
            {"port": "Ethernet0/0/3", "type": "access", "vlan": 20, "desc": "kitchen screen"},
            {"port": "Ethernet0/0/4", "type": "trunk", "pvid": 99, "allow": [50, 99], "desc": "AP1"},
            {"port": "Ethernet0/0/5", "type": "access", "vlan": 40, "desc": "NVR"},
        ],
        "svis": [{"vlan": 99, "ip": "192.168.99.11/24"}],
        "routes": [{"dest": "0.0.0.0/0", "next_hop": "192.168.99.254"}],
        "telnet": True,
    })

    devs.append({
        "name": "HQ-Acc2", "model": "S3700", "role": "总部接入交换机（办公/AC）", "site": "HQ",
        "pos": [500, 420],
        "vlans": [10, 20, 30, 40, 50, 99],
        "ports": [
            {"port": "Ethernet0/0/1", "type": "trunk", "allow": [10, 20, 30, 40, 50, 99],
             "pvid": 99, "desc": "to HQ-Core"},
            {"port": "Ethernet0/0/2", "type": "access", "vlan": 30, "desc": "office"},
            {"port": "Ethernet0/0/3", "type": "trunk", "allow": [50, 99],
             "pvid": 99, "desc": "to HQ-AC"},
            {"port": "Ethernet0/0/4", "type": "trunk", "pvid": 99, "allow": [50, 99], "desc": "AP2"},
        ],
        "svis": [{"vlan": 99, "ip": "192.168.99.12/24"}],
        "routes": [{"dest": "0.0.0.0/0", "next_hop": "192.168.99.254"}],
        "telnet": True,
    })

    devs.append({
        "name": "HQ-AC", "model": "AC6005", "role": "无线控制器", "site": "HQ",
        "pos": [720, 520],
        "vlans": [50, 99],
        "ports": [
            {"port": "GigabitEthernet0/0/1", "type": "trunk", "allow": [50, 99],
             "pvid": 99, "desc": "to HQ-Acc2"},
        ],
        "svis": [
            {"vlan": 50, "site": "HQ", "dhcp": True},
            {"vlan": 99, "ip": "192.168.99.5/24"},
        ],
        "ospf": {"process": 1, "router_id": "7.7.7.7",
                 "areas": [{"area": "0.0.0.0",
                            "networks": ["192.168.50.0/24", "192.168.99.0/24"]}]},
        # AC6005 的 VTY 不认 `set authentication password` / `password` 系列
        # （`set authentication password cipher X` 报 Too many parameters），
        # 实际工程中 AC 也常走独立管理通道，这里不配 telnet。
        "dhcp_enable": True, "telnet": False, "ipv6": True,
        "wlan": {"ssid": "KFC-WiFi", "vlan": 50, "capwap_source_vlan": 99, "security": "wpa2-psk",
                 "password": "Kfc@2026", "ap_group": "kfc",
                 "aps": ["HQ-AP1", "HQ-AP2", "BR1-AP", "BR2-AP", "BR3-AP"]},
    })

    for name, x, vlan in [
        ("HQ-PC-Cashier", 180, 10), ("HQ-PC-Kitchen", 300, 20),
        ("HQ-PC-Office", 440, 30), ("HQ-PC-CCTV", 560, 40),
    ]:
        devs.append({"name": name, "model": "PC", "role": "终端", "site": "HQ",
                     "pos": [x, 540], "terminal": pc_terminal("HQ", vlan)})

    devs.append({"name": "HQ-AP1", "model": "AP6050", "role": "无线 AP", "site": "HQ",
                 "pos": [230, 640]})
    devs.append({"name": "HQ-AP2", "model": "AP6050", "role": "无线 AP", "site": "HQ",
                 "pos": [540, 640]})
    devs.append({"name": "HQ-STA", "model": "STA", "role": "无线终端", "site": "HQ",
                 "pos": [305, 620], "terminal": {"dhcp": True}})
    return devs


# ───────────────────────── 分店 ─────────────────────────
def branch_devices(code, ar_name, sw_name, x, wan_ip, router_id):
    nets = SITE_NETS[code]
    devs = []

    # VLAN_DEFS 已包含 99，这里不能再 append 一次 —— 重复会让 _ipv6 给同一个
    # 子接口写两遍地址，第二条报 "The address has already existed"
    # 管理 VLAN 99 给 AP 分配地址，保留交换机静态地址。
    subs = [{"port": "GigabitEthernet0/0/0", "vlan": v, "site": code,
             "dhcp": v in (10, 20, 30, 40, 50, 99),
             **({"option43": AC_IP, "dhcp_exclude": [f"192.168.{nets['99']}.11"]} if v == 99 else {})}
            for v, *_ in VLAN_DEFS]

    devs.append({
        "name": ar_name, "model": "AR2220", "role": f"{SITE_NAMES[code]}出口路由器",
        "site": code, "pos": [x, 320],
        "ports": [{"port": "GigabitEthernet0/0/1", "type": "routed", "ip": wan_ip,
                   "desc": "to WAN-SW"}],
        "subinterfaces": subs,
        "ospf": {"process": 1, "router_id": router_id,
                 "areas": [{"area": "0.0.0.0", "networks": [
                     "200.1.2.0/24"] + [f"192.168.{nets[str(v)]}.0/24" for v, *_ in VLAN_DEFS]}]},
        "nat": [{"interface": "GigabitEthernet0/0/1", "kind": "easy-ip"}],
        "dhcp_enable": True, "telnet": True, "ipv6": True,
    })

    devs.append({
        "name": sw_name, "model": "S3700", "role": f"{SITE_NAMES[code]}接入交换机",
        "site": code, "pos": [x, 430],
        "vlans": [10, 20, 30, 40, 50, 99],
        "ports": [
            # 上联 AR 走单臂路由：全部 VLAN 都要带标签，不能设 pvid，
            # 否则管理 VLAN 99 的帧会以 untag 到达 AR 的物理口被丢弃
            {"port": "Ethernet0/0/1", "type": "trunk",
             "allow": [10, 20, 30, 40, 50, 99], "desc": "to AR"},
            {"port": "Ethernet0/0/2", "type": "access", "vlan": 10, "desc": "POS"},
            {"port": "Ethernet0/0/3", "type": "access", "vlan": 30, "desc": "office"},
            {"port": "Ethernet0/0/4", "type": "access", "vlan": 40, "desc": "CCTV"},
            {"port": "Ethernet0/0/5", "type": "trunk", "pvid": 99, "allow": [50, 99], "desc": "AP"},
        ],
        "svis": [{"vlan": 99, "ip": f"192.168.{nets['99']}.11/24"}],
        # 网关是 AR 子接口 .99 的地址（gateway_host=254），不是 .1
        "routes": [{"dest": "0.0.0.0/0", "next_hop": f"192.168.{nets['99']}.254"}],
        "telnet": True,
    })

    devs.append({"name": f"{code}-PC-Cashier", "model": "PC", "role": "终端",
                 "site": code, "pos": [x - 60, 540], "terminal": pc_terminal(code, 10)})
    devs.append({"name": f"{code}-PC-Office", "model": "PC", "role": "终端",
                 "site": code, "pos": [x + 60, 540], "terminal": pc_terminal(code, 30)})
    devs.append({"name": f"{code}-AP", "model": "AP6050", "role": "无线 AP",
                 "site": code, "pos": [x, 640]})
    return devs


def wan_devices():
    return [
        {"name": "ISP", "model": "AR2220", "role": "运营商模拟路由器", "site": "",
         "pos": [760, 80],
         "ports": [
             {"port": "GigabitEthernet0/0/0", "type": "routed", "ip": "100.1.1.1/30",
              "desc": "to HQ leased line"},
             {"port": "GigabitEthernet0/0/1", "type": "routed", "ip": "200.1.2.254/24",
              "desc": "to WAN-SW"},
         ],
         "ospf": {"process": 1, "router_id": "5.5.5.5",
                  "areas": [{"area": "0.0.0.0",
                             "networks": ["100.1.1.0/30", "200.1.2.0/24"]}]},
         "telnet": True},

        {"name": "WAN-SW", "model": "S3700", "role": "公网汇聚交换机（二层）", "site": "",
         "pos": [1000, 160],
         # 二层交换机默认全端口 VLAN 1，不需要任何端口配置
         "ports": [],
         "svis": [{"vlan": 1, "ip": "200.1.2.253/24"}],
         "telnet": True},

        {"name": "Web-Server", "model": "Server", "role": "外网 Web 服务器", "site": "",
         "pos": [860, 160],
         # 挂在 WAN-SW 的 VLAN 1 二层里，网关指向 ISP GE0/0/1
         "terminal": {"dhcp": False, "ip": "200.1.2.2/24", "gateway": "200.1.2.254"}},
    ]


def links():
    out = [
        ("HQ-AR1", "GigabitEthernet0/0/0", "HQ-Core", "GigabitEthernet0/0/24"),
        ("HQ-AR1", "GigabitEthernet0/0/1", "ISP", "GigabitEthernet0/0/0"),
        ("HQ-Core", "GigabitEthernet0/0/1", "HQ-Acc1", "Ethernet0/0/1"),
        ("HQ-Core", "GigabitEthernet0/0/2", "HQ-Acc2", "Ethernet0/0/1"),
        ("HQ-Acc2", "Ethernet0/0/3", "HQ-AC", "GigabitEthernet0/0/1"),
        ("HQ-Acc1", "Ethernet0/0/2", "HQ-PC-Cashier", "Ethernet0/0/1"),
        ("HQ-Acc1", "Ethernet0/0/3", "HQ-PC-Kitchen", "Ethernet0/0/1"),
        ("HQ-Acc2", "Ethernet0/0/2", "HQ-PC-Office", "Ethernet0/0/1"),
        ("HQ-Acc1", "Ethernet0/0/5", "HQ-PC-CCTV", "Ethernet0/0/1"),
        ("HQ-Acc1", "Ethernet0/0/4", "HQ-AP1", "GigabitEthernet0/0/1"),
        ("HQ-Acc2", "Ethernet0/0/4", "HQ-AP2", "GigabitEthernet0/0/1"),
        ("ISP", "GigabitEthernet0/0/1", "WAN-SW", "Ethernet0/0/1"),
        ("WAN-SW", "Ethernet0/0/2", "BR1-AR1", "GigabitEthernet0/0/1"),
        ("WAN-SW", "Ethernet0/0/3", "BR2-AR1", "GigabitEthernet0/0/1"),
        ("WAN-SW", "Ethernet0/0/4", "BR3-AR1", "GigabitEthernet0/0/1"),
        ("WAN-SW", "Ethernet0/0/5", "Web-Server", "Ethernet0/0/1"),
    ]
    for code, ar, sw in [("BR1", "BR1-AR1", "BR1-SW1"), ("BR2", "BR2-AR1", "BR2-SW1"),
                         ("BR3", "BR3-AR1", "BR3-SW1")]:
        out += [
            (ar, "GigabitEthernet0/0/0", sw, "Ethernet0/0/1"),
            (sw, "Ethernet0/0/2", f"{code}-PC-Cashier", "Ethernet0/0/1"),
            (sw, "Ethernet0/0/3", f"{code}-PC-Office", "Ethernet0/0/1"),
            (sw, "Ethernet0/0/5", f"{code}-AP", "GigabitEthernet0/0/1"),
        ]
    return [{"a": a, "a_port": ap, "b": b, "b_port": bp, "media": "Copper"}
            for a, ap, b, bp in out]


def build():
    devices = []
    devices += hq_devices()
    devices += branch_devices("BR1", "BR1-AR1", "BR1-SW1", 860, "200.1.2.11/24", "3.3.3.3")
    devices += branch_devices("BR2", "BR2-AR1", "BR2-SW1", 1060, "200.1.2.12/24", "4.4.4.4")
    devices += branch_devices("BR3", "BR3-AR1", "BR3-SW1", 1260, "200.1.2.13/24", "6.6.6.6")
    devices += wan_devices()

    return {
        "name": "A1 连锁餐饮企业园区网",
        "scenario": "A1",
        "description": "哈尔滨呼兰学院路肯德基总店 + 中央大街/哈西万达/松北融创三家分店。"
                       "总部走专线接 ISP，三家分店与 Web 服务器经公网汇聚交换机接入。"
                       "全网点 OSPF 单区域，四个站点均做 IPv6 双栈，总部部署 AC+AP 无线。",
        "vlans": [{"id": v, "name": n, "dept": d, "purpose": p, "isolated": iso}
                  for v, n, d, p, iso in VLAN_DEFS]
                 + [{"id": 100, "name": "互联", "dept": "总部",
                     "purpose": "HQ-Core 与 HQ-AR1 之间的 /30 三层互联", "isolated": True,
                     "transit": True}],
        "sites": sites(),
        "devices": devices,
        "links": links(),
    }


if __name__ == "__main__":
    out = Path(__file__).with_name("a1_chain_restaurant.json")
    out.write_text(json.dumps(build(), ensure_ascii=False, indent=2), encoding="utf-8")
    d = build()
    print(f"设备 {len(d['devices'])} 台，链路 {len(d['links'])} 条 -> {out}")
