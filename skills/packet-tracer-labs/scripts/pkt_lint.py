#!/usr/bin/env python3
"""pkt_lint.py -- read a .pkt back and prove it is shaped like a working lab.

Why this exists
---------------
`pkt_surgery.py` can write; until this script there was no way to *read back*
what was written.  A file can be byte-valid, load in Packet Tracer, and still be
dead on arrival: a cabled port with no ``interface`` block never comes up, a
blanket ``shutdown`` kills the outside interface, a trunk facing an access port
in another VLAN passes traffic nowhere.  None of those are visible from the
writer's side.

Three subcommands:

  check    structural + bring-up lint, exits non-zero on failure
  dump     the whole lab as one JSON document (devices, cables, config)
  configs  write every device's running-config to ``<outdir>/<device>.cfg``

Everything is read out of the container, nothing is regenerated, so a passing
check is evidence about *this* file.

Layout facts this relies on (verified against PT 9.0.1 builds):

  <DEVICE><ENGINE><TYPE model="2911">      model lives in the attribute
  <DEVICE><ENGINE><SAVE_REF_ID>            link endpoints reference this id
  <CABLE><FROM>save-ref-id:NNN</FROM>      not a device index
  <CABLE><PORT>GigabitEthernet0/2</PORT>   the logical port name
  <ENGINE><RUNNINGCONFIG><LINE>            one CLI line each, applied verbatim

Usage
-----
    python3 pkt_lint.py check lab.pkt
    python3 pkt_lint.py check lab.pkt --json --strict
    python3 pkt_lint.py dump lab.pkt -o lab.json
    python3 pkt_lint.py configs lab.pkt -o out/configs
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

try:
    from pkt_core import decode_bytes
except Exception:  # pragma: no cover - dependency hint
    decode_bytes = None

DEV_RE = re.compile(rb"<DEVICE>.*?</DEVICE>", re.S)
NAME_RE = re.compile(rb"<NAME[^>]*>([^<]*)</NAME>")
TYPE_RE = re.compile(rb'<TYPE(?P<attrs>[^>]*)>(?P<text>[^<]*)</TYPE>')
SAVE_REF_RE = re.compile(rb"<SAVE_REF_ID>([^<]*)</SAVE_REF_ID>")
POWER_RE = re.compile(rb"<POWER>([^<]*)</POWER>")
RC_RE = re.compile(rb"<RUNNINGCONFIG>(.*?)</RUNNINGCONFIG>", re.S)
LINE_RE = re.compile(rb"<LINE>([^<]*)</LINE>")
LINK_RE = re.compile(rb"<LINK>.*?</LINK>", re.S)
CABLE_RE = re.compile(rb"<CABLE>(.*?)</CABLE>", re.S)
PORT_TAG_RE = re.compile(rb"<PORT>([^<]*)</PORT>")
PORT_BLOCK_RE = re.compile(rb"<PORT>(.*?)</PORT>", re.S)

#: interface abbreviations PT itself accepts in a config; a cable can name the
#: long form while the config block uses the short one.
ABBREV = {
    "gi": "GigabitEthernet",
    "fa": "FastEthernet",
    "et": "Ethernet",
    "eth": "Ethernet",
    "se": "Serial",
    "s": "Serial",
    "te": "TenGigabitEthernet",
    "po": "Port-channel",
    "vl": "Vlan",
    "lo": "Loopback",
}

NO_PORT_TABLE = {"Server-PT", "PC-PT", "Printer-PT", "AccessPoint-PT",
                 "Power Distribution Device"}


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", "replace")


def norm_port(name: str) -> str:
    """Expand PT/Cisco interface abbreviations to the canonical long form."""
    name = (name or "").strip()
    m = re.match(r"^([A-Za-z][A-Za-z-]*)\s*([0-9/.:]+)$", name)
    if not m:
        return name.lower()
    prefix, num = m.group(1), m.group(2)
    for short, long in ABBREV.items():
        if prefix.lower() == short.lower():
            return (long + num).lower()
    return (prefix + num).lower()


def load_xml(path: pathlib.Path) -> bytes:
    if decode_bytes is None:
        raise SystemExit("pkt_core is not installed: pip install packet-tracer-pkt-format")
    obj = decode_bytes(path.read_bytes())
    # decode_bytes returns a Container in current releases; older ones return bytes.
    return obj.xml if hasattr(obj, "xml") else obj


# ---------- parsing ----------

def parse_devices(xml: bytes) -> list[dict]:
    out = []
    for i, m in enumerate(DEV_RE.finditer(xml)):
        blk = m.group(0)
        nm = NAME_RE.search(blk)
        attrs = None
        for t in TYPE_RE.finditer(blk):
            a = t.group("attrs") or b""
            if b"model=" in a:
                attrs = a
                break
        model = ""
        if attrs:
            cm = re.search(rb'customModel="([^"]*)"', attrs)
            mm = re.search(rb'\smodel="([^"]*)"', attrs)
            model = _decode(cm.group(1)) if cm and cm.group(1) else (
                _decode(mm.group(1)) if mm else "")
        sref = SAVE_REF_RE.search(blk)
        power = POWER_RE.search(blk)
        rc = RC_RE.search(blk)
        lines = [_decode(x.group(1)) for x in LINE_RE.finditer(rc.group(1))] if rc else []
        ports = []
        for pm in PORT_BLOCK_RE.finditer(blk):
            body = pm.group(1)

            def tag(t):
                mm2 = re.search(rb"<" + t + rb">([^<]*)</" + t + rb">", body)
                return _decode(mm2.group(1)) if mm2 else ""

            ports.append({
                "ip": tag(b"IP"),
                "subnet": tag(b"SUBNET"),
                "port_gateway": tag(b"PORT_GATEWAY"),
                "gateway": tag(b"GATEWAY"),
                "mac": tag(b"MACADDRESS"),
                "bia": tag(b"BIA"),
            })
        out.append({
            "index": i,
            "name": _decode(nm.group(1)) if nm else f"dev{i}",
            "model": model,
            "save_ref_id": _decode(sref.group(1)) if sref else "",
            "powered": (_decode(power.group(1)).strip().lower() == "true") if power else True,
            "config": lines,
            "ports": ports,
        })
    return out


def parse_cables(xml: bytes) -> list[dict]:
    out = []
    for lm in LINK_RE.finditer(xml):
        cm = CABLE_RE.search(lm.group(0))
        body = cm.group(1) if cm else lm.group(0)

        def g(tag):
            m = re.search(rb"<" + tag + rb">([^<]*)</" + tag + rb">", body)
            return _decode(m.group(1)).strip() if m else ""

        ports = [_decode(x) for x in PORT_TAG_RE.findall(body)]
        # <LINK><TYPE>eCopper</TYPE> is the medium; the last <TYPE> inside CABLE
        # is the actual cable kind (eStraightThrough / eCrossOver / eRollOver).
        kinds = [_decode(x).strip() for x in re.findall(rb"<TYPE>([^<]*)</TYPE>", body)]
        out.append({
            "from": g(b"FROM"),
            "from_port": ports[0] if ports else "",
            "to": g(b"TO"),
            "to_port": ports[1] if len(ports) > 1 else "",
            "cable": kinds[-1] if len(kinds) > 1 else (kinds[0] if kinds else ""),
        })
    return out


def parse_interfaces(lines: list[str]) -> dict[str, dict]:
    """Collapse a running-config into one record per interface."""
    out: dict[str, dict] = {}
    cur = None
    for raw in lines:
        s = raw.rstrip()
        if not s or s.startswith("!"):
            continue
        low = s.strip().lower()
        if low.startswith("interface "):
            cur = norm_port(s.strip()[len("interface "):])
            out.setdefault(cur, {"ip": None, "no_switchport": False,
                                 "trunk": False, "access_vlan": None,
                                 "shutdown": False})
            continue
        if cur is None:
            continue
        rec = out[cur]
        if low == "shutdown":
            rec["shutdown"] = True
        elif low == "no shutdown":
            rec["shutdown"] = False
        elif low == "no switchport":
            rec["no_switchport"] = True
        elif low.startswith("switchport mode trunk"):
            rec["trunk"] = True
        elif low.startswith("switchport access vlan "):
            rec["access_vlan"] = low.rsplit(" ", 1)[-1]
        elif low.startswith("ip address "):
            parts = low.split()
            if len(parts) >= 3:
                rec["ip"] = parts[2]
    return out


# ---------- checks ----------

def _ip_int(ip: str) -> int | None:
    parts = (ip or "").split(".")
    if len(parts) != 4:
        return None
    try:
        v = 0
        for p in parts:
            n = int(p)
            if not 0 <= n <= 255:
                return None
            v = (v << 8) | n
        return v
    except ValueError:
        return None


def _mask_int(mask: str) -> int | None:
    return _ip_int(mask)


def _in_subnet(ip: str, subnet: str, mask: str) -> bool | None:
    a, b, m = _ip_int(ip), _ip_int(subnet), _mask_int(mask)
    if a is None or b is None or m is None:
        return None
    return (a & m) == (b & m)


def check(xml: bytes, strict: bool = False) -> dict:
    devices = parse_devices(xml)
    cables = parse_cables(xml)
    by_ref = {d["save_ref_id"]: d for d in devices if d["save_ref_id"]}
    by_index = {str(d["index"]): d for d in devices}
    by_name = {d["name"]: d for d in devices}
    issues: list[dict] = []
    reported_speed: set[str] = set()

    def add(sev, code, subject, detail):
        issues.append({"severity": sev, "code": code, "subject": subject, "detail": detail})

    # -- container / identity gates: these make PT refuse the whole file --
    if not re.search(rb"<PHYSICAL>", xml):
        add("error", "no-physical-workspace", "-",
            "<PHYSICAL> missing: PT reports 'corrupted Physical Workspace data'")
    seen = {}
    for d in devices:
        if not d["save_ref_id"]:
            add("error", "missing-save-ref-id", d["name"],
                "no <SAVE_REF_ID>; cables cannot resolve to this device")
        elif d["save_ref_id"] in seen:
            add("error", "duplicate-save-ref-id", d["name"],
                f"same save-ref-id as {seen[d['save_ref_id']]}")
        else:
            seen[d["save_ref_id"]] = d["name"]

    macs = {}
    for d in devices:
        for i, p in enumerate(d["ports"]):
            if not p["mac"]:
                continue
            key = p["mac"]
            prev = macs.get(key)
            if prev and prev[0] != d["name"]:
                # PT reuses one base MAC across the ports of a single device;
                # only a cross-device collision is a real defect.
                add("warning", "duplicate-mac", f"{d['name']} port#{i}",
                    f"MAC {key} already used by {prev[1]}")
            elif not prev:
                macs[key] = (d["name"], f"{d['name']} port#{i}")

    # -- per-cable bring-up checks --
    for n, c in enumerate(cables):
        ends = []
        for ref, port in ((c["from"], c["from_port"]), (c["to"], c["to_port"])):
            dev = by_ref.get(ref) or by_index.get(ref) or by_name.get(ref)
            if dev is None:
                add("error", "dangling-endpoint", f"cable#{n}",
                    f"endpoint {ref!r} matches no device (cables use save-ref-id, not index)")
                ends.append(None)
                continue
            ends.append((dev, port))

        for dev, port in [(e[0], e[1]) for e in ends if e]:
            if not dev["powered"]:
                add("warning", "power-off", dev["name"], "<POWER> is not true; device boots off")
            if dev["model"] in NO_PORT_TABLE or not dev["config"]:
                continue  # end devices have no interface blocks to check
            ifaces = parse_interfaces(dev["config"])
            if norm_port(port) not in ifaces:
                add("warning", "no-interface-block", f"{dev['name']} {port}",
                    "cable terminates on a port the running-config never configures; "
                    "the link stays dead (link() draws a wire, rlink() configures an interface)")
                continue
            rec = ifaces[norm_port(port)]
            if rec["shutdown"]:
                add("warning", "shutdown", f"{dev['name']} {port}",
                    "interface block ends in 'shutdown'")
            if rec["trunk"] and (rec["no_switchport"] or rec["ip"]):
                add("warning", "routed-and-trunk", f"{dev['name']} {port}",
                    "configured as routed port and as trunk in the same block; the later "
                    "block wins and the port falls back to Layer 2")
            for line in dev["config"]:
                ll = line.strip().lower()
                # PT itself writes 'speed auto' / 'duplex auto'.  Only an
                # explicit value forces the port down/down.
                if re.match(r"(speed\s+(10|100|1000|10000)|duplex\s+(full|half))\b", ll):
                    if dev["name"] not in reported_speed:
                        reported_speed.add(dev["name"])
                        add("warning", "speed-duplex-preset", dev["name"],
                            f"'{ll}' in the startup config forces the port down/down")

        # both ends: mode mismatch
        a, b = ends[0], ends[1]
        if a and b:
            ia = parse_interfaces(a[0]["config"]) if a[0]["config"] else {}
            ib = parse_interfaces(b[0]["config"]) if b[0]["config"] else {}
            ra = ia.get(norm_port(a[1]))
            rb_ = ib.get(norm_port(b[1]))
            if ra and rb_:
                if ra["trunk"] and rb_["access_vlan"] is not None:
                    add("warning", "trunk-facing-access", f"cable#{n}",
                        f"{a[0]['name']} {a[1]} is trunk, {b[0]['name']} {b[1]} is "
                        f"access vlan {rb_['access_vlan']}; link up, traffic nowhere")
                if rb_["trunk"] and ra["access_vlan"] is not None:
                    add("warning", "trunk-facing-access", f"cable#{n}",
                        f"{b[0]['name']} {b[1]} is trunk, {a[0]['name']} {a[1]} is "
                        f"access vlan {ra['access_vlan']}; link up, traffic nowhere")
                if (ra["access_vlan"] and rb_["access_vlan"]
                        and ra["access_vlan"] != rb_["access_vlan"]):
                    add("warning", "vlan-mismatch", f"cable#{n}",
                        f"access vlan {ra['access_vlan']} vs {rb_['access_vlan']}")

    # -- endpoint addressing --
    ips = {}
    for d in devices:
        gw_sys = None
        for line in d["config"]:
            ll = line.strip().lower()
            if ll.startswith("ip default-gateway "):
                gw_sys = ll.split()[-1]
        for i, p in enumerate(d["ports"]):
            if p["ip"] and p["ip"] != "0.0.0.0":
                if p["ip"] in ips:
                    add("warning", "duplicate-ip", f"{d['name']} port#{i}",
                        f"{p['ip']} already used by {ips[p['ip']]}")
                else:
                    ips[p["ip"]] = f"{d['name']} port#{i}"
                if p["subnet"] and p["port_gateway"]:
                    inside = _in_subnet(p["port_gateway"], p["ip"], p["subnet"])
                    if inside is False:
                        add("warning", "gateway-not-in-subnet", d["name"],
                            f"gateway {p['port_gateway']} is outside {p['ip']}/{p['subnet']}")
                if p["port_gateway"] and p["gateway"] and p["port_gateway"] != p["gateway"]:
                    add("warning", "gateway-mismatch", d["name"],
                        f"PORT_GATEWAY={p['port_gateway']} vs GATEWAY={p['gateway']}; "
                        "the terminal uses one of them and drops traffic for the other")
                if not p["port_gateway"] and gw_sys:
                    add("info", "gateway-only-in-config", d["name"],
                        f"default gateway {gw_sys} only in running-config")

    errors = [i for i in issues if i["severity"] == "error"]
    warnings = [i for i in issues if i["severity"] == "warning"]
    return {
        "ok": not errors and (not strict or not warnings),
        "devices": len(devices),
        "cables": len(cables),
        "errors": len(errors),
        "warnings": len(warnings),
        "issues": issues,
    }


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
    xml = load_xml(path)
    report = check(xml, strict=args.strict)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render(report, str(path)))
    return 0 if report["ok"] else 1


def cmd_dump(args) -> int:
    path = pathlib.Path(args.pkt)
    xml = load_xml(path)
    devices = parse_devices(xml)
    for d in devices:
        d["interfaces"] = parse_interfaces(d["config"])
        d.pop("config", None)
    doc = {
        "file": str(path),
        "version": _decode((re.search(rb"<VERSION>([^<]*)</VERSION>", xml) or [b"", b""])[1])
                   if re.search(rb"<VERSION>([^<]*)</VERSION>", xml) else "",
        "devices": devices,
        "cables": parse_cables(xml),
    }
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    if args.out:
        pathlib.Path(args.out).write_text(text, encoding="utf-8")
        print(f"OK {args.out}")
    else:
        print(text)
    return 0


def cmd_configs(args) -> int:
    path = pathlib.Path(args.pkt)
    xml = load_xml(path)
    outdir = pathlib.Path(args.out or "out/configs")
    outdir.mkdir(parents=True, exist_ok=True)
    n = 0
    for d in parse_devices(xml):
        if not d["config"]:
            continue
        safe = re.sub(r"[^\w.-]+", "_", d["name"])
        (outdir / f"{safe}.cfg").write_text("\n".join(d["config"]) + "\n", encoding="utf-8")
        n += 1
    print(f"OK {n} configs -> {outdir}")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="read back and lint a .pkt")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="structural + bring-up lint")
    c.add_argument("pkt")
    c.add_argument("--json", action="store_true")
    c.add_argument("--strict", action="store_true", help="warnings also fail")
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
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
