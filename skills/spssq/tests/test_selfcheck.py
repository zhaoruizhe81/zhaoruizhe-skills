"""Selfcheck uses real bundled examples, but no live IBM or desktop session."""

import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import selfcheck
from spssq import win32desktop

ROOT = Path(__file__).resolve().parents[1]


class SelfcheckTests(unittest.TestCase):
    @unittest.skipUnless(sys.version_info >= (3, 11), "tomllib requires Python 3.11")
    def test_requirements_match_project(self):
        import tomllib

        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        dependencies = {name: version for name, (version, _) in selfcheck.OFFLINE.items()}
        expected = {f"{name}>={version}" for name, version in dependencies.items()}
        expected.update(
            f"{name}>={version}; sys_platform == 'win32'"
            for name, (version, _) in {**selfcheck.GUI, **selfcheck.WINDOWS}.items()
            if name not in dependencies
        )
        self.assertEqual(set(project["dependencies"]), expected)

    @unittest.skipIf(sys.platform == "win32", "Windows discovery covered separately with mocks")
    def test_offline_cli_from_other_directory_without_writes(self):
        # Run the real entry point in a fresh interpreter, including imports.
        guard = """
import os, runpy, sys
events = []
def observe(event, args):
    if event == 'open' and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
        events.append((event, str(args[0])))
    if event in ('os.mkdir', 'os.remove', 'os.rename', 'sqlite3.connect', 'subprocess.Popen', 'socket.connect'):
        events.append((event, str(args[0])))
sys.argv.pop(0)
sys.addaudithook(observe)
try:
    runpy.run_path(sys.argv[0], run_name='__main__')
finally:
    if events:
        raise RuntimeError(events)
"""
        proc = subprocess.run(
            [sys.executable, "-c", guard, str(ROOT / "scripts/selfcheck.py"), "--json"],
            cwd=ROOT / "tests",
            capture_output=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))
        self.assertEqual(len(proc.stdout.splitlines()), 1)
        result = json.loads(proc.stdout)
        self.assertTrue(result["ok"])
        self.assertEqual(result["require"], "offline")
        self.assertEqual(result["offline"]["missing"], [])
        self.assertEqual(result["offline"]["packages"].keys(), selfcheck.OFFLINE.keys())
        self.assertIn("data/练习 01.sav", result["offline"]["examples"])
        self.assertIn("data/survey.sav + verify-factor.json", result["offline"]["examples"])
        self.assertIn("report.json", result["offline"]["examples"])

    def test_requirement_controls_exit_code(self):
        for mode in selfcheck.MODES:
            with (
                self.subTest(mode=mode),
                patch.object(selfcheck.sys, "platform", "linux"),
                patch.object(
                    win32desktop, "resolve_exe", side_effect=AssertionError("Windows discovery")
                ) as resolve,
                redirect_stdout(io.StringIO()) as out,
            ):
                code = selfcheck.main(["--require", mode, "--json"])
                resolve.assert_not_called()
                result = json.loads(out.getvalue())
                self.assertEqual(result["require"], mode)
                self.assertEqual(code, 0 if mode == "offline" else 1)
                self.assertEqual(result["ok"], mode == "offline")
                for name in ("engine", "gui"):
                    self.assertEqual(result[name]["status"], "unsupported")
                    self.assertIn("Windows", result[name]["missing"][0])

    def test_missing_outdated_and_broken_imports(self):
        versions = [selfcheck.metadata.PackageNotFoundError("pyreadstat"), "2.0.9", "2.5.0"]
        with (
            patch.object(selfcheck.metadata, "version", side_effect=versions),
            patch.object(selfcheck, "import_module", side_effect=[object(), OSError("ABI mismatch")]),
        ):
            missing = []
            selfcheck.packages(
                {k: selfcheck.OFFLINE[k] for k in ("pyreadstat", "pandas", "numpy")}, missing
            )
        self.assertEqual(
            missing,
            ["pyreadstat>=1.3.1", "pandas>=2.1，当前 2.0.9", "numpy (numpy) OSError ABI mismatch"],
        )

    def test_unusable_local_package_fails_even_if_dependencies_are_installed(self):
        with patch("spssq.cli.main", None), patch.object(selfcheck.sys, "platform", "linux"):
            result = selfcheck.check()
        self.assertFalse(result["ok"])
        self.assertIn("spssq.cli:main", " ".join(result["offline"]["missing"]))

    def test_examples_must_be_usable(self):
        with (
            patch.object(selfcheck.sys, "platform", "linux"),
            patch("spssq.data.expected", return_value={"group": {}}),
            patch("spssq.spv_chart.validate_chart", side_effect=ValueError("bad chart")),
            patch("spssq.questionnaire.analyze", return_value={"n": 0}),
        ):
            result = selfcheck.check()
        self.assertFalse(result["ok"])
        errors = " ".join(result["offline"]["missing"])
        for text in ("练习 01.sav", "survey.sav", "report.json", "bad chart"):
            self.assertIn(text, errors)

    def test_absent_example_files(self):
        missing = []
        self.assertEqual(selfcheck.example_checks(ROOT / "missing-examples", missing), [])
        self.assertIn("frequencies.sps", " ".join(missing))
        self.assertIn("verify-factor.json", " ".join(missing))

    def windows(self, *, absent=(), locked=False):
        exe = str(ROOT / "IBM/stats.exe")
        with (
            patch.object(selfcheck.sys, "platform", "win32"),
            patch.object(selfcheck, "import_module"),
            patch.object(selfcheck.util, "find_spec", return_value=object()),
            patch.object(selfcheck.metadata, "version", return_value="999"),
            patch.object(win32desktop, "resolve_exe", return_value=exe) as resolve,
            patch.object(win32desktop, "native") as native,
            patch.object(Path, "is_file", lambda path: path.name not in absent),
        ):
            if locked:
                native.return_value.check_session.side_effect = RuntimeError("locked")
            groups = selfcheck.windows_checks([], exe)
            resolve.assert_called_once_with(exe, [])
            native.return_value.check_session.assert_called_once_with()
            native.return_value.windows.assert_not_called()
            return groups

    def test_windows_static_conditions_are_not_an_ibm_run(self):
        engine, gui = self.windows()
        for item in (engine, gui):
            self.assertTrue(item["ok"])
            self.assertIn("IBM 许可", item["unverified"])
        self.assertNotIn("pywinauto", engine["packages"])
        self.assertIn("pywinauto", gui["packages"])

    def test_locked_desktop_and_missing_jab_do_not_block_engine(self):
        engine, gui = self.windows(absent={"WindowsAccessBridge-64.dll"}, locked=True)
        self.assertTrue(engine["ok"])
        self.assertFalse(gui["ok"])
        self.assertIn("locked", " ".join(gui["missing"]))
        self.assertIn("WindowsAccessBridge-64.dll", " ".join(gui["missing"]))

    def test_both_windows_modes_require_ibm_python(self):
        for item in self.windows(absent={"statisticspython3.bat"}):
            self.assertFalse(item["ok"])
            self.assertIn("statisticspython3.bat", item["missing"])
