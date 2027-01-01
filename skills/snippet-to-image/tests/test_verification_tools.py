import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from tools import benchmark, ci, verify, visual_diff


class ToolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.old, self.new = self.root / 'old.png', self.root / 'new.png'
        self.mask = self.root / 'mask.png'

    def cli(self, tool, *args, code=0):
        command = ([verify.ROOT / 'tools/visual_diff.py'] if tool == 'visual_diff' else
                   [verify.ROOT / 'scripts/snip.py', tool])
        result = subprocess.run([sys.executable, '-B', *command, *args], cwd=self.root,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        self.assertEqual(result.stderr, '')
        return json.loads(result.stdout)

    def test_ci_checks_gui_through_snip_before_running_tests(self):
        with patch.object(ci, 'run', side_effect=[0, 0, 0, 1]) as run, \
                patch.object(unittest.defaultTestLoader, 'discover') as discover:
            self.assertEqual(ci.main([]), 1)
        run.assert_called_with('scripts/snip.py', 'doctor', '--gui')
        discover.assert_not_called()

    def test_verify_and_benchmark_require_snip_in_selected_skill(self):
        for tool in (verify, benchmark):
            with self.subTest(tool=tool.__name__), contextlib.redirect_stderr(io.StringIO()) as err, \
                    self.assertRaises(SystemExit) as error:
                tool.main(['--skill', str(self.root)])
            self.assertEqual(error.exception.code, 2)
            self.assertIn('scripts/snip.py', err.getvalue())

    def test_inventory_includes_each_example_batch_and_sql_output(self):
        batches = {}
        for path in verify.EXAMPLES.glob('*.json'):
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            if isinstance(data, dict) and 'items' in data:
                names = []
                for job in data['items']:
                    if job.get('sql_file') == 'queries.sql':
                        names.extend(['queries-001.png', 'queries-002.png'])
                    else:
                        names.append(job['output'])
                batches[path.stem] = names
        self.assertEqual(verify.SUITES, batches)
        outputs = [p for files in batches.values() for p in files]
        self.assertTrue(outputs)
        self.assertEqual(len(outputs), len(set(outputs)))
        self.assertEqual(batches['v3'], ['v3-summary.png', 'v3-terminal.png', 'v3-details.png'])

    def test_inventory_validation_is_independent_of_totals(self):
        inventory = self.root / 'suites.json'
        inventory.write_text('{"demo":["a.png"]}', encoding='utf-8')
        self.assertEqual(verify.load_suites(inventory), {'demo': ['a.png']})
        for invalid in ('{}', '[]', '{"": ["x.png"]}', '{"demo": []}', '{"demo": "x.png"}',
                        '{"demo": [null]}', '{"demo": ["../x.png"]}', '{"demo": ["x.jpg"]}',
                        '{"demo": ["a.png"], "demo": ["b.png"]}', '{"a": ["x.png"], "b": ["X.PNG"]}'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                inventory.write_text(invalid, encoding='utf-8')
                verify.load_suites(inventory)

    def test_default_and_explicit_legacy_suite_selection_without_rendering(self):
        legacy = ['terminals', 'database', 'xshell', 'windows', 'workspaces', 'idea-projects', 'eclipse',
                  'jupyter', 'creative', 'assistants', 'platforms', 'wireshark', 'vmware']
        self.assertEqual((len(legacy), sum(len(verify.SUITES[name]) for name in legacy)), (13, 85))
        row = dict(ok=True, files=[], returncode=0, generated=0, missing=[], unexpected=[])
        for names, args in [(list(verify.SUITES), []), (legacy, [arg for name in legacy for arg in ('--suite', name)])]:
            with patch.object(verify, 'verify_suite', return_value=row) as render, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(verify.main(['--report', str(self.root / 'report'), *args]), 0)
                self.assertEqual([call.args[0] for call in render.call_args_list], names)

    def test_report_cannot_write_into_or_link_to_baseline(self):
        baseline = self.root / 'reference'
        baseline.mkdir()
        original = baseline / 'linux.png'
        original.write_bytes(b'unchanged')
        linked = self.root / 'linked'
        linked.mkdir()
        (linked / 'diffs').symlink_to(baseline, target_is_directory=True)
        hard = self.root / 'hard'
        (hard / 'diffs').mkdir(parents=True)
        (hard / 'diffs' / 'windows.png').hardlink_to(original)
        alias = self.root / 'alias'
        alias.mkdir()
        (alias / 'report.json').symlink_to(original)
        for report, reference in [(baseline, baseline), (baseline / 'results', baseline),
                                  (self.root, self.root / 'diffs'), (linked, baseline),
                                  (hard, baseline), (alias, baseline)]:
            with self.subTest(report=report), patch.object(verify, 'verify_suite') as render, \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
                verify.main(['--baseline', str(reference), '--report', str(report), '--suite', 'terminals'])
            self.assertEqual(failure.exception.code, 2)
            render.assert_not_called()
        self.assertEqual(original.read_bytes(), b'unchanged')
        self.assertFalse((baseline / 'results').exists())

    def test_byte_only_change_is_optional_but_wrong_dpi_is_not(self):
        image = Image.new('RGB', (24, 24), 'red')
        image.save(self.old, dpi=(300, 300), compress_level=0)
        image.save(self.new, dpi=(300, 300), compress_level=9)
        result = self.cli('visual_diff', self.old, self.new, '--output', self.mask, '--dpi', '300')
        self.assertTrue(result['byte_diff'])
        self.assertFalse(result['pixel_diff'])
        self.assertFalse(self.mask.exists())
        strict = self.cli('visual_diff', self.old, self.new, '--strict-bytes', code=1)
        self.assertEqual(strict['issues'], ['byte_diff'])
        image.save(self.new, dpi=(300, 72))
        self.assertEqual(visual_diff.compare(self.old, self.new, dpi=300)['issues'], ['actual_dpi'])
        image.save(self.old)
        self.assertEqual(visual_diff.compare(self.old, self.new, dpi=300)['issues'], ['baseline_dpi', 'actual_dpi'])

    def test_rgba_changes_are_exact_but_preview_uses_blocks(self):
        image = Image.new('RGBA', (25, 24), (0, 0, 0, 0))
        image.save(self.old)
        image.putpixel((3, 4), (0, 1, 0, 0))
        image.putpixel((24, 16), (0, 0, 0, 1))
        image.save(self.new)
        result = self.cli('visual_diff', self.old, self.new, '--output', self.mask, code=1)
        self.assertEqual(result['changed_pixels'], 2)
        self.assertEqual(result['bbox'], [3, 4, 25, 17])
        with Image.open(self.mask) as preview:
            self.assertEqual(preview.size, image.size)
            self.assertEqual(preview.getpixel((0, 0)), 3)
            self.assertEqual(preview.getpixel((24, 23)), 3)
            self.assertEqual(preview.getpixel((12, 12)), 0)
        with self.assertRaises(ValueError):
            visual_diff.compare(self.old, self.new, output=self.old)

    def test_dimension_changes_count_only_nonoverlapping_pixels(self):
        Image.new('RGBA', (5, 3)).save(self.old)
        Image.new('RGBA', (3, 4)).save(self.new)
        result = visual_diff.compare(self.old, self.new, output=self.mask)
        self.assertEqual(result['changed_pixels'], 9)
        with Image.open(self.mask) as preview:
            self.assertEqual(preview.size, (5, 4))
            self.assertEqual([preview.getpixel(pos) for pos in [(4, 1), (1, 3), (4, 3)]], [1, 2, 0])

    def test_missing_corrupt_and_truncated_png(self):
        Image.new('RGB', (4, 4)).save(self.old)
        data = bytearray(self.old.read_bytes())
        self.new.write_bytes(data[:-1])
        self.assertEqual(visual_diff.compare(self.old, self.new)['issues'], ['actual_invalid_png'])
        data[data.index(b'IDAT') + 4] ^= 1
        self.new.write_bytes(data)
        result = visual_diff.compare(self.root / 'missing.png', self.new)
        self.assertEqual(result['issues'], ['baseline_missing', 'actual_invalid_png'])
        self.assertIsNone(result['pixel_diff'])
        self.assertIsNone(result['byte_diff'])

    def test_caches_and_external_output_guard(self):
        with patch.dict(os.environ, {'XDG_CACHE_HOME': '/original', 'PLAYWRIGHT_BROWSERS_PATH': ''}), \
                patch.object(sys, 'platform', 'linux'):
            env = verify.render_env(self.root)
            self.assertEqual(env['PLAYWRIGHT_BROWSERS_PATH'], '/original/ms-playwright')
            self.assertEqual(os.environ['XDG_CACHE_HOME'], '/original')
            os.environ['PLAYWRIGHT_BROWSERS_PATH'] = '0'
            self.assertEqual(verify.render_env(self.root)['PLAYWRIGHT_BROWSERS_PATH'], '0')
        manifest = self.root / 'batch.json'
        for fields in [{'output': '../file.png'}, {'output': '/file.png'}, {'output_dir': '~'}]:
            manifest.write_text(json.dumps({'defaults': fields, 'items': [{}]}), encoding='utf-8')
            with self.assertRaises(ValueError):
                verify.check_targets(manifest)

    def test_partial_failure_and_unexpected_png_do_not_leak_renderer_logs(self):
        entry = self.root / 'scripts' / 'snip.py'
        entry.parent.mkdir()
        entry.write_text('''import os, sys
from pathlib import Path
from PIL import Image
folder = Path.cwd()
assert sys.argv[1:] == ['batch', str(folder / 'terminals.json')]
assert (folder / 'terminals.json').is_file() and not list(folder.glob('*.png'))
assert (folder / 'creative' / 'coast-1.jpg').is_file()
for key in ('XDG_CACHE_HOME', 'SNIPPET_CACHE_HOME'):
    assert Path(os.environ[key]).is_relative_to(folder.parent)
print('private-source-content', file=sys.stderr)
print('private-source-content')
Image.new('RGB', (8, 8), 'blue').save('windows.png', dpi=(300, 300))
Path('linux.png').write_bytes(b'private-source-content')
Path('unexpected.PNG').touch()
sys.exit(7)
''', encoding='utf-8')
        report = self.root / 'result'
        baseline = self.root / 'reference'
        baseline.mkdir()
        for name in verify.SUITES['terminals']:
            Image.new('RGB', (8, 8), 'red').save(baseline / name, dpi=(300, 300))
        summary = self.cli('verify', '--suite', 'terminals', '--skill', self.root, '--baseline', baseline,
                           '--report', report, code=1)
        self.assertEqual((summary['unexpected'], summary['pixel_diffs'], summary['byte_diffs']), (1, 1, 2))
        self.assertEqual((summary['missing'], summary['missing_baselines'], summary['render_failures']), (1, 0, 1))
        raw = (report / 'report.json').read_text(encoding='utf-8')
        self.assertNotIn('private-source-content', raw)
        self.assertNotIn(str(self.root), raw)
        suite = json.loads(raw)['suites'][0]
        self.assertEqual(suite['returncode'], 7)
        self.assertEqual(suite['missing'], ['macos.png'])
        self.assertEqual(suite['unexpected'], ['unexpected.PNG'])
        self.assertEqual([f['issues'] for f in suite['files']], [['pixel_diff'], ['actual_invalid_png'], ['actual_missing']])
        self.assertEqual(list(report.rglob('*.png')), [report / suite['files'][0]['mask']])

    def test_successful_process_must_produce_expected_files(self):
        entry = self.root / 'scripts' / 'snip.py'
        entry.parent.mkdir()
        entry.write_text('''import sys
from pathlib import Path
work = Path.cwd()
if sys.argv[1] == 'batch':
    assert sys.argv[2:] == [str(work / 'terminals.json')]
else:
    assert sys.argv[1:] == ['render', '--ansi', '--input', str(work / 'input.log'),
                           '--split-lines', '50', '--output', str(work / 'page.png')]
''', encoding='utf-8')
        summary = self.cli('verify', '--suite', 'terminals', '--skill', self.root, '--report', self.root / 'report', code=1)
        self.assertEqual((summary['generated'], summary['passed'], summary['render_failures']), (0, 0, 0))
        result = self.cli('benchmark', '--case', 'log', '--skill', self.root, '--lines', '51', '--repeat', '2', code=1)
        self.assertEqual([s['expected_pngs'] for s in result['samples']], [2, 2])
        self.assertTrue(all(s['returncode'] == 0 and not s['ok'] for s in result['samples']))

    def test_benchmark_counts_generated_records_and_gui_jobs(self):
        for case, count in [('log', 2), ('grid', 3), ('mysql', 3), ('gui', 2)]:
            args, names = benchmark.prepare(self.root, case, count)
            if case == 'gui':
                self.assertEqual(args, ['batch', self.root / 'batch.json'])
                batch = json.loads(args[1].read_text(encoding='utf-8'))
                self.assertEqual(batch, {'version': 2, 'items': [
                    {'app': 'xshell', 'text': f'job {i}\n\x1b[32mOK\x1b[0m', 'output': f'gui-{i}.png'}
                    for i in (1, 2)]})
                self.assertEqual(names, {'gui-1.png', 'gui-2.png'})
            else:
                source = self.root / ('input.log' if case == 'log' else 'input.csv')
                expected = {'log': ['--ansi'], 'grid': ['--app', 'navicat', '--frame', 'none', '--grid'],
                            'mysql': ['--app', 'mysql', '--frame', 'none', '--mysql-table']}[case]
                self.assertEqual(args, ['render', *expected, '--input', source, '--split-lines', '50',
                                        '--output', self.root / 'page.png'])
                lines = source.read_text(encoding='utf-8').splitlines()
                self.assertEqual(len(lines), count + int(case in ('grid', 'mysql')))
                self.assertEqual(names, {'page-001.png'})


if __name__ == '__main__':
    unittest.main()
