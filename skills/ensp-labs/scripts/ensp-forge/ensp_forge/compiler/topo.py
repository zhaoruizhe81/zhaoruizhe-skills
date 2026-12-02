"""planning → Topo 中间表示 → `.topo` 文本。

两个有判断的地方：

- `com_port` 分配：eNSP 用它分配 console 的 TCP 端口，从 2000 起递增；
  PC / Server / Cloud 没有 console，必须保持 0。重复的 com_port 会让第二台
  设备的 console 连到第一台上。
- `settings`：PC / Server / AP 没有配置文件，地址方式只能写在这里。
  不写就是 eNSP 的出厂值（PC 静态 0.0.0.0），打开工程终端全是 0.0.0.0。
"""

from __future__ import annotations

import ipaddress
import re
from xml.sax.saxutils import quoteattr

from ..lib.models import get_spec
from ..lib.serializer import RenderOptions, Topo, TopoDevice, TopoLink, render, save, stable_dev_id
from ..lib.settings import (MAC_OUI_AP, ap_settings, pc_settings, server_settings,
                            stable_mac, stable_sn)
from ..lib.vrp import gateway_ip, split_cidr
from ..spec.model import DeviceSpec, Planning, SpecError, TerminalSpec

CONSOLE_PORT_BASE = 2000

_DEV_TAG = re.compile(r"<dev\b[^>]*>")


def _attr(key: str) -> re.Pattern:
    return re.compile(rf'\b{key}="([^"]*)"')


def build(p: Planning, opt: RenderOptions | None = None,
          id_map: dict[str, str] | None = None) -> Topo:
    """`id_map` 给出既有工程里 设备名 → UUID，用于重新生成时沿用旧目录。"""
    topo = Topo(title=p.name)
    next_port = CONSOLE_PORT_BASE
    ids = id_map or {}

    for d in p.devices:
        spec = get_spec(d.model)
        com = 0
        if spec.console:
            com = next_port
            next_port += 1
        topo.devices.append(TopoDevice(
            name=d.name,
            model=d.model,
            x=float(d.pos[0]),
            y=float(d.pos[1]),
            dev_id=ids.get(d.name) or stable_dev_id(p.name, d.name),
            com_port=com,
            settings=terminal_settings(p, d),
            bootmode=(opt.bootmode if opt else 0),
        ))

    for ln in p.links:
        topo.links.append(TopoLink(
            src=ln.a, src_port=ln.a_port,
            dst=ln.b, dst_port=ln.b_port,
            media=ln.media,
        ))
    return topo


def terminal_settings(p: Planning, d: DeviceSpec, mac: str = "") -> str:
    """终端 / AP 的 settings；其它设备返回空串。

    mac 留空时按机型挑 OUI：AP 用华为 00-E0-FC，PC/Server 用 54-89-98。
    """
    spec = get_spec(d.model)
    if spec.category == "ap":
        return ap_settings(mac or stable_mac(d.name, MAC_OUI_AP), stable_sn(d.name))
    if spec.category != "terminal":
        return ""
    mac = mac or stable_mac(d.name)

    t = d.terminal or TerminalSpec()
    if d.model == "Server":
        # Server 没有 DHCP 模式，地址缺了就是 0.0.0.0，不如在编译期就拦住
        if t.dhcp or not t.ip:
            raise ValueError(f"{d.name} 是 Server，必须在 terminal.ip 给静态地址")
        ip, mask = split_cidr(t.ip or "")
        return server_settings(mac, str(ip), mask, t.gateway or "0.0.0.0", t.dns or "0.0.0.0")

    if not t.dhcp and not t.ip:
        raise ValueError(f"{d.name} 关了 DHCP 却没给 terminal.ip")
    if t.ip:
        ip, mask = split_cidr(t.ip)
        gw = t.gateway or _gateway_for(p, d.site, ipaddress.ip_interface(t.ip)) or "0.0.0.0"
    else:
        ip, mask, gw = "0.0.0.0", "0.0.0.0", "0.0.0.0"
    if t.ipv6:
        v6 = ipaddress.ip_interface(t.ipv6)
        v6_addr, v6_len = str(v6.ip), v6.network.prefixlen
    else:
        v6_addr, v6_len = "::", 128
    return pc_settings(
        mac=mac, dhcp=t.dhcp, ip=str(ip), mask=mask, gateway=gw,
        dns1=t.dns or "0.0.0.0",
        ipv6=v6_addr, ipv6_prefix=v6_len, ipv6_gateway=t.ipv6_gateway or "::",
        dhcpv6=t.dhcpv6,
    )


def patch_settings(topo_text: str, p: Planning) -> tuple[str, int]:
    """把规划里的终端 / AP settings 原地写进**既有** .topo，其它字节一律不动。

    面向已经在 eNSP 里跑过、保存过配置的工程：那些配置存在 `<UUID>/vrpcfg.zip`
    里，重新生成一份 .topo 会换掉全部 UUID，等于丢光已下发的配置。
    所以这里只做字符串级替换：UUID、system_mac、坐标、连线全部沿用，
    PC 的 MAC 也从旧 settings 里继承，DHCP 租约才不会失效。

    返回 (新文本, 改动的设备数)。
    """
    changed = 0

    def repl(m: re.Match) -> str:
        nonlocal changed
        tag = m.group(0)
        name = _attr("name").search(tag)
        if not name:
            return tag
        try:
            d = p.device(name.group(1))
        except SpecError:
            return tag
        if get_spec(d.model).category not in ("terminal", "ap"):
            return tag

        old = _attr("settings").search(tag)
        old_val = old.group(1) if old else ""
        mac_m = _attr("-simpc_mac").search(old_val)
        new_val = terminal_settings(p, d, mac_m.group(1)) if mac_m else terminal_settings(p, d)
        if new_val == old_val:
            return tag
        changed += 1
        return _set_attr(tag, new_val)

    return _DEV_TAG.sub(repl, topo_text), changed


def _set_attr(tag: str, value: str) -> str:
    """替换（或追加）settings 属性，属性内按 XML 规则转义引号。"""
    m = _attr("settings").search(tag)
    if m:
        return tag[:m.start(1)] + _escape_attr(value) + tag[m.end(1):]
    return tag[:-1] + f" settings={quoteattr(value)}>"


def _escape_attr(value: str) -> str:
    return value.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


def render_topo(p: Planning, opt: RenderOptions | None = None) -> str:
    return render(build(p, opt), opt)


def write_topo(p: Planning, path: str, opt: RenderOptions | None = None) -> str:
    return save(build(p, opt), path, opt)


def _gateway_for(p: Planning, site: str, iface: ipaddress.IPv4Interface) -> str | None:
    for cidr in p.site(site).vlans.values():
        net = ipaddress.ip_network(cidr, strict=False)
        if iface.ip in net:
            return gateway_ip(cidr, p.site(site).gateway_host)
    return None
