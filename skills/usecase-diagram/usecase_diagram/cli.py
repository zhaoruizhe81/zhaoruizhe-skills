from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from .model import load_diagram
from .png import write_png
from .render_svg import render_svg
from .scene import prepare_scene


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a UML use case diagram to SVG or PNG.")
    parser.add_argument("input", help="Path to a JSON diagram file, or '-' for stdin.")
    parser.add_argument("-o", "--output", type=Path, help="Path for the output SVG or PNG file.")
    parser.add_argument("--check-layout", action="store_true", help="Print layout metrics as JSON.")
    parser.add_argument("--report", type=Path, help="Write layout metrics to a JSON file.")
    parser.add_argument("--auto-optimize", action="store_true", help="Choose the lowest-penalty layout.")
    parser.add_argument("--theme", choices=("default", "thesis"), default="default")
    parser.add_argument(
        "--format",
        choices=["auto", "svg", "png"],
        default="auto",
        help="Output format. Defaults to the --output extension.",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=3.0,
        help="PNG scale factor when exact PNG dimensions are not set. Default: 3.",
    )
    parser.add_argument("--png-width", type=int, help="Exact PNG output width in pixels.")
    parser.add_argument("--png-height", type=int, help="Exact PNG output height in pixels.")
    args = parser.parse_args(argv)
    if not (args.output or args.check_layout or args.report):
        parser.error("Specify --output, --check-layout or --report.")
    if not math.isfinite(args.scale) or args.scale <= 0:
        parser.error("--scale must be finite and positive.")
    for dimension in (args.png_width, args.png_height):
        if dimension is not None and not 1 <= dimension <= 32768:
            parser.error("PNG dimensions must be in 1..32768.")

    try:
        paths = [path.resolve() for path in (args.output, args.report) if path]
        if args.input != "-":
            paths.append(Path(args.input).resolve())
        if len(set(paths)) != len(paths):
            raise ValueError("Input, output and report must use different files.")
        output = args.output
        output_format = _resolve_format(output, args.format) if output else None
        data = _read_json(args.input)
        diagram = load_diagram(data)
        scene = prepare_scene(diagram, theme=args.theme, auto_optimize=args.auto_optimize)
        base_dir = _base_dir(args.input)
        if output_format == "svg":
            svg = render_svg(diagram, base_dir=base_dir, scene=scene)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(svg, encoding="utf-8")
        elif output_format == "png":
            write_png(
                diagram,
                output,
                scale=args.scale,
                output_width=args.png_width,
                output_height=args.png_height,
                base_dir=base_dir,
                scene=scene,
            )
        if args.report or args.check_layout:
            report = json.dumps(scene.report, indent=2)
            if args.report:
                args.report.parent.mkdir(parents=True, exist_ok=True)
                args.report.write_text(report + "\n", encoding="utf-8")
            if args.check_layout:
                print(report)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def _read_json(path: str) -> object:
    if path == "-":
        return json.load(sys.stdin)
    with Path(path).open("r", encoding="utf-8") as file:
        return json.load(file)


def _base_dir(path: str) -> Path:
    if path == "-":
        return Path.cwd()
    return Path(path).resolve().parent


def _resolve_format(output: Path, requested: str) -> str:
    if requested != "auto":
        return requested
    suffix = output.suffix.lower()
    if suffix == ".svg":
        return "svg"
    if suffix == ".png":
        return "png"
    raise ValueError("Cannot infer output format. Use --format svg or --format png.")


if __name__ == "__main__":
    raise SystemExit(main())
