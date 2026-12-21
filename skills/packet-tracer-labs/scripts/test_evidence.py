"""Local CLI and image regression tests, discovered by test_guard.py."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

import pkt_core
from PIL import Image, ImageDraw

import pkt_guard as G


GREEN, RED, ORANGE = (30, 200, 60), (220, 30, 30), (255, 135, 0)


def _run(expected, *args):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        rc = G.main([str(arg) for arg in args])
    assert rc == expected, (args, rc, stream.getvalue())
    return stream.getvalue()


def _report(expected, *args):
    report = json.loads(_run(expected, *args, "--json"))
    assert report["exit_code"] == expected and report["ok"] == (expected == 0), report
    return report


def _shot(path, *colours):
    image = Image.new("RGB", (240, 140), "white")
    draw = ImageDraw.Draw(image)
    for i, colour in enumerate(colours):
        x = 30 + 60 * i
        draw.polygon([(x, 70), (x + 12, 70), (x + 6, 81)], fill=colour)
    image.save(path)
    return path


def _delivery(tmp):
    folder = Path(tmp) / "delivery"
    folder.mkdir()
    lab = pkt_core.Lab()
    lab.prune_seed_devices()
    lab.add_device("PC-PT", "PC0", 100, 100, pc_ip=("10.0.0.2", "255.255.255.0", "10.0.0.1"))
    lab.save(str(folder / "lab.pkt"))
    (folder / "IP.md").write_text("10.0.0.1 10.0.0.2 10.0.0.3", encoding="utf-8")
    return folder


def test_lines_full_image_coordinates_and_debug(tmp):
    path = _shot(Path(tmp) / "canvas.png", GREEN, RED)
    overlay = Path(tmp) / "overlay.png"
    report = _report(1, "lines", path, "--box", "65,40,150,115", "--debug", overlay)
    shot = report["images"][0]
    assert not shot["green"] and len(shot["red"]) == 1, shot
    x0, y0, x1, y1 = shot["red"][0]["bbox"]
    assert 90 <= x0 < x1 <= 103 and 70 <= y0 < y1 <= 82, shot
    assert f"({(x0+x1)//2},{(y0+y1)//2})" in shot["reason"], shot
    with Image.open(overlay) as image:
        assert image.getpixel((x0 - 3, y0 - 3)) == (255, 0, 0)
        assert image.getpixel((65, 40)) == (0, 0, 255)
    for box in ("5,20,40", "0,x,4,5", "10,5,10,40", "20,10,300,100", "-1,0,90,80"):
        error = _report(1, "lines", path, f"--box={box}")["images"][0]["error"]
        assert "--box" in error, error


def test_lines_debug_never_overwrites_batch_inputs(tmp):
    root = Path(tmp)
    first = _shot(root / "one.png", GREEN)
    second = _shot(root / "two.png", GREEN, GREEN)
    original = first.read_bytes(), second.read_bytes()
    hard, soft = root / "hard.png", root / "soft.png"
    hard.hardlink_to(first)
    soft.symlink_to(first)
    for output in (first, hard, soft, second):
        report = _report(1, "lines", first, second, "--debug", output)
        assert "--debug" in report["error"], report
    overlay = root / "overlay.png"
    assert "--debug" in _run(1, "lines", first, second, "--debug", overlay, first)
    assert not overlay.exists(), "a later conflict must stop the entire batch before writing"
    assert (first.read_bytes(), second.read_bytes()) == original


def test_lines_reject_panels_and_cable_remnants(tmp):
    path = Path(tmp) / "noise.png"
    image = Image.new("RGB", (600, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 150, 200), fill=GREEN)
    draw.rectangle((160, 0, 260, 120), fill=RED)
    draw.rectangle((270, 0, 390, 120), fill=ORANGE)
    draw.line([(180, 150), (240, 150), (240, 200), (310, 200)], fill=RED, width=3)
    draw.line([(340, 180), (560, 180)], fill=RED, width=6)
    draw.line([(400, 210), (420, 210)], fill=RED, width=5)
    image.save(path)
    assert G.judge(G.analyse_image(path))[0] == "NONE"
    draw.polygon([(450, 80), (462, 80), (456, 91)], fill=GREEN)
    image.save(path)
    result = G.analyse_image(path)
    assert len(result["green"]) == 1 and G.judge(result)[0] == "PASS", result


def test_lines_fail_beats_wait_in_either_order(tmp):
    root = Path(tmp)
    orange = _shot(root / "wait.png", ORANGE)
    red = _shot(root / "down.png", RED)
    blank = _shot(root / "cli.png")
    bad = root / "broken.png"
    bad.write_bytes(b"invalid image")
    assert _report(0, "lines", blank)["verdict"] == "NONE"
    assert _report(3, "lines", blank, orange)["verdict"] == "WAIT"
    for inputs in ((red, orange), (orange, red), (orange, blank, "--require"),
                   (bad, orange), (orange, root / "missing.png")):
        result = _report(1, "lines", *inputs)
        assert result["verdict"] == "FAIL" and len(result["images"]) == 2, result
    assert "broken.png" in _run(1, "lines", bad)
    _report(1, "lines", blank, "--min-triangles", 1)
    _report(1, "lines", orange, "--min-triangles", 2)
    _report(3, "lines", _shot(orange, GREEN, ORANGE), "--min-triangles", 2)


def test_evidence_counts_distinct_valid_ipv4_addresses(tmp):
    folder = _delivery(tmp)
    _shot(folder / "map.png", GREEN)
    summary = folder / "IP.md"
    args = ("evidence", folder, "--min-shots", 1, "--no-lint")
    text = "10.0.0.1 10.0.0.1 10.0.0.2/24 999.999.999.999 10.0.0.256 010.0.0.3 1.2.3.4.5"
    summary.write_text(text, encoding="utf-8")
    assert "2 IP address" in " ".join(_report(1, *args)["errors"])
    summary.write_text(text + " 192.0.2.255.", encoding="utf-8")
    _report(0, *args)


def test_evidence_needs_topology_including_red_and_orange(tmp):
    folder = _delivery(tmp)
    path = _shot(folder / "view.PNG")
    args = ("evidence", folder, "--min-shots", 1)
    assert _report(1, *args)["counts"]["topology"] == 0
    _shot(path, ORANGE)
    assert _report(3, *args)["verdict"] == "WAIT"
    _shot(path, RED)
    assert _report(1, *args)["counts"]["topology"] == 1
    _shot(folder / "other.png", GREEN, GREEN)
    _shot(folder / "waiting.png", ORANGE)
    assert _report(1, *args)["counts"]["topology"] == 3
    _shot(path, GREEN)
    assert "EVIDENCE WAIT" in _run(3, *args)
    _shot(folder / "waiting.png")
    assert "EVIDENCE PASS" in _run(0, *args)
    assert "--min-triangles" in " ".join(_report(1, *args, "--min-triangles", 2)["errors"])


def test_evidence_decodes_every_candidate_even_with_explicit_topology(tmp):
    folder = _delivery(tmp)
    _shot(folder / "map.png", GREEN)
    _shot(folder / "cli.jpeg")
    (folder / "directory.jpg").mkdir()
    bad = _shot(folder / "truncated.png", RED)
    data = bad.read_bytes()
    bad.write_bytes(data[:len(data) // 2])
    # The PNG header still opens, so a metadata-only check would miss this.
    with Image.open(bad) as source:
        assert source.size == (240, 140)
    args = ("evidence", folder, "--no-lint", "--min-shots")
    for options in ((), ("--topology", "map.png")):
        report = _report(1, *args, 2, *options)
        assert report["counts"]["candidates"] == 3 and report["counts"]["screenshots"] == 2, report
        assert any(bad.name in msg for msg in report["errors"]), report
    assert "--min-shots" in " ".join(_report(1, *args, 3)["errors"])
    _shot(bad)
    _report(0, *args, 3)


def test_png_integrity_for_lines_and_all_evidence_shots(tmp):
    folder = _delivery(tmp)
    topo = _shot(folder / "map.png", GREEN)
    cli = _shot(folder / "cli.png")
    original, data = topo.read_bytes(), cli.read_bytes()
    topo.write_bytes(original[:-12])  # remove IEND
    cli.write_bytes(data[:-13] + bytes([data[-13] ^ 1]) + data[-12:])  # final IDAT CRC
    args = ("evidence", folder, "--min-shots", 1, "--no-lint")
    images = _report(1, "lines", topo, cli)["images"]
    assert "PNG" in images[0]["error"] and "IDAT" in images[1]["error"], images
    for options in ((), ("--topology", topo)):
        report = _report(1, *args, *options)
        assert report["counts"]["screenshots"] == 0, report
        assert {s["path"] for s in report["shots"] if "error" in s} == {topo.name, cli.name}
    topo.write_bytes(original)
    report = _report(1, *args, "--topology", topo)
    assert report["counts"]["screenshots"] == 1 and len(report["errors"]) == 1, report
    assert "IDAT" in report["errors"][0], report
    cli.write_bytes(data)
    _report(0, *args, "--topology", topo)


def test_png_iend_and_pixel_decode_after_verify(tmp):
    folder = _delivery(tmp)
    topo = _shot(folder / "map.png", GREEN)
    cli = _shot(folder / "cli.png")
    data = cli.read_bytes()
    args = ("evidence", folder, "--topology", topo, "--min-shots", 1, "--no-lint")
    for damaged in (data[:-1], data[:-1] + bytes([data[-1] ^ 1])):
        cli.write_bytes(damaged)
        assert "IEND" in _report(1, "lines", cli)["images"][0]["error"]
        assert "IEND" in _report(1, *args)["errors"][0]
    cli.write_bytes(data)
    jpeg = _shot(folder / "terminal.jpg")
    jpeg.write_bytes(jpeg.read_bytes()[:-2])
    # Header verification alone accepts this JPEG. Decoding must still run.
    with Image.open(jpeg) as source:
        source.verify()
    assert "error" in _report(1, "lines", jpeg)["images"][0]
    assert jpeg.name in _report(1, *args)["errors"][0]


def test_evidence_topology_selection_is_confined_and_required(tmp):
    folder = _delivery(tmp)
    (folder / "shots").mkdir()
    topo = _shot(folder / "shots" / "map.png", GREEN, GREEN)
    _shot(folder / "cli.png", RED)
    _shot(folder / "blank.png")
    outside = _shot(Path(tmp) / "outside.png", GREEN)
    args = ("evidence", folder, "--min-shots", 3, "--no-lint")
    _report(1, *args)
    report = _report(0, *args, "--topology", "shots/map.png", "--min-triangles", 2)
    assert report["counts"]["topology"] == 1, report
    assert _report(0, *args, "--topology", topo)["counts"]["screenshots"] == 3
    for other in ("blank.png", "cli.png", "missing.png", "IP.md", "../outside.png", outside):
        _report(1, *args, "--topology", topo, "--topology", other)
    _report(0, *args, "--topology", topo, "--topology", _shot(folder / "cli.png", GREEN))


def test_evidence_gate_ports_and_bad_container_reports(tmp):
    folder = _delivery(tmp)
    pkt = folder / "lab.pkt"
    _shot(folder / "lab.png", GREEN)
    gate = _report(0, "gate", pkt)
    assert gate["version"] and gate["devices"] == 1, gate
    assert _report(0, "ports", pkt)["devices"][0]["name"] == "PC0"
    result = _report(1, "evidence", folder, "--min-shots", 1, "--target", "1.0.0")
    assert any(i["code"] == "version-mismatch" for i in result["gates"][0]["issues"]), result
    pkt.write_bytes(b"not a packet tracer file")
    for command in ("gate", "ports"):
        assert "FAIL" in _run(1, command, pkt)
        assert _report(1, command, pkt)["error"]
    assert _report(1, "evidence", folder, "--min-shots", 1)["gates"][0]["error"]


def test_gate_and_ports_share_checked_document_structure(tmp):
    import pkt_surgery as surgery

    folder = _delivery(tmp)
    original = folder / "lab.pkt"
    version = _report(0, "gate", original)["version"]
    cont = surgery.load(original)
    xml = cont.xml.replace(b"<VERSION>", b"<!-- <VERSION>0.0.0</VERSION> --><VERSION>", 1)
    annotated = surgery.save(xml, folder / "annotated.pkt", cont)
    assert _report(0, "gate", annotated, "--target", version)["version"] == version
    # Individual DEVICEs are readable, but the document has an invalid root.
    invalid = surgery.save(cont.xml.replace(b"PACKETTRACER5", b"WRONGROOT"),
                           folder / "invalid.pkt", cont)
    assert _report(1, "gate", invalid)["issues"][0]["code"] == "invalid-root"
    assert "PACKETTRACER5" in _report(1, "ports", invalid)["error"]
