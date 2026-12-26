"""规划冲突检查。

错误分两级：`error` 阻断编译，`warning` 只提示。
凡是"能编译出一份看起来正常、但跑不起来的配置"的情况，一律列为 error ——
这类问题在 eNSP 里排查成本极高，必须在编译前拦住。

检查项：
  1. 设备名可作 Windows 配置文件名，设备名 / VLAN ID 不重复
  2. 站点网段重叠（同一 VLAN 在两个站点撞段）
  3. 链路引用不存在的设备、端口不属于机型、端口被两条链路占用
  4. 同一设备同一端口被配置两次
  5. SVI 引用未创建的 VLAN；ACL 应用引用未定义的 ACL
  6. 设备坐标重叠（图纸上会盖住）
  7. 必做项覆盖度：VLAN 数、Trunk 数、DHCP 网段数、OSPF/NAT/ACL 是否存在
  8. 地址族、静态终端网关、显式地址与站点推导地址冲突
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from ..lib.models import get_spec, index_of, ports_of
from ..lib.vrp import gateway_ip
from .model import NAT_ACL_BASE, AclSpec, Planning, SubIfSpec, TerminalSpec, valid_psk


# 在 macOS 上生成的配置也要能直接复制到 Windows。
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    prefix + suffix for prefix in ("COM", "LPT") for suffix in "123456789¹²³"
}


@dataclass(frozen=True)
class Issue:
    level: str        # error | warning
    where: str
    message: str

    def __str__(self) -> str:
        mark = "✗" if self.level == "error" else "!"
        return f"  {mark} [{self.where}] {self.message}"


def validate(p: Planning, *, native=False) -> list[Issue]:
    issues: list[Issue] = []
    issues += _check_unique_names(p)
    issues += _check_vlans(p)
    issues += _check_sites(p)
    issues += _check_devices(p, native=native)
    issues += _check_addresses(p)
    issues += _check_links(p)
    if not native:
        issues += _check_positions(p)
        issues += _check_requirements(p)
    names = {d.name for d in p.devices}
    for i, flow in enumerate(p.flows):
        for key in ('source', 'control'):
            device = getattr(flow, key)
            if device and device not in names:
                issues.append(Issue('error', f'flows[{i}].{key}', f'设备 {device} 未定义'))
        if flow.source == flow.control:
            issues.append(Issue('error', f'flows[{i}].control', '对照设备应与源设备不同'))
    return issues


def errors(issues: list[Issue]) -> list[Issue]:
    return [i for i in issues if i.level == "error"]


# ───────────────────────────── 各项检查 ─────────────────────────────
def _check_unique_names(p: Planning) -> list[Issue]:
    out: list[Issue] = []
    seen: dict[str, str] = {}
    for d in p.devices:
        name = d.name
        if name.endswith((" ", ".")) or any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name):
            out.append(Issue("error", repr(name), "设备名含路径分隔符、非法字符或尾随空格/点"))
        elif name.partition(".")[0].rstrip(" ").upper() in _WINDOWS_RESERVED:
            out.append(Issue("error", name, "设备名使用了 Windows 保留文件名"))
        key = name.casefold()
        if key in seen:
            out.append(Issue("error", name, f"设备名重复，与 {seen[key]} 忽略大小写后相同"))
        else:
            seen[key] = name
    return out


def _check_vlans(p: Planning) -> list[Issue]:
    out, seen = [], set()
    for v in p.vlans:
        if v.id in seen:
            out.append(Issue("error", f"VLAN {v.id}", "VLAN ID 重复"))
        seen.add(v.id)
    if not p.vlans and not p.static_exit:
        out.append(Issue("error", "规划", "没有定义任何 VLAN"))
    return out


def _check_sites(p: Planning) -> list[Issue]:
    out, seen = [], set()
    for s in p.sites:
        if s.code in seen:
            out.append(Issue("error", f"站点 {s.code}", "站点代码重复"))
        seen.add(s.code)
        if s.gateway_host < 1:
            out.append(Issue("error", f"站点 {s.code}", "gateway_host 必须为正整数"))

    # 站点之间不允许网段重叠 —— 跨站点撞段会让 OSPF 学到两条等价路由
    nets: list[tuple[ipaddress.IPv4Network, str]] = []
    vlan_ids = {str(v.id) for v in p.vlans} | {'1'}
    for s in p.sites:
        for vid, cidr in s.vlans.items():
            if vid not in vlan_ids:
                out.append(Issue('error', f'站点 {s.code}', f'未定义的 VLAN {vid}'))
            try:
                net = ipaddress.IPv4Network(cidr, strict=False)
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


def _missing_physical_port(model: str, interface: str) -> bool:
    # 子接口只核对父口。Vlanif、Loopback 等逻辑接口不在机型物理口表中。
    port = interface.partition(".")[0]
    kind = port.rstrip("0123456789/")
    if kind in ("ge", "eth"):
        port = ("gigabitethernet" if kind == "ge" else "ethernet") + port[len(kind):]
    elif not kind.endswith("ethernet") and kind != "serial":
        return False
    return not any(port == p.casefold() for p in ports_of(model))


def _check_rules(name: str, acl: AclSpec) -> list[Issue]:
    out = []
    seen = set()
    for i, rule in enumerate(acl.rules):
        where = f"{name} ACL {acl.number} rules[{i}]"
        words = rule.lower().split()
        if words[:1] != ['rule'] or any(c in rule for c in '\r\n'):
            out.append(Issue('error', where, '必须是单行 rule 命令'))
            continue
        words = words[1:]
        if words and words[0].isascii() and words[0].isdigit():
            raw = words.pop(0).lstrip('0') or '0'
            if len(raw) > 5 or int(raw) > 65534:
                out.append(Issue('error', where, f'规则编号 {raw} 超出 0-65534'))
            if raw in seen:
                out.append(Issue('error', where, f'规则编号 {raw} 重复'))
            seen.add(raw)
        if words[:1] not in (['permit'], ['deny']):
            out.append(Issue('error', where, '规则缺少 permit 或 deny'))
            continue
        args = words[1:]
        if acl.kind == 'advanced':
            if not args or args[0] in ('source', 'destination', 'source-port', 'destination-port'):
                out.append(Issue('error', where, '高级 ACL 缺少协议'))
            elif args[0].isdigit() and (not args[0].isascii() or len(args[0]) > 3 or int(args[0]) > 255):
                out.append(Issue('error', where, '协议号超出 0-255'))
        elif ((args and args[0] in ('ip', 'tcp', 'udp', 'icmp', 'ospf', 'gre', 'igmp'))
              or any(w in args for w in ('destination', 'source-port', 'destination-port'))):
            out.append(Issue('error', where, '基本 ACL 不支持协议、目的地址或端口匹配'))
        for j, key in enumerate(args):
            if key not in ('source', 'destination'):
                continue
            pair = args[j+1:j+3]
            if pair and (pair[0] == 'any' or (pair[0] == 'address-set' and len(pair) == 2)):
                continue
            try:
                if len(pair) != 2:
                    raise ValueError
                ipaddress.IPv4Address(pair[0])
                if pair[1] != '0':
                    ipaddress.IPv4Address(pair[1])
            except ValueError:
                out.append(Issue('error', where, f"{key} 地址或通配符掩码非法：{' '.join(pair)}"))
    return out


def _check_devices(p: Planning, *, native=False) -> list[Issue]:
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
            if svi.dhcp and not d.dhcp_enable:
                out.append(Issue("warning", d.name,
                                 "SVI 开了 DHCP 但设备没有 dhcp_enable，会生成不完整的配置"))

        local = set(d.vlans) | {1}
        if d.wlan:
            w = d.wlan
            if d.model != 'AC6005' or w.auth_mode != 'no-auth' or w.security != 'wpa2-psk':
                out.append(Issue('error', d.name, 'WLAN 仅支持 AC6005、no-auth 和 WPA2-PSK'))
            if not native and not valid_psk(w.password):
                out.append(Issue('error', d.name, 'WLAN 口令须为 8–63 位可打印 ASCII 字符'))
            if w.vlan not in local or w.vlan not in vlan_ids:
                out.append(Issue('error', d.name, f'WLAN 业务 VLAN {w.vlan} 未在规划及 AC 上声明'))
            src = w.capwap_source_vlan or w.vlan
            if not any(s.vlan == src for s in d.svis):
                out.append(Issue('error', d.name, f'缺少 CAPWAP 源接口 Vlanif{src}'))
            if not native:
                for site in {ap.site for ap in p.devices if ap.name in p.ap_names(d)}:
                    try:
                        p.subnet_of(site, w.vlan)
                    except ValueError:
                        out.append(Issue('error', d.name, f'AP 站点 {site} 缺少业务 VLAN {w.vlan} 网段'))
        for pt in d.ports:
            refs = []
            if pt.type == 'access':
                refs.append(('access', pt.vlan))
            if pt.type in ('trunk', 'hybrid'):
                refs.extend(('allow', vid) for vid in pt.allow)
                if pt.pvid is not None:
                    refs.append(('PVID', pt.pvid))
            for field, vid in refs:
                if type(vid) is not int or vid not in vlan_ids:
                    out.append(Issue('error', d.name, f'{pt.port} {field} 引用了未定义的 VLAN {vid}'))
                elif vid not in local:
                    out.append(Issue('error', d.name, f'{pt.port} {field} 引用的 VLAN {vid} 未在本设备创建'))

        if d.ipv6_acls or d.ipv6_acl_applies:
            from ..compiler.ipv6_acl import validate_ipv6_acls
            from .model import SpecError
            try:
                validate_ipv6_acls(d)
            except SpecError as exc:
                out.append(Issue('error', d.name, str(exc)))
        acl_ids = {a.number for a in d.acls}
        for acl in d.acls:
            out += _check_rules(d.name, acl)
        if len(acl_ids) != len(d.acls):
            out.append(Issue('error', d.name, 'ACL 编号重复'))
        for ap in d.acl_applies:
            if ap.acl not in acl_ids:
                out.append(Issue("error", d.name,
                                 f"接口 {ap.interface} 应用了未定义的 ACL {ap.acl}"))
            if ap.direction not in {"inbound", "outbound"}:
                out.append(Issue("error", d.name, f"ACL 方向 {ap.direction!r} 不合法"))
            interface = "".join(ap.interface.split()).casefold()
            if d.model == "S5700" and interface.startswith("vlanif"):
                out.append(Issue("error", d.name,
                                 f"本版 S5700 在 {ap.interface} 绑定 ACL {ap.acl} 时，"
                                 "traffic-filter 可能退回系统视图并全局生效，请绑定到流量的物理入口"))
            elif _missing_physical_port(d.model, interface):
                out.append(Issue("error", d.name,
                                 f"ACL {ap.acl} 绑定的接口 {ap.interface} 在 {d.model} 上不存在"))

        for nat in d.nat:
            if index_of(d.model, nat.interface) is None and not nat.interface.startswith("Vlanif"):
                out.append(Issue("error", d.name, f"NAT 绑在 {nat.interface}，该接口不存在"))
            if nat.kind == "outbound" and nat.acl is None:
                out.append(Issue("error", d.name, "NAT outbound 需要指定 acl"))
            if nat.acl not in (None, NAT_ACL_BASE) and nat.acl not in acl_ids:
                out.append(Issue('error', d.name, f'NAT 引用了未定义的 ACL {nat.acl}'))
            if nat.acl is None and NAT_ACL_BASE in acl_ids:
                out.append(Issue('error', d.name, f'默认 NAT ACL {NAT_ACL_BASE} 已被占用，请显式指定 nat.acl'))

        for r in d.routes:
            if not _is_ipv4_network(r.dest):
                out.append(Issue("error", d.name, f"静态路由目的 {r.dest!r} 不合法"))
            if r.preference is not None and (type(r.preference) is not int or not 1 <= r.preference <= 255):
                out.append(Issue('error', d.name, f'静态路由 {r.dest} preference 须为 1..255 的整数'))
            if not (r.interface or r.next_hop) or any(x is not None and (not isinstance(x, str) or not x.strip())
                                                    for x in (r.interface, r.next_hop)):
                out.append(Issue('error', d.name, f'静态路由 {r.dest} 需要有效出接口或下一跳'))

        if d.ospf and not d.ospf.router_id:
            out.append(Issue("warning", d.name, "OSPF 没配 router_id，将用接口地址自动选举"))
    return out


def _reserved_host(ip: ipaddress.IPv4Address, net: ipaddress.IPv4Network) -> bool:
    # /31 点对点链路两端都可用，/32 常用于 Loopback。
    return net.prefixlen < 31 and ip in (net.network_address, net.broadcast_address)


def _check_gateway(name: str, raw: str | None,
                   iface: ipaddress.IPv4Interface | ipaddress.IPv6Interface | None,
                   *, v6: bool = False) -> list[Issue]:
    if raw is None or raw == "":
        return []
    field = "terminal.ipv6_gateway" if v6 else "terminal.gateway"
    try:
        if not isinstance(raw, str):
            raise ValueError
        gw = ipaddress.IPv6Address(raw) if v6 else ipaddress.IPv4Address(raw)
    except ValueError:
        return [Issue("error", name, f"{field} {raw!r} 不是 IPv{6 if v6 else 4} 地址")]
    # eNSP 用 0.0.0.0 和 :: 表示未配置网关。
    if iface is None or gw.is_unspecified:
        return []
    if gw == iface.ip:
        return [Issue("error", name, f"{field} {gw} 不能指向终端自身")]
    if v6 and gw.is_link_local:
        return []
    if gw not in iface.network:
        return [Issue("error", name, f"{field} {gw} 与终端 {iface} 不在同一网段")]
    if not v6 and _reserved_host(gw, iface.network):
        return [Issue("error", name, f"{field} {gw} 是网络地址或广播地址")]
    return []


def _check_addresses(p: Planning) -> list[Issue]:
    out: list[Issue] = []
    local = set()
    owners: dict[ipaddress.IPv4Address | ipaddress.IPv6Address, str] = {}
    prefixes: dict[str, ipaddress.IPv6Network] = {}
    for site in p.sites:
        if not site.ipv6_prefix:
            continue
        try:
            if not isinstance(site.ipv6_prefix, str):
                raise ValueError
            prefix = ipaddress.IPv6Network(site.ipv6_prefix, strict=False)
            if prefix.prefixlen != 48:
                raise ValueError
            prefixes[site.code] = prefix
        except ValueError:
            out.append(Issue("error", f"站点 {site.code}",
                             f"ipv6_prefix {site.ipv6_prefix!r} 必须是 IPv6 /48 网段"))

    def assign(name: str, field: str, raw: str | None, *, v6: bool = False,
               active: bool = True) -> ipaddress.IPv4Interface | ipaddress.IPv6Interface | None:
        if raw is None:
            return None
        try:
            if not isinstance(raw, str) or (not v6 and "/" not in raw):
                raise ValueError
            iface = ipaddress.IPv6Interface(raw) if v6 else ipaddress.IPv4Interface(raw)
        except ValueError:
            out.append(Issue("error", name, f"{field} {raw!r} 不是合法的 IPv{6 if v6 else 4} 接口地址"))
            return None
        if not active:
            return None
        ip = iface.ip
        local.add((name, getattr(ip, 'ipv4_mapped', None) or ip))
        if not v6 and _reserved_host(ip, iface.network):
            out.append(Issue("error", name, f"{field} {iface} 是网络地址或广播地址"))
        # IPv6 链路本地地址可以在不同链路复用，不能按全网地址查重。
        if v6 and ip.is_link_local:
            return iface
        if ip in owners:
            out.append(Issue("error", name, f"{field} 地址冲突：{ip} 已由 {owners[ip]} 占用"))
        else:
            owners[ip] = f"{name} {field}"
        return iface

    for d in p.devices:
        for pt in d.ports:
            if pt.type == "routed":
                assign(d.name, pt.port, pt.ip or "")
        assign(d.name, "loopback", d.loopback)

        interfaces = [(f"Vlanif{s.vlan}", s) for s in d.svis]
        interfaces.extend((f"{s.port}.{s.vlan}", s) for s in d.subinterfaces)
        for label, spec in interfaces:
            ip, ipv6 = spec.ip, spec.ipv6
            only_v6 = isinstance(spec, SubIfSpec) and spec.ipv6_only
            try:
                if only_v6:
                    spec.check_mode(label)
                    if not d.ipv6:
                        raise ValueError('ipv6_only 需要设备开启 IPv6')
                site = p.site(spec.site) if spec.site else None
                if not only_v6 and not ip and site:
                    cidr = p.subnet_of(site.code, spec.vlan)
                    net = ipaddress.IPv4Network(cidr, strict=False)
                    ip = f"{gateway_ip(cidr, site.gateway_host)}/{net.prefixlen}"
                # 与 compiler.config._v6_gateway 一致，第 4 段是 VLAN 号。
                if d.ipv6 and not ipv6 and site and site.code in prefixes:
                    base = int(prefixes[site.code].network_address)
                    ipv6 = f"{ipaddress.IPv6Address(base | (spec.vlan << 64) | 1)}/64"
                if only_v6 and not ipv6:
                    raise ValueError('ipv6_only 需要显式 ipv6 地址或站点 ipv6_prefix')
            except ValueError as e:
                out.append(Issue("error", d.name, f"{label} 地址推导失败：{e}"))
            if not only_v6:
                assign(d.name, f"{label}.ip", ip)
            assign(d.name, f"{label}.ipv6", ipv6, v6=True, active=d.ipv6)

        if get_spec(d.model).category != "terminal":
            continue
        t = d.terminal or TerminalSpec()
        if d.model == "Server" and (t.dhcp or not t.ip):
            out.append(Issue("error", d.name, "Server 必须给 terminal.ip 静态地址（不支持 DHCP）"))
        v4 = assign(d.name, "terminal.ip", t.ip, active=not t.dhcp)
        v6 = assign(d.name, "terminal.ipv6", t.ipv6, v6=True, active=not t.dhcpv6)
        gateway = t.gateway
        # 只有 PC 的 settings 会在网关留空时按站点匹配子网。
        if v4 and not gateway and d.site and d.model != "Server":
            try:
                site = p.site(d.site)
                for cidr in site.vlans.values():
                    if v4.ip in ipaddress.IPv4Network(cidr, strict=False):
                        gateway = gateway_ip(cidr, site.gateway_host)
                        break
            except ValueError as e:
                out.append(Issue("error", d.name, f"terminal.gateway 推导失败：{e}"))
        out += _check_gateway(d.name, gateway, v4)
        out += _check_gateway(d.name, t.ipv6_gateway, v6, v6=True)
    # Reuse the resolved addresses, including inferred gateway addresses on VRP devices.
    for i, flow in enumerate(p.flows):
        target = ipaddress.ip_address(flow.destination)
        target = getattr(target, 'ipv4_mapped', None) or target
        for key in ('source', 'control'):
            name = getattr(flow, key)
            if (name, target) in local:
                out.append(Issue('error', f'flows[{i}].{key}', f'{name} 不能以本机地址验证通信'))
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

    # static_exit = 静态/缺省路由教学题（如简单局域网、子网划分）：无 VLAN/Trunk/DHCP 属正常
    lvl = "warning" if p.static_exit else "error"

    if len(p.vlans) < 4:
        out.append(Issue(lvl, "规划", f"只有 {len(p.vlans)} 个 VLAN，作业要求 ≥4"))

    trunks = [pt for d in p.devices for pt in d.ports if pt.type == "trunk"]
    if not trunks:
        out.append(Issue(lvl, "规划", "没有任何 Trunk 互连"))

    gateways = [g for d in p.devices for g in (*d.svis, *d.subinterfaces)]
    if not gateways and not any(pt.type == "routed" for d in p.devices for pt in d.ports):
        out.append(Issue("error", "规划", "没有 SVI、单臂路由子接口或三层路由口，VLAN 间不通"))

    dhcp_count = sum(g.dhcp for g in gateways)
    if dhcp_count < 2:
        out.append(Issue(lvl, "规划", f"只有 {dhcp_count} 个网段开 DHCP，作业要求 ≥2"))

    if not p.static_exit and not any(d.ospf for d in p.devices):
        out.append(Issue("error", "规划", "没有设备跑 OSPF（作业允许静态+缺省，但需说明理由）"))

    if not p.static_exit and not any(d.nat for d in p.devices):
        out.append(Issue("error", "规划", "没有 NAT，内网出不了外网"))

    has_acl = any(d.acls for d in p.devices)
    if not p.static_exit and not has_acl:
        out.append(Issue("error", "规划", "没有任何 ACL，作业要求 ≥1 条访问控制策略"))

    if p.static_exit and (not any(d.ospf for d in p.devices)
                          and not any(d.nat for d in p.devices)
                          and not has_acl):
        out.append(Issue("warning", "规划",
                         "static_exit 已声明：本题按静态+缺省路由教学题处理，无 OSPF/NAT/ACL（需在报告中说明）"))

    for d in p.devices:
        used = {ap.acl for ap in d.acl_applies} | {n.acl for n in d.nat}
        for acl in d.acls:
            if acl.number not in used:
                out.append(Issue('warning', d.name, f'定义了 ACL {acl.number} 但没有接口或 NAT 引用'))

    return out


# ───────────────────────────── 小工具 ─────────────────────────────
def VLAN_LABEL(vid: int) -> str:
    return str(vid)


def _is_ipv4_network(s: str) -> bool:
    try:
        ipaddress.IPv4Network(s, strict=False)
        return True
    except ValueError:
        return False
