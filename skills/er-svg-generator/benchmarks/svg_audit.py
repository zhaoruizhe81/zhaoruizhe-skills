"""Audit the final M/L paths emitted by the ER renderer, without importing er."""

from __future__ import annotations

import argparse
import json
import math
import re
import xml.etree.ElementTree as ET
from decimal import Decimal
from itertools import combinations
from pathlib import Path


Point = tuple[int, int]
Polyline = list[Point]
EDGE_CLASSES = {"attribute-edge", "relationship-edge"}
# The renderer writes hundredths. Integer orientation tests avoid epsilon-dependent contacts.
SCALE = 100
NUMBER = r"[+-]?(?:\d+(?:\.\d{0,2})?|\.\d{1,2})"
COMMAND = re.compile(rf"\s*([ML])\s*({NUMBER})[\s,]+({NUMBER})")


def _polyline(data: str) -> Polyline:
    points = []
    pos = 0
    data = data.strip()
    while pos < len(data):
        match = COMMAND.match(data, pos)
        if not match or match[1] != ("L" if points else "M"):
            raise ValueError(f"Expected renderer M/L path at offset {pos}: {data!r}")
        point = (int(Decimal(match[2]) * SCALE), int(Decimal(match[3]) * SCALE))
        if not points or point != points[-1]:
            points.append(point)
        pos = match.end()
    if len(points) < 2:
        raise ValueError(f"Missing or zero-length edge: {data!r}")
    return points


def _edges(svg: str | bytes) -> list[tuple[str, Polyline]]:
    root = ET.fromstring(svg)
    edges = []
    for element in root.iter():
        if "transform" in element.attrib:
            raise ValueError("Transformed SVG is outside the renderer format")
        classes = EDGE_CLASSES.intersection(element.get("class", "").split())
        tag = element.tag.rsplit("}", 1)[-1]
        if not classes and tag != "path":
            continue
        if tag != "path" or len(classes) != 1:
            raise ValueError(f"Unsupported edge element: {element.attrib}")
        edges.append((classes.pop().removesuffix("-edge"), _polyline(element.get("d", ""))))
    if not edges:
        raise ValueError("No ER edges found in SVG")
    return edges


def _orient(a: Point, b: Point, c: Point) -> int:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _alternating(left: Polyline, i: int, right: Polyline, j: int, p: Point) -> bool:
    # At a vertex the two paths cross only if their four outgoing rays alternate.
    rays = []
    for owner, path, start in ((0, left, i), (1, right, j)):
        before = start - (path[start] == p)
        after = start + 1 + (path[start + 1] == p)
        if before < 0 or after >= len(path):
            return False
        for x, y in (path[before], path[after]):
            rays.append((math.atan2(y - p[1], x - p[0]), owner))
    rays.sort()
    return len({angle for angle, _ in rays}) == 4 and rays[0][1] == rays[2][1]


def _pair(left: Polyline, right: Polyline) -> tuple[bool, bool]:
    crossing = overlap = False
    for i, (a, b) in enumerate(zip(left, left[1:])):
        for j, (c, d) in enumerate(zip(right, right[1:])):
            ac, ad = _orient(a, b, c), _orient(a, b, d)
            if ac * ad > 0:
                continue
            if ac == ad == 0:
                # Lexicographic order is monotone along any straight line, even vertical.
                overlap |= max(min(a, b), min(c, d)) < min(max(a, b), max(c, d))
                continue
            ca, cb = _orient(c, d, a), _orient(c, d, b)
            if ca * cb > 0:
                continue
            if ac * ad < 0 and ca * cb < 0:
                crossing = True
            else:
                contact = next(p for p, side in ((a, ca), (b, cb), (c, ac), (d, ad)) if side == 0)
                crossing |= _alternating(left, i, right, j, contact)
    return crossing, overlap


def audit_svg(svg: str | bytes) -> dict:
    """Return pair counts and one-based indices in SVG path order."""
    edges = _edges(svg)
    crossings, overlaps = [], []
    types = {"relationship_relationship": 0, "attribute_relationship": 0, "attribute_attribute": 0}
    for (i, (kind, left)), (j, (other, right)) in combinations(enumerate(edges, 1), 2):
        crosses, overlaps_line = _pair(left, right)
        if crosses:
            crossings.append((i, j))
            types["_".join(sorted((kind, other)))] += 1
        if overlaps_line:
            overlaps.append((i, j))

    detours = []
    ratios = []
    closed = []
    for index, (_, path) in enumerate(edges, 1):
        length = math.fsum(math.dist(a, b) for a, b in zip(path, path[1:]))
        direct = math.dist(path[0], path[-1])
        detours.append((max(0.0, length - direct) / SCALE, index))
        if direct:
            ratios.append((max(1.0, length / direct), index))
        else:
            closed.append(index)
    extra, extra_edge = max(detours)
    ratio, ratio_edge = max(ratios, default=(None, None))
    attributes = sum(kind == "attribute" for kind, _ in edges)
    return {
        "edges": len(edges),
        "relationship_edges": len(edges) - attributes,
        "attribute_edges": attributes,
        "crossing_pairs": len(crossings),
        "crossing_types": types,
        "crossing_indices": crossings,
        "overlap_pairs": len(overlaps),
        "overlap_indices": overlaps,
        "max_detour": round(extra, 2),
        "max_detour_edge": extra_edge,
        "max_detour_ratio": round(ratio, 4) if ratio is not None else None,
        "max_detour_ratio_edge": ratio_edge,
        "closed_edges": closed,
    }


def has_conflicts(report: dict) -> bool:
    return bool(report["crossing_pairs"] or report["overlap_pairs"] or report["closed_edges"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on crossing, overlap or closed edges")
    args = parser.parse_args(argv)
    failed = False
    for path in args.files:
        try:
            report = audit_svg(path.read_bytes())
        except (OSError, ET.ParseError, ValueError) as exc:
            parser.error(f"{path}: {exc}")
        print(json.dumps({"file": str(path), "svg_audit": report}, ensure_ascii=False))
        failed |= has_conflicts(report)
    return int(args.strict and failed)


if __name__ == "__main__":
    raise SystemExit(main())
