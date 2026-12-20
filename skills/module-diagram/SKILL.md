---
name: module-diagram
description: Generate, revise, and debug thesis-style function module diagrams, WBS tree diagrams, and Chinese 论文模块图/功能模块图 from JSON module trees, text module lists, or screenshot references. Use when Codex needs automatic SVG/PNG output with multi-level layout, vertical leaf labels, and orthogonal parent-child bus connectors, where the root box hugs its label instead of stretching to the full tree width.
---

# Module Diagram

## Quick Start

Use Python 3.8+ and keep the three bundled scripts together.

```bash
python3 <skill-dir>/scripts/draw_module_diagram.py \
  --config module_config.json \
  --output output/module_diagram.svg \
  --png output/module_diagram.png --png-scale 2
```

Omit `--png` for SVG only. Default SVG export uses the standard library. PNG uses CairoSVG and falls back to `rsvg-convert` on `PATH` if CairoSVG fails to load. Install fonts covering the labels on the rendering machine.

## Input Format

Convert the user's list or screenshot to a UTF-8 JSON tree, preserving order and hierarchy. A node is a nonblank string or an object with a nonblank string `label`. Omit `children` or use an empty array for a leaf. Only the root object may include `style`.

```json
{
  "label": "大学生科技竞赛管理系统",
  "children": [
    {
      "label": "用户",
      "children": ["团队管理", "注册登录", "竞赛列表"]
    }
  ]
}
```

UTF-8 BOM is accepted. Nest children up to 200 levels, counting the root. Only `label`, `children` and the root `style` are accepted. Remove unrelated metadata before rendering. Unknown fields, invalid labels, XML control characters and malformed child lists produce errors with a location such as `$.children[1].label`.

## Layout and export

Keep existing trees unchanged for default output. To customize a diagram, add e.g. `"style": {"layout": "balanced", "font_size": 16, "corner_radius": 0, "png_scale": 3}` alongside the root `label`. The flags `--layout`, `--page`, `--background` and `--png-scale` override the corresponding JSON keys. Unknown style keys are errors.

| `layout` | Use |
| --- | --- |
| `classic` (default) | Top-down tree with horizontal titles and vertical leaves. Center each parent over its children's full footprint. |
| `balanced` | For uneven branches, center each parent between its first and last child centers. |
| `compact` | Use 65% of the level gap and 60% of sibling and group gaps. |
| `horizontal` | Keep the top-down tree and use horizontal text throughout. |
| `left-right` | Grow from left to right with horizontal text and vertical buses. |
| `auto` | Try the modes in table order. Use the first that fits A4 at full size or the one requiring the least shrinkage. The command prints the selected mode. |

| Other `style` keys | Values and defaults |
| --- | --- |
| `page` | `natural` preserves the diagram's size. `a4-portrait`, `a4-landscape` and `a4-auto` center and scale it proportionally on a full A4 page. Automatic orientation follows the diagram's aspect ratio. |
| `background` | `white` by default. Use `transparent`, `#RGB` or `#RRGGBB` for the canvas. Boxes stay white and lines stay black. |
| `font_family`, `font_size` | Comma-separated unquoted family names and a positive size in pixels (14). Defaults start with PingFang SC, Microsoft YaHei and Noto Sans CJK SC. |
| `font_path` | Optional regular font file up to 64 MiB, absolute or relative to the working directory. Enables Pillow `getlength` measurements in place of Unicode width estimates. Match `font_family` to the installed font. SVG does not embed the file. |
| `stroke_width`, `corner_radius` | Positive line width (1.5) and nonnegative radius (2). Set radius to 0 for square corners. Thicker strokes expand the boxes to preserve space for labels. |
| `level_gap`, `sibling_gap`, `group_gap`, `margin` | Nonnegative pixel distances (40, 10, 34, 20). Adjacent leaves use the sibling gap. A group on either side uses the group gap. Minimum clearances account for stroke width. |
| `png_scale` | Number from 1 through 4, default 1. Use 2–4 for a sharper Word preview. SVG size is unchanged. |

Keep titles horizontal and sized to their own text, even over a large subtree. Vertical leaves share a height per depth. Chinese characters occupy separate lines and tokens like `API`, `Wi-Fi` and `V2.0` stay together. Split wide diagrams by subsystem if the command warns about legibility on A4.

## Validation

Use distinct paths for the JSON, optional font, SVG and PNG. Output directories are created automatically. Check the exit status before using either file.

The command stages both files and replaces each one atomically. If PNG replacement fails, it tries to restore the previous SVG or remove a newly created one. If restoration also fails, the error reports the location of the retained `.bak` file when an old SVG existed. A process interruption between replacements can still leave mismatched versions.

From the skill directory, run the regression tests and render the example above on macOS or Linux.

```bash
python3 -B -m unittest discover -s tests -v
out=$(mktemp -d)
awk '/^```json$/{p=1;next} /^```$/{p=0} p' SKILL.md |
  python3 -B scripts/draw_module_diagram.py --config /dev/stdin --output "$out/check.svg" --png "$out/check.png"
```

Inspect the SVG and PNG for readable glyphs. A single child connects by one straight line. For multiple children, the parent stem must meet the bus between the first and last child centers.
