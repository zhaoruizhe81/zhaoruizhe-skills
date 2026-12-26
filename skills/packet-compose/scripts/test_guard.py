#!/usr/bin/env python3
"""Regression tests for the guard rails in pkt_lint.py, pkt_surgery.py and pkt_guard.py.

Every case below was first a long debugging session in front of Packet Tracer.
The fixtures are generated with pkt_core on the fly, so no binary samples ship
with the skill and the tests run anywhere the venv does.

    python test_guard.py                   # generated cases only
    python test_guard.py --samples DIR     # + lint every .pkt in DIR, expect 0 errors

Exit code 0 = all green.  Also collected by pytest (functions are test_*).
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import pathlib
import re
import sys
import tempfile
import traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import pkt_core  # noqa: E402

import pkt_lint as L  # noqa: E402
import pkt_surgery as P  # noqa: E402

MASK = "255.255.255.0"


def _xml(lab, tmp, name):
    path = pathlib.Path(tmp) / name
    lab.save(str(path))
    return pkt_core.decode(str(path)).xml


def _host(lab, model, name, x, subnet):
    return lab.add_device(model, name, x, 420,
                          pc_ip=(f"192.168.{subnet}.2", MASK, f"192.168.{subnet}.1"))


def _lab():
    lab = pkt_core.Lab()
    lab.prune_seed_devices()
    return lab


def codes(report, code):
    return [i for i in report["issues"] if i["code"] == code]


def three_cards(tmp):
    """The incident: a 2811 with three WIC-1ENET cards, straight-through to hosts."""
    lab = _lab()
    r = lab.add_device("2811", "Router2", 500, 200, ios_config=["hostname Router2"])
    for _ in range(3):
        lab.install_module(r, "WIC-1ENET")
    for i, port in enumerate(("Ethernet0/0/0", "Ethernet0/1/0", "Ethernet0/2/0")):
        name, model = ("Server0", "Server-PT") if i == 2 else (f"PC{4 + i}", "PC-PT")
        lab.link(r, port, _host(lab, model, name, 300 + 200 * i, 80 + i),
                 "FastEthernet0", kind="copper")
    return _xml(lab, tmp, "three_cards.pkt")


def test_straight_into_10baset_is_an_error(tmp):
    hits = codes(L.check(three_cards(tmp)), "mdix-straight")
    got = sorted(i["subject"].split()[-1] for i in hits)
    assert got == ["Ethernet0/0/0", "Ethernet0/1/0", "Ethernet0/2/0"], got
    assert all(i["severity"] == "error" for i in hits), hits


def test_fix_mdix_clears_it(tmp):
    xml, fixes = P.fix_mdix(three_cards(tmp))
    assert len(fixes) == 3, fixes
    assert codes(L.check(xml), "mdix-straight") == []
    kinds = [c["cable"] for c in L.parse_cables(xml)]
    assert kinds == ["eCrossOver"] * 3, kinds
    # Nothing left to do: a second pass must change nothing.
    assert P.fix_mdix(xml)[1] == []


def test_fastethernet_and_switch_take_straight(tmp):
    """Guards the rule against over-firing: these pairings are fine as they are."""
    lab = _lab()
    r = lab.add_device("2811", "Router5", 400, 200)
    sw = lab.add_device("2950-24", "Switch1", 600, 200)
    lab.link(r, "FastEthernet0/0", _host(lab, "PC-PT", "PC2", 200, 76),
             "FastEthernet0", kind="copper")
    lab.link(sw, "FastEthernet0/1", _host(lab, "PC-PT", "PC3", 800, 76),
             "FastEthernet0", kind="copper")
    lab.link(r, "FastEthernet0/1", sw, "FastEthernet0/2", kind="copper")
    xml = _xml(lab, tmp, "fine.pkt")
    assert codes(L.check(xml), "mdix-straight") == []
    assert codes(L.check(xml), "no-such-port") == []


def test_port_name_the_device_lacks(tmp):
    """A 1841 already has a serial card in slot 0, so a WIC-1ENET lands in slot 1."""
    lab = _lab()
    r = lab.add_device("1841", "Router1", 400, 200, install="WIC-1ENET")
    lab.link(r, "Ethernet0/0/0", _host(lab, "PC-PT", "PC0", 200, 76),
             "FastEthernet0", kind="copper")
    xml = _xml(lab, tmp, "badport.pkt")
    hits = codes(L.check(xml), "no-such-port")
    assert len(hits) == 1 and hits[0]["severity"] == "error", hits
    assert "ethernet0/1/0" in hits[0]["detail"].lower(), hits[0]["detail"]
    ports = set(L.parse_port_table(xml)[0]["ports"])
    assert ports == {"ethernet0/1/0", "fastethernet0/0", "fastethernet0/1",
                     "serial0/0/0", "serial0/0/1"}, sorted(ports)


def test_startup_survives_after_sync(tmp):
    lab = _lab()
    lab.add_device("2811", "Router5", 400, 200,
                   ios_config=["hostname Router5", "enable secret 123",
                               "interface FastEthernet0/0"])
    xml = _xml(lab, tmp, "startup.pkt")
    before = codes(L.check(xml), "startup-empty")
    assert [i["subject"] for i in before] == ["Router5"], before
    xml, done = P.sync_startup(xml)
    assert done == ["Router5"], done
    assert codes(L.check(xml), "startup-empty") == []


def test_normalize_ports_only_touches_named_devices(tmp):
    lab = _lab()
    lab.add_device("1841", "Router1", 400, 200)
    lab.add_device("2811", "Router2", 600, 200)
    xml = _xml(lab, tmp, "power.pkt")
    assert re.search(rb"<POWER>false</POWER>", P.block_of(xml, "Router1")), \
        "the 1841 template used to ship ports powered down; fixture no longer exercises it"
    untouched = P.block_of(xml, "Router2")
    xml, touched = P.normalize_ports(xml, ["Router1"])
    assert touched == ["Router1"], touched
    fixed = P.block_of(xml, "Router1")
    assert b"<POWER>false</POWER>" not in fixed
    assert b"<FULLDUPLEX>false</FULLDUPLEX>" not in fixed
    assert P.block_of(xml, "Router2") == untouched


GREEN, RED, ORANGE = (30, 200, 60), (220, 30, 30), (240, 160, 30)


def test_home_router_dhcp_and_web_page(tmp):
    """The home-lab pieces: WRT300N GUI fields, terminals on DHCP, a Server page."""
    lab = _lab()
    lab.add_device("Linksys-WRT300N", "WirelessRouter0", 300, 200)
    lab.add_device("PC-PT", "PC2", 200, 420, pc_ip=("192.168.76.50", MASK, "192.168.76.1"))
    lab.add_device("Laptop-PT", "Laptop0", 400, 420, pc_ip=("192.168.76.51", MASK, "192.168.76.1"))
    lab.add_device("PC-PT", "PC9", 500, 420, pc_ip=("10.0.0.2", MASK, "10.0.0.1"))
    lab.add_device("Server-PT", "Server0", 600, 420,
                   pc_ip=("192.168.82.10", MASK, "192.168.82.1"))
    raw = _xml(lab, tmp, "home.pkt")

    xml, report = P.set_wrt300n(
        raw, wan_ip="192.168.77.2", wan_mask=MASK, gateway="192.168.77.1",
        lan_ip="192.168.76.1", lan_mask=MASK,
        pool_start="192.168.76.100", pool_end="192.168.76.149")
    assert report == {"device": "WirelessRouter0", "wan_port": True}, report
    blk = P.block_of(xml, "WirelessRouter0").decode()
    for tag, value in {"INTERNET_CONNECTION_TYPE": "2", "DEFAULT_GATEWAY": "192.168.77.1",
                       "LAN_IP_ADDRESS": "192.168.76.1", "NETWORK": "192.168.76.0",
                       "START_IP": "192.168.76.100", "END_IP": "192.168.76.149",
                       "MAX_USERS": "50", "INTERNET_IP_ADDRESS": "192.168.77.2"}.items():
        assert f"<{tag}>{value}</{tag}>" in blk, tag
    assert "<DHCP_SERVER>" in blk and "<ENABLED>1</ENABLED>" in blk

    entries = rb"<PORT_DATA_ENTRY>\s*<PORT>[^<]*</PORT>"
    before = re.findall(entries, raw)
    xml, touched = P.set_dhcp_client(xml, ["PC2", "Laptop0"])
    assert touched == ["PC2", "Laptop0"], touched
    for name in ("PC2", "Laptop0"):
        dev = P.block_of(xml, name)
        assert b"<PORT_DHCP_ENABLE>true</PORT_DHCP_ENABLE>" in dev, name
        assert b"192.168.76.5" not in dev, name
    assert P.block_of(xml, "PC9") == P.block_of(raw, "PC9")
    # PORT_DATA_ENTRY's <PORT> is a name, not a port block: it must survive intact.
    assert re.findall(entries, xml) == before and before, before
    assert L.check(xml)["errors"] == 0, L.check(xml)["issues"]
    assert P.set_dhcp_client(xml, ["PC2", "Laptop0"])[1] == []

    xml, found = P.set_http_page(xml, "Server0", "<h1>Welcome to Lab 6</h1>")
    assert found
    assert b"<TEXT>&lt;h1&gt;Welcome to Lab 6&lt;/h1&gt;</TEXT>" in P.block_of(xml, "Server0")
    assert not P.set_http_page(xml, "Nope", "x")[1]


def test_lines_reads_triangles_not_cables(tmp):
    """L2: a serial cable is drawn red and that is not a fault. Only the port
    triangles at the two ends of a link carry a status."""
    import pkt_guard as G
    from PIL import Image, ImageDraw

    def shot(name, triangles, zigzag=False):
        img = Image.new("RGB", (1920, 1080), "white")
        d = ImageDraw.Draw(img)
        for x, y, colour in triangles:
            d.polygon([(x, y), (x + 12, y), (x + 6, y + 11)], fill=colour)
        if zigzag:
            # thin and long, like the red zigzag PT draws for a serial cable
            d.line([(700, 300), (760, 300), (760, 340), (820, 340), (820, 300), (880, 300)],
                   fill=RED, width=3)
        img.save(str(pathlib.Path(tmp) / name))
        return G.analyse_image(str(pathlib.Path(tmp) / name), None, None)

    up = shot("up.png", [(600, 300, GREEN), (900, 300, GREEN)], zigzag=True)
    assert up["red_pixels"] > 0, "fixture no longer draws a red cable"
    verdict, reason = G.judge(up)
    assert verdict == "PASS", reason
    assert up["red"] == [] and len(up["green"]) == 2, (up["red"], up["green"])

    down = shot("down.png", [(600, 300, GREEN), (900, 300, RED)], zigzag=True)
    assert G.judge(down)[0] == "FAIL" and len(down["red"]) == 1, G.judge(down)

    assert G.judge(shot("stp.png", [(600, 300, GREEN), (900, 300, ORANGE)]))[0] == "WAIT"
    assert G.judge(shot("blank.png", [], zigzag=True))[0] == "NONE"

    # the same verdicts as exit codes, for use as a gate
    def run(name, require=False):
        ns = argparse.Namespace(images=[str(pathlib.Path(tmp) / name)], box=None,
                                debug=None, json=False, require=require)
        with contextlib.redirect_stdout(io.StringIO()):
            return G.cmd_lines(ns)

    assert run("up.png") == 0
    assert run("stp.png") == 3
    assert run("down.png") == 1
    assert run("blank.png") == 0
    assert run("blank.png", require=True) == 1


def sample_files(directory: pathlib.Path) -> list[pathlib.Path]:
    if not directory.is_dir():
        raise ValueError(f"not a sample directory: {directory}")
    paths = sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() == '.pkt')
    if not paths:
        raise ValueError(f"no .pkt samples in {directory}")
    return paths


def discover_tests():
    # Only collect functions defined in each file. Helpers imported from the
    # original test_guard module must never cause tests to run twice.
    for path in sorted(pathlib.Path(__file__).resolve().parent.glob('test_*.py')):
        module = sys.modules[__name__] if path.stem == 'test_guard' else importlib.import_module(path.stem)
        for name, fn in sorted(vars(module).items()):
            if name.startswith('test_') and callable(fn) and fn.__module__ == module.__name__:
                yield f'{path.stem}.{name}', fn


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--samples", type=pathlib.Path,
                    help="directory of real .pkt files; each must lint with 0 errors")
    a = ap.parse_args(argv[1:])
    try:
        samples = sample_files(a.samples) if a.samples else []
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
    if not __debug__:
        ap.error('assertions are disabled, run without -O or PYTHONOPTIMIZE')
    failed: list[str] = []
    tests = list(discover_tests())
    if not tests:
        ap.error('no regression tests discovered')
    for name, fn in tests:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                fn(tmp)
                print(f"ok    {name}")
            except (Exception, SystemExit):
                failed.append(name)
                print(f"FAIL  {name}")
                traceback.print_exc()
    passed = len(tests) - len(failed)
    passed_samples = 0
    for p in samples:
        try:
            rep = L.check(L.load_xml(p))
        except (Exception, SystemExit) as exc:
            failed.append(p.name)
            print(f"FAIL  sample {p.name}: {type(exc).__name__}: {exc}")
            continue
        mark = 'FAIL' if rep['errors'] else 'ok  '
        print(f"{mark}  sample {p.name}: {rep['errors']} error(s), {rep['warnings']} warning(s)")
        if rep['errors']:
            failed.append(p.name)
            print(L.render(rep, str(p)))
        else:
            passed_samples += 1
    print(f"{passed}/{len(tests)} tests passed"
          + (f", {passed_samples}/{len(samples)} samples passed" if samples else "")
          + (f"; FAILED: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
