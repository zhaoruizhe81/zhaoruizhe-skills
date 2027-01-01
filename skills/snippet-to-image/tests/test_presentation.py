import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import ImageChops

from scripts import snip
from scripts.cli import make_parser
from scripts.commands.render import read_requests
from scripts.core.plan import make_plans
from scripts.core.presentation import Annotation, parse_annotations
from scripts.core.request import Request
from scripts.engines.browser import Browser


def plan(*args):
    req = next(read_requests([*args, '--output', 'unused.png'], make_parser()))
    return next(make_plans(req))


class RequestTests(unittest.TestCase):
    def test_declared_aliases_accept_separate_and_attached_values(self):
        args = make_parser().parse_args(['--ui', 'windows', '--an', '--re', 'data.csv', '--u', 'test', '--v', 'editor'])
        self.assertEqual(vars(args), dict(ui_os='windows', ansi=True, result=[Path('data.csv')],
                                         username='test', view='editor'))
        self.assertEqual(make_parser().parse_args(['--ui-=linux']).ui_os, 'linux')

    def test_annotations_are_typed_and_reject_markup_as_selectors(self):
        self.assertEqual(parse_annotations('[{"target":"workspace"}]'), (Annotation('workspace'),))
        for item in ('[', {}, [None], [{}], [{'target': '#workspace'}], [{'target': 'x', 'class': 'a'}],
                     [{'target': 'x', 'color': 'red'}], [{'target': 'x', 'label': 'two\nlines'}],
                     [{'target': 'x', 'type': 'circle'}], [{'target': 'x'}] * 65):
            with self.subTest(item=item), self.assertRaises(ValueError):
                parse_annotations(item)

    def test_validation_precedes_launch(self):
        for values in (dict(ui_version='6'), dict(locale='fr'), dict(region='body'),
                       dict(annotations=(Annotation('missing'),)), dict(ui_scale=float('nan')),
                       dict(ui_scale=3.01), dict(ui_scale=2, width=300)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                next(make_plans(Request(text='OK', preset='xshell', output=Path('unused.png'), **values)))
        self.assertEqual(plan('--text', 'x', '--region', 'workspace').request.region, 'workspace')
        with self.assertRaisesRegex(ValueError, 'GUI'):
            plan('--text', 'x', '--region', 'line-0')

    def test_real_cli_archives_only_on_success_and_preserves_image_on_bad_dpi(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, XDG_CACHE_HOME=temp), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as errors:
            folder = Path(temp)
            args = ['render', '--output', str(folder / 'doc.png'), '--split-lines', '2', '--text']
            self.assertEqual(snip.main([*args, '1\n2\n3\n4\n5']), 0)
            first, last = folder / 'doc-001.png', folder / 'doc-003.png'
            original = first.read_bytes()
            self.assertEqual(snip.main([*args, 'x', '--dpi', '110000000']), 2)
            self.assertIn('--dpi must be at most', errors.getvalue())
            self.assertEqual(first.read_bytes(), original)
            batch = folder / 'jobs.json'
            batch.write_text(json.dumps({'items': [dict(text='x', output='doc.png', split_lines=2),
                                                  dict(input='missing.txt', output='oops.png')]}))
            self.assertEqual(snip.main(['batch', str(batch)]), 2)
            old = last.read_bytes()
            self.assertEqual(snip.main([*args, 'x']), 0)
            self.assertEqual(list(folder.glob('*.png')), [first])
            archived, = folder.glob('.snippet-to-image-archive/pages-*/doc-003.png')
            self.assertEqual(archived.read_bytes(), old)


class CaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gui = Browser()
        cls.addClassCleanup(cls.gui.close)
        try:
            cls.gui._launch()
        except ValueError as exc:
            if 'requirements.txt' in str(exc) or "Executable doesn't exist" in str(exc):
                raise unittest.SkipTest(str(exc).splitlines()[0]) from exc
            raise

    def render(self, *args):
        p = plan(*args)
        t = p.spec.template
        return self.gui.image(t, t.configure(p, clock=None), p.request.scale, request=p.request)

    def test_region_matches_split_and_hidden_targets_fail(self):
        args = ['--app', 'xshell', '--text', 'left', '--right-text', 'right', '--width', '810']
        with self.render(*args) as full, self.render(*args, '--region', 'right') as right:
            self.assertLess(right.width, full.width / 2)
            expected = full.crop((full.width - right.width, 0, full.width, full.height))
            self.assertIsNone(ImageChops.difference(right, expected).getbbox())
        for options in (['--frame', 'none', '--region', 'right-tabs'],
                        ['--region', 'right', '--annotations', '[{"target":"left-terminal"}]']):
            with self.assertRaisesRegex(ValueError, 'not visible'):
                self.render(*args, *options)
        self.assertEqual(self.gui.browser.contexts, [])

    def test_zoom_and_export_scale_are_independent(self):
        args = ['--app', 'xshell', '--text', 'ok', '--width', '801', '--rows', '2']
        with self.render(*args) as original, self.render(*args, '--ui-scale', '1.25') as zoomed, \
                self.render(*args, '--scale', '2') as doubled:
            self.assertEqual(zoomed.width, 801)
            self.assertAlmostEqual(zoomed.height, 1.25 * original.height, delta=1)
            self.assertEqual(doubled.size, tuple(2 * s for s in original.size))

    def test_arrow_and_box_track_scaled_target(self):
        args = ['--app', 'vm', '--view', 'summary', '--ui-version', '17', '--text', 'Demo',
                '--ui-scale', '1.25', '--region', 'summary']
        for kind, target in (('arrow', 'start-button'), ('box', 'devices')):
            annotation = json.dumps([dict(type=kind, target=target, color='#e60012')])
            with self.render(*args) as before, self.render(*args, '--annotations', annotation) as marked:
                self.assertEqual(before.size, marked.size)
                left, top, right, bottom = ImageChops.difference(before, marked).getbbox()
                if kind == 'arrow':
                    self.assertLess(left, marked.width / 4)
                    self.assertAlmostEqual(right - left, 80 * 1.25, delta=3)
                else:
                    self.assertGreater(bottom - top, 100)
                    self.assertLess(left, 20)
                colors = marked.getcolors(maxcolors=marked.width * marked.height)
                self.assertIn((230, 0, 18), (color for _, color in colors))

    def test_interface_language_changes_menus_only(self):
        args = ['--app', 'wireshark', '--input', str(Path(__file__).resolve().parents[1] / 'examples/wireshark/dns.json')]
        locales = ('zh-CN', 'en-US')
        for region in ('workspace', 'bytes'):
            with self.render(*args, '--region', region, '--locale', locales[0]) as zh, \
                    self.render(*args, '--region', region, '--locale', locales[1]) as en:
                same = zh.size == en.size and ImageChops.difference(zh, en).getbbox() is None
                self.assertEqual(same, region == 'bytes')
