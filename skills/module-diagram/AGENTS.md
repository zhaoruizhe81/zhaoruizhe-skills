# module-diagram

This directory is a standalone copy of the installed OpenCode skill. Run the local Python script below to exercise edits. The parent workspace’s npm commands apply to sibling MCP servers.

## Focused verification

Run from this directory on macOS or Linux. Keep exactly one fenced JSON example in `SKILL.md` for the smoke test.

```sh
out=$(mktemp -d)
python3 -B -m unittest discover -s tests -v
awk '/^```json$/{p=1;next} /^```$/{p=0} p' SKILL.md |
  python3 -B scripts/draw_module_diagram.py --config /dev/stdin --output "$out/check.svg" --png "$out/check.png"
test -s "$out/check.png"
```

Default SVG output needs only the standard library. Pillow is optional for `font_path`. PNG requires CairoSVG or `rsvg-convert`. Check for skipped optional tests. Export errors must give a nonzero CLI status even when an old PNG exists.

Keep failure tests in temporary directories. Use a private font copy for collision tests. Simulate PNG replacement failure after the SVG has been published and check both an existing and a missing previous SVG.

## Layout traps

- `scripts/diagram_io.py` handles validation and files. `scripts/diagram_style.py` handles style and text metrics. String leaves, missing children and empty child lists are equivalent. The root stays horizontal.
- In `scripts/draw_module_diagram.py`, `_pack()` measures subtree spans and anchors bottom-up. `_layout()` resolves positions once top-down. Keep box sizes independent of subtree spans. `build_svg()` must not move boxes.
- `tests/test_layout.py` checks serialized coordinates. Single children share the parent axis (x=109 in the example). Multiple children share a bus that intersects the parent stem. Transpose both rules for `left-right`.
