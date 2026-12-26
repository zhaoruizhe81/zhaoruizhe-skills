"""planning → Topo 中间表示 → `.topo` 文本。

两个有判断的地方：

- `com_port` 分配：eNSP 用它分配 console 的 TCP 端口，从 2000 起递增；
  PC / Server / Cloud 没有 console，必须保持 0。重复的 com_port 会让第二台
  设备的 console 连到第一台上。
- `settings`：PC / Server / AP 地址参数。离线 Server 另写 PC.xml。
  不写就是 eNSP 的出厂值（PC 静态 0.0.0.0），打开工程终端全是 0.0.0.0。
"""

from __future__ import annotations

import ipaddress
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from pathlib import Path
from xml.parsers import expat
from xml.sax.saxutils import escape, quoteattr

from ..lib.models import get_spec
from ..lib.serializer import RenderOptions, Topo, TopoDevice, TopoLink, render, save, stable_dev_id
from ..lib.settings import (MAC_OUI_AP, ap_settings, pc_settings, server_settings,
                            stable_mac, stable_sn)
from ..lib.vrp import gateway_ip, split_cidr
from ..spec.model import DeviceSpec, Planning, TerminalSpec

CONSOLE_PORT_BASE = 2000

_ATTR = re.compile(rb'''\s+([^\s=/>]+)\s*=\s*(["'])(.*?)\2''', re.DOTALL)
_OPTION = re.compile(r"(?<!\S)-(\w+)\s+([^\s-]\S*)")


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


def terminal_settings(p: Planning, d: DeviceSpec, mac: str = "", *, previous: str = "") -> str:
    """终端 / AP 的 settings；其它设备返回空串。

    优先沿用现场 settings 的网卡地址和 AP 序列号，缺失时按机型生成。
    """
    spec = get_spec(d.model)
    saved = dict(_OPTION.findall(previous))
    if spec.category == "ap":
        return ap_settings(mac or saved.get("apMac") or stable_mac(d.name, MAC_OUI_AP),
                           saved.get("apSN") or stable_sn(d.name))
    if spec.category != "terminal":
        return ""
    if d.model == 'STA':
        mac = mac or saved.get('simsta_mac') or stable_mac(d.name)
        if d.terminal and (not d.terminal.dhcp or d.terminal.ipv6 or d.terminal.ip):
            raise ValueError(f'{d.name} STA 仅支持 IPv4 DHCP')
        return (f' -simsta_ip 0.0.0.0  -simsta_mask 0.0.0.0  -simsta_gateway 0.0.0.0 '
                f' -simsta_mac {mac}  -simsta_check 0 ')
    mac = mac or saved.get("eth" if d.model == "Server" else "simpc_mac") or stable_mac(d.name)

    t = d.terminal or TerminalSpec()
    if d.model == "Server":
        # Server 没有 DHCP 模式，地址缺了就是 0.0.0.0，不如在编译期就拦住
        if t.dhcp or not t.ip:
            raise ValueError(f"{d.name} 是 Server，必须在 terminal.ip 给静态地址")
        ip, mask = split_cidr(t.ip or "")
        if t.dhcpv6:
            raise ValueError(f'{d.name} Server 不支持 DHCPv6')
        v6 = ipaddress.IPv6Interface(t.ipv6 or '2000::2/64')
        return server_settings(mac, str(ip), mask, t.gateway or "0.0.0.0", t.dns or "0.0.0.0",
                               str(v6.ip), t.ipv6_gateway or ('::' if t.ipv6 else '2000::1'),
                               v6.network.prefixlen)

    if not t.dhcp and not t.ip:
        raise ValueError(f"{d.name} 关了 DHCP 却没给 terminal.ip")
    if t.ip:
        ip, mask = split_cidr(t.ip)
        gw = t.gateway or _gateway_for(p, d.site, ipaddress.ip_interface(t.ip))
    elif saved.get("simpc_dhcp_state") == "1":
        # eNSP 保存时会把已租到的地址写回这三个字段。
        ip, mask, gw = (saved.get(f"simpc_{key}", "0.0.0.0") for key in ("ip", "mask", "gateway"))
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


def server_xml(p: Planning, d: DeviceSpec) -> bytes:
    """按 eNSP Server 原生格式写网卡参数，IPv6 前缀仅在拓扑中保存。"""
    settings = dict(_OPTION.findall(terminal_settings(p, d)))
    root = ET.Element('PC')
    frame = ET.SubElement(root, 'FrameCfg')
    card = ET.SubElement(frame, 'NetCardNode')
    for key in ('domain', 'eth', 'ipaddr', 'ipmask', 'gateway', 'ipv6addr',
                'ipv6gateway', 'ipv4dns', 'ipv6dns'):
        ET.SubElement(card, key).text = settings[key]
    ping = ET.SubElement(frame, 'Ping')
    for key, value in [('pingipv4', '0.0.0.0'), ('pingipv6', '2000::1'), ('pingtimes', '0')]:
        ET.SubElement(ping, key).text = value
    ET.indent(root)
    xml = '<?xml version="1.0" ?>\n' + ET.tostring(root, encoding='unicode') + '\n'
    return b'\xff\xfe' + xml.encode('utf-16le')


def patch_settings(topo_text: str, p: Planning) -> tuple[str, int]:
    """把规划里的终端 / AP settings 原地写进**既有** .topo，其它字节一律不动。

    面向已经在 eNSP 里跑过、保存过配置的工程：那些配置存在 `<UUID>/vrpcfg.zip`
    里，重新生成一份 .topo 会换掉全部 UUID，等于丢光已下发的配置。
    所以这里只做字符串级替换：UUID、system_mac、坐标、连线全部沿用，
    PC 的 MAC 也从旧 settings 里继承，DHCP 租约才不会失效。

    返回 (新文本, 改动的设备数)。
    """
    raw = topo_text.encode("utf-8")
    targets = {d.name: d for d in p.devices if d.spec.category in ("terminal", "ap")}
    if not targets:
        raise ValueError('规划中没有可匹配的终端或 AP')
    matched = set()
    pieces = []
    cursor = changed = 0
    for offset, attrs in _read_devices(raw):
        d = targets.get(attrs.get("name"))
        if d is None or attrs.get("model", d.model) != d.model:
            continue
        if d.name in matched:
            raise ValueError(f'拓扑中设备重复：{d.name}')
        matched.add(d.name)
        old = attrs.get("settings", "")
        new = terminal_settings(p, d, previous=old)
        if old == new:
            continue
        start, end, replacement = _settings_edit(raw, offset, new)
        pieces.extend((raw[cursor:start], replacement))
        cursor = end
        changed += 1
    if targets.keys() - matched:
        raise ValueError('拓扑未匹配以下设备名和机型：' + ', '.join(sorted(targets.keys() - matched)))
    pieces.append(raw[cursor:])
    return b"".join(pieces).decode("utf-8"), changed


def _read_devices(raw: bytes) -> list[tuple[int, dict[str, str]]]:
    """按真实 UTF-8 解析，保留原始 UNICODE 声明和每个设备的字节偏移。"""
    parser = expat.ParserCreate("UTF-8")
    devices = []
    stack = []

    def start(tag, attrs):
        if tag == "dev" and (not stack or stack[-1] in ("devices", "topo")):
            devices.append((parser.CurrentByteIndex, attrs))
        stack.append(tag)

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    try:
        parser.Parse(raw, True)
    except expat.ExpatError as exc:
        raise ValueError(f"拓扑 XML 格式错误：{exc}") from exc
    return devices


def _settings_edit(raw: bytes, offset: int, value: str) -> tuple[int, int, bytes]:
    """只定位真实 dev 的属性值，缺失时插在最后一个属性之后，保留原样的 />。"""
    if not raw.startswith(b"<dev", offset):
        raise ValueError("拓扑 XML 中的 dev 没有对应的起始标签")
    pos = offset + len(b"<dev")
    while attr := _ATTR.match(raw, pos):
        if attr[1] == b"settings":
            encoded = escape(value, {'"': "&quot;", "'": "&apos;"})
            return attr.start(3), attr.end(3), encoded.encode("utf-8")
        pos = attr.end()
    return pos, pos, f" settings={quoteattr(value)}".encode("utf-8")


def _backup(path: Path, original: bytes) -> Path:
    base = path.with_name(path.name + ".bak")
    backup = base
    index = 0
    while True:
        try:
            stream = backup.open("xb")
            break
        except FileExistsError:
            index += 1
            backup = base.with_name(f"{base.name}.{index}")
    try:
        with stream:
            shutil.copymode(path, backup)
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        backup.unlink(missing_ok=True)
        raise
    return backup


def device_dir(root: Path, uid: str) -> Path:
    if not re.fullmatch(r'[\w-]+', uid) or (root / uid).is_symlink():
        raise ValueError(f'不安全的设备目录 {uid!r}')
    return root / uid


def _update_card(original, settings):
    root = ET.fromstring(original)
    cards = root.findall('./FrameCfg/NetCardNode')
    if len(cards) != 1:
        raise ValueError('PC.xml 网卡记录不唯一')
    values = dict(_OPTION.findall(settings))
    changed = False
    for key in ('eth', 'ipaddr', 'ipmask', 'gateway', 'ipv6addr', 'ipv6gateway', 'ipv4dns', 'ipv6dns'):
        nodes = cards[0].findall(key)
        if len(nodes) > 1:
            raise ValueError(f'PC.xml 网卡属性 {key} 重复')
        node = nodes[0] if nodes else ET.SubElement(cards[0], key)
        if node.text != values[key]:
            node.text = values[key]
            changed = True
    if not changed:
        return original
    xml = '<?xml version="1.0" ?>\n' + ET.tostring(root, encoding='unicode') + '\n'
    return b'\xff\xfe' + xml.encode('utf-16le')


def _commit(files):
    with ExitStack() as cleanup:
        pending, backups = {}, {}
        for path, (before, after) in files.items():
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                cleanup.callback(Path(tmp.name).unlink, missing_ok=True)
                tmp.write(after)
                tmp.flush()
                os.fsync(tmp.fileno())
            pending[path] = tmp.name
            shutil.copymode(path, tmp.name)
            backups[path] = _backup(path, before)
        done = []
        try:
            for path, temp in pending.items():
                if path.is_symlink() or path.read_bytes() != files[path][0]:
                    raise OSError(f'{path} 已被其他程序修改，停止写回')
                os.replace(temp, path)
                done.append(path)
        except BaseException:
            for path in reversed(done):
                os.replace(backups[path], path)
            raise
        return next(iter(backups.values()), None)


def patch_topo_file(src: str | Path, p: Planning,
                    out: str | Path | None = None) -> tuple[int, Path | None]:
    """验证后原子写入；原地修改前独占创建备份。返回改动数和备份路径。"""
    source = Path(src).absolute()
    dst = Path(out).absolute() if out else source
    if source.is_symlink() or dst.is_symlink() or dst.parent.is_symlink():
        raise ValueError('补丁路径不能为符号链接')
    inplace = dst == source
    if not inplace and dst.exists():
        raise FileExistsError(dst)
    original = source.read_bytes()
    text, changed = patch_settings(original.decode("utf-8"), p)
    data = text.encode("utf-8")
    devices = [attrs for _, attrs in _read_devices(data)]
    old = {a.get('name'): a.get('settings', '') for _, a in _read_devices(original)}
    files = {source: (original, data)} if changed else {}
    servers = {d.name for d in p.devices if d.model == 'Server'}
    for a in devices:
        if a.get('name') not in servers or a.get('model', 'Server') != 'Server':
            continue
        uid = a.get('id', '')
        if sum(b.get('id') == uid for b in devices) != 1:
            raise ValueError(f'{a["name"]} 设备 ID 缺失或重复')
        card = device_dir(source.parent, uid) / 'PC.xml'
        if card.is_symlink() or not card.is_file():
            raise ValueError(f'{a["name"]} 缺少普通文件 {card}')
        before = card.read_bytes()
        after = _update_card(before, a['settings'])
        if before != after:
            files[card] = (before, after)
            changed += int(old[a['name']] == a['settings'])
        if not inplace and (before != after or dst.parent != source.parent):
            raise ValueError('Server 需同步 PC.xml，请复制整个工程后在副本中原地 patch')
    if inplace:
        return changed, _commit(files)
    if not changed:
        return 0, None
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=dst.parent, delete=False)
    try:
        with tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        shutil.copymode(source, tmp.name)
        os.link(tmp.name, dst)
        return changed, None
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def render_topo(p: Planning, opt: RenderOptions | None = None) -> str:
    return render(build(p, opt), opt)


def write_topo(p: Planning, path: str, opt: RenderOptions | None = None) -> str:
    return save(build(p, opt), path, opt)


def _gateway_for(p: Planning, site: str, iface: ipaddress.IPv4Interface) -> str:
    if site:
        site_spec = p.site(site)
        for cidr in site_spec.vlans.values():
            if iface.ip in ipaddress.ip_network(cidr, strict=False):
                return gateway_ip(cidr, site_spec.gateway_host)
    return "0.0.0.0"
