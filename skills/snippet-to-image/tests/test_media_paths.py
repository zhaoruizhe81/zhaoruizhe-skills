"""Direct images keep the request path, independent of the label shown by the app."""
import base64
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from scripts.capabilities import media
from scripts.cli import make_parser
from scripts.commands.render import read_requests
from scripts.content.scene import local_image
from scripts.core.limits import read_bytes
from scripts.core.output import Output, Page
from scripts.core.plan import make_plans
from scripts.plugins import PluginRegistry


class MediaPaths(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root),
                         SNIPPET_PLUGIN_HOME=str(self.root / 'plugins'))
        env.start()
        self.addCleanup(env.stop)
        self.parser = make_parser()

    def plan(self, app, source, output='unused.png'):
        args = [str(source), '--app', app, '-o', str(self.root / output)]
        return next(make_plans(next(read_requests(args, self.parser))))

    def check_still(self, app, source, expected):
        plan = self.plan(app, source, expected)
        out = Output()
        out.protect(plan.request)
        with self.assertRaisesRegex(ValueError, 'overwrite an input'):
            out.save(plan, Page(None, lambda: self.fail('overwrote the source image')))
        with patch('scripts.content.scene.read_bytes', wraps=read_bytes) as read:
            config = plan.spec.template.configure(plan)
        read.assert_called_once_with(Path(source).expanduser())
        url = config['preview' if app == 'jy' else 'screen']
        self.assertEqual(base64.b64decode(url.split(',', 1)[1]), expected.read_bytes())
        if app == 'jy':
            self.assertEqual(config['media'][0]['image'], url)
            self.assertEqual(config['ratio'], '9:16')

    def test_leading_space_with_and_without_plain_sibling(self):
        spaced = self.root / ' ref.png'
        Image.new('RGB', (18, 32), 'red').save(spaced)
        for both in (False, True):
            if both:
                Image.new('RGB', (32, 18), 'blue').save(self.root / 'ref.png')
            for app in ('jy', 'vm'):
                with self.subTest(app=app, both=both):
                    self.check_still(app, spaced, spaced)

    def test_only_the_complete_input_expands_home(self):
        still = self.root / 'shots' / '~take.png'
        still.parent.mkdir()
        Image.new('RGB', (18, 32), 'red').save(still)
        for source in (still, '~/shots/~take.png', os.path.relpath(still)):
            for app in ('jy', 'vm'):
                with self.subTest(app=app, source=source):
                    self.check_still(app, source, still)

    def test_direct_image_check_rejects_a_rewritten_path_before_reading(self):
        Image.new('RGB', (18, 32), 'red').save(self.root / ' ref.png')
        Image.new('RGB', (32, 18), 'blue').save(self.root / 'ref.png')
        for app, field in (('jy', 'media.image'), ('vm', 'screen')):
            plan = self.plan(app, self.root / ' ref.png')
            with self.subTest(app=app), patch('scripts.content.scene.read_bytes', wraps=read_bytes) as read:
                with self.assertRaisesRegex(ValueError, 'input image'):
                    media.scene_call(lambda p: local_image('ref.png', p.request.input.parent, field), plan)
                read.assert_not_called()

    def test_explicit_scene_paths_keep_their_own_whitespace_rules(self):
        folder = self.root / 'scenes'
        folder.mkdir()
        src = folder / 'shot.json'
        for name, color in [('ref.png', 'red'), (' ref.png', 'blue')]:
            Image.new('RGB', (18, 32), color).save(folder / name)
        for app, field, name, expected in [('jy', 'preview', ' ref.png ', 'ref.png'),
                                            ('jy', 'preview', ' ref.png', 'ref.png'),
                                            ('vm', 'screen', ' ref.png', ' ref.png'),
                                            ('jy', 'preview', ' ~/scenes/ref.png ', 'ref.png')]:
            with self.subTest(app=app, name=name):
                src.write_text(json.dumps({field: name}), encoding='utf-8')
                source = Path('~/scenes/shot.json')
                plan = self.plan(app, source)
                fields = media.image_fields(plan.spec.assets, plan.spec.trim_assets)
                self.assertEqual(set(media.scene_images(source, fields)), {folder / expected})
                with patch('scripts.content.scene.read_bytes', wraps=read_bytes) as read:
                    plan.spec.template.configure(plan)
                read.assert_called_once_with(folder / expected)

    def test_batch_reserves_exact_spelling_before_writing_a_sibling(self):
        registry = PluginRegistry(self.root / 'plugins')
        source, manifest = self.root / 'scene.json', self.root / 'jobs.json'
        plain, spaced = self.root / 'ref.png', self.root / ' ref.png'
        for app, field, actual, sibling in [('vm', 'screen', spaced, plain), ('jy', 'preview', plain, spaced)]:
            source.write_text(json.dumps({field: spaced.name}), encoding='utf-8')
            for target in (actual, sibling):
                with self.subTest(app=app, output=target.name):
                    for path, color in ((actual, 'red'), (sibling, 'blue')):
                        Image.new('RGB', (4, 3), color).save(path)
                    original, other = actual.read_bytes(), sibling.read_bytes()
                    result = self.root / 'screen.png'
                    result.unlink(missing_ok=True)
                    jobs = [dict(text='new', output=target.name),
                            dict(app=app, input=source.name, output=result.name)]
                    manifest.write_text(json.dumps(dict(version=2, items=jobs)), encoding='utf-8')
                    out, err = io.StringIO(), io.StringIO()
                    with (redirect_stdout(out), redirect_stderr(err),
                          patch('scripts.engines.browser.Browser.render',
                                side_effect=lambda _: Image.new('RGB', (3, 3), 'green'))):
                        status = registry.run(['batch', str(manifest), '--json'])
                    reply = json.loads(out.getvalue())
                    self.assertEqual(actual.read_bytes(), original)
                    if target == actual:
                        self.assertEqual(status, 2, reply)
                        self.assertIn('item 1: output would overwrite an input file', reply['error'])
                        self.assertFalse(result.exists())
                        self.assertEqual(sibling.read_bytes(), other)
                    else:
                        self.assertEqual(status, 0, reply)
                        self.assertEqual(reply['count'], 2)
                        self.assertTrue(result.is_file())
                        self.assertNotEqual(sibling.read_bytes(), other)
