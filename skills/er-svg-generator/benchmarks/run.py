"""Generate or render reproducible benchmarks. Write one JSON record per case."""

from __future__ import annotations

import argparse
import json
from itertools import islice
from pathlib import Path
from time import perf_counter

from .cases import FAMILIES, SEEDS, SIZES, cases, make_case
from .svg_audit import audit_svg, has_conflicts


def benchmark(data: dict, output_dir: Path | None = None) -> dict:
    from er.layout import build_layout
    from er.parser import parse_spec
    from er.post_layout import apply_post_layout
    from er.render_svg import render_svg
    from er.stats import route_stats

    start = perf_counter()
    spec = parse_spec(data)
    layout = build_layout(spec)
    apply_post_layout(layout, spec.layout.post_layout)
    svg = render_svg(layout, spec.title)
    elapsed = perf_counter() - start
    if output_dir:
        (output_dir / f"{data['title']}.svg").write_text(svg, encoding="utf-8")
    audit = audit_svg(svg)
    expected_relationships = sum(len(rel["participants"]) for rel in data["relationships"])
    expected_attributes = sum(len(item.get("attributes", [])) for collection in ("entities", "relationships")
                              for item in data[collection])
    if (audit["relationship_edges"], audit["attribute_edges"]) != (expected_relationships, expected_attributes):
        raise ValueError(f"{data['title']}: expected {expected_relationships} relationship and "
                         f"{expected_attributes} attribute edges, got {audit}")
    return {"render_seconds": round(elapsed, 4), "svg_audit": audit, "solver_stats": route_stats(layout)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Use the full 280-case matrix before filtering")
    parser.add_argument("--family", choices=FAMILIES, nargs="+")
    parser.add_argument("--size", type=int, nargs="+")
    parser.add_argument("--seed", type=int, nargs="+")
    parser.add_argument("--limit", type=int, help="Stop after this many selected cases")
    parser.add_argument("--output-dir", type=Path, help="Keep generated JSON and SVG files")
    parser.add_argument("--generate-only", action="store_true", help="Write JSON inputs without rendering")
    parser.add_argument("--strict", action="store_true", help="Exit 1 for SVG conflicts")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    if args.size and min(args.size) < 4:
        parser.error("--size must be at least 4")
    if args.generate_only and (not args.output_dir or args.strict):
        parser.error("--generate-only requires --output-dir and excludes --strict")
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)

    selected = cases(args.family or (FAMILIES if args.all else FAMILIES[:1]),
                     args.size or (SIZES if args.all else SIZES[:1]),
                     args.seed or (SEEDS if args.all else SEEDS[:1]))
    failed = False
    for family, size, seed in islice(selected, args.limit):
        data = make_case(family, size, seed)
        record = {"case": data["title"], "family": family, "size": size, "seed": seed}
        if args.output_dir:
            path = args.output_dir / f"{data['title']}.json"
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if not args.generate_only:
            record.update(benchmark(data, args.output_dir))
            failed |= has_conflicts(record["svg_audit"])
        print(json.dumps(record, ensure_ascii=False, allow_nan=False), flush=True)
    return int(args.strict and failed)


if __name__ == "__main__":
    raise SystemExit(main())
