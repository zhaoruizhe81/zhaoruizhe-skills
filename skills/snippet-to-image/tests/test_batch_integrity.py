"""Exercise input protection across the public batch command and real PNG writes."""
import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from PIL import Image

from scripts.engines.browser import Browser
from scripts.plugins import PluginRegistry
from test_plugin_manager import PluginHome


SCENE = 'project/scene.json'
STILL = 'project/still.png'


class BatchIntegrity(PluginHome):
    def setUp(self):
        super().setUp()
        self.registry = PluginRegistry(self.home)
        self.manifest = self.root / 'jobs.json'
        scene = self.root / SCENE
        scene.parent.mkdir()
        data = dict(preview='still.png', captions=[dict(text='A', image='caption.png')],
                    songs=[dict(cover='cover.png')])
        scene.write_text(json.dumps(data), encoding='utf-8')
        with Image.new('RGB', (3, 2), 'green') as image:
            image.save(self.root / 'control.png')
        self.original = (self.root / 'control.png').read_bytes()
        for name in (STILL, 'project/caption.png', 'ref.png'):
            (self.root / name).write_bytes(self.original)

    def command(self, *args, status=0):
        out, err = io.StringIO(), io.StringIO()
        with (redirect_stdout(out), redirect_stderr(err),
              patch.dict(os.environ, XDG_CACHE_HOME=str(self.root / 'cache'))):
            code = self.registry.run([*args, '--json'])
        self.assertEqual(code, status, out.getvalue() + err.getvalue())
        reply = json.loads(out.getvalue())
        self.assertIs(reply['ok'], status == 0)
        return reply, err.getvalue()

    def disable(self):
        result, _ = self.command('plugin', 'disable', 'jianying')
        self.assertFalse(result['enabled'])

    def batch(self, data, status=2):
        self.manifest.write_text(json.dumps(data), encoding='utf-8')
        # Substitute only the pixels. A missed conflict must still replace the file on disk.
        with patch.object(Browser, 'render', side_effect=lambda page: Image.new('RGB', (4, 2), 'red')):
            reply, progress = self.command('batch', str(self.manifest), status=status)
        self.assertEqual(reply['command'], 'batch')
        return reply, progress

    def jobs(self, *items, legacy=False, defaults=None, status=2):
        data = dict(defaults=defaults or {}, items=items)
        if not legacy:
            data['version'] = 2
        return self.batch(data, status)

    def conflict(self, later, target=STILL, *, legacy=False, defaults=None):
        path = self.root / target
        path.write_bytes(self.original)
        reply, progress = self.jobs(dict(text='{}', output=target), dict(later, output='next.png'),
                                    legacy=legacy, defaults=defaults)
        self.assertEqual(path.read_bytes(), self.original, (reply, progress))
        self.assertEqual(reply['error'], f'item 1: output would overwrite an input file: {path}')
        self.assertEqual(progress, '')
        self.assertFalse((self.root / 'next.png').exists())

    def test_enabled_and_invalid_selectors(self):
        for fields in (dict(app='jy'), dict(app='jianying', view='missing'), dict(app='jy', rows=-1),
                       dict(app='jianying2'), dict(preset='jianying2'), dict(app='jy', preset='cmd')):
            with self.subTest(fields=fields):
                self.conflict(dict(fields, input=SCENE))
        self.conflict(dict(app='jy', rows=-1), defaults=dict(app='cmd', input=SCENE))

    def test_malformed_views_protect_assets_outside_the_default_view(self):
        (self.root / SCENE).write_text('{"screen":"still.png","avatar":"caption.png"}', encoding='utf-8')
        for app, view, target in [('win11', ['browser'], STILL), ('coze', ['agent'], 'project/caption.png')]:
            with self.subTest(app=app, source='direct'):
                self.conflict(dict(app=app, view=view, input=SCENE), target)
            with self.subTest(app=app, source='inherited'):
                self.conflict(dict(app=app, view=view), target, defaults=dict(input=SCENE))
            with self.subTest(app=app, source='array'):
                self.conflict(dict(preset=app, view=view, input=['control.png', SCENE]), target)
            with self.subTest(app=app, source='legacy'):
                self.conflict(dict(preset=app, view=view, input=SCENE), target, legacy=True)

    def test_conflicting_namespaces_protect_each_declared_input(self):
        foreign = {'xshell.right_input': 'ref.png'}
        both = {**foreign, 'cmd.right_input': STILL}
        self.conflict(dict(foreign, app='cmd', text='log'), 'ref.png')
        self.conflict(dict(foreign, rows=-1), 'ref.png', defaults=dict(app='cmd'))
        self.conflict(dict(foreign, preset='cmd'), 'ref.png', legacy=True)
        for target in ('ref.png', STILL):
            with self.subTest(target=target):
                self.conflict(both, target)

    def test_mixed_prefixes_keep_candidate_scenes_without_an_explicit_app(self):
        scene = dict(preview=' still.png ', screen='caption.png', avatar='unrelated.png')
        (self.root / SCENE).write_text(json.dumps(scene), encoding='utf-8')
        mixed = {'jianying.playhead': 0, 'vmware.vm_device': 'cpu'}
        for fields in (mixed, dict(reversed(mixed.items()))):
            for target in (STILL, 'project/caption.png'):
                with self.subTest(fields=fields, target=target):
                    self.conflict(dict(fields, input=SCENE), target)
                    self.conflict(fields, target, defaults=dict(input=SCENE))
        for reset in (dict(app=None), dict(preset=None), dict(theme='dark')):
            with self.subTest(reset=reset):
                self.conflict(dict(mixed, **reset), defaults=dict(app='cmd', input=SCENE))
        with_path = {'jianying.playhead': 0, 'cmd.right_input': 'ref.png'}
        for target in (STILL, 'ref.png'):
            with self.subTest(target=target):
                self.conflict(dict(with_path, input=[SCENE, 'control.png']), target)
                self.conflict(dict(with_path, input=SCENE), target, legacy=True)
        self.disable()
        self.conflict(dict(with_path, input=SCENE))

    def test_mixed_prefixes_do_not_reserve_unrelated_or_replaced_assets(self):
        mixed = {'jianying.playhead': 0, 'vmware.vm_device': 'cpu'}
        for later, target in [(dict(mixed, input=SCENE), 'project/cover.png'),
                              (dict(mixed, input=None), STILL), (dict(mixed, text='new'), STILL)]:
            with self.subTest(later=later):
                reply, progress = self.jobs(dict(text='ok', output=target), dict(later, output='next.png'),
                                            defaults=dict(input=SCENE))
                self.assertIn('item 2: item.vmware.vm_device', reply['error'])
                self.assertEqual(progress, f'Rendered {self.root / target}\n')

    def test_theme_conflict_keeps_the_inherited_plugins_scene(self):
        scene = dict(preview=' still.png ', screen='caption.png')
        (self.root / SCENE).write_text(json.dumps(scene), encoding='utf-8')
        for app, name, value, target in [('jy', 'jianying.playhead', 0, STILL),
                                         ('vm', 'vmware.vm_name', 'Guest', 'project/caption.png')]:
            for key in (name, name.split('.')[1]):
                for selector in ('app', 'preset'):
                    with self.subTest(app=app, key=key, selector=selector):
                        later = {key: value, 'theme': 'dark'}
                        self.conflict(dict(later, input=SCENE), target, defaults={selector: app})
                        self.conflict(later, target, defaults={selector: app, 'input': SCENE})
        self.conflict(dict(theme='dark', playhead=-1, input=SCENE), defaults=dict(app='jy'))
        self.conflict(dict(theme='dark', vm_device='invalid', input=[SCENE]), 'project/caption.png',
                      defaults=dict(app='vm'))
        mixed = {'theme': 'dark', 'playhead': 0, 'jianying.playhead': 0, 'vmware.vm_name': 'Guest'}
        self.conflict(mixed, 'project/caption.png', defaults=dict(app='jy', input=SCENE))

    def test_theme_conflict_respects_overrides_and_reports_original_error(self):
        defaults = dict(app='jy', input=SCENE)
        for replacement, target in [(dict(input=None), STILL), (dict(text='new'), STILL),
                                    (dict(input='ref.png'), STILL), ({}, 'project/cover.png')]:
            with self.subTest(replacement=replacement):
                later = {'theme': 'dark', 'jianying.playhead': 0, 'output': 'next.png', **replacement}
                reply, progress = self.jobs(dict(theme='light', text='ok', output=target), later, defaults=defaults)
                self.assertEqual(reply['error'], 'item 2: item.playhead is not supported by this view')
                self.assertEqual(progress, f'Rendered {self.root / target}\n')
                self.assertFalse((self.root / 'next.png').exists())

    def test_theme_conflict_keeps_the_explicit_views_scene(self):
        for app, view, field in [('jy', 'timeline', 'preview'), ('vm', 'console', 'screen'),
                                 ('win11', 'browser', 'screen'), ('coze', 'agent', 'avatar')]:
            (self.root / SCENE).write_text(json.dumps({field: 'still.png'}), encoding='utf-8')
            later = dict(theme='dark', view=view)
            for selector in ('app', 'preset'):
                with self.subTest(app=app, selector=selector):
                    self.conflict(dict(later, input=SCENE), defaults={selector: app, 'view': view})
                    self.conflict(later, defaults={selector: app, 'input': SCENE})
                    self.conflict(dict(later, rows=-1, input=[SCENE]), defaults={selector: app})

    def test_mode_conflict_keeps_the_inherited_views_scene(self):
        for app, view, field in [('win11', 'browser', 'screen'), ('coze', 'agent', 'avatar')]:
            (self.root / SCENE).write_text(json.dumps({field: 'still.png'}), encoding='utf-8')
            defaults = dict(app=app, view=view)
            for later in (dict(ansi=True), dict(mode='plain'), dict(lexer='html'),
                          dict(mode='grid', rows=-1), dict(layout='query-result')):
                with self.subTest(app=app, later=later):
                    self.conflict(dict(later, input=SCENE), defaults=defaults)
                    self.conflict(later, defaults=dict(defaults, input=SCENE))
        # Switching to the console normally discards a summary's direct image.
        self.conflict(dict(mode='grid'), defaults=dict(app='vm', view='summary', input=STILL))

    def test_failed_view_switch_respects_resets_and_preserves_error_order(self):
        (self.root / SCENE).write_text('{"screen":"still.png","avatar":"caption.png"}', encoding='utf-8')
        defaults = dict(app='win11', view='browser', input=SCENE)
        for later, reason in [(dict(theme='dark', view='browser'), 'item.view browser conflicts'),
                              (dict(ansi=True), 'item.ansi requires a terminal log')]:
            for change, target in [(dict(input=None), STILL), (dict(text='replacement'), STILL),
                                   (dict(input='ref.png'), STILL), ({}, 'project/caption.png')]:
                with self.subTest(later=later, change=change):
                    reply, progress = self.jobs(dict(theme='light', text='ok', output=target),
                                                dict(later, output='next.png', **change), defaults=defaults)
                    self.assertIn('item 2: ' + reason, reply['error'])
                    self.assertEqual(progress, f'Rendered {self.root / target}\n')
        for change in (dict(view=None), dict(view='desktop'), dict(app='coze')):
            with self.subTest(change=change):
                reply, progress = self.jobs(dict(theme='light', text='ok', output=STILL),
                                            dict(ansi=True, output='next.png', **change), defaults=defaults)
                self.assertIn('item 2:', reply['error'])
                self.assertEqual(progress, f'Rendered {self.root / STILL}\n')

    def test_invalid_view_preserves_inherited_screenshot(self):
        for app, view in [('vm', 'console'), ('vmware', 'summary')]:
            defaults = dict(app=app, view=view, input=STILL)
            for invalid in ([view], {}, '', False, 0, 'missing', 'browser'):
                with self.subTest(app=app, view=invalid):
                    self.conflict(dict(view=invalid), defaults=defaults)

    def test_invalid_view_respects_source_overrides(self):
        defaults = dict(app='vm', view='console', input=STILL)
        for replacement in (dict(input=None), dict(input='ref.png'), dict(text='replacement')):
            with self.subTest(replacement=replacement):
                later = dict(replacement, view=['console'], output='next.png')
                reply, progress = self.jobs(dict(text='ok', output=STILL), later, defaults=defaults)
                self.assertEqual(reply['error'], 'item 2: item.view requires a string')
                self.assertEqual(progress, f'Rendered {self.root / STILL}\n')

    def test_preflight_scans_past_invalid_items_and_qualified_conflicts(self):
        (self.root / SCENE).write_text('{"avatar":"still.png"}', encoding='utf-8')
        for target in ('ref.png', STILL):
            with self.subTest(target=target):
                path = self.root / target
                path.write_bytes(self.original)
                reply, progress = self.jobs(dict(text='new', output=target), None,
                                            {'app': 'coze', 'view': ['agent'], 'input': SCENE,
                                             'xshell.right_input': 'ref.png', 'output': 'next.png'})
                self.assertEqual(reply['error'], f'item 1: output would overwrite an input file: {path}')
                self.assertEqual(path.read_bytes(), self.original)
                self.assertEqual(progress, '')

    def test_unrelated_output_precedes_original_view_or_namespace_error(self):
        (self.root / SCENE).write_text('{"screen":"still.png","avatar":"caption.png"}', encoding='utf-8')
        for later, target, reason in [
                (dict(app='win11', view=['browser'], input=SCENE), 'project/caption.png', 'item.view requires a string'),
                (dict(app='coze', view=['agent'], input=SCENE), STILL, 'item.view requires a string'),
                ({'app': 'cmd', 'xshell.right_input': 'ref.png', 'xshell.right_text': STILL}, STILL,
                 'item.xshell.right_input 属于插件 xshell，当前软件是 cmd')]:
            with self.subTest(later=later):
                path = self.root / target
                path.write_bytes(self.original)
                reply, progress = self.jobs(dict(text='new', output=target), dict(later, output='next.png'))
                self.assertEqual(reply['error'], f'item 2: {reason}')
                self.assertEqual(progress, f'Rendered {path}\n')
                self.assertNotEqual(path.read_bytes(), self.original)
                self.assertFalse((self.root / 'next.png').exists())

    def test_non_string_selectors_with_inputs(self):
        for legacy in (False, True):
            for key, value in [('preset', []), ('preset', {}), ('app', [])]:
                fields = {key: value}
                for source, target in [('ref.png', 'ref.png'), (SCENE, STILL)]:
                    with self.subTest(legacy=legacy, fields=fields, target=target):
                        self.conflict(dict(fields, input=source), target, legacy=legacy)
                with self.subTest(legacy=legacy, fields=fields, target='safe.png'):
                    prefix = self.root / 'safe.png'
                    prefix.unlink(missing_ok=True)
                    reply, progress = self.jobs(dict(text='ok', output=prefix.name),
                                                dict(fields, input=SCENE, output='next.png'), legacy=legacy)
                    reason = f'item.{key} requires a string'
                    if legacy:
                        reason = 'invalid option app' if key == 'app' else 'preset requires a string'
                    self.assertEqual(reply['error'], f'item 2: {reason}')
                    self.assertEqual(progress, f'Rendered {prefix}\n')
                    self.assertTrue(prefix.is_file())
                    self.assertEqual((self.root / STILL).read_bytes(), self.original)
                    self.assertFalse((self.root / 'next.png').exists())

    def test_disabled_scene(self):
        self.disable()
        for legacy, key in ((False, 'app'), (False, 'preset'), (True, 'preset')):
            for name in ('jianying', 'jy', 'jianying2'):
                with self.subTest(legacy=legacy, key=key, name=name):
                    self.conflict({key: name, 'input': SCENE}, legacy=legacy)
        with self.subTest(source='direct'):
            self.conflict(dict(app='jy', input='ref.png'), 'ref.png')
        with self.subTest(source='mixed'):
            self.conflict(dict(app='jy', input=['control.png', None, SCENE]), 'project/caption.png')

    def test_disabled_plugin_preserves_error_order_without_conflicts(self):
        self.disable()
        # A plain JSON document does not consume its preview, even with a disabled plugin.
        reply, progress = self.jobs(dict(input=SCENE, output=STILL),
                                    dict(app='jy', input='control.png', output='next.png'))
        self.assertTrue(reply['error'].startswith('item 2:'), reply)
        self.assertIn('jianying', reply['error'])
        self.assertEqual(progress, f'Rendered {self.root / STILL}\n')
        self.assertNotEqual((self.root / STILL).read_bytes(), self.original)
        self.assertFalse((self.root / 'next.png').exists())

    def test_input_array(self):
        mixed = [None, False, 'control.png', 12, {}, SCENE, '', 'bad\0name', 'ref.png']
        for legacy in (False, True):
            for sources, target in [(['control.png', 'ref.png'], 'ref.png'), (['control.png', SCENE], STILL),
                                    (mixed, 'control.png'), (mixed, 'project/caption.png'), (mixed, 'ref.png')]:
                with self.subTest(legacy=legacy, sources=sources, target=target):
                    self.conflict(dict(preset='jy', input=sources), target, legacy=legacy)
        with self.subTest(selector='plain'):
            self.conflict(dict(input=['control.png', 'ref.png']), 'ref.png')
        with self.subTest(selector='app switch'):
            self.conflict(dict(app='jy', input=mixed, rows=-1), defaults=dict(app='cmd'))

    def test_conflict_after_success_precedes_invalid_items(self):
        prefix = self.root / 'ok.png'
        reply, progress = self.jobs(dict(text='ok', output=prefix.name), dict(text='new', output=STILL), None,
                                    dict(app='jy', input=['control.png', SCENE], output='next.png'))
        self.assertEqual((self.root / STILL).read_bytes(), self.original, (reply, progress))
        self.assertEqual(reply['error'], f'item 2: output would overwrite an input file: {self.root / STILL}')
        self.assertEqual(progress, f'Rendered {prefix}\n')
        self.assertTrue(prefix.is_file())
        self.assertFalse((self.root / 'next.png').exists())

    def test_no_conflict_reports_first_bad_item_after_progress(self):
        bad = dict(preset='jy', input=['control.png', None, SCENE], output='next.png')
        for legacy, later, expected in [(False, bad, 'item.input'), (True, bad, 'input'),
                                        (False, None, 'must be an object')]:
            with self.subTest(legacy=legacy, later=later):
                prefix = self.root / 'ok.png'
                prefix.write_bytes(self.original)
                reply, progress = self.jobs(dict(text='ok', output=prefix.name), later,
                                            dict(text='tail', output='tail.png'), legacy=legacy)
                self.assertTrue(reply['error'].startswith(f'item 2: {expected}'), reply)
                self.assertEqual(progress, f'Rendered {prefix}\n')
                self.assertNotEqual(prefix.read_bytes(), self.original)
                self.assertEqual((self.root / STILL).read_bytes(), self.original)
                self.assertFalse((self.root / 'next.png').exists())
                self.assertFalse((self.root / 'tail.png').exists())

    def test_malformed_manifest_fails_before_output(self):
        jobs = [dict(text='new', output=STILL)]
        for data, reason in [(dict(version='2', items=jobs), 'version'), (dict(defaults=[], items=jobs), 'defaults'),
                             (dict(version=2, defaults=dict(input=['control.png', SCENE]), items=jobs),
                              'item 1: defaults.input')]:
            with self.subTest(data=data):
                reply, progress = self.batch(data)
                self.assertIn(reason, reply['error'])
                self.assertEqual(progress, '')
                self.assertEqual((self.root / STILL).read_bytes(), self.original)

    def test_valid_jobs_only_protect_consumed_assets(self):
        (self.root / 'project/guest.json').write_text('{"screen":"guest.png"}', encoding='utf-8')
        for legacy, defaults, later, target in [
                (False, {}, dict(input=SCENE), STILL),
                (False, dict(app='jy', input=SCENE), dict(theme='dark'), STILL),
                (False, dict(app='jy', view='timeline', input=SCENE), dict(theme='dark', view='editor'), STILL),
                (False, dict(app='vm', view='summary', input=STILL), dict(ansi=True), STILL),
                (False, dict(app='jy', input=SCENE), {'theme': 'light', 'jianying.playhead': None}, STILL),
                (False, {}, dict(app='jy', input=SCENE), 'project/cover.png'),
                (False, {}, dict(app='vm', view='settings', input='project/guest.json'), 'project/guest.png'),
                (False, dict(app='jy', input=SCENE), dict(input=None, text='{}'), STILL),
                (True, dict(preset='jy', input=SCENE), dict(text='{}'), STILL)]:
            with self.subTest(legacy=legacy, defaults=defaults, later=later):
                path, other = self.root / target, self.root / 'next.png'
                path.write_bytes(self.original)
                other.unlink(missing_ok=True)
                reply, progress = self.jobs(dict(text='{}', output=target), dict(later, output=other.name),
                                            legacy=legacy, defaults=defaults, status=0)
                self.assertEqual(reply['count'], 2)
                self.assertEqual(reply['outputs'], sorted([str(path), str(other)]))
                self.assertEqual(progress, f'Rendered {path}\nRendered {other}\n')
                for result in (path, other):
                    with Image.open(result) as image:
                        self.assertEqual((image.format, image.size), ('PNG', (4, 2)))
