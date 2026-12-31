"""Run two 1 ms firmware controllers with independent inputs and 5 ms frames."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


HOST = Path(__file__).resolve().parents[1] / "examples/dual/host.c"
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")


@unittest.skipUnless(CC, "需要 C99 编译器 cc、clang 或 gcc")
class DualControlTests(unittest.TestCase):
    def test_dual_control(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "dual-test"
            subprocess.run(
                [CC, "-std=c99", "-O3", "-Wall", "-Wextra", "-Werror", str(HOST), "-o", str(binary)],
                cwd=directory,
                check=True,
            )
            for case in ("jog", "home", "commands", "clamps", "interlock", "timeout", "faults", "motion"):
                with self.subTest(case=case):
                    result = subprocess.run(
                        [str(binary), case], cwd=directory, capture_output=True, text=True, timeout=5
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.strip(), f"{case} PASS")


if __name__ == "__main__":
    unittest.main()
