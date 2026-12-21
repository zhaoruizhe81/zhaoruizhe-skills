"""Targeted regressions for topology reading, link resolution and IOS lint."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

import pkt_lint as L
import pkt_surgery as P
import pkt_topology as T
from test_guard import codes, three_cards


# A 10BASE-T router card wired to a host. Keep the in-memory fixture small so
# individual malformed fields can be varied independently of pkt_core's writer.
_LINK = (b'<LINK><TYPE>eCopper</TYPE><CABLE><FROM>save-ref-id:10</FROM>'
         b'<PORT>Ethernet0/0/0</PORT><TO>save-ref-id:11</TO><PORT>FastEthernet0</PORT>'
         b'<GEO_VIEW_COLOR>#000000</GEO_VIEW_COLOR><TYPE>eStraightThrough</TYPE></CABLE></LINK>')
_XML = (b'<PACKETTRACER5><VERSION>9.0.1.0858</VERSION><NETWORK><DEVICES>'
        b'<DEVICE><ENGINE><TYPE model="2811" customModel="Branch">Router</TYPE>'
        b'<NAME translate="true">R&#38;D</NAME><SAVE_REF_ID>save-ref-id:10</SAVE_REF_ID>'
        b'<MODULE><TYPE>eNonRemovableModule</TYPE><PORT><TYPE>eCopperFastEthernet</TYPE>'
        b'<POWER>false</POWER></PORT><SLOT><TYPE>eInterfaceCard</TYPE><MODULE>'
        b'<TYPE>eInterfaceCard</TYPE><MODEL>WIC-1ENET</MODEL><PORT><TYPE>eCopperEthernet</TYPE>'
        b'</PORT></MODULE></SLOT></MODULE><POWER>true</POWER>'
        b'<RUNNINGCONFIG><LINE>interface Eth0/0/0</LINE><LINE> description A &amp; B</LINE>'
        b'</RUNNINGCONFIG><STARTUPCONFIG/></ENGINE><WORKSPACE><LOGICAL><DEV_ADDR>42</DEV_ADDR>'
        b'</LOGICAL><PHYSICAL>Rack,R&amp;D</PHYSICAL></WORKSPACE></DEVICE>'
        b'<DEVICE><ENGINE><TYPE model="PC-PT" customModel="">Pc</TYPE><NAME>Host</NAME>'
        b'<SAVE_REF_ID>save-ref-id:11</SAVE_REF_ID><GATEWAY>10.0.0.1</GATEWAY>'
        b'<PORT_DATA_ENTRY><PORT>FastEthernet0</PORT></PORT_DATA_ENTRY>'
        b'<MODULE><TYPE>ePtHostModule</TYPE><PORT><TYPE>eCopperFastEthernet</TYPE>'
        b'<PORT_GATEWAY>10.0.0.1</PORT_GATEWAY><IP>10.0.0.2</IP><SUBNET>255.255.255.0</SUBNET>'
        b'</PORT></MODULE></ENGINE><WORKSPACE><PHYSICAL>Rack,Host</PHYSICAL></WORKSPACE></DEVICE>'
        b'</DEVICES><LINKS>' + _LINK + b'</LINKS></NETWORK>'
        b'<PHYSICALWORKSPACE><NODE/></PHYSICALWORKSPACE></PACKETTRACER5>')


def test_decoded_fields_and_port_scope(tmp):
    topology = T.parse_topology(_XML)
    router, host = topology.devices
    assert router["name"] == "R&D" and router["powered"]
    assert (router["kind"], router["model"], router["dev_addr"]) == ("Router", "Branch", "42")
    assert router["config"][-1] == " description A & B"
    assert router["startup"] == [] and host["startup"] is None
    assert host["model"] == "PC-PT" and len(host["ports"]) == 1
    assert topology.tables[0]["ports"]["ethernet0/0/0"]["model"] == "WIC-1ENET"
    assert L.parse_devices(_XML) == topology.devices == T.parse_devices(_XML)
    assert L.parse_cables(_XML) == topology.cables == T.parse_cables(_LINK)
    assert L.parse_port_table(_XML) == topology.tables
    assert L.LINK_RE.findall(_XML) == [_LINK]
    assert not codes(L.check(_XML), "gateway-mismatch")
    bad = _XML.replace(b"<GATEWAY>10.0.0.1", b"<GATEWAY>10.0.0.9")
    assert codes(L.check(bad), "gateway-mismatch")[0]["subject"] == "Host"


def test_fail_closed_on_invalid_document_and_tables(tmp):
    valid = _XML.replace(b"eStraightThrough", b"eCrossOver")
    assert L.check(valid)["ok"]
    for xml, code in (
        (valid[:-1], "invalid-xml"),
        (b'<?xml version="1.0" encoding="NO_SUCH_ENCODING"?><foo/>', "invalid-xml"),
        (b"<other><PHYSICAL>x</PHYSICAL></other>", "invalid-root"),
        (valid.replace(b"9.0.1.0858", b"9.x"), "invalid-version"),
        (valid.replace(b"NETWORK", b"OTHER"), "invalid-structure"),
        (valid.replace(b"LINKS", b"WIRES"), "invalid-structure"),
        (valid.replace(b"<DEVICES>", b"<DEVICES/><DEVICES>"), "invalid-structure"),
        (valid.replace(b"<DEVICES>", b"<DEVICES/><OTHER>").replace(b"</DEVICES>", b"</OTHER>"),
         "no-devices"),
        (valid.replace(b"<NODE/>", b""), "no-physical-workspace"),
        (valid.replace(b"PHYSICALWORKSPACE", b"OTHER"), "no-physical-workspace"),
        (valid.replace(b"<PHYSICAL>Rack,Host</PHYSICAL>", b""), "no-physical-workspace"),
        (valid.replace(b"<NAME>Host</NAME>", b"<NAME/>"), "invalid-device"),
        (valid.replace(b"<FROM>", b"<FROM>1</FROM><FROM>"), "invalid-cable"),
        (valid.replace(b"<TO>", b"<PORT>wrong</PORT><TO>"), "invalid-cable"),
        (valid.replace(b"<PORT>Ethernet0/0/0</PORT>", b"<PORT/>"), "invalid-cable"),
        (valid.replace(b"eInterfaceCard", b"unknown", 1), "invalid-port-table"),
        (valid.replace(b"<TYPE>eCopperEthernet</TYPE>", b""), "invalid-port-table"),
        (valid.replace(b"<SLOT>", b"<MODULE><PORT><TYPE>eCopperFastEthernet</TYPE></PORT>"
                       b"</MODULE><SLOT>"), "invalid-port-table"),
    ):
        report = L.check(xml)
        assert not report["ok"] and report["errors"] and codes(report, code), (code, report)
        assert set(report) == {"ok", "devices", "cables", "errors", "warnings", "issues"}
        assert L.render(report, "broken.pkt").startswith("FAIL")
    with patch.object(T, "parse_port_table", return_value=[]):
        assert codes(L.check(valid), "invalid-port-table")
    try:
        T.parse_port_table(valid[:-1])
    except T.TopologyError as exc:
        assert exc.code == "invalid-xml" and isinstance(exc.__cause__, ET.ParseError)
    else:
        raise AssertionError("malformed XML silently returned an empty port table")


def test_versioned_references_and_repairs(tmp):
    indexed = _XML.replace(b"<FROM>save-ref-id:10", b"<FROM>0").replace(b"<TO>save-ref-id:11", b"<TO>1")
    no_ids = indexed.replace(b"<SAVE_REF_ID>save-ref-id:10</SAVE_REF_ID>", b"").replace(
        b"<SAVE_REF_ID>save-ref-id:11</SAVE_REF_ID>", b"")
    mixed = _XML.replace(b"<FROM>save-ref-id:10", b"<FROM>0")
    for version, source in ((b"9.0.1", _XML), (b"8.2", _XML), (b"7.3", mixed), (b"7.2", _XML),
                            (b"7.1", _XML), (b"6.2", no_ids), (b"5.4", no_ids)):
        xml = source.replace(b"9.0.1.0858", version)
        issues = L.check(xml)
        assert issues["errors"] == 1 and codes(issues, "mdix-straight"), (version, issues)
        repaired, fixes = P.fix_mdix(xml)
        assert len(fixes) == 1 and fixes[0]["name"] == "R&D"
        assert L.check(repaired)["ok"] and P.fix_mdix(repaired) == (repaired, [])
    for source, code in (
        (indexed, "dangling-endpoint"), (no_ids, "missing-save-ref-id"),
        (mixed.replace(b"9.0.1.0858", b"8.2.0.0162"), "dangling-endpoint"),
        (_XML.replace(b"9.0.1.0858", b"6.2"), "dangling-endpoint"),
        (_XML.replace(b"<FROM>save-ref-id:10", b"<FROM>R&amp;D"), "dangling-endpoint"),
        (_XML.replace(b"<TO>save-ref-id:11", b"<TO>save-ref-id:999"), "dangling-endpoint"),
        (_XML.replace(b"save-ref-id:11", b"save-ref-id:10"), "duplicate-save-ref-id"),
        (_XML.replace(b"save-ref-id:10", b"save-ref-id:abc"), "invalid-save-ref-id"),
        (_XML.replace(b"<NAME>Host", b"<NAME>R&amp;D"), "duplicate-device-name"),
        (_XML.replace(_LINK, _LINK + _LINK), "duplicate-endpoint"),
        (_XML.replace(b"Ethernet0/0/0", b"Ethernet0/9/0"), "no-such-port"),
    ):
        report = L.check(source)
        assert not report["ok"] and codes(report, code), (code, report)
        assert not codes(report, "mdix-straight") and P.fix_mdix(source) == (source, [])
    typo = _XML.replace(b"FastEthernet0</PORT>", b"FastEthernet999</PORT>")
    assert P.fix_mdix(typo) == (typo, [])


def test_ambiguous_ends_excluded_from_independent_repairs(tmp):
    xml = three_cards(tmp)
    links = L.LINK_RE.findall(xml)
    # Two cables occupy one card. A separate, valid third cable can still be fixed.
    malformed = xml.replace(b"<PORT>Ethernet0/1/0</PORT>", b"<PORT>Ethernet0/0/0</PORT>")
    report = L.check(malformed)
    assert codes(report, "duplicate-endpoint")
    assert [x["subject"] for x in codes(report, "mdix-straight")] == ["Router2 Ethernet0/2/0"]
    fixed, fixes = P.fix_mdix(malformed)
    assert [f["cable"] for f in fixes] == [2]
    assert L.LINK_RE.findall(fixed)[:2] == L.LINK_RE.findall(malformed)[:2]
    assert L.LINK_RE.findall(fixed)[2] != links[2]


def test_special_ports_keep_ordinary_interfaces_strict(tmp):
    octal = (_XML.replace(b"WIC-1ENET", b"HWIC-8A").replace(b"eCopperEthernet", b"")
             .replace(b"Ethernet0/0/0", b"Async0/0/7").replace(b"FastEthernet0</PORT>", b"Auxiliary</PORT>")
             .replace(b"<TYPE>eCopper</TYPE>", b"<TYPE>eOctal</TYPE>")
             .replace(b"<TYPE>eStraightThrough</TYPE>", b""))
    assert L.check(octal)["ok"] and not codes(L.check(octal), "no-interface-block")
    assert codes(L.check(octal.replace(b"Async0/0/7", b"Async0/0/8")), "no-such-port")
    for name in (b"Console", b"Auxiliary"):
        assert L.check(octal.replace(b"Async0/0/7", name))["ok"]
    phone = (_XML.replace(b'"PC-PT"', b'"7960"').replace(b">Pc</TYPE>", b">IpPhone</TYPE>")
             .replace(b"FastEthernet0</PORT>", b"Switch</PORT>"))
    assert L.check(phone)["ok"] and not T.parse_port_table(phone)[1]["derivable"]
    bad = phone.replace(b"Ethernet0/0/0", b"FastEthernet0/99")
    assert codes(L.check(bad), "no-such-port")[0]["subject"] == "R&D FastEthernet0/99"


def _serial_lab():
    # Both routers own both serial ports. A stale DCEPORT can name a perfectly
    # valid interface, even one used at the opposite end of the same cable.
    root = ET.fromstring(_XML)
    devices = root.find("NETWORK/DEVICES")
    devices.remove(devices[1])
    engine = devices[0].find("ENGINE")
    module = engine.find("MODULE/SLOT/MODULE")
    module.find("MODEL").text = "WIC-2T"
    module.find("PORT/TYPE").text = "eSmartSerial"
    ET.SubElement(ET.SubElement(module, "PORT"), "TYPE").text = "eSmartSerial"
    for tag in ("RUNNINGCONFIG", "STARTUPCONFIG"):
        config = engine.find(tag)
        config.clear()
        for port in ("Serial0/0/0", "Serial0/0/1"):
            ET.SubElement(config, "LINE").text = "interface " + port
    peer = ET.fromstring(ET.tostring(devices[0]))
    peer.find("ENGINE/NAME").text = "Peer"
    peer.find("ENGINE/SAVE_REF_ID").text = "save-ref-id:11"
    devices.append(peer)
    link = root.find("NETWORK/LINKS/LINK")
    link.find("TYPE").text = "eSerial"
    cable = link.find("CABLE")
    cable.remove(cable.find("TYPE"))
    for field in cable.findall("PORT"):
        field.text = "Serial0/0/0"
    ET.SubElement(cable, "DCEDEV").text = "save-ref-id:10"
    ET.SubElement(cable, "DCEPORT").text = "Serial0/0/0"
    return ET.tostring(root)


def test_serial_dce_matches_one_complete_endpoint(tmp):
    raw = _serial_lab()
    assert L.check(raw, strict=True)["ok"]
    moved = raw.replace(b"<PORT>Serial0/0/0", b"<PORT>Serial0/0/1", 1)
    fixed = moved.replace(b"<DCEPORT>Serial0/0/0", b"<DCEPORT>Serial0/0/1")
    other_end = moved.replace(b"<DCEDEV>save-ref-id:10", b"<DCEDEV>save-ref-id:11")
    for xml in (fixed, other_end):
        assert L.check(xml, strict=True)["ok"], L.check(xml)
    for xml in (moved, raw.replace(b"<DCEDEV>save-ref-id:10", b"<DCEDEV>0"),
                raw.replace(b"<DCEDEV>save-ref-id:10", b"<DCEDEV>Peer"),
                raw.replace(b"<DCEDEV>save-ref-id:10", b"<DCEDEV>save-ref-id:99")):
        report = L.check(xml)
        hit, = codes(report, "dce-endpoint-mismatch")
        assert not report["ok"] and hit["severity"] == "error" and "DCEPORT" in hit["detail"]
    # A transitional file can refer to the same device by index and ID.
    mixed = fixed.replace(b"9.0.1.0858", b"7.3.0").replace(b"<DCEDEV>save-ref-id:10", b"<DCEDEV>0")
    topology = T.parse_topology(mixed)
    issues = []
    refs = T.device_references(topology, issues)
    assert not issues and refs["0"] is refs["save-ref-id:10"] is topology.devices[0]
    ambiguous = mixed.replace(b"save-ref-id:11", b"save-ref-id:10")
    assert T.device_references(T.parse_topology(ambiguous), issues) == {}
    assert issues == codes(L.check(ambiguous), "duplicate-save-ref-id") and len(issues) == 2
    assert L.check(mixed, strict=True)["ok"]
    legacy = (mixed.replace(b"7.3.0", b"5.2.0.0068")
              .replace(b"<SAVE_REF_ID>save-ref-id:10</SAVE_REF_ID>", b"")
              .replace(b"<SAVE_REF_ID>save-ref-id:11</SAVE_REF_ID>", b"")
              .replace(b"<FROM>save-ref-id:10", b"<FROM>0").replace(b"<TO>save-ref-id:11", b"<TO>1"))
    assert L.check(legacy, strict=True)["ok"], L.check(legacy)
    assert codes(L.check(legacy.replace(b"<DCEDEV>0", b"<DCEDEV>1")), "dce-endpoint-mismatch")


def test_serial_requires_a_single_dce_pair_and_rejects_copper_types(tmp):
    raw = _serial_lab()
    dev = b"<DCEDEV>save-ref-id:10</DCEDEV>"
    port = b"<DCEPORT>Serial0/0/0</DCEPORT>"
    for pair in (dev, port, b"", dev + port + port, dev + dev + port, dev + b"<DCEPORT/>",
                 b"<DCEDEV> </DCEDEV>" + port):
        report = L.check(raw.replace(dev + port, pair))
        assert not report["ok"] and codes(report, "invalid-dce"), (pair, report)
    for kind in (b"eCrossOver", b"eStraightThrough", b"eRollOver"):
        report = L.check(raw.replace(b"</CABLE>", b"<TYPE>" + kind + b"</TYPE></CABLE>"))
        assert not report["ok"] and codes(report, "invalid-cable"), (kind, report)
    copper = _XML.replace(b"eStraightThrough", b"eCrossOver")
    assert L.check(copper)["ok"]
    assert codes(L.check(copper.replace(b"</CABLE>", dev + port + b"</CABLE>")), "invalid-dce")


def test_empty_ios_configs_fail_only_for_relevant_devices(tmp):
    healthy = P.set_running_config(_XML.replace(b"eStraightThrough", b"eCrossOver"),
                                   "R&D", ["interface Eth0/0/0", " no shutdown"])
    assert L.check(healthy, strict=True)["ok"]
    for contents in (b"", b"<LINE/>", b"<LINE>  </LINE><LINE>\t</LINE>", b"<LINE>!</LINE>"):
        for tag, code in (("RUNNINGCONFIG", "no-interface-block"), ("STARTUPCONFIG", "startup-empty")):
            root = ET.fromstring(healthy)
            config = root.find(f"NETWORK/DEVICES/DEVICE/ENGINE/{tag}")
            config.clear()
            config.extend(ET.fromstring(b"<LINES>" + contents + b"</LINES>"))
            report = L.check(ET.tostring(root), strict=True)
            hit, = codes(report, code)
            assert not report["ok"] and hit["subject"].startswith("R&D"), (tag, report)
    root = ET.fromstring(healthy)
    engine = root.find("NETWORK/DEVICES/DEVICE/ENGINE")
    engine.remove(engine.find("RUNNINGCONFIG"))
    assert codes(L.check(ET.tostring(root)), "no-interface-block")
    for kind in ("WirelessRouter", "WirelessRouterNewGeneration", "Server", "IpPhone", "Pc"):
        engine.find("TYPE").text = kind
        assert L.check(ET.tostring(root), strict=True)["ok"], kind
    engine.find("TYPE").text = "Router"
    root.find("NETWORK/LINKS").clear()
    assert L.check(ET.tostring(root), strict=True)["ok"]


def test_matching_interface_outside_ios_kinds(tmp):
    raw = _XML.replace(b">Router</TYPE>", b">Firewall</TYPE>")
    bad = P.set_running_config(raw, "R&D", ["int Eth0/0/0", " shutdown", " speed 100"])
    report = L.check(bad, strict=True)
    assert not report["ok"] and {i["code"] for i in report["issues"]} == {"shutdown", "speed-duplex-preset"}
    for port in (b"Ethernet0/0/1", b"Console"):
        other = bad.replace(b"<PORT>Ethernet0/0/0</PORT>", b"<PORT>" + port + b"</PORT>")
        if port == b"Console":
            other = other.replace(b"int Eth0/0/0", b"int Console")
        assert L.check(other, strict=True)["ok"], L.check(other)


def test_ios_blocks_final_state_and_wired_scope(tmp):
    lines = ["interface Ethernet 0/0/0", " shutdown", " speed 100", " duplex full", "!",
             "interface Fa0/0", " speed 1000", " duplex half", "exit",
             "int Eth0/0/0", " no shut", " speed auto", " no duplex", "router ospf 1",
             " shutdown", " speed 100", "line vty 0 4", " duplex full"]
    good = P.set_running_config(_XML, "R&D", lines)
    report = L.check(good)
    for code in ("shutdown", "no-interface-block", "speed-duplex-preset"):
        assert not codes(report, code), (code, report)
    bad = P.set_running_config(good, "R&D", lines + ["interface et0/0/0", " duplex half", " speed 10"])
    hit, = codes(L.check(bad), "speed-duplex-preset")
    assert hit["subject"] == "R&D Ethernet0/0/0" and "duplex half" in hit["detail"]
    assert "speed 10" in hit["detail"] and "running-config" in hit["detail"]
    # An innocuous device label must not opt a real router out of IOS checks.
    alias = bad.replace(b'customModel="Branch"', b'customModel="PC-PT"')
    assert codes(L.check(alias), "speed-duplex-preset") == [hit]
    for reset in ([" no speed", " duplex auto"], [" default duplex", " default speed"]):
        reset_xml = P.set_running_config(bad, "R&D", T.parse_devices(bad)[0]["config"] + reset)
        assert not codes(L.check(reset_xml), "speed-duplex-preset")
    for block_end in ("!", " exit", "end", "router rip", "line con 0", "vlan 12"):
        state = L.parse_interfaces(["int Fa0/1", block_end, "shutdown", "speed 100"])["fastethernet0/1"]
        assert not state["shutdown"] and not state["speed"], (block_end, state)


def test_check_reads_xml_and_each_ios_config_once(tmp):
    xml = three_cards(tmp)
    with (patch.object(T.ET, "fromstring", wraps=ET.fromstring) as read_xml,
          patch.object(L, "parse_interfaces", wraps=L.parse_interfaces) as parse_ios):
        report = L.check(xml)
    assert report["cables"] == 3 and len(codes(report, "mdix-straight")) == 3
    assert read_xml.call_count == 1 and parse_ios.call_count == 1


def _address_lab():
    # PT stores the WIC before the onboard port here. The slot walker visits
    # onboard ports first, so pairing these two lists by position is wrong.
    onboard = b'<PORT><TYPE>eCopperFastEthernet</TYPE><POWER>false</POWER></PORT>'
    duplicate = onboard.replace(b'</PORT>', b'<IP>10.0.0.2</IP></PORT>')
    return (_XML.replace(onboard, b'').replace(b'</SLOT>', b'</SLOT>' + duplicate)
            .replace(b'eStraightThrough', b'eCrossOver'))


def test_router_ip_only_overrides_the_named_physical_port(tmp):
    raw = _address_lab()
    assert [p["ip"] for p in T.parse_devices(raw)[0]["ports"]] == ["", "10.0.0.2"]
    for lines in ([], ["hostname Edge"], ["interface Fa0/0"], ["int Fa0/0", " shutdown"],
                  ["int Eth0/0/0", " no ip address"], ["int Fa0/0", " ip address 192.0.2.1"],
                  ["int Fa0/0", " ip address 192.0.2.1 255.255"],
                  ["int Fa0/0", " ip address 192.0.2.1 255.0.255.0"]):
        xml = P.set_running_config(raw, "R&D", lines)
        hit, = codes(L.check(xml), "duplicate-ip")
        assert "10.0.0.2" in hit["detail"] and "R&D" in hit["detail"], (lines, hit)
    for cmd in ("no ip address", "ip address 192.0.2.1 255.255.255.0", "ip address dhcp"):
        xml = P.set_running_config(raw, "R&D", ["int Fa0/0", cmd, " shutdown"])
        assert not codes(L.check(xml), "duplicate-ip"), cmd
    # A port unknown to the slot walker retains its physical address.
    unknown = raw.replace(b"eCopperFastEthernet", b"vendorPort", 1)
    assert codes(L.check(P.set_running_config(unknown, "R&D", ["int Fa0/0", "no ip address"])),
                 "duplicate-ip")


def test_router_static_ip_final_state_and_non_ios_peer(tmp):
    raw = _address_lab().replace(b"<IP>10.0.0.2</IP>", b"<IP>192.0.2.9</IP>", 1)
    assert not codes(L.check(raw), "duplicate-ip")
    lines = ["interface FastEthernet0/0", " no ip address", " shutdown",
             "interface Ethernet0/0/0", " ip address 192.0.2.1 255.255.255.0",
             "int Eth0/0/0", " ip address 10.0.0.2 255.255.255.0", "!",
             "interface Ethernet0/0/0", " no shutdown"]
    conflict = P.set_running_config(raw, "R&D", lines)
    report = L.check(conflict, strict=True)
    hit, = codes(report, "duplicate-ip")
    assert not report["ok"] and hit["subject"] == "Host port#0" and "10.0.0.2" in hit["detail"]
    for cmd in ("no ip address", "ip address 192.0.2.1 255.255.255.0"):
        corrected = P.set_running_config(raw, "R&D", lines + [cmd])
        assert L.check(corrected, strict=True)["ok"], L.check(corrected)
    same_router = P.set_running_config(raw, "R&D", lines + ["ip address 192.0.2.1 255.255.255.0",
                                        "int Fa0/0", "ip address 192.0.2.1 255.255.255.0"])
    hit, = codes(L.check(same_router), "duplicate-ip")
    assert "192.0.2.1" in hit["detail"] and "R&D" in hit["subject"]


def test_configs_preflight_protects_collisions_and_existing_files(tmp):
    out = Path(tmp) / "cfgs"
    raw = _XML.replace(b"<NAME>Host</NAME>", b"<NAME>Host</NAME><RUNNINGCONFIG>"
                        b"<LINE>hostname Host</LINE></RUNNINGCONFIG>")

    def export(xml):
        err = io.StringIO()
        with patch.object(L, "load_xml", return_value=xml), contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(io.StringIO()):
            status = L.main(["configs", "source.pkt", "-o", str(out)])
        return status, err.getvalue()

    for first, second in (("A/B", "A:B"), ("R1", "r1"), ("é", "e\u0301")):
        xml = raw.replace(b"R&#38;D", first.encode()).replace(b"<NAME>Host", b"<NAME>" + second.encode())
        status, err = export(xml)
        assert status == 1 and "collision" in err and "device#0" in err and "device#1" in err, err
        assert not list(out.glob("*.cfg"))
    out.mkdir(exist_ok=True)
    existing = out / "HOST.cfg"
    existing.write_text("keep me", encoding="utf-8")
    status, err = export(raw)
    assert status == 1 and "already exists" in err and existing.read_text(encoding="utf-8") == "keep me"
    assert not (out / "R_D.cfg").exists()
    status, err = export(_XML)
    assert status == 0, err
    assert (out / "R_D.cfg").read_text(encoding="utf-8") == "interface Eth0/0/0\n description A & B\n"


def test_lint_cli_rejects_invalid_container_and_dump_alias(tmp):
    path = Path(tmp) / "bad.pkt"
    path.write_bytes(b"broken")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert L.main(["check", str(path), "--json"]) == 1
    report = json.loads(out.getvalue())
    assert not report["ok"] and codes(report, "invalid-container"), report
    three_cards(tmp)
    source = Path(tmp) / "three_cards.pkt"
    alias = Path(tmp) / "out.json"
    alias.hardlink_to(source)
    before = source.read_bytes()
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert L.main(["dump", str(source), "-o", str(alias)]) == 1
    assert "same file" in err.getvalue() and source.read_bytes() == before
