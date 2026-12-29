"""Exercise public CLI arguments, including the optional paired IBM 27 sample pack."""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from spssq import cli

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "evals/acceptance.json").read_bytes())
DEMO = Path(os.environ.get("SPSSQ_DEMO", ROOT / "dist/spssq-0.6-demo.zip"))


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        env = patch.dict(os.environ, LOCALAPPDATA=str(self.folder))
        env.start()
        self.addCleanup(env.stop)

    def run_case(self, method, extra):
        params, key, expected = CASES[method]
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = cli.main(
                [
                    "stats",
                    method,
                    "--sav",
                    str(ROOT / "examples/data/survey.sav"),
                    "--params",
                    json.dumps(params),
                    "--json",
                    *extra,
                ]
            )
        self.assertEqual(code, 0, stderr.getvalue())
        report = json.loads(stdout.getvalue())
        self.assertEqual(report["n"], 60)
        self.assertEqual(report["validated"], bool(extra))
        self.assertEqual(report["spv_tables_verified"], bool(extra))
        value = report["statistics"]
        for part in key.split("."):
            value = value[int(part) if part.isdecimal() else part]
        self.assertAlmostEqual(value, expected, places=9)
        return report

    def test_offline(self):
        self.assertEqual(len(CASES), 10)
        for method in CASES:
            with self.subTest(method=method):
                self.run_case(method, [])

    @unittest.skipUnless(DEMO.is_file(), "Set SPSSQ_DEMO to the IBM 27 sample zip")
    def test_bilingual(self):
        tables = cells = recomputed = 0
        with ZipFile(DEMO) as archive:
            self.assertEqual(
                archive.read("survey.sav"), (ROOT / "examples/data/survey.sav").read_bytes()
            )
            for language in ("zh", "en"):
                for method in CASES:
                    with self.subTest(language=language, method=method):
                        extra = []
                        for extension in ("xml", "spv"):
                            target = self.folder / f"output.{extension}"
                            target.write_bytes(archive.read(f"{language}/{method}/output.{extension}"))
                            extra.extend(["--" + extension, str(target)])
                        report = self.run_case(method, extra)
                        tables += report["spv_checked"]["tables"]
                        cells += report["spv_checked"]["cells"]
                        recomputed += report["oxml_checked"]["cells"]
                        if method.endswith("-t"):
                            self.assertIn("effect_sizes", report["unverified"])
        self.assertEqual((tables, cells, recomputed), (60, 750, 694))
