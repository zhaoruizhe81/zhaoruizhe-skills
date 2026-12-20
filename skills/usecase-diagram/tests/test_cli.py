import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def cli(self, *args, stdin="", success=True):
        result = subprocess.run([sys.executable, "-B", "-S", "-m", "usecase_diagram", *args],
                                input=stdin, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def test_svg_icon_theme_and_report_without_pillow(self):
        out = self.folder / "diagram.svg"
        report = self.folder / "sub" / "layout.json"
        result = self.cli("examples/admin_icon_actor.json", "-o", out, "--check-layout",
                          "--report", report, "--auto-optimize", "--theme", "thesis")
        self.assertEqual(json.loads(result.stdout), json.loads(report.read_text()))
        root = ElementTree.parse(out).getroot()
        self.assertIn("Songti", root.get("font-family"))
        self.assertTrue(root.find(".//{*}image").get("href").startswith("data:image/png;base64,"))

    def test_stdin_check_only(self):
        result = self.cli("-", "--check-layout", stdin='{"usecases":[{"id":"中文"}]}')
        self.assertEqual(json.loads(result.stdout), {
            "node_overlaps": 0, "text_overflows": 0, "edge_node_collisions": 0,
            "label_overlaps": 0, "edge_crossings": 0, "clipped_elements": 0, "layout_score": 100})

    def test_bad_arguments_fail_before_output(self):
        out = self.folder / "file.png"
        for option, value in [("--scale", "nan"), ("--scale", "0"), ("--png-width", "-1"),
                              ("--png-height", "99999"), ("--report", out)]:
            with self.subTest(option=option, value=value):
                self.cli("-", "-o", out, option, value, stdin="{}", success=False)
                self.assertFalse(out.exists())

    def test_readable_missing_pillow_error(self):
        result = self.cli("-", "-o", self.folder / "out.png", stdin="{}", success=False)
        self.assertIn("pip install", result.stderr)

    def test_invalid_reference_does_not_replace_report(self):
        report = self.folder / "report.json"
        report.write_text("previous")
        result = self.cli("-", "--report", report, stdin='{"edges":[{"source":"a","target":"b"}]}',
                          success=False)
        self.assertIn("source", result.stderr)
        self.assertEqual(report.read_text(), "previous")
