"""Check real image loads against the field paths reserved before a batch starts."""
import json
import re
from dataclasses import replace
from unittest.mock import patch

from PIL import Image

from scripts.apps.catalog import ALL_SPECS
from scripts.capabilities import media
from scripts.cli import make_parser
from scripts.commands.render import read_requests
from scripts.content.scene import local_image
from scripts.core.plan import make_plans
from scripts.plugins import PluginRegistry
from test_plugin_manager import PluginHome


def probes():
    # Generate inputs independently of the declarations so a missing field cannot hide itself.
    for app, views in [('vmware', ('console', 'summary')), ('windows-client', ('browser',))]:
        for view in views:
            yield app, view, dict(screen='screen.png')
    message = dict(role='user', images=['messages.images.png'])
    for app in ('deepseek', 'qwen', 'coze', 'doubao', 'kimi', 'wenxin', 'xinghuo', 'yuanbao'):
        yield app, 'chat', dict(messages=[message], images=['images.png'])
    for app in ('coze', 'wenxin', 'xinghuo'):
        data = dict(avatar='avatar.png', messages=[message])
        if app != 'coze':
            data['images'] = ['images.png']
        yield app, 'agent', data
    for app in ('jimeng', 'wanxiang', 'kling', 'wenxin'):
        for view in ('image', 'video') if app != 'wenxin' else ('image',):
            yield app, view, dict(images=['images.png'], records=[dict(images=['records.images.png'],
                                                                       references=['records.references.png'])])
    for view in ('custom', 'agent'):
        yield 'haimian', view, dict(songs=[dict(title='Demo', cover='songs.cover.png')])
    for view in ('editor', 'captions', 'timeline', 'home', 'export'):
        yield 'jianying', view, dict(preview='preview.png', media=[dict(image='media.image.png')],
                                     drafts=[dict(image='drafts.image.png')],
                                     captions=[dict(text='字幕', image='captions.image.png')],
                                     tracks=[dict(clips=[dict(image='tracks.clips.image.png')])])


class SceneAssets(PluginHome):
    def setUp(self):
        super().setUp()
        self.src = self.root / 'scene.json'

    def plan(self, app, view, data):
        self.src.write_text(json.dumps(data), encoding='utf-16')
        args = ['--app', app, '--view', view, str(self.src), '-o', str(self.root / 'result.png')]
        return next(make_plans(next(read_requests(args, make_parser()))))

    def image(self, name):
        target = self.root / name
        with Image.new('RGB', (4, 3), 'green') as image:
            image.save(target)
        return target

    def test_every_image_view_reads_its_declared_preflight_paths(self):
        covered = set()
        for app, view, data in probes():
            with self.subTest(app=app, view=view):
                plan = self.plan(app, view, data)
                self.assertEqual((plan.spec.app, plan.spec.view), (app, view))
                fields = media.image_fields(plan.spec.assets, plan.spec.trim_assets)
                reserved = set(media.scene_images(self.src, fields))
                for filename in reserved:
                    self.image(filename.name)
                with patch('scripts.content.scene.check_image', wraps=media.check_image) as reads:
                    plan.spec.template.configure(plan)
                actual = {(re.sub(r'\[\d+\]', '', field), path) for (field, path), _ in reads.call_args_list}
                expected = set(plan.spec.assets)
                if app == 'jianying' and view != 'home':
                    expected.remove('drafts.image')  # Reserved for the shared project, shown only on Home.
                self.assertEqual(actual, {(field, self.root / f'{field}.png') for field in expected})
                self.assertEqual(reserved, {self.root / f'{field}.png' for field in plan.spec.assets})
                covered.add((app, view))
        self.assertEqual(covered, {(s.app, s.view) for s in ALL_SPECS if s.assets})

    def test_undeclared_field_fails_before_io_even_when_another_field_cached_the_image(self):
        self.image('frame.png')
        plan = self.plan('jy', 'editor', dict(media=[dict(image='frame.png')],
                                              captions=[dict(text='Demo', image='frame.png')]))
        for assets in ((), ('media.image',)):
            broken = replace(plan, spec=replace(plan.spec, assets=assets))
            field = 'captions.image' if assets else 'media.image'
            with self.subTest(assets=assets), patch('scripts.content.scene.read_bytes',
                                                    return_value=(self.root / 'frame.png').read_bytes()) as read:
                with self.assertRaisesRegex(ValueError, f'jianying/editor: {field}.*ViewSpec.assets'):
                    broken.spec.template.configure(broken)
                self.assertEqual(read.call_count, len(assets))
        self.assertTrue(plan.spec.template.configure(plan)['media'][0]['image'])

    def test_trimmed_and_literal_paths_are_protected(self):
        plain = self.image('frame.png')
        spaced = self.image(' frame.png')
        for app, view, data, expected in [('jy', 'editor', {'preview': ' frame.png '}, plain),
                                          ('vm', 'console', {'screen': ' frame.png'}, spaced)]:
            with self.subTest(app=app):
                plan = self.plan(app, view, data)
                fields = media.image_fields(plan.spec.assets, plan.spec.trim_assets)
                self.assertEqual(set(media.scene_images(self.src, fields)), {expected})
                with patch('scripts.content.scene.read_bytes', return_value=expected.read_bytes()) as read:
                    plan.spec.template.configure(plan)
                read.assert_called_once_with(expected)

    def test_paginated_reads_checked_without_leaking_context_to_caller(self):
        plan = self.plan('vm', 'summary', {'screen': 'frame.png'})
        self.image('frame.png')
        self.image('other.png')

        def pages(plan):
            yield local_image('frame.png', self.root, 'screen')
            yield local_image('other.png', self.root, 'screen')

        iterator = media.scene_call(pages, plan, paginate=True)
        self.assertTrue(next(iterator))
        self.assertTrue(local_image('other.png', self.root, 'outside'))
        with self.assertRaisesRegex(ValueError, 'vmware/summary: screen.*ViewSpec.assets'):
            next(iterator)
        self.assertTrue(local_image('other.png', self.root, 'outside'))

    def test_external_hook_checks_field_and_exact_source_path(self):
        entry = '''
import json
from scripts.content.scene import local_image
def configure(plan, clock=None):
    data = json.loads(plan.raw)
    return dict(text=local_image(data['file'], plan.request.input.parent, data['field']))
'''
        self.place('matlab', entry=entry, views=[dict(view='main', options=['width'], assets=['cover'])])
        self.image('still.png')
        with PluginRegistry(self.home).use():
            for field, cover in [('hidden', 'still.png'), ('cover', 'other.png')]:
                plan = self.plan('matlab', 'main', dict(cover=cover, field=field, file='still.png'))
                with self.assertRaisesRegex(ValueError, f'matlab/main: {field}.*ViewSpec.assets'):
                    plan.spec.template.configure(plan)
            plan = self.plan('matlab', 'main', dict(cover='still.png', field='cover', file='still.png'))
            self.assertTrue(plan.spec.template.configure(plan)['text'].startswith('data:image/png;'))
