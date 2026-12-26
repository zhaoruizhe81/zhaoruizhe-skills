#!/usr/bin/env python3
"""pkt_guard -- executable guard rails for Packet Tracer lab work.

Each subcommand answers one question that cost real hours when it was
answered by eye:

  gate PKT       may this file leave the desk?
                 (pkt_lint in strict mode + the PT version that will open it)
  lines IMG...   is every link up in this PT screenshot?
                 Counts the status TRIANGLES at the ports.  The colour of a
                 cable is not a status: a serial cable is always drawn as a
                 red zigzag, straight cables are black, crossover cables are
                 dashed black.  A night was lost reading the red zigzag as
                 "link down" while `show interfaces` said up/up all along.
  evidence DIR   is the delivery folder complete and free of other people's
                 names?  (.pkt + screenshots + IP summary text)
  ports PKT      which interface names does this file really have?
                 (names are derived from slots, never stored -- a cable on a
                 name that does not exist makes the WHOLE file Incompatible)

`gate` cannot see runtime facts.  A file has passed lint with zero errors
and zero warnings while three links were dead on the canvas, so the chain is
gate -> open in PT -> lines -> ping.  `gate` passing is the start of L2, not
the end of the work.

Requires: pillow (lines/evidence), packet-tracer-pkt-format (gate/ports/evidence).
Exit codes: 0 pass or optional NONE, 1 fail, 2 usage, 3 wait (STP / negotiation).
Use --json on any subcommand for a single report on stdout.
"""
from __future__ import annotations

import argparse
import io
from ipaddress import IPv4Address
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

# Re-export the original screenshot API for callers that import pkt_guard.
from pkt_image import (  # noqa: E402, F401
    DEFAULT_BOX, MIN_TRIANGLE_AREA, OPEN_KERNEL, _and, _open_mask, _sub_gt,
    _subtract, _thr, analyse_image, blobs, colour_masks, decoded_size, judge,
)


def _error(path, message):
    return {"path": str(path), "verdict": "FAIL", "ok": False, "error": message}


def _emit(args, report, render) -> int:
    rc = {"PASS": 0, "NONE": 0, "FAIL": 1, "WAIT": 3}[report["verdict"]]
    if getattr(args, "json", False):
        print(json.dumps({**report, "ok": rc == 0, "exit_code": rc}, ensure_ascii=False))
    elif "error" in report:
        print(f"FAIL {report['path']}: {report['error']}")
    else:
        render(report)
    return rc


def _shot(path, box=None, debug=None, minimum=1, *, decode_only=False):
    try:
        if not pathlib.Path(path).is_file():
            return _error(path, "not a file")
        if decode_only:
            return {"path": str(path), "size": decoded_size(path), "verdict": "SKIP"}
        result = analyse_image(path, box, debug)
        result["verdict"], result["reason"] = judge(result, minimum)
        return result
    except Exception as exc:  # A bad decoder input must not hide subsequent shots.
        detail = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
        return _error(path, f"cannot analyse image ({detail})")


def _print_lines(report):
    for shot in report["images"]:
        if "error" in shot:
            print(f"FAIL {shot['path']}: {shot['error']}")
            continue
        note = ""
        if shot["red_pixels"] and not shot["red"]:
            note = f"  [{shot['red_pixels']} red pixels ignored: cable colour is not a status]"
        print(f"{shot['verdict']} {shot['path']}: {shot['reason']}"
              f" (canvas {shot['size'][0]}x{shot['size'][1]}, box {','.join(map(str, shot['box']))}){note}")


def _file_key(name):
    # stat follows symlinks and identifies hard links. Reserve missing inputs too.
    path = pathlib.Path(name)
    try:
        info = path.stat()
    except FileNotFoundError:
        return path.resolve()
    return info.st_dev, info.st_ino


def _check_debug_paths(images, outputs):
    sources = {_file_key(path): path for path in images}
    for output in outputs:
        source = sources.get(_file_key(output))
        if source is not None:
            raise ValueError(f"{output} would overwrite input {source}")


def cmd_lines(args) -> int:
    minimum = getattr(args, "min_triangles", None)
    required = args.require or minimum is not None
    debug = args.debug or []
    if debug:
        try:
            _check_debug_paths(args.images, debug)
        except (OSError, RuntimeError, ValueError) as exc:
            failure = _error("lines", f"--debug {exc}")
            return _emit(args, {**failure, "images": []}, _print_lines)
    images = [_shot(path, args.box, debug[i] if i < len(debug) else None, minimum or 1)
              for i, path in enumerate(args.images)]
    statuses = {shot["verdict"] for shot in images}
    if "FAIL" in statuses or (required and "NONE" in statuses):
        verdict = "FAIL"
    elif "WAIT" in statuses:
        verdict = "WAIT"
    else:
        verdict = "PASS" if "PASS" in statuses else "NONE"
    return _emit(args, {"verdict": verdict, "images": images}, _print_lines)


# --------------------------------------------------------------------------
# gate / ports: the file itself
# --------------------------------------------------------------------------
def _load(path):
    import pkt_lint
    return pkt_lint.load_xml(pathlib.Path(path)), pkt_lint


def _file_version(xml):
    # The version is usually the first child. Ignore comments and nested fields.
    depth = 0
    for event, node in ET.iterparse(io.BytesIO(xml), events=("start", "end")):
        if event == "start":
            depth += 1
        else:
            if depth == 2 and node.tag == "VERSION":
                return (node.text or "").strip()
            depth -= 1
    return None


def _gate_report(path, target):
    try:
        xml, pkt_lint = _load(path)
        report = pkt_lint.check(xml, strict=True, target=target)
        return {**report, "path": str(path), "verdict": "PASS" if report["ok"] else "FAIL",
                "version": _file_version(xml) if report["devices"] else None, "target": target}
    except (Exception, SystemExit) as exc:  # load_xml may exit if pkt_core is missing.
        return _error(path, f"cannot decode or check .pkt ({exc})")


def _print_gate(report):
    import pkt_lint
    print(pkt_lint.render(report, report["path"]).rstrip())
    target = report["target"]
    print(f"  version: {report['version'] or '?'}{', target ' + target if target else ''}")
    if report["ok"]:
        print("  NOT CHECKED BY THIS GATE: opens in PT (pt_open.ps1), "
              "link triangles (pkt_guard lines), ping (L3).")
        return
    codes = {i["code"] for i in report["issues"]}
    if codes & {"mdix-straight", "startup-empty"}:
        print("  FIX: scripts/pkt_surgery.py autofix <src> <dst> fixes mdix-straight and startup-empty. "
              "It sets POWER/FULLDUPLEX only on router ports.")
    if "power-off" in codes:
        print("  CHECK: power-off requires a manual check of device power in Packet Tracer.")
    if "no-such-port" in codes:
        print("  CHECK: no-such-port needs a real interface name (pkt_guard ports).")


def cmd_gate(args) -> int:
    return _emit(args, _gate_report(args.pkt, args.target), _print_gate)


def _natural(name: str):
    """Sort fastethernet0/2 before fastethernet0/10."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


def _print_ports(report):
    for tab in report["devices"]:
        prefix = f"{tab['name']:<16} {tab['model']:<12}"
        if not tab["derivable"]:
            print(f"{prefix} (interface names not derivable)")
            continue
        flag = "" if tab["simple"] else "  [layout not fully modelled: W]"
        print(f"{prefix} {', '.join(tab['ports'])}{flag}")


def cmd_ports(args) -> int:
    try:
        xml, pkt_lint = _load(args.pkt)
        topology = pkt_lint.parse_topology(xml)
        rows = [{**tab, "name": dev["name"], "ports": sorted(tab["ports"], key=_natural)}
                for dev, tab in zip(topology.devices, topology.tables)]
        report = {"path": str(args.pkt), "verdict": "PASS", "devices": rows}
    except (Exception, SystemExit) as exc:
        report = _error(args.pkt, f"cannot decode .pkt or read port tables ({exc})")
    return _emit(args, report, _print_ports)


# --------------------------------------------------------------------------
# evidence: the delivery folder
# --------------------------------------------------------------------------
SHOT_EXT = {".png", ".jpg", ".jpeg"}
DOC_EXT = {".md", ".txt", ".docx"}
IP_RE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w|\.\d)", re.ASCII)


def doc_text(path: pathlib.Path) -> str:
    if path.suffix.lower() == ".docx":
        try:
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", "replace")
            return re.sub(r"<[^>]+>", " ", xml)
        except (KeyError, zipfile.BadZipFile):
            return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _check_documents(docs, entries, root, forbid, bad):
    if not docs:
        bad.append("no summary document (.md/.txt/.docx) at the top level")
    else:
        text = "\n".join(doc_text(p) for p in docs)
        ips = set()
        for candidate in IP_RE.findall(text):
            try:
                ips.add(IPv4Address(candidate))
            except ValueError:
                continue
        if len(ips) < 3:
            bad.append(f"summary document lists {len(ips)} IP address(es), need >= 3")
        for name in forbid:
            if name in text:
                bad.append(f"forbidden name {name!r} appears in the summary document")
    for name in forbid:
        for p in entries:
            if name in p.name:
                bad.append(f"forbidden name {name!r} in file name {p.relative_to(root)}")


def _select_topologies(root, shots, names, bad):
    """Resolve only names already present in the scan. None means auto-detect."""
    if not names:
        return None
    available = {p.absolute(): p for p in shots}
    selected = set()
    for name in names:
        path = pathlib.Path(name)
        shot = available.get((root / path).absolute()) or available.get(path.absolute())
        if shot is None:
            bad.append(f"--topology {name}: expected an existing screenshot under {root}")
        else:
            selected.add(shot)
    return selected


def _check_shots(args, root, shots, bad):
    selected = _select_topologies(root, shots, getattr(args, "topology", None), bad)
    box = getattr(args, "box", None)
    minimum = getattr(args, "min_triangles", None) or 1
    results = []
    for path in shots:
        relative = str(path.relative_to(root))
        if path.is_symlink() and not path.resolve().is_relative_to(root.resolve()):
            shot = _error(path, "screenshot points outside the delivery folder")
        else:
            shot = _shot(path, box, minimum=minimum,
                         decode_only=selected is not None and path not in selected)
        shot["path"] = relative
        results.append(shot)
        if "error" in shot:
            bad.append(f"{relative}: {shot['error']}")
            continue
        if shot["verdict"] == "FAIL" or (shot["verdict"] == "NONE" and selected is not None):
            bad.append(f"topology screenshot {relative}: {shot['reason']}")

    decoded = sum("error" not in s for s in results)
    topo = sum("error" not in s and s["verdict"] not in ("NONE", "SKIP") for s in results)
    if decoded < args.min_shots:
        bad.append(f"only {decoded} decodable screenshot(s), --min-shots is {args.min_shots}")
    if not topo:
        bad.append("no topology screenshot with status triangles (check --topology and --box)")
    return results, decoded, topo


def _evidence_report(args):
    root = pathlib.Path(args.dir)
    if not root.is_dir():
        return _error(root, "not a directory")
    entries = sorted(root.rglob("*"))
    files = [p for p in entries if p.parent == root and p.is_file()]
    pkts = [p for p in files if p.suffix.lower() == ".pkt"]
    docs = [p for p in files if p.suffix.lower() in DOC_EXT]
    shots = [p for p in entries if p.suffix.lower() in SHOT_EXT and not p.is_dir()]
    bad = []
    if not pkts:
        bad.append("no .pkt at the top level of the delivery folder")
    _check_documents(docs, entries, root, args.forbid, bad)
    gates = [] if args.no_lint else [_gate_report(p, args.target) for p in pkts]
    for gate in gates:
        if not gate["ok"]:
            bad.append(f"{gate['path']}: {gate.get('error', 'fails the file gate')}")
    results, decoded, topo = _check_shots(args, root, shots, bad)
    wait = any(shot["verdict"] == "WAIT" for shot in results)
    return {"path": str(root), "verdict": "FAIL" if bad else "WAIT" if wait else "PASS",
            "counts": {"pkt": len(pkts), "candidates": len(shots), "screenshots": decoded,
                       "topology": topo, "documents": len(docs)},
            "errors": bad, "gates": gates, "shots": results}


def _print_evidence(report):
    for gate in report["gates"]:
        if "error" not in gate:
            _print_gate(gate)
    for shot in report["shots"]:
        if "error" not in shot and shot["verdict"] not in ("NONE", "SKIP"):
            print(f"     {shot['verdict']} {shot['path']}: {shot['reason']}")
    count = report["counts"]
    print(f"EVIDENCE {report['verdict']}  {report['path']}: {count['pkt']} pkt, "
          f"{count['screenshots']}/{count['candidates']} decodable screenshots "
          f"({count['topology']} topology), {count['documents']} doc")
    for reason in report["errors"]:
        print(f"  BAD  {reason}")
    if report["verdict"] == "WAIT":
        print("  WAIT an orange triangle is STP/negotiation: re-shoot after it settles")


def cmd_evidence(args) -> int:
    try:
        report = _evidence_report(args)
    except (OSError, RuntimeError, ValueError) as exc:
        report = _error(args.dir, f"cannot inspect delivery folder ({exc})")
    return _emit(args, report, _print_evidence)


def _positive(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return value


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pkt_guard.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gate", help="file may leave the desk (strict lint + version)")
    g.add_argument("pkt")
    g.add_argument("--target", help="PT version that will open it, e.g. 9.0.1")
    g.set_defaults(fn=cmd_gate)

    li = sub.add_parser("lines", help="link triangles in PT screenshots")
    li.add_argument("images", nargs="+")
    li.add_argument("--debug", nargs="+", help="per-image overlay output path")
    li.add_argument("--require", action="store_true",
                    help="a shot without triangles is a failure too")
    li.set_defaults(fn=cmd_lines)

    e = sub.add_parser("evidence", help="delivery folder gate")
    e.add_argument("dir")
    e.add_argument("--min-shots", type=_positive, default=4, help="minimum decodable shots (default: 4)")
    e.add_argument("--topology", action="append", metavar="FILE",
                   help="check triangles only on this delivery screenshot (repeatable, relative to DIR)")
    e.add_argument("--forbid", nargs="*", default=[], help="names that must not appear (others' info)")
    e.add_argument("--target")
    e.add_argument("--no-lint", action="store_true")
    e.set_defaults(fn=cmd_evidence)

    p = sub.add_parser("ports", help="print the real interface names per device")
    p.add_argument("pkt")
    p.set_defaults(fn=cmd_ports)

    for parser in (li, e):
        parser.add_argument("--box", help="canvas crop x0,y0,x1,y1 in full-image pixels")
        parser.add_argument("--min-triangles", type=_positive, metavar="N",
                            help="require N or more indicators on each topology (implies lines --require)")
    for parser in (g, li, e, p):
        parser.add_argument("--json", action="store_true", help="emit one JSON report")

    args = ap.parse_args(argv)
    if args.cmd == "lines" and args.debug and len(args.debug) > len(args.images):
        ap.error("--debug has more output paths than input images")
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
