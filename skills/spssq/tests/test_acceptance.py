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
CURRENT = ROOT / "dist/spssq-0.11-demo.zip"
if not CURRENT.is_file():
    CURRENT = ROOT / "dist/spssq-0.10-demo.zip"
DEMO = Path(
    os.environ.get("SPSSQ_DEMO", CURRENT if CURRENT.is_file() else ROOT / "dist/spssq-0.6-demo.zip")
)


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

    def _sample(self, name, *command):
        directory = self.folder / name
        with ZipFile(DEMO) as archive:
            if f"{name}/input.sav" not in archive.namelist():
                self.skipTest("Requires the 0.10 IBM 27 sample pack")
            for member in ("input.sav", "output.xml", "output.spv"):
                archive.extract(f"{name}/{member}", self.folder)
            if name == "unequal":
                archive.extract("unequal/params.json", self.folder)
        args = [
            *command,
            "--sav",
            str(directory / "input.sav"),
            "--spv",
            str(directory / "output.spv"),
            "--json",
        ]
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = cli.main(args)
        self.assertEqual(code, 0, stderr.getvalue())
        return json.loads(stdout.getvalue())

    @unittest.skipUnless(DEMO.is_file(), "Set SPSSQ_DEMO to the IBM 27 sample zip")
    def test_effects_for_unequal_groups(self):
        directory = self.folder / "unequal"
        report = self._sample(
            "unequal",
            "stats",
            "independent-t",
            "--params-file",
            str(directory / "params.json"),
            "--xml",
            str(directory / "output.xml"),
        )
        self.assertTrue(report["validated"] and report["spv_tables_verified"])
        self.assertEqual(report["oxml_checked"]["cells"], 36)
        self.assertEqual(report["spv_checked"], {"tables": 3, "cells": 36})
        stats = report["statistics"]
        self.assertEqual([g["n"] for g in stats["groups"]], [18, 30])
        effects = stats["effect_sizes"]
        self.assertAlmostEqual(effects["cohens_d"]["estimate"], -0.35701006535)
        self.assertAlmostEqual(effects["hedges_correction"]["estimate"], -0.35115208622)
        self.assertAlmostEqual(effects["glass_delta"]["estimate"], -0.31948712872)

    @unittest.skipUnless(DEMO.is_file(), "Set SPSSQ_DEMO to the IBM 27 sample zip")
    def test_value_labelled_frequency_bars(self):
        report = self._sample(
            "labelled",
            "oxml",
            "frequencies",
            str(self.folder / "labelled/output.xml"),
            "--variables",
            "group",
            "--bar-data",
        )
        self.assertTrue(
            report["tables_verified"] and report["spv_tables_verified"] and report["bar_data_verified"]
        )
        rows = report["results"]["group"]["categories"]
        self.assertEqual([(row["label"], row["count"]) for row in rows], [("一组", 2), ("二组", 3)])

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
                            self.assertIn("cohens_d", report["statistics"]["effect_sizes"])
                            self.assertFalse(
                                any(k.startswith("effect_sizes") for k in report["unverified"])
                            )
                            self.assertEqual(
                                report["oxml_checked"]["cells"], report["spv_checked"]["cells"]
                            )
        self.assertEqual((tables, cells, recomputed), (60, 750, 750))
