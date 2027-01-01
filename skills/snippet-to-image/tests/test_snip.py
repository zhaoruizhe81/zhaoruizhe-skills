"""Public snip commands, including their file and machine-readable contracts."""
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from PIL import Image

from scripts import __version__, snip
from scripts.cli import make_parser
from scripts.render_snippet import main as legacy
from tools.visual_diff import fingerprint, compare_fingerprint


class SnipTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name).resolve()

    def call(self, *args, status=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = snip.main([*map(str, args), '--json'])
        self.assertEqual(code, status, (out.getvalue(), err.getvalue()))
        data = json.loads(out.getvalue())
        self.assertEqual(data['ok'], status == 0)
        if status == 2:
            self.assertTrue(data['error'])
        return data

    def test_cold_version_from_other_directory(self):
        result = subprocess.run([sys.executable, '-S', '-B', snip.__file__, 'version', '--json'],
                                cwd=self.work, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)['version'], __version__)

    def test_error_contract(self):
        for argv in [('render', '--frame', 'oops'), ('render', 'a.py', '--text', 'x'),
                     ('render', '--app', 'missing-demo', 'file.txt'), ('render', '--text', 'abc'),
                     ('render', '--app', 'idea', '--preset', 'cmd'), ('batch',), ('doctor', '--bad'),
                     ('benchmark', '--repeat', '0'), ('verify', '--suite', 'missing-demo'),
                     ('plugin', 'create'), ('info',), ('version', 'bad'), ('unknown',)]:
            with self.subTest(argv=argv):
                self.call(*argv, status=2)

    def test_workspace_and_preset_defaults(self):
        parser = make_parser(unified=True)
        def request(*args):
            return snip._request(vars(parser.parse_args(['demo.py', *args])), parser)
        for app in ('vscode', 'idea', 'navicat'):
            job = request('--app', app)
            self.assertEqual((job.view, job.frame), ('editor', 'workspace'))
            frames = self.call('views', app)['views']
            self.assertEqual(next(r['default_frame'] for r in frames if r['framed'] and r['view'] == 'editor'),
                             job.frame)
        self.assertEqual(request('--app', 'vscode', '--ansi').view, 'terminal')
        self.assertEqual(request('--app', 'vscode', '--frame', 'none').frame, 'none')
        self.assertIsNone(request('--preset', 'vscode-dark').view)
        self.assertEqual(request('--app', 'vscode-light').preset, 'vscode-light')
        self.assertEqual(snip._request({'_file': Path('img.PNG')}, parser).output, Path('img-snippet.png'))

    def test_default_output_matches_existing_workspace(self):
        source = self.work / '数字 demo.py'
        source.write_text('print(123)', encoding='utf-8')
        target = self.work / 'legacy.png'
        data = self.call('render', source, '--app', 'vscode', '--view', 'editor')
        self.assertEqual(data['outputs'], [str(source.with_suffix('.png'))])
        with redirect_stdout(io.StringIO()):
            legacy(['--input', str(source), '--preset', 'vscode-dark', '--view', 'editor',
                    '--frame', 'workspace', '--output', str(target)])
        self.assertEqual(target.read_bytes(), source.with_suffix('.png').read_bytes())

    def test_batch_relative_paths_and_protection(self):
        manifest = self.work / 'jobs.json'
        jobs = [{'text': 'one', 'output': 'a.png'}, {'input': 'a.png', 'output': 'b.png'}]
        manifest.write_text(json.dumps(dict(version=2, items=jobs)), encoding='utf-8')
        self.call('batch', manifest, status=2)
        self.assertFalse((self.work / 'a.png').exists())
        jobs[1] = {'text': 'two', 'output': 'b.png'}
        manifest.write_text(json.dumps(dict(version=2, items=jobs)), encoding='utf-8')
        result = self.call('batch', manifest)
        self.assertEqual(result['outputs'], [str(self.work / x) for x in ('a.png', 'b.png')])

    def test_portable_reference_distinguishes_encoding_and_pixels(self):
        path = self.work / 'out.png'
        im = Image.new('RGB', (32, 32), 'white')
        im.save(path, compress_level=0, dpi=(300, 300))
        ref = json.loads(json.dumps(fingerprint(path)))
        self.assertTrue(compare_fingerprint(ref, path, strict_bytes=True, dpi=300)['ok'])
        im.save(path, compress_level=9, dpi=(300, 300))
        self.assertTrue(compare_fingerprint(ref, path)['ok'])
        self.assertEqual(compare_fingerprint(ref, path, strict_bytes=True)['issues'], ['byte_diff'])
        im.putpixel((1, 1), (0, 1, 2))
        im.save(path)
        self.assertCountEqual(compare_fingerprint(ref, path, dpi=300)['issues'], ['actual_dpi', 'pixel_diff'])
