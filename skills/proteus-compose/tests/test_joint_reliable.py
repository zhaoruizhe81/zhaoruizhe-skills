"""Build the reliable firmware against the archived bus and a host register model."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "examples/stm32f401/joint/reliable/host.c"
ARCHIVE = ROOT / "build/stm32f401/joint-servo/src"
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")


@unittest.skipUnless(CC, "需要 C99 编译器 cc、clang 或 gcc")
class JointReliableTests(unittest.TestCase):
    def test_firmware(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "joint-test"
            flags = [CC, "-std=c99", "-O3", "-Wall", "-Wextra", str(HOST)]
            subprocess.run(
                [
                    *flags,
                    "-DCHECK_PRODUCTION",
                    "-isystem",
                    str(ARCHIVE),
                    "-Werror",
                    "-fsyntax-only",
                ],
                cwd=directory,
                check=True,
            )
            subprocess.run(
                [*flags, "-Werror", "-o", str(binary)], cwd=directory, check=True
            )
            for case in (
                "input",
                "recovery",
                "motion",
                "encoder",
                "records",
                "calibration",
                "concurrency",
                "drift",
                "interruption",
                "snapshot",
            ):
                with self.subTest(case=case):
                    result = subprocess.run(
                        [str(binary), case],
                        check=False,
                        cwd=directory,
                        timeout=10,
                        text=True,
                        capture_output=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.strip(), f"{case} PASS")


if __name__ == "__main__":
    unittest.main()
