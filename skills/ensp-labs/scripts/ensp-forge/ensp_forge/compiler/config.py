"""planning → 每台设备的 VRP 配置。

生成顺序遵循 VRP 的依赖关系：VLAN 先建、ACL 先定义再引用、DHCP 先全局使能
再在接口上选池。顺序错了 VRP 会报 `Error: The VLAN does not exist`。

终端设备（PC / Server / 手机）没有 VRP 命令行，跳过并单独给出手工配置说明。
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from ..lib.models import get_spec
from ..lib.settings import MAC_OUI_AP, stable_mac
from ..lib.vrp import Script, gateway_ip, net_and_wildcard, split_cidr
from ..spec.model import DeviceSpec, Planning, SpecError, TerminalSpec

TELNET_PASSWORD = "Huawei@123"
NAT_ACL_BASE = 2000


@dataclass
class CfgFile:
    device: str
    model: str
    role: str
    text: str

    @property
    def filename(self) -> str:
        return f"{self.device}.cfg"


@dataclass
class ManualNote:
    """需要人在 eNSP 界面里点的配置（PC / Server 没有 CLI）。"""
    device: str
    model: str
    lines: list[str]


def compile_all(p: Planning) -> tuple[list[CfgFile], list[ManualNote]]:
    cfgs, notes = [], []
    for d in p.devices:
        category = get_spec(d.model).category
        if category == "ap":
            continue   # AP 不下发：配置由 AC 经 CAPWAP 推，AP 自己没有可登录的 CLI
        if category == "terminal":
            note = _manual_note(p, d)
            if note:
                notes.append(note)
        else:
            cfgs.append(compile_device(p, d))
    return cfgs, notes


def compile_device(p: Planning, d: DeviceSpec) -> CfgFile:
    s = Script(device=d.name, role=d.role)
    _header(s, p, d)
    s.cmd("system-view")
    s.cmd(f"sysname {d.name}")
    s.cmd("undo info-center enable")
    _vlans(s, p, d)
    _dhcp_global(s, p, d)
    _ports(s, p, d)
    _subinterfaces(s, p, d)
    _svis(s, p, d)
    _ipv6(s, p, d)
    _ospf(s, p, d)
    _routes(s, p, d)
    _acls(s, p, d)
    _acl_applies(s, p, d)
    _nat(s, p, d)
    _wlan(s, p, d)
    _telnet(s, p, d)
    s.cmd("return")
    return CfgFile(device=d.name, model=d.model, role=d.role, text=s.text())


# ───────────────────────────── 各段 ─────────────────────────────
def _header(s: Script, p: Planning, d: DeviceSpec) -> None:
    s.cmd("#")
    s.cmd(f"# {d.name} — {d.role or d.model}")
    s.cmd(f"# 场景：{p.name}（{p.scenario}）")
    s.cmd(f"# 机型：{d.model}    站点：{d.site or '—'}")
    s.cmd("# 由 ensp-forge 从规划文件生成，改规划后重新编译。")
    s.cmd("#")


def _vlans(s: Script, p: Planning, d: DeviceSpec) -> None:
    # VLAN 1 是出厂默认，创建它会报 "already exists"
    ids = [v for v in sorted(d.vlans) if v != 1]
    if not ids:
        return
    s.sep("VLAN")
    s.cmd("vlan batch " + " ".join(str(v) for v in ids))


def _dhcp_global(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.dhcp_enable:
        return
    s.sep("DHCP")
    s.cmd("dhcp enable")


def _ports(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.ports:
        return
    s.sep("物理接口")
    is_switch = get_spec(d.model).category == "switch"

    for pt in d.ports:
        s.open(f"interface {pt.port}")
        if _ascii(pt.desc):
            s.cmd(f"description {pt.desc}")

        # 交换机端口默认二层，但上一轮若被 `undo portswitch` 切成过 Route Port，
        # 残留状态会让后面的 port link-type 被拒。这里无条件恢复二层：
        # 已经是二层口时设备报 "already a L2 interface"，属幂等，BENIGN 放行。
        if is_switch and pt.type in ("access", "trunk", "hybrid"):
            s.cmd("portswitch")

        if pt.type == "access":
            s.cmd("port link-type access")
            s.cmd(f"port default vlan {pt.vlan}")
        elif pt.type == "trunk":
            s.cmd("port link-type trunk")
            s.cmd("port trunk allow-pass vlan " + " ".join(str(v) for v in sorted(pt.allow)))
            if pt.pvid is not None:
                s.cmd(f"port trunk pvid vlan {pt.pvid}")
        elif pt.type == "hybrid":
            s.cmd("port link-type hybrid")
            if pt.pvid is not None:
                s.cmd(f"port hybrid pvid vlan {pt.pvid}")
            s.cmd("port hybrid tagged vlan " + " ".join(str(v) for v in sorted(pt.allow)))
        elif pt.type == "routed":
            if is_switch:
                if d.model.startswith("S3700"):
                    raise ValueError(f"{d.name}({d.model}) 是纯二层交换机，{pt.port} 不能配三层地址")
                s.cmd("undo portswitch")
            ip, mask = split_cidr(pt.ip or "")
            s.cmd(f"ip address {ip} {mask}")
        elif pt.type == "unused":
            s.cmd("shutdown")
        s.close()


def _subinterfaces(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.subinterfaces:
        return
    s.sep("单臂路由子接口")

    # 物理口先 up —— 子接口不 up 物理口就是死的
    parents = sorted({si.port for si in d.subinterfaces})
    for parent in parents:
        s.open(f"interface {parent}")
        s.cmd("undo shutdown")
        s.close()

    for si in d.subinterfaces:
        cidr = si.ip or _svi_cidr(p, si.site, si.vlan)
        ip, mask = split_cidr(cidr)
        s.open(f"interface {si.port}.{si.vlan}")
        s.cmd(f"dot1q termination vid {si.vlan}")
        s.cmd(f"ip address {ip} {mask}")
        s.cmd("arp broadcast enable")
        if si.dhcp:
            s.cmd("dhcp select interface")
        if si.option43:
            # 分店 AP 与 AC 隔着三层，广播发现到不了 AC；用 Option 43 告诉它 AC 的地址
            # （华为 AP 约定 sub-option 3 + ascii 十进制 IP）
            s.cmd(f"dhcp server option 43 sub-option 3 ascii {si.option43}")
        s.close()


def _svis(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.svis:
        return
    s.sep("VLAN 三层接口（SVI）")
    for svi in d.svis:
        cidr = svi.ip or _svi_cidr(p, svi.site, svi.vlan)
        ip, mask = split_cidr(cidr)
        s.open(f"interface Vlanif{svi.vlan}")
        s.cmd(f"ip address {ip} {mask}")
        for ex in svi.dhcp_exclude:
            s.cmd(f"dhcp server excluded-ip-address {ex}")
        if svi.dhcp:
            s.cmd("dhcp select interface")
        s.close()


def _ospf(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.ospf:
        return
    o = d.ospf
    s.sep(f"OSPF 进程 {o.process}")
    header = f"ospf {o.process}"
    if o.router_id:
        header += f" router-id {o.router_id}"
    s.open(header)
    if o.default_route_advertise:
        s.cmd("default-route-advertise always")
    for area in o.areas:
        s.open(f"area {area.area}")
        for net in area.networks:
            base, wild = net_and_wildcard(net)
            s.cmd(f"network {base} {wild}")
        s.close()
    s.close()


def _routes(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.routes:
        return
    s.sep("静态路由")
    for r in d.routes:
        net = ipaddress.ip_network(r.dest, strict=False)
        if net.prefixlen == 0:
            # 默认路由在 VRP 里是 0.0.0.0 0.0.0.0。用 hostmask 会得到
            # 255.255.255.255，那表示只匹配 0.0.0.0/32，等于没配。
            base, wild = "0.0.0.0", "0.0.0.0"
        else:
            base, wild = net_and_wildcard(r.dest)
        nxt = r.next_hop or r.interface
        line = f"ip route-static {base} {wild} {nxt}"
        if r.preference is not None:
            line += f" preference {r.preference}"
        s.cmd(line)


def _acls(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.acls:
        return
    s.sep("ACL")
    for a in d.acls:
        s.open(f"acl number {a.number}")
        for rule in a.rules:
            s.cmd(rule)
        s.close()


def _acl_applies(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.acl_applies:
        return
    s.sep("ACL 应用")
    for ap in d.acl_applies:
        s.open(f"interface {ap.interface}")
        s.cmd(f"traffic-filter {ap.direction} acl {ap.acl}")
        s.close()


def _nat(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.nat:
        return
    s.sep("NAT（easy-ip）")
    internal = _internal_nets(p)
    acl_no = NAT_ACL_BASE

    s.open(f"acl number {acl_no}")
    for i, net in enumerate(internal):
        s.cmd(f"rule {5 + i * 5} permit source {net.network_address} {net.hostmask}")
    s.close()

    for n in d.nat:
        s.open(f"interface {n.interface}")
        s.cmd(f"nat outbound {n.acl or acl_no}")
        s.close()


def _ipv6(s: Script, p: Planning, d: DeviceSpec) -> None:
    """IPv6 双栈：站点基址 /48 + VLAN 号填第 4 段 → /64 网关。

    只给有站点归属的接口配地址 —— WAN 互联段没有 IPv6 规划时跳过，
    避免生成一堆孤立的 v6 地址。
    """
    if not d.ipv6:
        return
    s.sep("IPv6 双栈")
    s.cmd("ipv6")

    for svi in d.svis:
        addr = svi.ipv6 or _v6_gateway(p, svi.site, svi.vlan)
        if not addr:
            continue
        s.open(f"interface Vlanif{svi.vlan}")
        s.cmd("ipv6 enable")
        s.cmd(f"ipv6 address {addr}")
        if svi.dhcp:
            s.cmd("ipv6 address auto link-local")
        s.close()

    for si in d.subinterfaces:
        addr = si.ipv6 or _v6_gateway(p, si.site, si.vlan)
        if not addr:
            continue
        s.open(f"interface {si.port}.{si.vlan}")
        s.cmd("ipv6 enable")
        s.cmd(f"ipv6 address {addr}")
        s.close()


def _v6_gateway(p: Planning, site: str | None, vid: int) -> str | None:
    """站点 v6 基址 /48 的第 4 段换成 VLAN 号，主机位取 1。"""
    if not site:
        return None
    try:
        base_prefix = p.site(site).ipv6_prefix
    except Exception:
        return None
    if not base_prefix:
        return None
    net = ipaddress.ip_network(base_prefix, strict=False)
    if net.prefixlen != 48:
        raise ValueError(
            f"站点 {site} 的 ipv6_prefix={base_prefix!r} 必须是 /48（第 4 段留给 VLAN 号）")
    value = int(net.network_address) | (vid << 64) | 1
    return f"{ipaddress.IPv6Address(value)}/64"


def _wlan(s: Script, p: Planning, d: DeviceSpec) -> None:
    """AC 上的 WLAN 业务。AP 侧不配 —— capwap 隧道起来后由 AC 统一下发。"""
    if not d.wlan:
        return
    w = d.wlan
    s.sep(f"WLAN 业务（{w.ssid}，VLAN {w.vlan}）")
    s.cmd("wlan")
    # 没有 auth-mode 与 capwap source 时 AP 能拿到 DHCP 地址却永远不入线：
    # `display capwap configuration` 里 Source interface 为 "-"，AP 的发现请求无人应答
    s.cmd(f"ap auth-mode {w.auth_mode}")
    src_vlan = w.capwap_source_vlan or w.vlan
    if any(x.vlan == src_vlan for x in d.svis):
        s.cmd(f"capwap source interface vlanif {src_vlan}")
    s.cmd(f"security-profile name {w.ap_group}")
    # eNSP 的 AC6005 不认 `wpa2-psk` 连写，`security ?` 的选项是
    # open/wapi/wep/wpa/wpa-wpa2/wpa2，二层再选 dot1x/psk —— 必须拆成两个词
    sec = w.security.replace("-psk", " psk")
    s.cmd(f"security {sec} pass-phrase {w.password} aes")
    s.cmd("quit")
    s.cmd(f"ssid-profile name {w.ap_group}")
    s.cmd(f"ssid {w.ssid}")
    s.cmd("quit")
    s.cmd(f"vap-profile name {w.ap_group}")
    s.cmd(f"service-vlan vlan-id {w.vlan}")
    s.cmd(f"ssid-profile {w.ap_group}")
    s.cmd(f"security-profile {w.ap_group}")
    s.cmd("quit")
    s.cmd(f"ap-group name {w.ap_group}")
    s.cmd(f"vap-profile {w.ap_group} wlan 1 radio all")
    s.cmd("quit")
    # no-auth 模式下 AP 默认落在 default 组，拿不到上面的 VAP；
    # 按规划里写死的 MAC 逐台登记并划入业务组（MAC 来自 lib/settings.stable_mac，
    # 与 .topo 的 -apMac 同源，所以一定对得上）
    if w.auth_mode == "no-auth":
        names = w.aps if w.aps is not None else [
            x.name for x in p.devices
            if get_spec(x.model).category == "ap" and x.site == d.site]
        for i, name in enumerate(names):
            mac = stable_mac(name, MAC_OUI_AP).replace("-", "").lower()
            s.cmd(f"ap-id {i}")
            s.cmd(f"ap-mac {mac[0:4]}-{mac[4:8]}-{mac[8:12]}")
            s.cmd(f"ap-name {name}")
            s.cmd(f"ap-group {w.ap_group}")
            s.cmd("quit")
    s.cmd("quit")


def _telnet(s: Script, p: Planning, d: DeviceSpec) -> None:
    if not d.telnet:
        return
    s.sep("远程管理")
    s.cmd("telnet server enable")
    s.open("user-interface vty 0 4")
    s.cmd("authentication-mode password")
    s.cmd(f"set authentication password cipher {TELNET_PASSWORD}")
    s.cmd("user privilege level 15")
    s.close()


# ───────────────────────────── 工具 ─────────────────────────────
def _svi_cidr(p: Planning, site: str | None, vid: int) -> str:
    if not site:
        raise ValueError(f"VLAN {vid} 的网关既没写 ip 也没写 site")
    subnet = p.subnet_of(site, vid)
    net = ipaddress.ip_network(subnet, strict=False)
    gw = gateway_ip(subnet, p.site(site).gateway_host)
    return f"{gw}/{net.prefixlen}"


def _internal_nets(p: Planning) -> list[ipaddress.IPv4Network]:
    """把所有站点的**业务**网段汇总。

    优先用一条覆盖全部站点的超网 —— 16 条逐网段 ACL 既难核对也容易漏。
    超网大于 /16 时退回精确汇总，避免把不相干地址也 NAT 出去。

    标了 `transit` 的 VLAN（HQ-Core ↔ HQ-AR1 的 /30 互联）不算业务网段：
    它一旦混进来，首末地址跨度会把超网撑到 /8 以下，汇总直接失效。
    """
    nets = []
    for site in p.sites:
        for vid, cidr in site.vlans.items():
            if _is_transit(p, vid):
                continue
            nets.append(ipaddress.ip_network(cidr, strict=False))
    if not nets:
        return []
    supernet = _supernet(nets)
    if supernet is not None and supernet.prefixlen >= 16:
        return [supernet]
    return sorted(ipaddress.collapse_addresses(nets), key=lambda n: int(n.network_address))


def _is_transit(p: Planning, vid: str) -> bool:
    try:
        return p.vlan(int(vid)).transit
    except (SpecError, ValueError):
        return False


def _supernet(nets: list[ipaddress.IPv4Network]) -> ipaddress.IPv4Network | None:
    """覆盖全部网段的最小前缀网络。"""
    first = min(int(n.network_address) for n in nets)
    last = max(int(n.broadcast_address) for n in nets)
    bits = 32 - (first ^ last).bit_length()
    return ipaddress.ip_network(f"{ipaddress.IPv4Address(first)}/{bits}", strict=False)


def _ascii(s: str) -> bool:
    """VRP 的 description 对中文支持不稳，含非 ASCII 时宁可不写。"""
    return bool(s) and all(ord(c) < 128 for c in s)


def _manual_note(p: Planning, d: DeviceSpec) -> ManualNote | None:
    """终端的地址方式已经写进 .topo 的 settings，打开工程即生效；
    这里只生成一段人看得懂的说明，README 和交付文档里用。"""
    t = d.terminal or TerminalSpec()
    lines = []
    for pt in d.ports:
        if pt.ip:
            cidr = ipaddress.ip_interface(pt.ip)
            gw = _gateway_for(p, d.site, cidr)
            lines.append(f"IP 地址 {cidr.ip}  子网掩码 {cidr.netmask}"
                         + (f"  网关 {gw}" if gw else ""))
        elif pt.vlan is not None:
            lines.append(f"接口 {pt.port} 接在 VLAN {pt.vlan} 上，IP 由 DHCP 自动获取")
    if t.ip:
        cidr = ipaddress.ip_interface(t.ip)
        gw = t.gateway or _gateway_for(p, d.site, cidr)
        lines.append(f"IPv4 静态 {cidr.ip}/{cidr.network.prefixlen}"
                     + (f"  网关 {gw}" if gw else ""))
    elif t.dhcp:
        lines.append("IPv4 由 DHCP 自动获取（settings 已写入 .topo）")
    if t.ipv6:
        lines.append(f"IPv6 静态 {t.ipv6}" + (f"  网关 {t.ipv6_gateway}" if t.ipv6_gateway else ""))
    if not lines:
        return None
    return ManualNote(device=d.name, model=d.model, lines=lines)


def _gateway_for(p: Planning, site: str, iface: ipaddress.IPv4Interface) -> str | None:
    for s in p.sites:
        if s.code != site:
            continue
        for cidr in s.vlans.values():
            net = ipaddress.ip_network(cidr, strict=False)
            if iface.ip in net:
                return gateway_ip(cidr, s.gateway_host)
    return None
