#!/usr/bin/env python3
"""Local or CI checks. Pixel baselines are opt-in because fonts vary across hosts."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.run([sys.executable, '-B', *args], cwd=ROOT).returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, help='Compare examples against a PNG directory after tests')
    parser.add_argument('--report', type=Path, help='Output directory for the comparison report')
    parser.add_argument('--strict-bytes', action='store_true', help='Also require byte-identical PNG files')
    parser.add_argument('--allow-skips', action='store_true', help='Allow missing platform-specific fonts in tests')
    args = parser.parse_args(argv)
    if (args.report or args.strict_bytes) and not args.baseline:
        parser.error('--report and --strict-bytes require --baseline')
    if (run('tools/plugin_manifest.py', '--check') or run('tools/capabilities.py', '--check')
            or run('tools/fingerprints.py', '--check') or run('scripts/snip.py', 'doctor', '--gui')):
        return 1
    sys.path.insert(0, str(ROOT))
    suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests'))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or not result.testsRun:
        return 1
    if result.skipped and not args.allow_skips:
        print('Skipped tests require review. See the test log above.', file=sys.stderr)
        return 1
    if args.baseline:
        compare = ['scripts/snip.py', 'verify', '--baseline', args.baseline.expanduser().resolve()]
        if args.report:
            compare.extend(['--report', args.report.expanduser().resolve()])
        if args.strict_bytes:
            compare.append('--strict-bytes')
        return run(*compare)
    return 0


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as isolated:
        os.environ['SNIPPET_PLUGIN_HOME'] = isolated
        raise SystemExit(main())
