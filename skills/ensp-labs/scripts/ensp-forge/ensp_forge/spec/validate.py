"""规划冲突检查。

错误分两级：`error` 阻断编译，`warning` 只提示。
凡是"能编译出一份看起来正常、但跑不起来的配置"的情况，一律列为 error ——
这类问题在 eNSP 里排查成本极高，必须在编译前拦住。

检查项：
  1. 设备名 / VLAN ID 重复
  2. 站点网段重叠（同一 VLAN 在两个站点撞段）
  3. 链路引用不存在的设备、端口不属于机型、端口被两条链路占用
  4. 同一设备同一端口被配置两次
  5. SVI 引用未创建的 VLAN；ACL 应用引用未定义的 ACL
  6. 设备坐标重叠（图纸上会盖住）
  7. 必做项覆盖度：VLAN 数、Trunk 数、DHCP 网段数、OSPF/NAT/ACL 是否存在
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from ..lib.models import get_spec, index_of, ports_of
from .model import Planning, TerminalSpec


@dataclass(frozen=True)
class Issue:
    level: str        # error | warning
    where: str
    message: str

    def __str__(self) -> str:
        mark = "✗" if self.level == "error" else "!"
        return f"  {mark} [{self.where}] {self.message}"


def validate(p: Planning) -> list[Issue]:
    issues: list[Issue] = []
    issues += _check_unique_names(p)
    issues += _check_vlans(p)
    issues += _check_sites(p)
    issues += _check_devices(p)
    issues += _check_links(p)
    issues += _check_positions(p)
    issues += _check_requirements(p)
    return issues


def errors(issues: list[Issue]) -> list[Issue]:
    return [i for i in issues if i.level == "error"]


# ───────────────────────────── 各项检查 ─────────────────────────────
def _check_unique_names(p: Planning) -> list[Issue]:
    out, seen = [], set()
    for d in p.devices:
        if d.name in seen:
            out.append(Issue("error", d.name, "设备名重复"))
        seen.add(d.name)
    return out


def _check_vlans(p: Planning) -> list[Issue]:
    out, seen = [], set()
    for v in p.vlans:
        if v.id in seen:
            out.append(Issue("error", f"VLAN {v.id}", "VLAN ID 重复"))
        seen.add(v.id)
    if not p.vlans:
        out.append(Issue("error", "规划", "没有定义任何 VLAN"))
    return out


def _check_sites(p: Planning) -> list[Issue]:
    out, seen = [], set()
    for s in p.sites:
        if s.code in seen:
            out.append(Issue("error", f"站点 {s.code}", "站点代码重复"))
        seen.add(s.code)

    # 站点之间不允许网段重叠 —— 跨站点撞段会让 OSPF 学到两条等价路由
    nets: list[tuple[ipaddress.IPv4Network, str]] = []
    for s in p.sites:
        for vid, cidr in s.vlans.items():
            try:
                net = ipaddress.ip_network(cidr, strict=False)
            except ValueError as e:
                out.append(Issue("error", f"站点 {s.code} VLAN {vid}", f"网段 {cidr!r} 非法：{e}"))
                continue
            if net.prefixlen > 30:
                out.append(Issue("error", f"站点 {s.code} VLAN {vid}",
                                 f"{cidr} 太小，放不下网关和主机"))
            for other, label in nets:
                if net.overlaps(other):
                    out.append(Issue("error", f"站点 {s.code} VLAN {vid}",
                                     f"{net} 与 {label} 重叠"))
            nets.append((net, f"{s.code}/VLAN{vid}"))
    return out


def _check_devices(p: Planning) -> list[Issue]:
    out: list[Issue] = []
    # VLAN 1 是交换机出厂默认 VLAN，不需要在规划里声明，也不需要 vlan batch
    vlan_ids = {v.id for v in p.vlans} | {1}

    for d in p.devices:
        # 端口名必须属于机型
        for pt in d.ports:
            if index_of(d.model, pt.port) is None:
                out.append(Issue("error", d.name, f"{d.model} 没有接口 {pt.port}"))
        # 同一端口不能重复配置
        names = [pt.port for pt in d.ports]
        for n in set(names):
            if names.count(n) > 1:
                out.append(Issue("error", d.name, f"接口 {n} 被配置了 {names.count(n)} 次"))

        for vid in d.vlans:
            if vid not in vlan_ids:
                out.append(Issue("error", d.name, f"创建了未在规划中定义的 VLAN {vid}"))

        for svi in d.svis:
            if svi.vlan != 1 and svi.vlan not in d.vlans:
                out.append(Issue("error", d.name,
                                 f"SVI{VLAN_LABEL(svi.vlan)} 未在本设备的 vlans 里声明"))
            if svi.site and svi.site not in {s.code for s in p.sites}:
                out.append(Issue("error", d.name, f"SVI 引用了不存在的站点 {svi.site}"))
            if svi.dhcp and not d.dhcp_enable:
                out.append(Issue("warning", d.name,
                                 "SVI 开了 DHCP 但设备没有 dhcp_enable，会生成不完整的配置"))

        for pt in d.ports:
            if pt.type == "routed" and not _is_ipv4_interface(pt.ip or ""):
                out.append(Issue("error", d.name, f"{pt.port} 的地址 {pt.ip!r} 不合法（要 a.b.c.d/nn）"))
            if pt.type == "access" and pt.vlan not in vlan_ids:
                out.append(Issue("error", d.name, f"{pt.port} 划入未定义的 VLAN {pt.vlan}"))
            for vid in pt.allow:
                if vid not in vlan_ids:
                    out.append(Issue("error", d.name, f"{pt.port} 放通了未定义的 VLAN {vid}"))

        if d.loopback and not _is_ipv4_interface(d.loopback):
            out.append(Issue("error", d.name, f"loopback {d.loopback!r} 不合法"))

        # 终端：Server 没有 DHCP 模式，地址必须在规划里给死；地址/网关格式要能被 eNSP 吃下
        if get_spec(d.model).category == "terminal":
            t = d.terminal or TerminalSpec()
            if d.model == "Server" and (t.dhcp or not t.ip):
                out.append(Issue("error", d.name, "Server 必须给 terminal.ip 静态地址（不支持 DHCP）"))
            if t.ip and not _is_ipv4_interface(t.ip):
                out.append(Issue("error", d.name, f"terminal.ip {t.ip!r} 不合法（要 a.b.c.d/nn）"))
            if t.gateway and not _is_ipv4(t.gateway):
                out.append(Issue("error", d.name, f"terminal.gateway {t.gateway!r} 不是 IPv4 地址"))
            if t.ipv6:
                try:
                    ipaddress.ip_interface(t.ipv6)
                except ValueError:
                    out.append(Issue("error", d.name, f"terminal.ipv6 {t.ipv6!r} 不合法"))
            if t.ipv6_gateway:
                try:
                    ipaddress.IPv6Address(t.ipv6_gateway)
                except ValueError:
                    out.append(Issue("error", d.name,
                                     f"terminal.ipv6_gateway {t.ipv6_gateway!r} 不是 IPv6 地址"))

        acl_ids = {a.number for a in d.acls}
        for ap in d.acl_applies:
            if ap.acl not in acl_ids:
                out.append(Issue("error", d.name,
                                 f"接口 {ap.interface} 应用了未定义的 ACL {ap.acl}"))
            if ap.direction not in {"inbound", "outbound"}:
                out.append(Issue("error", d.name, f"ACL 方向 {ap.direction!r} 不合法"))

        for nat in d.nat:
            if index_of(d.model, nat.interface) is None and not nat.interface.startswith("Vlanif"):
                out.append(Issue("error", d.name, f"NAT 绑在 {nat.interface}，该接口不存在"))
            if nat.kind == "outbound" and nat.acl is None:
                out.append(Issue("error", d.name, "NAT outbound 需要指定 acl"))

        for r in d.routes:
            if not _is_ipv4_network(r.dest):
                out.append(Issue("error", d.name, f"静态路由目的 {r.dest!r} 不合法"))

        if d.ospf and not d.ospf.router_id:
            out.append(Issue("warning", d.name, "OSPF 没配 router_id，将用接口地址自动选举"))
    return out


def _check_links(p: Planning) -> list[Issue]:
    out: list[Issue] = []
    names = {d.name for d in p.devices}
    used: dict[tuple[str, str], int] = {}

    for i, ln in enumerate(p.links):
        where = f"links[{i}]"
        for side in (ln.a, ln.b):
            if side not in names:
                out.append(Issue("error", where, f"引用了不存在的设备 {side!r}"))
        if ln.a == ln.b:
            out.append(Issue("error", where, "自己连自己"))
            continue

        for dev_name, port in ((ln.a, ln.a_port), (ln.b, ln.b_port)):
            if dev_name not in names:
                continue
            dev = p.device(dev_name)
            if index_of(dev.model, port) is None:
                out.append(Issue("error", where,
                                 f"{dev_name}({dev.model}) 没有接口 {port}"))
                continue
            key = (dev_name, port)
            if key in used:
                out.append(Issue("error", where,
                                 f"{dev_name} {port} 已被 links[{used[key]}] 占用"))
            used[key] = i

        # 同一条线两端不能是同一对端口（重复连线）
        for j, other in enumerate(p.links[:i]):
            if ((ln.a, ln.a_port, ln.b, ln.b_port) ==
                    (other.a, other.a_port, other.b, other.b_port)):
                out.append(Issue("error", where, f"与 links[{j}] 完全重复"))
    return out


def _check_positions(p: Planning) -> list[Issue]:
    """图标宽高约 87×87，坐标太近会在图纸上叠成一坨。"""
    out = []
    for i, a in enumerate(p.devices):
        for b in p.devices[i + 1:]:
            dx, dy = abs(a.pos[0] - b.pos[0]), abs(a.pos[1] - b.pos[1])
            if dx < 70 and dy < 70:
                out.append(Issue("warning", f"{a.name} / {b.name}",
                                 f"坐标过近（Δx={dx:.0f}, Δy={dy:.0f}），图标会重叠"))
    return out


def _check_requirements(p: Planning) -> list[Issue]:
    """作业的 8 项必做，缺一项扣 5 分 —— 编译期就提醒，不留到交作业前一天。"""
    out: list[Issue] = []

    if len(p.vlans) < 4:
        out.append(Issue("error", "规划", f"只有 {len(p.vlans)} 个 VLAN，作业要求 ≥4"))

    trunks = [pt for d in p.devices for pt in d.ports if pt.type == "trunk"]
    if not trunks:
        out.append(Issue("error", "规划", "没有任何 Trunk 互连"))

    svi_gateways = [s for d in p.devices for s in d.svis]
    routed = [pt for d in p.devices for pt in d.ports if pt.type == "routed"]
    if not svi_gateways and not routed:
        out.append(Issue("error", "规划", "既没有 SVI 也没有三层路由口，VLAN 间不通"))

    dhcp_nets = [s for d in p.devices for s in d.svis if s.dhcp]
    if len(dhcp_nets) < 2:
        out.append(Issue("error", "规划", f"只有 {len(dhcp_nets)} 个网段开 DHCP，作业要求 ≥2"))

    if not any(d.ospf for d in p.devices):
        out.append(Issue("error", "规划", "没有设备跑 OSPF（作业允许静态+缺省，但需说明理由）"))

    if not any(d.nat for d in p.devices):
        out.append(Issue("error", "规划", "没有 NAT，内网出不了外网"))

    if not any(d.acls for d in p.devices):
        out.append(Issue("error", "规划", "没有任何 ACL，作业要求 ≥1 条访问控制策略"))

    if not any(d.acl_applies for d in p.devices):
        out.append(Issue("warning", "规划", "定义了 ACL 但没应用到任何接口，等于没配"))

    return out


# ───────────────────────────── 小工具 ─────────────────────────────
def VLAN_LABEL(vid: int) -> str:
    return str(vid)


def _is_ipv4(s: str) -> bool:
    try:
        ipaddress.IPv4Address(s)
        return True
    except ValueError:
        return False


def _is_ipv4_interface(s: str) -> bool:
    if "/" not in s:
        return False
    try:
        ipaddress.ip_interface(s)
        return True
    except ValueError:
        return False


def _is_ipv4_network(s: str) -> bool:
    try:
        ipaddress.ip_network(s, strict=False)
        return True
    except ValueError:
        return False
