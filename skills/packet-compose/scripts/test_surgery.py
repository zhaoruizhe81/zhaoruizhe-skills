"""Focused editor regressions. Each test receives an isolated temporary directory."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

import pkt_surgery as P
from test_guard import MASK, _host, _lab, _xml


def _raises(error, fn, *args):
    try:
        fn(*args)
    except error as exc:
        return exc
    raise AssertionError(f"{fn.__name__} accepted invalid input")


def _cli(*args, fail=False):
    argv = ["pkt_surgery.py", *map(str, args)]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        if fail:
            assert _raises(SystemExit, P.main, argv).code != 0
            assert err.getvalue() and "Traceback" not in err.getvalue()
            return err.getvalue()
        P.main(argv)
    return out.getvalue()


def test_dhcp_default_scope_and_explicit_server(tmp):
    lab = _lab()
    for i, (model, name) in enumerate((("PC-PT", "A"), ("Laptop-PT", "B"), ("Server-PT", "C"))):
        _host(lab, model, name, 100 * i, 70 + i)
    for i, model in enumerate(("2811", "Linksys-WRT300N", "2950-24")):
        lab.add_device(model, f"PC{i}", 100 * i, 100)
    raw = _xml(lab, tmp, "hosts.pkt")
    xml, names = P.set_dhcp_client(raw)
    assert names == ["A", "B"], names
    for name in ("C", "PC0", "PC1", "PC2"):
        assert P.block_of(xml, name) == P.block_of(raw, name), name
    assert P.set_dhcp_client(xml) == (xml, [])
    assert P.set_dhcp_client(raw, []) == (raw, [])
    for name in ("PC0", "PC1", "PC2", "absent"):
        _raises((ValueError, KeyError), P.set_dhcp_client, raw, ["A", name])
    server, names = P.set_dhcp_client(raw, ["C"])
    assert names == ["C"] and P.block_of(server, "A") == P.block_of(raw, "A")
    assert b"<PORT_DHCP_ENABLE>true</PORT_DHCP_ENABLE>" in P.block_of(server, "C")


def test_real_ports_only_and_static_after_dhcp(tmp):
    raw = (b'<DEVICE><ENGINE><TYPE model="PC-PT">Pc</TYPE><NAME>A</NAME>'
           b'<POWER>false</POWER><GATEWAY/><FULLDUPLEX>false</FULLDUPLEX>'
           b'<PORT_DATA_ENTRY><PORT>FastEthernet0</PORT><POWER>false</POWER></PORT_DATA_ENTRY>'
           b'<MODULE><PORT><ACL_IN_ID/><TYPE>eCopperFastEthernet</TYPE>'
           b'<POWER>false</POWER><FULLDUPLEX>false</FULLDUPLEX><IP>10.0.0.2</IP>'
           b'<SUBNET>255.0.0.0</SUBNET><PORT_GATEWAY>10.0.0.1</PORT_GATEWAY>'
           b'<PORT_DNS>10.0.0.4</PORT_DNS><PORT_DHCP_ENABLE>false</PORT_DHCP_ENABLE>'
           b'<VENDOR><POWER>false</POWER></VENDOR></PORT></MODULE></ENGINE></DEVICE>')
    before = b'<POWER>false</POWER><FULLDUPLEX>false</FULLDUPLEX>'
    fixed, names = P.normalize_ports(raw)
    assert names == ["A"] and fixed == raw.replace(before, before.replace(b"false", b"true"))
    assert P.normalize_ports(fixed) == (fixed, [])
    assert P.normalize_ports(raw, []) == (raw, [])
    dhcp, names = P.set_dhcp_client(raw)
    assert names == ["A"] and b"10.0.0." not in dhcp
    _raises(ValueError, P.set_dhcp_client, raw.replace(b"<NAME>A", b"<TYPE>Router</TYPE><NAME>A"))
    static = P.set_port_ip(dhcp, "A", "10.0.1.2", MASK, "10.0.1.1")
    eng = ET.fromstring(static).find("ENGINE")
    assert eng.findtext("GATEWAY") == eng.findtext("MODULE/PORT/PORT_GATEWAY") == "10.0.1.1"
    assert eng.findtext("MODULE/PORT/PORT_DHCP_ENABLE") == "false"
    assert eng.findtext("PORT_DATA_ENTRY/PORT") == "FastEthernet0"


def test_escaped_names_scoped_physical_edits(tmp):
    raw = (b'<PACKETTRACER5><NETWORK><DEVICES><DEVICE><ENGINE>'
           b'<TYPE model="2811" customModel="Alias">Router</TYPE><NAME translate="true">A&#38;B</NAME>'
           b'<SYS_NAME>A&amp;B</SYS_NAME><VENDOR><NAME translate="true">A&amp;B</NAME></VENDOR>'
           b'</ENGINE><WORKSPACE><PHYSICAL translate="true">Rack,A&amp;B</PHYSICAL>'
           b'<LOGICAL><X>3</X><Y>4</Y></LOGICAL><PHYSICAL_CPUR><X>3</X></PHYSICAL_CPUR>'
           b'</WORKSPACE></DEVICE></DEVICES></NETWORK><PHYSICALWORKSPACE><NODE>'
           b'<NAME>A&amp;B</NAME><CHILDREN><NODE><NAME>A&amp;B</NAME></NODE>'
           b'<NODE><NAME>Keep</NAME></NODE></CHILDREN></NODE></PHYSICALWORKSPACE></PACKETTRACER5>')
    assert P.devices(raw)[0]["model"] == "Alias"
    name = r'研发 & <二> "\1\g<2>"'
    renamed = P.rename_device(raw, "A&B", name)
    moved = P.move(renamed, {name: (12, 15)})
    tree = ET.fromstring(moved)
    assert tree.findtext(".//ENGINE/NAME") == tree.findtext(".//SYS_NAME") == name
    assert tree.findtext(".//PHYSICAL") == "Rack," + name
    assert tree.findtext(".//VENDOR/NAME") == "A&B"
    assert tree.findtext(".//LOGICAL/X") == "12" and tree.findtext(".//PHYSICAL_CPUR/X") == "3"
    assert tree.findtext(".//CHILDREN/NODE/NAME") == name
    deleted = ET.fromstring(P.delete_device(moved, name))
    assert [n.text for n in deleted.iter("NAME")] == ["A&B", "Keep"]
    duplicate = raw.replace(b"</DEVICES>", P.block_of(raw, "A&B") + b"</DEVICES>")
    _raises(ValueError, P.rename_device, duplicate, "A&B", "other")
    _raises(ValueError, P.delete_device, duplicate, "A&B")


def test_startup_semantics_and_literal_config(tmp):
    lines = [r'hostname R&1', r'description <trunk> \1 \g<2> &amp; 中文', 'banner "x"\rline']
    raw = (b'<DEVICE><ENGINE><TYPE>Router</TYPE><NAME>R</NAME><RUNNINGCONFIG />'
           b'<STARTUPCONFIG><LINE>keep&#38;me</LINE></STARTUPCONFIG></ENGINE></DEVICE>')
    xml = P.set_running_config(raw, "R", lines, sync_startup=False)
    assert [x.text for x in ET.fromstring(xml).findall(".//RUNNINGCONFIG/LINE")] == lines
    assert b"<LINE>keep&#38;me</LINE>" in xml
    assert P.sync_startup(xml) == (xml, [])
    assert P.sync_startup(xml, [], overwrite=True) == (xml, [])
    forced, done = P.sync_startup(xml, overwrite=True)
    assert done == ["R"] and forced == P.set_running_config(raw, "R", lines)
    assert [x.text for x in ET.fromstring(forced).findall(".//STARTUPCONFIG/LINE")] == lines
    for empty in (b"<STARTUPCONFIG />", b"<STARTUPCONFIG></STARTUPCONFIG>", b""):
        source = raw.replace(b"<STARTUPCONFIG><LINE>keep&#38;me</LINE></STARTUPCONFIG>", empty)
        edited = P.set_running_config(source, "R", lines)
        assert (b"<STARTUPCONFIG>" in edited) == bool(empty)
        synced, done = P.sync_startup(edited)
        assert done == ([] if empty else ["R"])
        assert synced == forced and P.sync_startup(synced) == (synced, [])
    _raises(ValueError, P.set_running_config, raw, "R", ["invalid\x00"])


def test_startup_blank_lines_and_empty_running_config(tmp):
    template = (b'<DEVICE><ENGINE><TYPE>Router</TYPE><NAME>R</NAME>'
                b'<RUNNINGCONFIG>%s</RUNNINGCONFIG><STARTUPCONFIG>%s</STARTUPCONFIG>'
                b'</ENGINE></DEVICE>')
    running = b'\n <LINE/>\n <LINE>hostname R&#38;1</LINE>\n'
    saved = b'<LINE>hostname keep</LINE>'
    blanks = (b'<LINE/>', b'<LINE></LINE>', b'<LINE> \t\r\n </LINE>',
              b'\n <LINE />\n <LINE> &#32; </LINE>\n', b'<LINE> ! </LINE>',
              b'<LINE> EXIT </LINE><LINE>eNd</LINE>')
    for blank in blanks:
        assert P.sync_startup(template % (running, blank)) == (template % (running, running), ["R"])
        for startup in (saved, blank):
            xml = template % (blank, startup)
            assert P.sync_startup(xml, overwrite=True) == (xml, [])
        missing = template.replace(b'<STARTUPCONFIG>%s</STARTUPCONFIG>', b'') % blank
        assert P.sync_startup(missing) == (missing, [])
    for content in (saved, b'<VENDOR/>', b'raw configuration', b'<LINE>!<VENDOR/></LINE>',
                    b'raw text<LINE>! note</LINE>', b'<LINE>! note</LINE>tail'):
        xml = template % (running, blanks[0] + content)
        assert P.sync_startup(xml) == (xml, [])
        if content != saved:
            assert P.sync_startup(xml, overwrite=True) == (xml, [])


def test_startup_comments_and_strict_autofix(tmp):
    import pkt_lint as lint

    lab = _lab()
    lab.add_device("2811", "R", 100, 100, ios_config=["hostname R"])
    raw = _xml(lab, tmp, "router.pkt")
    notes = ["  ! owner & team", "exit", " EnD "]
    no_commands = P.set_running_config(raw, "R", notes, sync_startup=False)
    assert lint.check(no_commands, strict=True)["ok"]
    assert P.sync_startup(no_commands) == (no_commands, [])
    saved = P.sync_startup(raw)[0]
    protected = P.set_running_config(saved, "R", notes, sync_startup=False)
    assert P.sync_startup(protected, overwrite=True) == (protected, [])

    source = P.set_running_config(raw, "R", notes)
    source = P.set_running_config(source, "R", ["hostname R"], sync_startup=False)
    source = source.replace(b"owner &amp; team", b"owner &#38; team")
    before = lint.check(source, strict=True)
    assert not before["ok"] and [i["code"] for i in before["issues"]] == ["startup-empty"], before
    src, dst = Path(tmp) / "notes.pkt", Path(tmp) / "fixed.pkt"
    P.save(source, src, P.load(Path(tmp) / "router.pkt"))
    _cli("autofix", src, dst)
    fixed = P.load(dst).xml
    assert b"<LINE>  ! owner &#38; team</LINE>" in fixed
    lines = ET.fromstring(fixed).findall(".//STARTUPCONFIG/LINE")
    assert [line.text for line in lines] == [notes[0], "hostname R"]
    assert lint.check(fixed, strict=True)["ok"] and P.sync_startup(fixed) == (fixed, [])


def test_link_roundtrip_mixed_legacy_templates(tmp):
    serial = (b'<LINK><TYPE>eSerial</TYPE><CABLE><FROM>00</FROM><PORT>Serial0</PORT>'
              b'<TO>1</TO><PORT>Serial1</PORT><DCEDEV>00</DCEDEV><DCEPORT>Serial0</DCEPORT>'
              b'<VENDOR a="1"><TYPE>untouched</TYPE></VENDOR></CABLE></LINK>')
    copper = (b'<LINK><TYPE>eCopper</TYPE><CABLE><FROM>1</FROM><PORT>A&#38;B</PORT>'
              b'<TO>2</TO><PORT>Fa1</PORT><FROM_PORT_MEM_ADDR>007</FROM_PORT_MEM_ADDR>'
              b'<GEO_VIEW_COLOR>#f7990d</GEO_VIEW_COLOR><TYPE>eCrossOver</TYPE></CABLE></LINK>')
    fiber = (b'<LINK><TYPE>eFiber</TYPE><CABLE><FROM>2</FROM><PORT>Gi0</PORT>'
             b'<TO>3</TO><PORT>Gi1</PORT><FUNCTIONAL>false</FUNCTIONAL>'
             b'<IS_MANAGED_IN_RACK_VIEW>true</IS_MANAGED_IN_RACK_VIEW><EXTRA/></CABLE></LINK>')
    raw = b'<LINKS>\r\n' + serial + b'<!-- keep -->' + copper + fiber + b'\n</LINKS>'
    rows = json.loads(json.dumps(P.dump_links(raw)))
    assert rows[0]["from"] == "00" and rows[1]["from_port"] == "A&B"
    assert rows[2]["link_type"] == "eFiber" and rows[2]["functional"] == "false"
    assert P.set_links(raw, rows) == raw
    rows[1]["to_port"] = r"X\1 & <2>"
    changed = P.set_links(raw, rows)
    assert changed == raw.replace(b"Fa1", rb"X\1 &amp; &lt;2&gt;")
    assert P.set_links(raw, [rows[2], rows[0]]) == (
        b'<LINKS>\r\n' + fiber + b'<!-- keep -->' + serial + b'\n</LINKS>')
    _raises(ValueError, P.set_links, raw, [rows[0], rows[0]])
    _raises(ValueError, P.set_links, raw, [dict(rows[0], link_type="eCopper")])
    _raises(ValueError, P.set_links, raw, [dict(rows[0], to_port="")])
    _raises(ValueError, P.dump_links, raw + raw)
    _raises(ValueError, P.dump_links, raw.replace(b"<TO>2", b"<TO>0</TO><TO>2"))
    _raises(ValueError, P.dump_links, raw.replace(b"<TO>2", b"<PORT>x</PORT><TO>2"))
    _raises(ValueError, P.dump_links, raw.replace(b"<PORT>Gi0</PORT>", b""))
    old = {k: rows[0][k] for k in ("from", "to", "from_port", "to_port")}
    _raises(ValueError, P.set_links, b"<LINKS>" + serial * 2 + b"</LINKS>", [old])
    created = P.set_links(b'<LINKS />', [dict(old, from_port="A&B", to_port="Fa0")])
    assert P.dump_links(created)[0]["from_port"] == "A&B" and b"FUNCTIONAL" not in created


def test_serial_dce_tracks_the_original_endpoint(tmp):
    lab = _lab()
    r5 = lab.add_device("2811", "Router5", 100, 100, install="WIC-2T")
    r1 = lab.add_device("1841", "Router1", 300, 100)
    lab.link(r5, "Serial0/0/0", r1, "Serial0/0/0", kind="serial", dce=r5, clock=64000)
    raw = _xml(lab, tmp, "serial.pkt")
    rows = json.loads(json.dumps(P.dump_links(raw)))
    assert P.set_links(raw, rows) == raw
    row, = rows
    assert row["dce_dev"] == row["from"] and row["dce_port"] == row["from_port"] == row["to_port"]
    row["from_port"] = "Serial0/0/1"
    edited = P.set_links(raw, rows)
    expected = raw.replace(b"<PORT>Serial0/0/0</PORT>", b"<PORT>Serial0/0/1</PORT>", 1)
    assert edited == expected.replace(b"<DCEPORT>Serial0/0/0</DCEPORT>", b"<DCEPORT>Serial0/0/1</DCEPORT>")
    assert row["dce_port"] == "Serial0/0/0"  # caller-owned JSON is not mutated
    row["from"] = "save-ref-id:42"
    changed, = P.dump_links(P.set_links(raw, rows))
    assert (changed["dce_dev"], changed["dce_port"]) == (row["from"], row["from_port"])

    legacy = (b'<LINKS><LINK><TYPE>eSerial</TYPE><CABLE><FROM>00</FROM><PORT>Serial0</PORT>'
              b'<TO>1</TO><PORT>Serial1</PORT><DCEDEV>1</DCEDEV><DCEPORT>Serial1</DCEPORT>'
              b'<VENDOR x="1"/></CABLE></LINK></LINKS>')
    old, = P.dump_links(legacy)
    assert P.set_links(legacy, [old]) == legacy
    edited = P.set_links(legacy, [dict(old, to="2", to_port="Serial2")])
    assert edited == legacy.replace(b">1<", b">2<").replace(b"Serial1", b"Serial2")
    assert P.set_links(legacy, [dict(old, from_port="Serial3")]) == legacy.replace(b"Serial0", b"Serial3")
    swapped = P.set_links(legacy, [dict(old, dce_dev="00", dce_port="Serial0")])
    assert b"<DCEDEV>00</DCEDEV><DCEPORT>Serial0</DCEPORT>" in swapped


def test_serial_dce_rejects_unproven_endpoint_edits(tmp):
    template = (b'<LINKS><LINK><TYPE>eSerial</TYPE><CABLE><FROM>0</FROM><PORT>Serial0</PORT>'
                b'<TO>1</TO><PORT>Serial1</PORT>%s</CABLE></LINK></LINKS>')
    pair = b'<DCEDEV>0</DCEDEV><DCEPORT>Serial0</DCEPORT>'
    valid = template % pair
    old, = P.dump_links(valid)
    for edits in ({"dce_dev": "1"}, {"dce_port": "Serial9"}, {"dce_port": ""},
                  {"to": "0", "to_port": "Serial0"}, {"from_port": "Serial3", "dce_port": "Serial4"}):
        _raises(ValueError, P.set_links, valid, [dict(old, **edits)])
    ambiguous = valid.replace(b"<TO>1</TO><PORT>Serial1", b"<TO>0</TO><PORT>Serial0")
    for xml in (ambiguous, template % b'', template % b'<DCEDEV>0</DCEDEV>',
                template % b'<DCEPORT>Serial0</DCEPORT>',
                template % b'<DCEDEV/><DCEPORT>Serial0</DCEPORT>',
                template % b'<DCEDEV>1</DCEDEV><DCEPORT>Serial0</DCEPORT>'):
        rows = P.dump_links(xml)
        assert P.set_links(xml, rows) == xml
        rows[0]["from_port"] = "Serial3"
        _raises(ValueError, P.set_links, xml, rows)


def test_serial_mixed_device_references_preserve_xml(tmp):
    import pkt_lint as lint
    from test_topology import _serial_lab

    raw = (_serial_lab().replace(b"9.0.1.0858", b"7.3.0")
           .replace(b"<DCEDEV>save-ref-id:10", b"<DCEDEV>0"))
    row, = P.dump_links(raw)
    assert row["from"] == "save-ref-id:10" and row["dce_dev"] == "0"
    assert lint.check(raw, strict=True)["ok"] and P.set_links(raw, [row]) == raw
    peer = P.set_links(raw, [dict(row, to_port="Serial0/0/1")])
    assert peer == raw.replace(b"</TO><PORT>Serial0/0/0", b"</TO><PORT>Serial0/0/1")
    local = P.set_links(raw, [dict(row, from_port="Serial0/0/1")])
    assert local == (raw.replace(b"</FROM><PORT>Serial0/0/0", b"</FROM><PORT>Serial0/0/1")
                     .replace(b"<DCEPORT>Serial0/0/0", b"<DCEPORT>Serial0/0/1"))
    for edited in (peer, local):
        assert lint.check(edited, strict=True)["ok"] and b"<DCEDEV>0</DCEDEV>" in edited
    # Changing a reference spelling alone must not rewrite the original DCEDEV.
    canonical = raw.replace(b"<DCEDEV>0", b"<DCEDEV>save-ref-id:10")
    original, = P.dump_links(canonical)
    assert P.set_links(canonical, [dict(original, **{"from": "0"})]) == canonical.replace(
        b"<FROM>save-ref-id:10", b"<FROM>0")


def test_serial_mixed_device_references_require_unique_identity(tmp):
    from test_topology import _serial_lab

    modern = _serial_lab()
    row, = P.dump_links(modern)
    for edits in ({"dce_dev": "0"}, {"from": "0"}, {"to": "1"}):
        _raises(ValueError, P.set_links, modern, [row | edits])
    wrong_version = modern.replace(b"<DCEDEV>save-ref-id:10", b"<DCEDEV>0")
    mixed = wrong_version.replace(b"9.0.1.0858", b"7.3.0")
    for raw in (wrong_version, mixed.replace(b"<TO>save-ref-id:11", b"<TO>0"),
                mixed.replace(b"<SAVE_REF_ID>save-ref-id:11", b"<SAVE_REF_ID>save-ref-id:10"),
                mixed.replace(b"<DCEDEV>0", b"<DCEDEV>99")):
        row, = P.dump_links(raw)
        assert P.set_links(raw, [row]) == raw
        _raises(ValueError, P.set_links, raw, [dict(row, to_port="Serial0/0/1")])
    row, = P.dump_links(mixed)
    _raises(ValueError, P.set_links, mixed, [dict(row, to="0")])
    _raises(ValueError, P.set_links, mixed, [dict(row, dce_port="Serial0/0/1")])


def test_serial_device_references_parsed_once_per_edit(tmp):
    import pkt_topology as topology
    from test_topology import _serial_lab

    raw = (_serial_lab().replace(b"9.0.1.0858", b"7.3.0")
           .replace(b"<DCEDEV>save-ref-id:10", b"<DCEDEV>0"))
    cable = raw[raw.index(b"<LINK>"):raw.index(b"</LINK>") + len(b"</LINK>")]
    other = cable.replace(b"Serial0/0/0", b"Serial0/0/1")
    raw = raw.replace(cable, cable + other)
    first, second = P.dump_links(raw)
    with patch.object(topology, "parse_topology", wraps=topology.parse_topology) as parse:
        edited = P.set_links(raw, [dict(first, to_port="Serial0/0/1"), dict(second, to_port="Serial0/0/0")])
        assert parse.call_count == 1
    assert edited == raw.replace(cable + other,
                                 cable.replace(b"</TO><PORT>Serial0/0/0", b"</TO><PORT>Serial0/0/1") +
                                 other.replace(b"</TO><PORT>Serial0/0/1", b"</TO><PORT>Serial0/0/0"))


def test_cli_preview_errors_and_aliases(tmp):
    lab = _lab()
    _host(lab, "PC-PT", "A", 100, 71)
    lab.add_device("2811", "R", 200, 100)
    raw = _xml(lab, tmp, "source.pkt")
    src, dst = Path(tmp) / "source.pkt", Path(tmp) / "dest.pkt"
    original = src.read_bytes()
    assert "dry-run" in _cli("dhcp-client", src, "--dry-run")
    assert "A" in _cli("dhcp-client", src, dst, "--only", " A ", "--dry-run")
    assert not dst.exists()
    for only in ("", ",", "   ", "A,", "A,missing", "A,R"):
        _cli("dhcp-client", src, dst, "--only", only, fail=True)
    assert not dst.exists()
    symlink, hardlink = Path(tmp) / "sym.pkt", Path(tmp) / "hard.pkt"
    symlink.symlink_to(src)
    hardlink.hardlink_to(src)
    for alias in (src, symlink, hardlink):
        assert "same file" in _cli("autofix", src, alias, fail=True)
    assert src.read_bytes() == original and symlink.is_symlink() and hardlink.samefile(src)
    _cli("dhcp-client", src, dst)
    container = P.load(dst)
    assert container.format_name == P.load(src).format_name
    assert container.xml == P.set_dhcp_client(raw)[0] and src.read_bytes() == original
    bad = Path(tmp) / "empty.pkt"
    bad.touch()
    _cli("info", bad, fail=True)


def test_http_page_protects_both_inputs_and_aliases(tmp):
    lab = _lab()
    _host(lab, "Server-PT", "Server0", 100, 71)
    raw = _xml(lab, tmp, "source.pkt")
    src, page, dst = (Path(tmp) / name for name in ("source.pkt", "page.html", "edited.pkt"))
    page.write_bytes(b'<h1>Original & untouched</h1>\r\n')
    original = src.read_bytes(), page.read_bytes()
    for input_path in (page, src):
        sym, hard = (Path(tmp) / (prefix + input_path.name) for prefix in ("sym-", "hard-"))
        sym.symlink_to(input_path)
        hard.hardlink_to(input_path)
        for alias in (input_path, sym, hard):
            err = _cli("http-page", src, alias, "--name", "Server0", "--file", page, fail=True)
            assert "same file" in err and input_path.name in err
            assert (src.read_bytes(), page.read_bytes()) == original
            assert sym.is_symlink() and hard.samefile(input_path)
    _cli("http-page", src, dst, "--name", "Server0", "--file", page)
    assert P.load(dst).xml == P.set_http_page(raw, "Server0", page.read_text(encoding="utf-8"))[0]
    assert (src.read_bytes(), page.read_bytes()) == original


def test_save_failure_is_atomic(tmp):
    lab = _lab()
    _host(lab, "PC-PT", "A", 100, 71)
    xml = _xml(lab, tmp, "source.pkt")
    container = P.load(Path(tmp) / "source.pkt")
    dst = Path(tmp) / "existing.pkt"
    dst.write_bytes(b"pre-existing destination")
    before = set(Path(tmp).iterdir())
    with patch.object(P, "encode_bytes", side_effect=AssertionError("encoded malformed XML")):
        _raises(ValueError, P.save, b"<broken>", dst, container)
    with patch.object(P.os, "replace", side_effect=OSError("write failed")):
        _raises(OSError, P.save, xml, dst, container)
    assert dst.read_bytes() == b"pre-existing destination" and set(Path(tmp).iterdir()) == before
