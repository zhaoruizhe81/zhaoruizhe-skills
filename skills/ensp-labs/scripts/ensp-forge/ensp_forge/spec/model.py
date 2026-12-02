"""planning.json 的内存模型。

一份规划描述「我要一个什么样的网络」，不描述「怎么敲命令」。
所有产物（.topo / VRP 配置 / 规划表 / 拓扑图）都从这里派生。

字段解析是严格模式：拼错的字段名直接报错，不静默忽略 ——
静默忽略一个 `ospf` 会让整份配置少一条路由，而编译仍然"成功"。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..lib.models import get_spec


class SpecError(ValueError):
    """规划文件本身有问题。"""


# ───────────────────────────── 叶子结构 ─────────────────────────────
@dataclass
class VlanSpec:
    id: int
    name: str
    dept: str = ""
    purpose: str = ""
    isolated: bool = False       # 需要 ACL 隔离（收银 / 监控）
    transit: bool = False        # 三层互联段（/30），不是业务网段，不参与 NAT 汇总

    @classmethod
    def parse(cls, d: dict, path: str) -> VlanSpec:
        _expect(d, {"id", "name", "dept", "purpose", "isolated", "transit"}, path)
        if not 1 <= _int(d, "id", path) <= 4094:
            raise SpecError(f"{path}.id 必须是 1-4094")
        return cls(
            id=d["id"],
            name=_req_str(d, "name", path),
            dept=d.get("dept", ""),
            purpose=d.get("purpose", ""),
            isolated=bool(d.get("isolated", False)),
            transit=bool(d.get("transit", False)),
        )


@dataclass
class SiteSpec:
    """一个物理站点。VLAN 的网段是站点属性 —— 同一 VLAN 10 在
    总部是 192.168.10.0/24，在一号分店是 192.168.110.0/24。"""

    code: str
    name: str = ""
    vlans: dict[str, str] = field(default_factory=dict)   # "10" -> "192.168.10.0/24"
    gateway_host: int = 254
    ipv6_prefix: str = ""        # 站点 v6 基址，如 "2001:db8:1::/48"

    @classmethod
    def parse(cls, d: dict, path: str) -> SiteSpec:
        _expect(d, {"code", "name", "vlans", "gateway_host", "ipv6_prefix"}, path)
        vlans = d.get("vlans", {})
        if not isinstance(vlans, dict):
            raise SpecError(f"{path}.vlans 必须是 {{\"10\": \"192.168.10.0/24\"}} 形式")
        return cls(
            code=_req_str(d, "code", path),
            name=d.get("name", ""),
            vlans={str(k): str(v) for k, v in vlans.items()},
            gateway_host=int(d.get("gateway_host", 254)),
            ipv6_prefix=d.get("ipv6_prefix", ""),
        )


@dataclass
class PortSpec:
    port: str
    type: str = "access"          # access | trunk | hybrid | routed | unused
    vlan: int | None = None       # access
    allow: list[int] = field(default_factory=list)   # trunk
    pvid: int | None = None       # trunk
    ip: str | None = None         # routed
    desc: str = ""

    @classmethod
    def parse(cls, d: dict, path: str) -> PortSpec:
        _expect(d, {"port", "type", "vlan", "allow", "pvid", "ip", "desc"}, path)
        p = cls(
            port=_req_str(d, "port", path),
            type=str(d.get("type", "access")).lower(),
            vlan=d.get("vlan"),
            allow=[int(v) for v in d.get("allow", [])],
            pvid=d.get("pvid"),
            ip=d.get("ip"),
            desc=d.get("desc", ""),
        )
        if p.type not in {"access", "trunk", "hybrid", "routed", "unused"}:
            raise SpecError(f"{path}.type={p.type!r} 不合法（access/trunk/hybrid/routed/unused）")
        if p.type == "access" and p.vlan is None:
            raise SpecError(f"{path} 是 access 口但没给 vlan")
        if p.type == "trunk" and not p.allow:
            raise SpecError(f"{path} 是 trunk 口但 allow 为空")
        if p.type == "routed" and not p.ip:
            raise SpecError(f"{path} 是 routed 口但没给 ip")
        return p


@dataclass
class SviSpec:
    vlan: int
    ip: str | None = None         # 显式写；不写则按 site 推导
    site: str | None = None
    dhcp: bool = False
    dhcp_exclude: list[str] = field(default_factory=list)
    ipv6: str | None = None       # 显式 v6 地址；不写则按 site.ipv6_prefix 推导

    @classmethod
    def parse(cls, d: dict, path: str) -> SviSpec:
        _expect(d, {"vlan", "ip", "site", "dhcp", "dhcp_exclude", "ipv6"}, path)
        s = cls(
            vlan=_int(d, "vlan", path),
            ip=d.get("ip"),
            site=d.get("site"),
            dhcp=bool(d.get("dhcp", False)),
            dhcp_exclude=list(d.get("dhcp_exclude", [])),
            ipv6=d.get("ipv6"),
        )
        if not s.ip and not s.site:
            raise SpecError(f"{path} 既没给 ip 也没给 site，无法确定网关地址")
        return s


@dataclass
class SubIfSpec:
    """单臂路由子接口。AR 系列的二层子接口靠 dot1q 终结承载 VLAN 网关。

    与 `SviSpec` 二选一：三层交换机用 SVI，路由器用子接口。
    作业两种都认，这里两种都实现。
    """

    port: str                     # 物理口，如 GigabitEthernet0/0/0
    vlan: int
    ip: str | None = None
    site: str | None = None
    dhcp: bool = False
    ipv6: str | None = None
    # DHCP Option 43 里写给 AP 的 AC 地址（仅 dhcp=True 时有意义）
    option43: str | None = None

    @classmethod
    def parse(cls, d: dict, path: str) -> SubIfSpec:
        _expect(d, {"port", "vlan", "ip", "site", "dhcp", "ipv6", "option43"}, path)
        s = cls(port=_req_str(d, "port", path), vlan=_int(d, "vlan", path),
                ip=d.get("ip"), site=d.get("site"), dhcp=bool(d.get("dhcp", False)),
                ipv6=d.get("ipv6"), option43=d.get("option43"))
        if not s.ip and not s.site:
            raise SpecError(f"{path} 既没给 ip 也没给 site")
        return s


@dataclass
class OspfAreaSpec:
    area: str = "0.0.0.0"
    networks: list[str] = field(default_factory=list)


@dataclass
class OspfSpec:
    process: int = 1
    router_id: str = ""
    areas: list[OspfAreaSpec] = field(default_factory=list)
    default_route_advertise: bool = False   # 出口路由器向内网下发缺省路由

    @classmethod
    def parse(cls, d: dict, path: str) -> OspfSpec:
        _expect(d, {"process", "router_id", "areas", "default_route_advertise"}, path)
        return cls(
            process=int(d.get("process", 1)),
            router_id=d.get("router_id", ""),
            areas=[OspfAreaSpec(area=a.get("area", "0.0.0.0"),
                                networks=list(a.get("networks", [])))
                   for a in _list(d, "areas", path)],
            default_route_advertise=bool(d.get("default_route_advertise", False)),
        )


@dataclass
class RouteSpec:
    dest: str
    next_hop: str | None = None
    interface: str | None = None
    preference: int | None = None

    @classmethod
    def parse(cls, d: dict, path: str) -> RouteSpec:
        _expect(d, {"dest", "next_hop", "interface", "preference"}, path)
        r = cls(dest=_req_str(d, "dest", path), next_hop=d.get("next_hop"),
                interface=d.get("interface"), preference=d.get("preference"))
        if not r.next_hop and not r.interface:
            raise SpecError(f"{path} 需要 next_hop 或 interface")
        return r


@dataclass
class AclSpec:
    number: int
    rules: list[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return "basic" if 2000 <= self.number <= 2999 else "advanced"

    @classmethod
    def parse(cls, d: dict, path: str) -> AclSpec:
        _expect(d, {"number", "rules"}, path)
        n = _int(d, "number", path)
        if not (2000 <= n <= 3999):
            raise SpecError(f"{path}.number={n} 必须落在 2000-3999")
        return cls(number=n, rules=list(d.get("rules", [])))


@dataclass
class AclApplySpec:
    acl: int
    interface: str
    direction: str = "inbound"

    @classmethod
    def parse(cls, d: dict, path: str) -> AclApplySpec:
        _expect(d, {"acl", "interface", "direction"}, path)
        return cls(acl=_int(d, "acl", path), interface=_req_str(d, "interface", path),
                   direction=str(d.get("direction", "inbound")).lower())


@dataclass
class NatSpec:
    interface: str
    kind: str = "easy-ip"        # easy-ip | outbound
    acl: int | None = None

    @classmethod
    def parse(cls, d: dict, path: str) -> NatSpec:
        _expect(d, {"interface", "kind", "acl"}, path)
        return cls(interface=_req_str(d, "interface", path),
                   kind=str(d.get("kind", "easy-ip")).lower(), acl=d.get("acl"))


# ───────────────────────────── 无线 ─────────────────────────────
@dataclass
class WlanSpec:
    """AC 上的一个 WLAN 业务。

    AP 侧不需要单独配置 —— capwap 隧道建立后由 AC 统一下发，
    所以 WLAN 业务只挂在 AC 设备的 `wlan` 字段上，AP 设备只声明型号和位置。
    """

    ssid: str
    vlan: int
    security: str = "wpa2-psk"
    password: str = "Huawei@123"
    ap_group: str = "default"
    # AP 认证模式：no-auth 让 AP 拿到地址就自动上线；否则要逐台录 MAC/SN 白名单
    auth_mode: str = "no-auth"
    # CAPWAP 源接口用的 SVI；不写就用 vlan（AC 必须在该 VLAN 有三层口）
    capwap_source_vlan: int | None = None
    # 要归入 ap_group 的 AP 名单；不写 = 与 AC 同站点的全部 AP
    aps: list[str] | None = None

    @classmethod
    def parse(cls, d: dict, path: str) -> WlanSpec:
        _expect(d, {"ssid", "vlan", "security", "password", "ap_group",
                    "auth_mode", "capwap_source_vlan", "aps"}, path)
        vlan = _int(d, "vlan", path)
        if not 1 <= vlan <= 4094:
            raise SpecError(f"{path}.vlan 必须是 1-4094")
        src = d.get("capwap_source_vlan")
        if src is not None and not 1 <= int(src) <= 4094:
            raise SpecError(f"{path}.capwap_source_vlan 必须是 1-4094")
        aps = d.get("aps")
        if aps is not None and (not isinstance(aps, list) or not all(isinstance(x, str) for x in aps)):
            raise SpecError(f"{path}.aps 必须是设备名列表")
        return cls(
            ssid=_req_str(d, "ssid", path),
            vlan=vlan,
            security=str(d.get("security", "wpa2-psk")).lower(),
            password=d.get("password", "Huawei@123"),
            ap_group=d.get("ap_group", "default"),
            auth_mode=str(d.get("auth_mode", "no-auth")).lower(),
            capwap_source_vlan=int(src) if src is not None else None,
            aps=list(aps) if aps is not None else None,
        )


# ───────────────────────────── 终端 ─────────────────────────────
@dataclass
class TerminalSpec:
    """PC / Server 没有 VRP 命令行，它们的全部状态都在 eNSP 的图形界面里，
    序列化到 .topo 时塞进 <dev settings="..."> 一个属性。这里只描述意图，
    字符串怎么拼由 lib/settings.py 负责。"""

    dhcp: bool = True
    ip: str | None = None                 # 静态地址 a.b.c.d/nn；dhcp=False 时必填
    gateway: str | None = None            # 不写则按站点网段推导
    dns: str | None = None
    ipv6: str | None = None               # 静态 v6，如 2001:db8:1:10::100/64
    ipv6_gateway: str | None = None
    dhcpv6: bool = False

    @classmethod
    def parse(cls, d: dict, path: str) -> TerminalSpec:
        _expect(d, {"dhcp", "ip", "gateway", "dns", "ipv6", "ipv6_gateway", "dhcpv6"}, path)
        t = cls(
            dhcp=bool(d.get("dhcp", True)),
            ip=d.get("ip"),
            gateway=d.get("gateway"),
            dns=d.get("dns"),
            ipv6=d.get("ipv6"),
            ipv6_gateway=d.get("ipv6_gateway"),
            dhcpv6=bool(d.get("dhcpv6", False)),
        )
        if not t.dhcp and not t.ip:
            raise SpecError(f"{path} 关了 DHCP 却没给静态 ip")
        return t


# ───────────────────────────── 设备 ─────────────────────────────
@dataclass
class DeviceSpec:
    name: str
    model: str
    role: str = ""
    site: str = ""
    pos: list[float] = field(default_factory=lambda: [0.0, 0.0])
    vlans: list[int] = field(default_factory=list)      # 本设备上创建的 VLAN
    ports: list[PortSpec] = field(default_factory=list)
    svis: list[SviSpec] = field(default_factory=list)
    subinterfaces: list[SubIfSpec] = field(default_factory=list)
    loopback: str | None = None
    ospf: OspfSpec | None = None
    routes: list[RouteSpec] = field(default_factory=list)
    acls: list[AclSpec] = field(default_factory=list)
    acl_applies: list[AclApplySpec] = field(default_factory=list)
    nat: list[NatSpec] = field(default_factory=list)
    dhcp_enable: bool = False
    telnet: bool = False
    ipv6: bool = False
    wlan: WlanSpec | None = None
    terminal: TerminalSpec | None = None   # PC / Server 的地址方式

    @property
    def spec(self):
        return get_spec(self.model)

    @classmethod
    def parse(cls, d: dict, path: str) -> DeviceSpec:
        keys = {"name", "model", "role", "site", "pos", "vlans", "ports", "svis",
                "subinterfaces", "loopback", "ospf", "routes", "acls",
                "acl_applies", "nat", "dhcp_enable", "telnet", "ipv6", "wlan",
                "terminal"}
        _expect(d, keys, path)
        name = _req_str(d, "name", path)
        path = f"设备 {name}"
        model = _req_str(d, "model", path)
        get_spec(model)   # 未知机型立刻炸，不留到序列化阶段

        pos = d.get("pos", [0.0, 0.0])
        if not (isinstance(pos, list) and len(pos) == 2):
            raise SpecError(f"{path}.pos 必须是 [x, y]")

        return cls(
            name=name,
            model=model,
            role=d.get("role", ""),
            site=d.get("site", ""),
            pos=[float(pos[0]), float(pos[1])],
            vlans=[int(v) for v in d.get("vlans", [])],
            ports=[PortSpec.parse(p, f"{path}.ports[{i}]")
                   for i, p in enumerate(_list(d, "ports", path))],
            svis=[SviSpec.parse(s, f"{path}.svis[{i}]")
                  for i, s in enumerate(_list(d, "svis", path))],
            subinterfaces=[SubIfSpec.parse(s, f"{path}.subinterfaces[{i}]")
                           for i, s in enumerate(_list(d, "subinterfaces", path))],
            loopback=d.get("loopback"),
            ospf=OspfSpec.parse(d["ospf"], f"{path}.ospf") if d.get("ospf") else None,
            routes=[RouteSpec.parse(r, f"{path}.routes[{i}]")
                    for i, r in enumerate(_list(d, "routes", path))],
            acls=[AclSpec.parse(a, f"{path}.acls[{i}]")
                  for i, a in enumerate(_list(d, "acls", path))],
            acl_applies=[AclApplySpec.parse(a, f"{path}.acl_applies[{i}]")
                         for i, a in enumerate(_list(d, "acl_applies", path))],
            nat=[NatSpec.parse(n, f"{path}.nat[{i}]")
                 for i, n in enumerate(_list(d, "nat", path))],
            dhcp_enable=bool(d.get("dhcp_enable", False)),
            telnet=bool(d.get("telnet", False)),
            ipv6=bool(d.get("ipv6", False)),
            wlan=WlanSpec.parse(d["wlan"], f"{path}.wlan") if d.get("wlan") else None,
            terminal=TerminalSpec.parse(d["terminal"], f"{path}.terminal")
            if d.get("terminal") else None,
        )


@dataclass
class LinkSpec:
    a: str
    a_port: str
    b: str
    b_port: str
    media: str = "Copper"

    @classmethod
    def parse(cls, d: dict, path: str) -> LinkSpec:
        _expect(d, {"a", "a_port", "b", "b_port", "media"}, path)
        return cls(a=_req_str(d, "a", path), a_port=_req_str(d, "a_port", path),
                   b=_req_str(d, "b", path), b_port=_req_str(d, "b_port", path),
                   media=d.get("media", "Copper"))


# ───────────────────────────── 顶层 ─────────────────────────────
@dataclass
class Planning:
    name: str
    scenario: str = ""
    description: str = ""
    vlans: list[VlanSpec] = field(default_factory=list)
    sites: list[SiteSpec] = field(default_factory=list)
    devices: list[DeviceSpec] = field(default_factory=list)
    links: list[LinkSpec] = field(default_factory=list)

    @classmethod
    def parse(cls, data: dict) -> Planning:
        _expect(data, {"name", "scenario", "description", "vlans", "sites",
                       "devices", "links"}, "根")
        p = cls(
            name=_req_str(data, "name", "根"),
            scenario=data.get("scenario", ""),
            description=data.get("description", ""),
            vlans=[VlanSpec.parse(v, f"vlans[{i}]")
                   for i, v in enumerate(_list(data, "vlans", "根"))],
            sites=[SiteSpec.parse(s, f"sites[{i}]")
                   for i, s in enumerate(_list(data, "sites", "根"))],
            devices=[DeviceSpec.parse(d, f"devices[{i}]")
                     for i, d in enumerate(_list(data, "devices", "根"))],
            links=[LinkSpec.parse(l, f"links[{i}]")
                   for i, l in enumerate(_list(data, "links", "根"))],
        )
        return p

    # ── 查询 ──
    def device(self, name: str) -> DeviceSpec:
        for d in self.devices:
            if d.name == name:
                return d
        raise SpecError(f"规划里没有设备 {name!r}")

    def site(self, code: str) -> SiteSpec:
        for s in self.sites:
            if s.code == code:
                return s
        raise SpecError(f"规划里没有站点 {code!r}")

    def vlan(self, vid: int) -> VlanSpec:
        for v in self.vlans:
            if v.id == vid:
                return v
        raise SpecError(f"规划里没有 VLAN {vid}")

    def subnet_of(self, site_code: str, vid: int) -> str:
        """站点 + VLAN → 网段（CIDR）。"""
        s = self.site(site_code)
        key = str(vid)
        if key not in s.vlans:
            raise SpecError(f"站点 {site_code} 没有为 VLAN {vid} 分配网段")
        return s.vlans[key]


# ───────────────────────────── 解析工具 ─────────────────────────────
def _expect(d: dict, allowed: set[str], path: str) -> None:
    if not isinstance(d, dict):
        raise SpecError(f"{path} 必须是对象，实际是 {type(d).__name__}")
    unknown = set(d) - allowed
    if unknown:
        raise SpecError(
            f"{path}: 未知字段 {', '.join(sorted(unknown))}"
            f"（可用：{', '.join(sorted(allowed))}）"
        )


def _req_str(d: dict, key: str, path: str) -> str:
    v = d.get(key)
    if not isinstance(v, str) or not v.strip():
        raise SpecError(f"{path}.{key} 必须是非空字符串")
    return v


def _int(d: dict, key: str, path: str) -> int:
    v = d.get(key)
    if not isinstance(v, int) or isinstance(v, bool):
        raise SpecError(f"{path}.{key} 必须是整数")
    return v


def _list(d: dict, key: str, path: str) -> list:
    v = d.get(key, [])
    if not isinstance(v, list):
        raise SpecError(f"{path}.{key} 必须是数组")
    return v
