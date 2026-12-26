"""Read Packet Tracer topology data without rewriting the source XML.

The three list readers also accept an already parsed element.  parse_topology
is the checked, single-parse entry point for a complete file.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import re
import xml.etree.ElementTree as ET


CARD_MODULE_TYPE = "eInterfaceCard"
HOST_MODULE_TYPES = ("ePtHostModule", "ePtLaptopModule")
SERIAL_PORT_TYPES = ("eSmartSerial", "eSerial")
COPPER_CABLE_TYPES = {"eStraightThrough", "eCrossOver", "eRollOver"}
PORT_TYPE_PREFIX = {
    "eCopperEthernet": "ethernet",
    "eCopperFastEthernet": "fastethernet",
    "eCopperGigabitEthernet": "gigabitethernet",
    "eCopperTenGigabitEthernet": "tengigabitethernet",
    "eSmartSerial": "serial",
    "eSerial": "serial",
}
SLOT_GROUP = {
    "eNonRemovableModule": ("pass", None),
    "eNonRemovableInterfaceCard": ("three", 0),
    "eInterfaceCard": ("wic", None),
    "eNetworkModule": ("two", "nm"),
}


class TopologyError(ValueError):
    """An input error with a stable code for pkt_lint's JSON report."""

    def __init__(self, code: str, detail: str, subject: str = "-"):
        super().__init__(detail)
        self.code = code
        self.subject = subject


@dataclass
class Topology:
    version: str
    devices: list[dict]
    cables: list[dict]
    tables: list[dict]
    # Indexed by LINK order so the public parse_cables records stay compatible.
    dce: dict[int, tuple[str, str]] = field(default_factory=dict)

    @property
    def release(self) -> tuple[int, int]:
        major, minor = self.version.split(".")[:2]
        return int(major), int(minor)


def device_references(topology: Topology, issues: list[dict]) -> dict[str, dict]:
    """Map valid references to the original device objects, reporting ambiguous identities."""
    def error(code, subject, detail):
        issues.append({"severity": "error", "code": code, "subject": subject, "detail": detail})

    devices = topology.devices
    release = topology.release
    # 7.1/7.2 samples include both ID-based labs and labs without any IDs.
    # 7.3 can mix both reference forms even on a single cable.
    by_id = release >= (7, 1)
    by_index = release < (8, 2)
    ids = Counter(d["save_ref_id"] for d in devices if d["save_ref_id"])
    names = Counter(d["name"] for d in devices)
    refs = {}
    for dev in devices:
        name, ref = dev["name"], dev["save_ref_id"]
        valid = True
        if names[name] > 1:
            error("duplicate-device-name", name, f"device#{dev['index']} has a non-unique display name")
            valid = False
        if not ref and (not by_index or ids):
            error("missing-save-ref-id", name, "missing ENGINE/SAVE_REF_ID")
            valid = False
        elif ref and not re.fullmatch(r"save-ref-id:(?:0|[1-9][0-9]*)", ref):
            error("invalid-save-ref-id", name, f"invalid SAVE_REF_ID {ref!r}")
            valid = False
        elif ref and ids[ref] > 1:
            error("duplicate-save-ref-id", name, f"{ids[ref]} devices share {ref!r}")
            valid = False
        if valid:
            if by_index:
                refs[str(dev["index"])] = dev
            if by_id and ref:
                refs[ref] = dev
    return refs


def _root(xml: bytes | ET.Element) -> ET.Element:
    if isinstance(xml, ET.Element):
        return xml
    try:
        return ET.fromstring(xml)
    except (ET.ParseError, LookupError, ValueError) as exc:
        # Unknown/unsupported XML encodings need not raise ParseError.
        raise TopologyError("invalid-xml", str(exc)) from exc


def _members(xml: bytes | ET.Element, group: str, item: str) -> list[ET.Element]:
    root = _root(xml)
    if root.tag == item:
        return [root]
    if root.tag == group:
        return root.findall(item)
    if root.tag == "NETWORK":
        return root.findall(f"{group}/{item}")
    return root.findall(f"NETWORK/{group}/{item}")


def _text(node: ET.Element, tag: str, default: str = "") -> str:
    return node.findtext(tag, default).strip()


def _one(node: ET.Element, tag: str, subject: str = "-",
         code: str = "invalid-structure") -> ET.Element:
    matches = node.findall(tag)
    if len(matches) != 1:
        raise TopologyError(code, f"expected one {node.tag}/{tag}, found {len(matches)}", subject)
    return matches[0]


def _device_type(engine: ET.Element) -> tuple[str, str]:
    tag = engine.find("TYPE")
    if tag is None:
        return "", ""
    custom = (tag.get("customModel") or "").strip()
    return (tag.text or "").strip(), custom or (tag.get("model") or "").strip()


def _lines(config: ET.Element) -> list[str]:
    return [line.text or "" for line in config.findall("LINE")]


def has_ios_commands(lines):
    for line in lines or ():
        command = line.strip().lower()
        if command and not command.startswith("!") and command not in {"exit", "end"}:
            return True
    return False


def _physical_ports(engine: ET.Element):
    # PORT_DATA_ENTRY/PORT is a string, not a physical interface.
    return (port for port in engine.iter("PORT") if len(port))


def _device(dev: ET.Element, index: int) -> dict:
    engine = _one(dev, "ENGINE", f"device#{index}")
    kind, model = _device_type(engine)
    running = engine.find("RUNNINGCONFIG")
    startup = engine.find("STARTUPCONFIG")
    gateway = _text(engine, "GATEWAY")
    ports = []
    for port in _physical_ports(engine):
        ports.append({
            "type": _text(port, "TYPE"),
            "ip": _text(port, "IP"),
            "subnet": _text(port, "SUBNET"),
            "port_gateway": _text(port, "PORT_GATEWAY"),
            "gateway": gateway or _text(port, "GATEWAY"),
            "mac": _text(port, "MACADDRESS"),
            "bia": _text(port, "BIA"),
        })
    return {
        "index": index,
        "name": engine.findtext("NAME", f"dev{index}"),
        "kind": kind,
        "model": model,
        "dev_addr": _text(dev, "WORKSPACE/LOGICAL/DEV_ADDR", "?"),
        "save_ref_id": _text(engine, "SAVE_REF_ID"),
        "powered": _text(engine, "POWER", "true").lower() == "true",
        "config": _lines(running) if running is not None else [],
        # A missing tag (old PT) is distinct from an empty <STARTUPCONFIG/>.
        "startup": _lines(startup) if startup is not None else None,
        "ports": ports,
    }


def parse_devices(xml: bytes | ET.Element) -> list[dict]:
    return [_device(dev, i) for i, dev in enumerate(_members(xml, "DEVICES", "DEVICE"))]


def _cable(link: ET.Element) -> dict:
    cable = link.find("CABLE")
    body = cable if cable is not None else link
    ports = [p.text or "" for p in body.findall("PORT")]
    kinds = body.findall("TYPE")
    return {
        "from": _text(body, "FROM"),
        "from_port": ports[0] if ports else "",
        "to": _text(body, "TO"),
        "to_port": ports[1] if len(ports) > 1 else "",
        # LINK/TYPE is the medium.  Serial CABLEs may have no TYPE at all.
        "cable": (kinds[-1].text or "").strip() if kinds else "",
    }


def parse_cables(xml: bytes | ET.Element) -> list[dict]:
    return [_cable(link) for link in _members(xml, "LINKS", "LINK")]


def _port_table(dev: ET.Element, index: int) -> dict:
    engine = _one(dev, "ENGINE", f"device#{index}")
    kind, model = _device_type(engine)
    ports = {}
    info = {"kind": kind, "model": model, "derivable": False, "simple": True, "ports": ports}
    # An IP phone (7960) has a numbered model too, but ports named Switch/PC.
    # The display model may also be a custom label over a real router model.
    hardware = (_one(engine, "TYPE", f"device#{index}").get("model") or "").strip() or model
    if (kind.lower() not in {"router", "switch", "multilayerswitch", "hub"}
            or not re.match(r"^(?:ISR\s*)?\d", hardware, re.I)):
        return info

    subject = _text(engine, "NAME", f"device#{index}")
    first = 0 if kind.lower() == "router" else 1
    counters = {"wic": 0, "nm": 0}
    # WIC ports may precede onboard ports in the XML. Match by element
    # identity, not by the order in which the slot walker derives names.
    physical_index = {port: i for i, port in enumerate(_physical_ports(engine))}

    def invalid(detail):
        raise TopologyError("invalid-port-table", detail, subject)

    def visit(node, form, slot):
        for child in node:
            if child.tag == "SLOT":
                slot_type = _text(child, "TYPE")
                if len(child.findall("TYPE")) != 1:
                    invalid("missing or ambiguous SLOT/TYPE")
                group = SLOT_GROUP.get(slot_type)
                if group is None:
                    if child.find(".//PORT") is not None:
                        invalid(f"unrecognised populated slot {slot_type!r} on {model}")
                    continue
                child_form, num = group
                if child_form == "wic":
                    num = counters["wic"]
                    counters["wic"] += 1
                elif num == "nm":
                    counters["nm"] += 1
                    num = counters["nm"]
                    if child.find(".//PORT") is not None:
                        info["simple"] = False
                elif num is None:
                    child_form, num = form, slot
                visit(child, child_form, num)
            elif child.tag == "MODULE":
                module, card = _text(child, "TYPE"), _text(child, "MODEL")
                if len(child.findall("TYPE")) > 1 or len(child.findall("MODEL")) > 1:
                    invalid("ambiguous MODULE type or model")
                seen = {}
                for port in child.findall("PORT"):
                    ptype = _text(port, "TYPE")
                    if len(port.findall("TYPE")) != 1:
                        invalid(f"missing or ambiguous PORT/TYPE on {card or model}")
                    # HWIC-8A stores a single physical octal connector, with
                    # an empty TYPE, for eight individually cabled lines.
                    if card == "HWIC-8A" and form == "wic" and not ptype:
                        if len(child.findall("PORT")) != 1 or f"async0/{slot}/0" in ports:
                            invalid(f"ambiguous HWIC-8A connector in slot {slot}")
                        for n in range(8):
                            ports[f"async0/{slot}/{n}"] = {
                                "type": ptype, "module": module, "model": card}
                        continue
                    if not ptype:
                        invalid(f"empty PORT/TYPE on {card or model}")
                    prefix = PORT_TYPE_PREFIX.get(ptype)
                    if prefix is None:
                        continue
                    n = seen.get(prefix, first)
                    seen[prefix] = n + 1
                    if card in {"C3650-BUILTIN", "C3650-SFP-BUILTIN"}:
                        bank = 1 if card == "C3650-SFP-BUILTIN" else 0
                        name = f"{prefix}1/{bank}/{n}"
                    elif form == "wic":
                        name = f"{prefix}0/{slot}/{n}"
                    elif form == "three":
                        name = f"{prefix}{slot}/0/{n}"
                    else:
                        name = f"{prefix}{slot}/{n}"
                    if name in ports:
                        invalid(f"multiple module ports map to {name}")
                    ports[name] = {"type": ptype, "module": module, "model": card,
                                   "port_index": physical_index[port]}
                visit(child, form, slot)

    try:
        visit(engine, "two", 0)
    except RecursionError as exc:
        raise TopologyError("invalid-port-table", "excessive slot nesting", subject) from exc
    if not ports and kind.lower() != "hub":
        invalid(f"no identifiable module ports on {model}")
    info["derivable"] = bool(ports)
    return info


def parse_port_table(xml: bytes | ET.Element) -> list[dict]:
    """One slot-derived interface map per device, in DEVICE order."""
    return [_port_table(dev, i) for i, dev in enumerate(_members(xml, "DEVICES", "DEVICE"))]


def _validate_devices(devices):
    for i, dev in enumerate(devices):
        subject = f"device#{i}"
        engine = _one(dev, "ENGINE", subject)
        for tag in ("TYPE", "NAME"):
            field = _one(engine, tag, subject)
            if not (field.text or "").strip() or len(field):
                raise TopologyError("invalid-device", f"invalid ENGINE/{tag}", subject)
        if len(engine.findall("SAVE_REF_ID")) > 1:
            raise TopologyError("duplicate-save-ref-id", "multiple ENGINE/SAVE_REF_ID tags", subject)
        for tag in ("POWER", "RUNNINGCONFIG", "STARTUPCONFIG"):
            if len(engine.findall(tag)) > 1:
                raise TopologyError("invalid-device", f"ambiguous ENGINE/{tag}", subject)
        ref = engine.find("SAVE_REF_ID")
        if ref is not None and (len(ref) or (ref.text or "") != _text(engine, "SAVE_REF_ID")):
            raise TopologyError("invalid-save-ref-id", "invalid ENGINE/SAVE_REF_ID", subject)
        if not _text(dev, "WORKSPACE/PHYSICAL"):
            raise TopologyError("no-physical-workspace", "missing WORKSPACE/PHYSICAL path", subject)


def _validate_links(links) -> dict[int, tuple[str, str]]:
    dce = {}
    for i, link in enumerate(links):
        subject = f"cable#{i}"
        cable = _one(link, "CABLE", subject, "invalid-cable")
        fields = [f for f in cable if f.tag in {"FROM", "TO", "PORT"}]
        if [f.tag for f in fields] != ["FROM", "PORT", "TO", "PORT"]:
            raise TopologyError("invalid-cable", "expected FROM, PORT, TO, PORT in order", subject)
        for field in fields:
            text = field.text or ""
            if len(field) or not text or text.strip() != text:
                raise TopologyError("invalid-cable", f"invalid CABLE/{field.tag}", subject)
        medium = (_one(link, "TYPE", subject, "invalid-cable").text or "").strip()
        kind = _text(cable, "TYPE")
        if len(cable.findall("TYPE")) > 1:
            raise TopologyError("invalid-cable", "ambiguous CABLE/TYPE", subject)
        if (not medium or (medium == "eCopper" and not kind)
                or (kind in COPPER_CABLE_TYPES and medium != "eCopper")
                or (medium == "eSerial" and kind == "eCopper")):
            raise TopologyError("invalid-cable", f"invalid medium {medium!r} / cable {kind!r}", subject)
        # PT 5.2 through 9.x store the clocking end on the serial CABLE,
        # without an inner TYPE. Octal management cables have no DCE end.
        if medium == "eSerial":
            dev = _one(cable, "DCEDEV", subject, "invalid-dce")
            port = _one(cable, "DCEPORT", subject, "invalid-dce")
            for node in (dev, port):
                if len(node) or not node.text or node.text.strip() != node.text:
                    raise TopologyError("invalid-dce", f"invalid CABLE/{node.tag}", subject)
            dce[i] = dev.text, port.text
        elif cable.find("DCEDEV") is not None or cable.find("DCEPORT") is not None:
            raise TopologyError("invalid-dce", f"unexpected DCEDEV/DCEPORT on {medium}", subject)
    return dce


def parse_topology(xml: bytes | ET.Element) -> Topology:
    """Validate the document shape before assigning any link or device index."""
    root = _root(xml)
    if root.tag != "PACKETTRACER5":
        raise TopologyError("invalid-root", f"expected PACKETTRACER5, found {root.tag!r}")
    version = (_one(root, "VERSION").text or "").strip()
    if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,10}){1,3}", version):
        raise TopologyError("invalid-version", f"invalid Packet Tracer version {version!r}")
    network = _one(root, "NETWORK")
    devices = _one(network, "DEVICES")
    links = _one(network, "LINKS")
    if not len(devices):
        raise TopologyError("no-devices", "NETWORK/DEVICES contains no DEVICE")
    for group, tag in ((devices, "DEVICE"), (links, "LINK")):
        if any(child.tag != tag for child in group) or len(group) != sum(1 for _ in root.iter(tag)):
            raise TopologyError("invalid-structure", f"ambiguous {group.tag}/{tag} layout")
    physical = _one(root, "PHYSICALWORKSPACE", code="no-physical-workspace")
    if not len(physical):
        raise TopologyError("no-physical-workspace", "empty PHYSICALWORKSPACE")
    _validate_devices(devices)
    dce = _validate_links(links)
    parsed = parse_devices(devices)
    tables = parse_port_table(devices)
    if len(tables) != len(parsed):
        raise TopologyError("invalid-port-table", f"{len(tables)} tables for {len(parsed)} devices")
    return Topology(version, parsed, parse_cables(links), tables, dce)
