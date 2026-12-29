#!/usr/bin/env python3
"""Read a Packet Tracer file back and check the topology PT will load.

    python3 pkt_lint.py check lab.pkt --json --strict
    python3 pkt_lint.py dump lab.pkt -o lab.json
    python3 pkt_lint.py configs lab.pkt -o out/configs

The structural reader lives in pkt_topology. The check and the MDIX repair
share one interpretation of the version, device identities and cable ends.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import pathlib
import re
import sys
import unicodedata

from pkt_topology import (
    CARD_MODULE_TYPE, HOST_MODULE_TYPES, PORT_TYPE_PREFIX, SERIAL_PORT_TYPES, SLOT_GROUP,
    Topology, TopologyError, device_references, has_ios_commands,
    parse_cables, parse_devices, parse_port_table, parse_topology,
)

try:
    from pkt_core import decode_bytes
except ModuleNotFoundError as exc:  # keep XML-only callers usable without pkt_core
    if exc.name != "pkt_core":
        raise
    decode_bytes = None


# Kept for callers that need the byte offsets of PT's plain <LINK> blocks.
LINK_RE = re.compile(rb"<LINK>.*?</LINK>", re.S)
NO_MDIX_TYPES = ("eCopperEthernet",)
IOS_KINDS = {"router", "switch", "multilayerswitch"}
NO_PORT_TABLE = {"Server-PT", "PC-PT", "Printer-PT", "AccessPoint-PT",
                 "Power Distribution Device"}
ABBREV = {
    "gi": "GigabitEthernet", "fa": "FastEthernet", "et": "Ethernet", "eth": "Ethernet",
    "se": "Serial", "s": "Serial", "te": "TenGigabitEthernet", "po": "Port-channel",
    "vl": "Vlan", "lo": "Loopback",
}


def norm_port(name: str) -> str:
    """Match a cable's long interface name to an abbreviated IOS block."""
    name = (name or "").strip().lower()
    match = re.fullmatch(r"([a-z][a-z-]*)\s*([0-9/.:]+)", name)
    if not match:
        return name
    prefix, number = match.groups()
    return ABBREV.get(prefix, prefix).lower() + number


def load_xml(path: pathlib.Path) -> bytes:
    if decode_bytes is None:
        raise SystemExit("pkt_core is not installed: pip install packet-tracer-pkt-format")
    from pkt_core.errors import PacketTracerError
    try:
        obj = decode_bytes(path.read_bytes())
    except PacketTracerError as exc:
        raise ValueError(f"cannot decode {path}: {exc}") from exc
    if path.suffix.lower() == '.pka' or getattr(obj, 'is_activity', False):
        raise ValueError('PKA 活动请使用 pkt-compose pka inspect，普通工程检查仅适用于 .pkt')
    return obj.xml if hasattr(obj, "xml") else obj


# ---------- IOS interface blocks ----------

def parse_interfaces(lines: list[str]) -> dict[str, dict]:
    """Fold repeated blocks in order, retaining the final state per port."""
    interfaces = {}
    current = None
    for line in lines:
        cmd = " ".join(line.lower().split())
        if not cmd:
            continue
        if (cmd.startswith("!") or cmd in {"exit", "end"}
                or cmd.startswith(("line ", "router ", "vlan ", "ip dhcp pool ", "ip access-list ",
                                   "class-map ", "policy-map ", "route-map ", "controller ",
                                   "interface range ", "int range "))):
            current = None
            continue
        if cmd.startswith(("default interface ", "no interface ")):
            interfaces.pop(norm_port(cmd.split(" ", 2)[2]), None)
            current = None
            continue
        if cmd.startswith(("interface ", "int ")):
            key = norm_port(cmd.split(" ", 1)[1])
            current = interfaces.setdefault(key, {
                "ip": None, "no_switchport": False, "trunk": False, "access_vlan": None,
                "shutdown": False, "speed": None, "duplex": None,
            })
            continue
        if current is None:
            continue
        words = cmd.split()
        if cmd in {"shutdown", "shut", "no shutdown", "no shut", "default shutdown"}:
            current["shutdown"] = cmd in {"shutdown", "shut"}
        elif cmd in {"switchport", "no switchport", "default switchport"}:
            current["no_switchport"] = cmd == "no switchport"
        elif cmd.startswith(("switchport mode ", "no switchport mode", "default switchport mode")):
            current["trunk"] = cmd == "switchport mode trunk"
        elif cmd.startswith("switchport access vlan "):
            current["access_vlan"] = words[-1]
        elif cmd.startswith(("no switchport access vlan", "default switchport access vlan")):
            current["access_vlan"] = None
        elif cmd in {"no ip address", "default ip address"}:
            current.update(ip=None, subnet=None, ip_explicit=True)
        elif cmd in {"ip address dhcp", "ip address negotiated"}:
            current.update(ip=words[2], subnet=None, ip_explicit=True)
        elif cmd.startswith("ip address ") and len(words) == 4:
            ip, mask = _ip_int(words[2]), _ip_int(words[3])
            # A truncated command or non-contiguous mask cannot establish an
            # override. Preserve the last complete command or physical value.
            if ip and mask and (mask | (mask - 1)) == 0xFFFFFFFF:
                current.update(ip=words[2], subnet=words[3], ip_explicit=True)
        elif words[0] in {"speed", "duplex"} and len(words) >= 2:
            current[words[0]] = None if words[1] == "auto" else words[1]
        elif len(words) >= 2 and words[0] in {"no", "default"} and words[1] in {"speed", "duplex"}:
            current[words[1]] = None
    return interfaces


# ---------- device identities and cable endpoints ----------

def _issue(issues, severity, code, subject, detail):
    issues.append({"severity": severity, "code": code, "subject": subject, "detail": detail})


@dataclass
class _End:
    device: dict
    port: str
    key: str
    physical: dict | None

    @property
    def subject(self):
        return f"{self.device['name']} {self.port}"

    @property
    def management(self):
        return self.key in {"console", "auxiliary", "rs232"} or self.key.startswith("async")


def _resolve_links(topology: Topology, issues: list[dict]) -> list[list[_End | None]]:
    refs = device_references(topology, issues)
    links = []
    occupied = {}
    for n, cable in enumerate(topology.cables):
        ends = [None, None]
        links.append(ends)
        for side, field in enumerate(("from", "to")):
            ref, port = cable[field], cable[field + "_port"]
            dev = refs.get(ref)
            if dev is None:
                _issue(issues, "error", "dangling-endpoint", f"cable#{n}",
                       f"{field.upper()} {ref!r} is not a unique device reference for PT {topology.version}")
                continue
            table = topology.tables[dev["index"]]
            key = norm_port(port)
            physical = table["ports"].get(key)
            end = _End(dev, port, key, physical)
            if table["derivable"] and physical is None and key not in {"console", "auxiliary"}:
                names = ", ".join(sorted(table["ports"]))
                _issue(issues, "error" if table["simple"] else "warning", "no-such-port", end.subject,
                       f"PT numbers the ports on {dev['model']} as [{names}]. "
                       f"Invalid port {port!r} can cause 'Incompatible File'.")
                continue
            location = (dev["index"], key)
            if location in occupied:
                previous, previous_side = occupied[location]
                # Neither copy may be rewritten, even when the first was valid
                # before the duplicate appeared later in the document.
                links[previous][previous_side] = None
                _issue(issues, "error", "duplicate-endpoint", end.subject,
                       f"cable#{previous} and cable#{n} both use this port")
                continue
            occupied[location] = n, side
            ends[side] = end
        if n in topology.dce:
            ref, port = topology.dce[n]
            device = refs.get(ref)
            # Both routers can have the same port name. The device and port
            # must match together, using the same version rules as FROM/TO.
            if not any(end and end.device is device and end.port == port for end in ends):
                _issue(issues, "error", "dce-endpoint-mismatch", f"cable#{n}",
                       f"DCEDEV={ref!r} DCEPORT={port!r} must identify one endpoint of "
                       f"{cable['from']} {cable['from_port']} <-> {cable['to']} {cable['to_port']}")
    return links


MDIX_MSG = ("'{model}' is 10BASE-T with no auto-MDIX. A straight-through cable to "
            "{other} {other_port} leaves this end up with line protocol down. "
            "Use eCrossOver and GEO_VIEW_COLOR #f7990d.")


def _mdi_peer(end: _End) -> bool:
    kind = end.device["kind"].lower()
    if kind == "router":
        return end.physical is not None and end.physical["type"] in NO_MDIX_TYPES
    if kind not in {"pc", "laptop", "server", "printer"}:
        return False
    # Host ports are not slot-numbered. Only a known copper NIC is evidence
    # for a crossover. A misspelt peer, wireless NIC or unknown box is not.
    counts = Counter(PORT_TYPE_PREFIX.get(p["type"]) for p in end.device["ports"])
    return any(prefix and prefix.endswith("ethernet") and end.key == f"{prefix}{i}"
               for prefix, count in counts.items() for i in range(count))


def _mdix(topology, links):
    fixes = []
    for n, (a, b) in enumerate(links):
        if topology.cables[n]["cable"] != "eStraightThrough" or a is None or b is None:
            continue
        for here, other in ((a, b), (b, a)):
            port = here.physical
            if (here.device["kind"].lower() == "router" and port is not None
                    and port["type"] in NO_MDIX_TYPES and _mdi_peer(other)):
                fixes.append({"cable": n, "name": here.device["name"], "port": here.port,
                              "model": port["model"] or port["type"],
                              "other": other.device["name"], "other_port": other.port})
    return fixes


def find_mdix_straight(xml: bytes, devices: list[dict] | None = None,
                       cables: list[dict] | None = None,
                       tables: list[dict] | None = None) -> list[dict]:
    """Return one repair per offending cable end, in original LINK order."""
    topology = parse_topology(xml)
    # Old callers may pass snapshots. Never patch byte offsets based on stale data.
    for supplied, actual in ((devices, topology.devices), (cables, topology.cables),
                             (tables, topology.tables)):
        if supplied is not None and supplied != actual:
            raise ValueError("MDIX input does not match the source XML")
    return _mdix(topology, _resolve_links(topology, []))


# ---------- checks ----------

def _check_interfaces(interfaces, links, issues):
    for n, ends in enumerate(links):
        records = []
        for end in ends:
            if end is None:
                continue
            d = end.device
            if not d["powered"]:
                _issue(issues, "warning", "power-off", d["name"], "device boots with POWER off")
            p = end.physical
            if p and p["type"] in SERIAL_PORT_TYPES and p["module"] == CARD_MODULE_TYPE:
                _issue(issues, "info", "serial-red-line", end.subject,
                       "PT draws a serial cable as a red zigzag. Read the endpoint triangles "
                       "and confirm with 'show interfaces'.")
            if end.management:
                continue
            rec = interfaces[d["index"]].get(end.key)
            if rec is None:
                if d["kind"].lower() in IOS_KINDS:
                    _issue(issues, "warning", "no-interface-block", end.subject,
                           "no interface block in the running-config for this cabled port")
                continue
            records.append(rec)
            if rec["shutdown"]:
                _issue(issues, "warning", "shutdown", end.subject, "interface block ends in 'shutdown'")
            if rec["trunk"] and (rec["no_switchport"] or rec["ip"]):
                _issue(issues, "warning", "routed-and-trunk", end.subject,
                       "configured as both a routed port and a trunk")
            presets = []
            if rec["speed"] and rec["speed"].isdigit():
                presets.append(f"speed {rec['speed']}")
            if rec["duplex"] in {"full", "half"}:
                presets.append(f"duplex {rec['duplex']}")
            if presets:
                _issue(issues, "warning", "speed-duplex-preset", end.subject,
                       f"{', '.join(presets)} in running-config can force this port down/down")
        if len(records) != 2:
            continue
        a, b = records
        if a["trunk"] != b["trunk"]:
            trunk = 0 if a["trunk"] else 1
            vlan = records[1 - trunk]["access_vlan"]
            if vlan is not None:
                _issue(issues, "warning", "trunk-facing-access", f"cable#{n}",
                       f"{ends[trunk].subject} is trunk, {ends[1 - trunk].subject} is access vlan {vlan}")
        elif (not a["trunk"] and a["access_vlan"] and b["access_vlan"]
              and a["access_vlan"] != b["access_vlan"]):
            _issue(issues, "warning", "vlan-mismatch", f"cable#{n}",
                   f"access vlan {a['access_vlan']} vs {b['access_vlan']}")


def _ip_int(ip: str) -> int | None:
    parts = (ip or "").split(".")
    if len(parts) != 4:
        return None
    value = 0
    for part in parts:
        if not re.fullmatch(r"[0-9]{1,3}", part) or int(part) > 255:
            return None
        value = (value << 8) | int(part)
    return value


def _in_subnet(ip: str, subnet: str, mask: str) -> bool | None:
    a, b, m = _ip_int(ip), _ip_int(subnet), _ip_int(mask)
    if a is None or b is None or m is None:
        return None
    return (a & m) == (b & m)


def _check_addresses(topology, interfaces, issues):
    ips, macs = {}, {}
    for d, table, config in zip(topology.devices, topology.tables, interfaces):
        # PT retains the physical IP even on a shutdown interface unless IOS
        # actually sets or clears its address. Never guess an unmapped port.
        overrides = {}
        if d["kind"].lower() == "router":
            for name, rec in config.items():
                index = table["ports"].get(name, {}).get("port_index")
                if index is not None and rec.get("ip_explicit"):
                    overrides[index] = rec
        gw_sys = None
        for line in d["config"]:
            cmd = line.strip().lower()
            if cmd.startswith("ip default-gateway "):
                gw_sys = cmd.split()[-1]
            elif cmd.startswith("no ip default-gateway"):
                gw_sys = None
        for i, p in enumerate(d["ports"]):
            subject = f"{d['name']} port#{i}"
            if p["mac"]:
                # PT can reuse a base MAC on ports of the same device.
                owner, previous = macs.setdefault(p["mac"].lower(), (d["index"], subject))
                if owner != d["index"]:
                    _issue(issues, "warning", "duplicate-mac", subject,
                           f"MAC {p['mac']} already used by {previous}")
            if i in overrides:
                rec = overrides[i]
                # DHCP and negotiated interfaces have no static address.
                p = dict(p, ip=rec["ip"] if rec["subnet"] else None, subnet=rec["subnet"])
            if not p["ip"] or p["ip"] == "0.0.0.0":
                continue
            if p["ip"] in ips:
                _issue(issues, "warning", "duplicate-ip", subject,
                       f"{p['ip']} already used by {ips[p['ip']]}")
            else:
                ips[p["ip"]] = subject
            gateway = p["port_gateway"]
            if gateway and _in_subnet(gateway, p["ip"], p["subnet"]) is False:
                _issue(issues, "warning", "gateway-not-in-subnet", d["name"],
                       f"gateway {gateway} is outside {p['ip']}/{p['subnet']}")
            if gateway and p["gateway"] and gateway != p["gateway"]:
                _issue(issues, "warning", "gateway-mismatch", d["name"],
                       f"PORT_GATEWAY={gateway} vs GATEWAY={p['gateway']}")
            if not gateway and gw_sys:
                _issue(issues, "info", "gateway-only-in-config", d["name"],
                       f"default gateway {gw_sys} only in running-config")


def _report(issues, strict, devices=0, cables=0):
    errors = sum(i["severity"] == "error" for i in issues)
    warnings = sum(i["severity"] == "warning" for i in issues)
    return {"ok": not errors and (not strict or not warnings), "devices": devices,
            "cables": cables, "errors": errors, "warnings": warnings, "issues": issues}


def check(xml: bytes, strict: bool = False, target: str | None = None) -> dict:
    issues = []
    try:
        topology = parse_topology(xml)
    except TopologyError as exc:
        _issue(issues, "error", exc.code, exc.subject, str(exc))
        return _report(issues, strict)

    links = _resolve_links(topology, issues)
    interfaces = [parse_interfaces(d["config"]) if d["config"] else {} for d in topology.devices]
    _check_interfaces(interfaces, links, issues)
    for bad in _mdix(topology, links):
        _issue(issues, "error", "mdix-straight", f"{bad['name']} {bad['port']}", MDIX_MSG.format(**bad))
    if topology.release >= (7, 0):
        for d in topology.devices:
            if has_ios_commands(d["config"]) and not has_ios_commands(d["startup"]):
                _issue(issues, "warning", "startup-empty", d["name"],
                       f"{len(d['config'])} running-config lines but STARTUPCONFIG is empty. "
                       "A Power Cycle or reload loses these changes. Use sync-startup or 'copy run start'.")
    if target and topology.version.split(".")[:3] != target.split(".")[:3]:
        _issue(issues, "warning", "version-mismatch", topology.version,
               f"file is PT {topology.version} but the target is {target}")
    _check_addresses(topology, interfaces, issues)
    return _report(issues, strict, len(topology.devices), len(topology.cables))


# ---------- reporting ----------

def render(report: dict, path: str) -> str:
    head = "PASS" if report["ok"] else "FAIL"
    lines = [f"{head}  {path}",
             f"  {report['devices']} devices, {report['cables']} cables, "
             f"{report['errors']} errors, {report['warnings']} warnings"]
    for i in report["issues"]:
        lines.append(f"  [{i['severity'][0].upper()}] {i['code']:<24} {i['subject']}")
        lines.append(f"      {i['detail']}")
    return "\n".join(lines)


def cmd_check(args) -> int:
    path = pathlib.Path(args.pkt)
    try:
        xml = load_xml(path)
    except (ValueError, OSError) as exc:
        issues = []
        _issue(issues, "error", "invalid-container", str(path), str(exc))
        report = _report(issues, args.strict)
    else:
        report = check(xml, strict=args.strict, target=args.target)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render(report, str(path)))
    return 0 if report["ok"] else 1


def cmd_dump(args) -> int:
    path = pathlib.Path(args.pkt)
    topology = parse_topology(load_xml(path))
    for d in topology.devices:
        d["interfaces"] = parse_interfaces(d.pop("config"))
    doc = {"file": str(path), "version": topology.version,
           "devices": topology.devices, "cables": topology.cables}
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    if args.out:
        destination = pathlib.Path(args.out)
        if destination.exists() and destination.samefile(path):
            raise ValueError(f"dump output is the same file as the source: {path}")
        destination.write_text(text, encoding="utf-8")
        print(f"OK {args.out}")
    else:
        print(text)
    return 0


def _filename_key(name):
    return unicodedata.normalize("NFC", name).casefold()


def cmd_configs(args) -> int:
    devices = parse_devices(load_xml(pathlib.Path(args.pkt)))
    outdir = pathlib.Path(args.out or "out/configs")
    planned = {}
    try:
        for d in devices:
            if not d["config"]:
                continue
            safe = re.sub(r"[^\w.-]+", "_", unicodedata.normalize("NFC", d["name"]))
            path = outdir / f"{safe}.cfg"
            key = _filename_key(path.name)
            if key in planned:
                previous = planned[key][1]
                raise ValueError(f"config filename collision at {path}: "
                                 f"device#{previous['index']} {previous['name']!r} and "
                                 f"device#{d['index']} {d['name']!r}")
            planned[key] = path, d
        outdir.mkdir(parents=True, exist_ok=True)
        for existing in outdir.iterdir():
            if _filename_key(existing.name) in planned:
                raise FileExistsError(f"config already exists: {existing}")
        # Exclusive creation also guards against files added after the preflight.
        for path, device in planned.values():
            with path.open("x", encoding="utf-8") as config:
                config.write("\n".join(device["config"]) + "\n")
    except (ValueError, OSError) as exc:
        print(f"ERROR configs: {exc}", file=sys.stderr)
        return 1
    print(f"OK {len(planned)} configs -> {outdir}")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="read back and lint a .pkt")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="structural + bring-up lint")
    c.add_argument("pkt")
    c.add_argument("--json", action="store_true")
    c.add_argument("--strict", action="store_true", help="warnings also fail")
    c.add_argument("--target", metavar="VER", help="PT version that will open the file, e.g. 9.0.1")
    c.set_defaults(func=cmd_check)

    d = sub.add_parser("dump", help="whole lab as JSON")
    d.add_argument("pkt")
    d.add_argument("-o", "--out")
    d.set_defaults(func=cmd_dump)

    cf = sub.add_parser("configs", help="export running-config per device")
    cf.add_argument("pkt")
    cf.add_argument("-o", "--out")
    cf.set_defaults(func=cmd_configs)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError) as exc:
        print(f"ERROR {args.cmd}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
