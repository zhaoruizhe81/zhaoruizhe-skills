#!/usr/bin/env python3
"""在原生 Packet Tracer 模板上修改设备、配置、端口和链路。"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

from pkt_core.codec.container import decode, encode_bytes
from pkt_core.errors import PacketTracerError

from pkt_edit import Fragment, dump_links, element, one, set_links, splice
from pkt_topology import parse_devices


DEV_RE = re.compile(rb"<DEVICE(?:\s[^>]*)?>.*?</DEVICE>", re.S)
_PHYSICAL = re.compile(rb"<PHYSICALWORKSPACE\b[^>]*?(?:/>|>.*?</PHYSICALWORKSPACE>)", re.S)


def load(path: str | pathlib.Path):
    """返回原容器，保存时沿用其 format_name。"""
    return decode(str(path))


def version(xml: bytes) -> str:
    m = re.search(rb"<VERSION>([^<]*)</VERSION>", xml)
    return m.group(1).decode() if m else "?"


def devices(xml: bytes) -> list[dict]:
    """按原稿顺序列出设备，保留旧版序号和新版 SAVE_REF_ID 两种引用。"""
    fields = ("index", "name", "model", "dev_addr", "save_ref_id")
    return [{k: d[k] for k in fields} for d in parse_devices(xml)]


def _targets(xml: bytes, names=None, default=None) -> list[tuple[dict, re.Match]]:
    """统一按已解码的设备名选取。None 用默认范围，空列表表示不选任何设备。"""
    if isinstance(names, str):
        names = [names]
    wanted = set(names) if names is not None else None
    if wanted is not None and not wanted:
        return []
    records = parse_devices(xml)
    spans = list(DEV_RE.finditer(xml))
    if len(spans) != len(records):
        raise ValueError("ambiguous DEVICE offsets")
    if wanted is None:
        wanted = {d["name"] for d in records if default is None or default(d)}
    result = []
    seen = set()
    for d, span in zip(records, spans):
        name = d["name"]
        if name not in wanted:
            continue
        if name in seen:
            raise ValueError(f"ambiguous device name: {name!r}")
        result.append((d, span))
        seen.add(name)
    if wanted - seen:
        raise KeyError("unknown device: " + ", ".join(sorted(wanted - seen)))
    return result


def _edit(xml: bytes, targets, change) -> tuple[bytes, list[str]]:
    edits, touched = [], []
    for dev, span in targets:
        part = Fragment(span.group())
        engine = one(part.root, "ENGINE")
        if one(engine, "NAME").text != dev["name"]:
            raise ValueError(f"ambiguous DEVICE offset for {dev['name']!r}")
        change(part, engine, dev)
        if part.changes:
            edits.append((span.start(), span.end(), part.finish()))
            touched.append(dev["name"])
    return splice(xml, edits), touched


def block_of(xml: bytes, name: str) -> bytes:
    return _targets(xml, [name])[0][1].group()


def replace_block(xml: bytes, name: str, new_block: bytes) -> bytes:
    _, span = _targets(xml, [name])[0]
    return xml[:span.start()] + new_block + xml[span.end():]


def _physical_node(xml: bytes, old: str, new: str | None, path: str) -> bytes:
    matches = list(_PHYSICAL.finditer(xml))
    if not matches:
        return xml
    if len(matches) != 1:
        raise ValueError("ambiguous PHYSICALWORKSPACE")
    span = matches[0]
    part = Fragment(span.group())
    # 新版路径末段是 UUID。旧版只有名字，限定在物理工作区的叶节点中匹配。
    leaf = path.rsplit(",", 1)[-1]
    nodes = [n for n in part.root.iter("NODE") if n.findtext("NAME") == old
             and n.find(".//NODE") is None]
    if leaf != old and leaf.startswith("{") and leaf.endswith("}"):
        nodes = [n for n in nodes if n.findtext("UUID_STR") == leaf]
    if len(nodes) > 1:
        raise ValueError(f"ambiguous physical node: {old!r}")
    if not nodes:
        return xml
    if new is None:
        part.replace(nodes[0], b"")
    else:
        part.set_text(one(nodes[0], "NAME"), new)
    return xml[:span.start()] + part.finish() + xml[span.end():]


def rename_device(xml: bytes, old: str, new: str) -> bytes:
    """更新设备名、SYS_NAME、旧版物理路径和对应的物理叶节点。"""
    if not new.strip():
        raise ValueError("empty device name")
    targets = _targets(xml, default=lambda d: d["name"] in (old, new))
    if not any(d["name"] == old for d, _ in targets):
        raise KeyError(f"unknown device: {old}")
    if old == new:
        return xml
    if len(targets) > 1:
        raise ValueError(f"device already exists: {new!r}")
    path = ""

    def rename(part, engine, dev):
        nonlocal path
        part.set_text(one(engine, "NAME"), new)
        sys_name = one(engine, "SYS_NAME", optional=True)
        if sys_name is not None:
            part.set_text(sys_name, new)
        physical = one(part.root, "WORKSPACE/PHYSICAL", optional=True)
        if physical is not None:
            path = physical.text or ""
            if path == old or path.endswith("," + old):
                part.set_text(physical, path[:-len(old)] + new)

    xml, _ = _edit(xml, targets, rename)
    return _physical_node(xml, old, new, path)


def delete_device(xml: bytes, name: str) -> bytes:
    """仅删除对应设备及物理叶节点。链路由调用方按原稿引用重排。"""
    _, span = _targets(xml, [name])[0]
    path = ET.fromstring(span.group()).findtext("WORKSPACE/PHYSICAL", "")
    return _physical_node(xml[:span.start()] + xml[span.end():], name, None, path)


def set_running_config(xml: bytes, name: str, lines: list[str],
                       sync_startup: bool = True) -> bytes:
    """写入运行配置，默认同步已有的 STARTUPCONFIG。缺失的标签由 sync_startup 补齐。"""
    inner = b"".join(element("LINE", line) for line in lines)

    def configure(part, engine, dev):
        part.set_inner(one(engine, "RUNNINGCONFIG"), inner)
        if sync_startup:
            startup = one(engine, "STARTUPCONFIG", optional=True)
            if startup is not None:
                part.set_inner(startup, inner)

    return _edit(xml, _targets(xml, [name]), configure)[0]


def sync_startup(xml: bytes, only: list[str] | None = None,
                 overwrite: bool = False) -> tuple[bytes, list[str]]:
    """仅从含有效命令的运行配置同步。默认补缺时保留启动配置中的用户注释。"""
    from pkt_topology import has_ios_commands

    def sync(part, engine, dev):
        running = one(engine, "RUNNINGCONFIG")
        startup = one(engine, "STARTUPCONFIG", optional=True)
        content = part.inner(running)
        if startup is None:
            part.after(running, b"<STARTUPCONFIG>" + content + b"</STARTUPCONFIG>")
            return
        # 只有纯 LINE 列表可按 IOS 配置处理，保留未知元素和混合文本。
        if (startup.text or "").strip() or any(
                line.tag != "LINE" or len(line) or (line.tail or "").strip() for line in startup):
            return
        if has_ios_commands(dev["startup"]):
            if not overwrite:
                return
        else:
            notes = (part.raw(line) for line in startup
                     if re.match(r"\s*!\s*\S", line.text or ""))
            content = b"".join(notes) + content
        part.set_inner(startup, content)

    targets = [(dev, span) for dev, span in _targets(xml, only)
               if has_ios_commands(dev["config"])]
    return _edit(xml, targets, sync)


def _ports(engine: ET.Element):
    # PORT_DATA_ENTRY/PORT 是端口名。真实 PORT 的 TYPE 前面还可能有 ACL_IN_ID。
    metadata = {p for entry in engine.iter("PORT_DATA_ENTRY") for p in entry.iter("PORT")}
    for port in engine.iter("PORT"):
        if port not in metadata and port.find("TYPE") is not None:
            yield port


def _set_if_present(part: Fragment, parent: ET.Element, tag: str, value: str) -> bool:
    node = one(parent, tag, optional=True)
    if node is None:
        return False
    part.set_text(node, value)
    return True


def set_port_ip(xml: bytes, name: str, ip: str, mask: str, gw: str) -> bytes:
    """给第一张有 IPv4 配置的网卡写静态地址，并同步端口和设备网关。"""
    def configure(part, engine, dev):
        port = next((p for p in _ports(engine) if p.find("IP") is not None), None)
        if port is None:
            raise ValueError(f"no IPv4 port on {name!r}")
        part.set_text(one(port, "IP"), ip)
        part.set_text(one(port, "SUBNET"), mask)
        _set_if_present(part, port, "PORT_GATEWAY", gw)
        _set_if_present(part, port, "PORT_DHCP_ENABLE", "false")
        if not _set_if_present(part, engine, "GATEWAY", gw):
            sys_name = one(engine, "SYS_NAME", optional=True)
            if sys_name is not None:
                part.after(sys_name, element("GATEWAY", gw))
            else:
                part.append(engine, element("GATEWAY", gw))

    return _edit(xml, _targets(xml, [name]), configure)[0]


def normalize_ports(xml: bytes, names: list[str] | None = None, *,
                    routers_only: bool = False) -> tuple[bytes, list[str]]:
    """仅更新真实端口已有的 POWER 和 FULLDUPLEX，保留设备电源状态。"""
    def normalize(part, engine, dev):
        for port in _ports(engine):
            for tag in ("POWER", "FULLDUPLEX"):
                _set_if_present(part, port, tag, "true")

    def default(d):
        return not routers_only or d["kind"].lower().startswith("router")

    return _edit(xml, _targets(xml, names, default), normalize)


def set_dhcp_client(xml: bytes, names: list[str] | None = None) -> tuple[bytes, list[str]]:
    """默认仅 PC 和 Laptop。Server 须点名，其他类型不可作为 DHCP 客户端编辑。"""
    targets = _targets(xml, names, lambda d: d["kind"].lower() in ("pc", "laptop"))
    for dev, _ in targets:
        if dev["kind"].lower() not in ("pc", "laptop", "server"):
            raise ValueError(f"{dev['name']!r} ({dev['kind']}) is not a PC, Laptop or Server")

    def configure(part, engine, dev):
        one(engine, "TYPE")
        ports = [p for p in _ports(engine) if p.find("IP") is not None
                 or p.find("PORT_DHCP_ENABLE") is not None]
        if not ports:
            if names is not None:
                raise ValueError(f"no DHCP-capable port on {dev['name']!r}")
            return
        for port in ports:
            for tag in ("IP", "SUBNET", "PORT_GATEWAY", "PORT_DNS"):
                _set_if_present(part, port, tag, "")
            if not _set_if_present(part, port, "PORT_DHCP_ENABLE", "true"):
                part.append(port, element("PORT_DHCP_ENABLE", "true"))
        _set_if_present(part, engine, "GATEWAY", "")

    return _edit(xml, targets, configure)


def set_wrt300n(xml: bytes, name: str | None = None, *, wan_ip: str, wan_mask: str,
                gateway: str, lan_ip: str, lan_mask: str, pool_start: str,
                pool_end: str, max_users: int = 50) -> tuple[bytes, dict]:
    """配置指定的 WRT300N，未指定时使用第一台对应型号的设备。"""
    report = {"device": None, "wan_port": False}
    targets = _targets(xml, default=lambda d: "WRT300N" in d["model"]
                       and (name is None or d["name"] == name))

    def configure(part, engine, dev):
        report["device"] = dev["name"]
        for tag, value in {
            "INTERNET_CONNECTION_TYPE": "2", "DEFAULT_GATEWAY": gateway,
            "LAN_IP_ADDRESS": lan_ip, "LAN_SUBNET_MASK": lan_mask,
            "INTERNET_IP_ADDRESS": wan_ip, "INTERNET_SUBNET_MASK": wan_mask,
            "DHCP_SERVER/ENABLED": "1",
        }.items():
            part.set_text(one(engine, tag), value)
        pool = one(engine, "DHCP_SERVER/POOLS/POOL")
        for tag, value in {
            "NETWORK": _network(lan_ip, lan_mask), "START_IP": pool_start, "END_IP": pool_end,
            "MAX_USERS": str(max_users), "DEFAULT_ROUTER": lan_ip,
        }.items():
            part.set_text(one(pool, tag), value)
        _set_if_present(part, pool, "MASK", lan_mask)
        for port in _ports(engine):
            if port.findtext("IP"):
                part.set_text(one(port, "IP"), wan_ip)
                part.set_text(one(port, "SUBNET"), wan_mask)
                report["wan_port"] = True
                break

    return _edit(xml, targets[:1], configure)[0], report


def _network(ip: str, mask: str) -> str:
    a, m = (int(x) for x in ip.split(".")), (int(x) for x in mask.split("."))
    return ".".join(str(x & y) for x, y in zip(a, m))


def set_http_page(xml: bytes, name: str, page_html: str) -> tuple[bytes, bool]:
    """替换服务器 http: 目录下的首个 index.html。"""
    found = False

    def configure(part, engine, dev):
        nonlocal found
        page = engine.find(".//FILE[NAME='http:']/FILES/FILE[NAME='index.html']/FILE_CONTENT/TEXT")
        if page is not None:
            part.set_text(page, page_html)
            found = True

    targets = _targets(xml, default=lambda d: d["name"] == name)
    return _edit(xml, targets, configure)[0], found


def fix_mdix(xml: bytes) -> tuple[bytes, list[dict]]:
    """与 pkt_lint 复用同一判定，对每根命中的直通线只改一次。"""
    import pkt_lint as L
    fixes = L.find_mdix_straight(xml)
    if not fixes:
        return xml, []
    links = dump_links(xml)
    if len(links) != len(L.parse_cables(xml)):
        raise ValueError("ambiguous LINK offsets")
    for index in {f["cable"] for f in fixes}:
        row = links[index]
        if row["link_type"] != "eCopper" or row["cable_type"].strip() != "eStraightThrough":
            raise ValueError(f"unexpected cable type at LINK {index}")
        row["cable_type"] = "eCrossOver"
        if row["geo_view_color"]:
            row["geo_view_color"] = "#f7990d"
    return set_links(xml, links), fixes


def move(xml: bytes, positions: dict[str, tuple[float, float]]) -> bytes:
    """仅编辑逻辑视图中的坐标。"""
    def reposition(part, engine, dev):
        logical = one(part.root, "WORKSPACE/LOGICAL")
        x, y = positions[dev["name"]]
        part.set_text(one(logical, "X"), str(x))
        part.set_text(one(logical, "Y"), str(y))

    return _edit(xml, _targets(xml, positions), reposition)[0]


def _validate(xml: bytes) -> None:
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, LookupError, ValueError) as exc:
        raise ValueError(f"invalid XML: {exc}") from exc
    if root.tag in ('PACKETTRACER_ACTIVITY', 'PACKETTRACER5_ACTIVITY'):
        raise ValueError('PKA 活动应使用 pkt-compose pka roundtrip 另存')


def save(xml: bytes, dst: str | pathlib.Path, cont) -> pathlib.Path:
    """先校验 XML，再按原容器格式编码，同目录临时文件写完后原子替换。"""
    path = pathlib.Path(dst)
    if path.suffix.lower() == '.pka' or getattr(cont, 'is_activity', False):
        raise ValueError('PKA 活动应使用 pkt-compose pka roundtrip 另存')
    _validate(xml)
    payload = encode_bytes(xml, cont.format_name)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".pkt-", delete=False)
    try:
        with tmp:
            tmp.write(payload)
        os.replace(tmp.name, path)
    finally:
        pathlib.Path(tmp.name).unlink(missing_ok=True)
    return path


def _only(value: str) -> list[str]:
    names = [name.strip() for name in value.split(",")]
    if not all(names):
        raise argparse.ArgumentTypeError("--only requires nonempty device names")
    return names


def _run(a: argparse.Namespace) -> None:
    if getattr(a, "dst", None):
        dst = pathlib.Path(a.dst)
        inputs = [a.src, a.file] if a.cmd == "http-page" else [a.src]
        for path in inputs:
            src = pathlib.Path(path)
            if src.resolve() == dst.resolve() or (dst.exists() and src.samefile(dst)):
                raise ValueError(f"input {src} and destination {dst} refer to the same file")
    cont = load(a.src)
    if pathlib.Path(a.src).suffix.lower() == '.pka' or cont.is_activity:
        raise ValueError('PKA 活动包含分离的网络快照，请使用 pkt-compose pka inspect')
    xml = cont.xml
    if a.cmd == "info":
        print(f"file    : {a.src}")
        print(f"version : {version(xml)}")
        for d in devices(xml):
            print(f"  [{d['index']}] {d['name']:<12} {d['model']}")
        print(f"links   : {len(dump_links(xml))}")
        return
    if a.cmd == "links":
        print(json.dumps(dump_links(xml), ensure_ascii=False, indent=2))
        return

    only = getattr(a, "only", None)
    if a.cmd == "dhcp-client":
        xml, done = set_dhcp_client(xml, only)
        print(f"dhcp     : {len(done)} device(s){': ' + ', '.join(done) if done else ''}")
    elif a.cmd == "wrt300n":
        xml, rep = set_wrt300n(xml, a.name, wan_ip=a.wan, wan_mask=a.wan_mask,
                               gateway=a.gateway, lan_ip=a.lan, lan_mask=a.lan_mask,
                               pool_start=a.pool_start, pool_end=a.pool_end, max_users=a.max_users)
        if rep["device"] is None:
            raise ValueError("no matching Linksys WRT300N in this file")
        print(f"wrt300n  : {rep['device']} wan={a.wan} lan={a.lan} "
              f"pool={a.pool_start}-{a.pool_end} internet-port={'set' if rep['wan_port'] else 'NOT FOUND'}")
    elif a.cmd == "http-page":
        xml, ok = set_http_page(xml, a.name, pathlib.Path(a.file).read_text(encoding="utf-8"))
        if not ok:
            raise ValueError(f"no http/index.html file on device {a.name}")
        print(f"http     : index.html on {a.name} replaced ({a.file})")
    else:
        if a.cmd in ("fix-mdix", "autofix"):
            xml, fixes = fix_mdix(xml)
            for f in fixes:
                print(f"mdix     : {f['name']} {f['port']} <-> {f['other']} {f['other_port']} -> eCrossOver")
            print(f"mdix     : {len(fixes)} cable end(s) rewired")
        if a.cmd in ("normalize-ports", "autofix"):
            xml, touched = normalize_ports(xml, only, routers_only=True)
            print(f"ports    : POWER/FULLDUPLEX=true on {len(touched)} device(s)"
                  f"{': ' + ', '.join(touched) if touched else ''}")
        if a.cmd in ("sync-startup", "autofix"):
            xml, done = sync_startup(xml, only=only, overwrite=getattr(a, "overwrite", False))
            print(f"startup  : synced {len(done)} device(s){': ' + ', '.join(done) if done else ''}")
    if a.dry_run:
        _validate(xml)
        print("dry-run  : XML validated, no file written")
    else:
        print(f"written  : {save(xml, a.dst, cont)}")
        print("next     : pkt_guard.py gate <dst> --target <PT version>")


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, help_ in (("info", "版本、设备、链路数"), ("links", "导出链路 JSON")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("src")

    def writer(name, help_):
        p = sub.add_parser(name, help=help_)
        p.add_argument("src")
        p.add_argument("dst", nargs="?", help="另存路径，预演时可省略")
        p.add_argument("--dry-run", action="store_true", help="预演并校验 XML，不写文件")
        return p

    writer("fix-mdix", "修复 10BASE-T 卡口接错的直通线")
    writer("autofix", "修复线型、路由器端口和空启动配置")
    for name, help_ in (("normalize-ports", "仅设置真实端口 POWER/FULLDUPLEX，默认路由器"),
                        ("sync-startup", "复制运行配置到启动配置"),
                        ("dhcp-client", "默认 PC 和 Laptop 改为 DHCP，Server 需 --only 点名")):
        p = writer(name, help_)
        p.add_argument("--only", type=_only, help="只处理列出的设备，逗号分隔")
        if name == "sync-startup":
            p.add_argument("--overwrite", action="store_true", help="已有 startup 的设备也重写")
    p = writer("wrt300n", "配置 Linksys WRT300N 的 Internet 口、LAN 和 DHCP 池")
    p.add_argument("--name", help="设备显示名，默认第一台 WRT300N")
    for opt in ("--wan", "--wan-mask", "--gateway", "--lan", "--lan-mask", "--pool-start", "--pool-end"):
        p.add_argument(opt, required=True)
    p.add_argument("--max-users", type=int, default=50)
    p = writer("http-page", "替换某台 Server 的 index.html")
    p.add_argument("--name", required=True)
    p.add_argument("--file", required=True, help="HTML 文件（UTF-8）")
    a = ap.parse_args(argv[1:])
    if hasattr(a, "dst") and not a.dst and not a.dry_run:
        ap.error("dst is required unless --dry-run is used")
    try:
        _run(a)
    except (OSError, ValueError, KeyError, RuntimeError, PacketTracerError) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main(sys.argv)
