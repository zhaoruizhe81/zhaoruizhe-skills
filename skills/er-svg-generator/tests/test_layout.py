import json
import tempfile
import unittest
from pathlib import Path

from er.cli import main
from er.web_editor import WebEditor, WebEditorConfig


class LayoutTests(unittest.TestCase):
    def test_manual_coordinates_survive_cli_and_editor_render(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, svg, sidecar = (root / name for name in ("diagram.json", "diagram.svg", "layout.json"))
            positions = {
                "entities": {"order": {"x": 0, "y": 0}, "payment": {"x": 430, "y": 180}},
                "relationships": {"generates": {"x": 150, "y": 110}},
            }
            source.write_text(json.dumps({
                "entities": [
                    {"id": name, "attributes": [{"id": f"{name}_id", "key": True}]}
                    for name in positions["entities"]
                ],
                "relationships": [{
                    "id": "generates", "participants": [{"entity": name} for name in positions["entities"]],
                }],
            }), encoding="utf-8")
            sidecar.write_text(json.dumps({"layout": {"positions": positions}}), encoding="utf-8")
            exported = root / "exported.json"
            self.assertEqual(main([
                str(source), "-o", str(svg), "--layout-file", str(sidecar),
                "--post-layout", "align-arrange", "--export-layout", str(exported),
            ]), 0)
            self.assertEqual(json.loads(exported.read_text())["layout"]["positions"], positions)

            editor = WebEditor(WebEditorConfig(
                input_path=source, output_path=svg, layout_path=sidecar, png_path=None,
                host="127.0.0.1", port=0, open_browser=False, post_layout="align-arrange",
                debug_territory=False, target_aspect=None, png_scale=3, png_dpi=300, png_width=None,
            ))
            restored = editor.state()
            self.assertEqual(restored["positions"], positions)
            self.assertEqual(restored["svg"], svg.read_text(encoding="utf-8"))
