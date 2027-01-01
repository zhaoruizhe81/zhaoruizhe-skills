import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.core import limits, request
from scripts.core.plan import make_plans


class BatchItems(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = make_parser()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def read(self, data):
        path = self.root / 'jobs.json'
        path.write_text(json.dumps(data), encoding='utf-8-sig')
        return batch_items(path, self.parser)

    def jobs(self, defaults, *items, legacy=False):
        data = {'items': items, 'defaults': defaults}
        if not legacy:
            data['version'] = 2
        return self.read(data)

    def one(self, defaults, item, **options):
        index, values, origins = next(self.jobs(defaults, item, **options))
        self.assertEqual(index, 1)
        self.assertEqual(origins.keys(), values.keys())
        return values

    def test_app_selects_windows_without_changing_legacy_presets(self):
        self.assertEqual(self.one({}, {'app': 'vscode'}),
                         dict(preset='vscode-dark', view='editor', frame='workspace'))
        self.assertEqual(self.one({'app': 'vscode'}, {'ansi': True})['view'], 'terminal')
        self.assertEqual(self.one({'app': 'vscode'}, {'frame': 'none'}),
                         dict(preset='vscode-dark', frame='none'))
        self.assertEqual(self.one({'app': 'idea', 'frame': 'none'}, {'app': 'vscode'})['frame'], 'workspace')
        self.assertEqual(self.one({'app': 'idea'}, {'app': None}), {})
        self.assertEqual(self.one({}, {'preset': 'vscode-dark'}), dict(preset='vscode-dark'))
        self.assertEqual(self.one({'app': 'idea'}, {'preset': 'vscode-dark'}), dict(preset='vscode-dark'))
        for bad in (dict(app=7), dict(app='idea', preset='cmd'), dict(app='not-installed')):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'item 1'):
                self.one({}, bad)

    def test_shape_versions_and_first_error(self):
        for data in ([], {}, {'items': []}, {'items': [1]}, {'items': [{}], 'defaults': []},
                     {'items': [{}], 'extra': True}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                list(self.read(data))
        for version in (None, False, 1, 2.0, '2', 3):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, 'version'):
                list(self.read({'items': [{}], 'version': version}))
        for legacy in (False, True):
            jobs = self.jobs({}, {'text': 'OK', 'output': 'a.png'}, {'u': 'root'}, None, legacy=legacy)
            self.assertEqual(next(jobs), (1, {'text': 'OK', 'output': self.root / 'a.png'},
                                          {'text': 'item', 'output': 'item'}))
            with self.assertRaisesRegex(ValueError, 'item 2: .*option u'):
                next(jobs)

    def test_preloaded_manifest_is_lazy_relative_and_never_reread(self):
        path = self.root / 'missing.json'
        for version in ({}, {'version': 2}):
            data = dict(version, defaults={'input': 'source.py'}, items=[{'output': 'a.png'}, None])
            jobs = batch_items(path, self.parser, data=data)
            self.assertIs(iter(jobs), jobs)
            self.assertEqual(next(jobs), (1, {'input': self.root / 'source.py', 'output': self.root / 'a.png'},
                                          {'input': 'defaults', 'output': 'item'}))
            with self.assertRaisesRegex(ValueError, 'item 2: must be an object'):
                next(jobs)
            self.assertEqual(data['defaults'], {'input': 'source.py'})
        with self.assertRaisesRegex(ValueError, 'nonempty items'):
            next(batch_items(path, self.parser, data={}))

    def test_manifest_byte_limit_includes_utf8_bom(self):
        jobs = self.jobs({}, {'text': 'ok'})
        length = (self.root / 'jobs.json').stat().st_size
        with patch.object(limits, 'MAX_INPUT_BYTES', length - 1), self.assertRaisesRegex(ValueError, 'too large'):
            next(jobs)
        with patch.object(limits, 'MAX_INPUT_BYTES', length):
            self.assertEqual(self.one({}, {'text': 'ok'}), {'text': 'ok'})

    def test_legacy_merge_before_validation_and_coercion(self):
        defaults = {'preset': 'xshell', 'frame': 'session', 'tabs': [], 'rows': 'bad',
                    'right_input': 'remote.txt', 'clock': True, 'mode': 'plain', 'text': 12,
                    'scale': '1.5', 'font_size': '17', 'line_numbers': True}
        job = self.jobs(defaults, {'theme': 'light', 'line_numbers': False}, legacy=True)
        _, values, origins = next(job)
        self.assertEqual(values, {'theme': 'light', 'plain_text': True, 'text': '12',
                                  'scale': 1.5, 'font_size': 17})
        self.assertEqual(origins['plain_text'], 'defaults')
        self.assertEqual(origins['theme'], 'item')
        for item in ({'view': 'editor'}, {'ui_os': 'windows'}, {'frame': 'none'},
                     {'text': None}, {'dpi': 2.5}, {'grid': 1}):
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, 'item 1'):
                self.one({}, item, legacy=True)

    def test_legacy_retains_old_failure_conditions_and_sql_pairing(self):
        for defaults, item, retained in (
                ({'preset': 'cmd', 'split_lines': 35}, {'preset': 'xshell'}, 'split_lines'),
                ({'preset': 'navicat', 'mode': 'grid'}, {'preset': 'cmd'}, 'grid'),
                ({'preset': 'xshell', 'clock': True, 'right_tabs': ['vm']}, {'clock': False}, 'right_tabs'),
                ({'input': 'a.sql', 'layout': 'query-result', 'result': 'a.csv'}, {'text': 'b'}, 'result')):
            with self.subTest(retained=retained):
                self.assertIn(retained, self.one(defaults, item, legacy=True))

    def test_invalid_preset_is_checked_after_legacy_overrides(self):
        defaults = {'preset': ['jy']}
        self.assertEqual(self.one(defaults, {'preset': 'cmd'}, legacy=True), {'preset': 'cmd'})
        self.assertEqual(self.one(defaults, {'theme': 'light'}, legacy=True), {'theme': 'light'})
        with self.assertRaisesRegex(ValueError, 'item 1: preset requires a string'):
            self.one(defaults, {}, legacy=True)
        with self.assertRaisesRegex(ValueError, 'item 1: defaults.preset requires a string'):
            self.one(defaults, {'preset': 'cmd'})

    def test_path_errors_identify_job_and_list_position(self):
        for legacy in (False, True):
            for bad in ('nul\0.csv', 'bad\ud800.csv', 'bad\udc80.csv'):
                with self.subTest(legacy=legacy, bad=bad):
                    jobs = self.jobs({}, {'input': ' \U0001f4c4.txt'}, {'result': ['a.csv', bad]}, legacy=legacy)
                    self.assertEqual(next(jobs)[1]['input'], self.root / ' \U0001f4c4.txt')
                    with self.assertRaisesRegex(ValueError, r'item 2: (item\.)?result path 2'):
                        next(jobs)
                    with self.assertRaisesRegex(ValueError, r'item 1: (item\.)?input'):
                        self.one({}, {'input': bad}, legacy=legacy)

    def test_paths_lists_and_origins(self):
        absolute = self.root / 'second.csv'
        for legacy in (False, True):
            defaults = {'output': 'old.png', 'input': 'old.sql', 'scale': 2, 'layout': 'query-result'}
            item = {'sql_file': '~/query.sql', 'output_dir': 'images', 'result': ['a.csv', str(absolute)]}
            _, values, origins = next(self.jobs(defaults, item, legacy=legacy))
            self.assertEqual(values, {'scale': 2.0, 'layout': 'query-result', 'sql_file': Path.home() / 'query.sql',
                                      'output_dir': self.root / 'images', 'result': [self.root / 'a.csv', absolute]})
            self.assertIsInstance(values['scale'], float)
            self.assertEqual(origins, {'scale': 'defaults', 'layout': 'defaults', 'sql_file': 'item',
                                       'result': 'item', 'output_dir': 'item'})
            self.assertEqual(self.one({}, {'mode': 'plain'}, legacy=legacy), {'plain_text': True})
            for mode in ('auto', 'code'):
                self.assertEqual(self.one({'mode': 'ansi'}, {'mode': mode}, legacy=legacy), {})

    def test_v2_rejects_invalid_defaults_even_if_replaced(self):
        invalid = {'text': 42, 'username': [], 'rows': '3', 'tab_size': 1.0, 'font_size': True,
                   'split': 81, 'dpi': 0, 'max_columns': 1, 'line_gap': -1, 'scale': float('inf'),
                   'right_tabs': ['ok', ''], 'box': [], 'right_box': [' '], 'result': ['x', None],
                   'right_input': '', 'frame': 'full', 'ui_os': 'win', 'select_cell': '0,1',
                   'grid': 1, 'batch': None, 'split-lines': 2, 'unknown': None, 'mode': [],
                   'preset': 'unknown', 'view': 'unknown-view'}
        for key, value in invalid.items():
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, rf'item 1: defaults.*{key}'):
                self.one({key: value}, {key: None})
        with self.assertRaisesRegex(ValueError, 'item 1: item.scale'):
            self.one({}, {'scale': '2'})

    def test_explicit_conflicts(self):
        for item in ({'input': 'a', 'text': ''}, {'output': 'a.png', 'output_dir': '.'},
                     {'preset': 'idea', 'theme': 'dark'}, {'clock': True, 'right_text': ''},
                     {'mode': 'plain', 'plain_text': False}, {'mode': 'grid', 'structure': True},
                     {'mode': 'ansi', 'lexer': 'python'}, {'view': 'result', 'messages': True},
                     {'view': 'messages', 'select_cell': '1,1'}, {'layout': 'query-result'},
                     {'result': 'result.csv'}, {'preset': 'xshell', 'split_lines': 35},
                     {'preset': 'cmd', 'rows': 2}, {'preset': 'xshell', 'focus': 'right'}):
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, 'item 1: item'):
                self.one({}, item)
        with self.assertRaisesRegex(ValueError, 'item.view.*defaults.preset'):
            self.one({'preset': 'cmd'}, {'view': 'result'})

    def test_false_only_disables_the_named_v2_mode(self):
        defaults = dict(grid=True, text='id\n1', select_cell='1,1', split_lines=3)
        unchanged, disabled, replaced, restored = self.jobs(
            defaults, {'ansi': False}, {'grid': False}, {'plain_text': True}, {})
        self.assertEqual(unchanged[1], {**defaults, 'ansi': False})
        self.assertEqual((unchanged[2]['grid'], unchanged[2]['ansi']), ('defaults', 'item'))
        self.assertEqual(disabled[1], {'text': 'id\n1', 'grid': False})
        self.assertEqual(replaced[1], {'text': 'id\n1', 'plain_text': True})
        self.assertEqual(restored[1], defaults)
        self.assertEqual(self.one({'lexer': 'python'}, {'grid': False}), {'lexer': 'python', 'grid': False})
        self.assertEqual(self.one({'mode': 'ansi'}, {'plain_text': False}, legacy=True), {})

    def test_paired_editor_mode_switch_preserves_source_lexer(self):
        defaults = dict(preset='idea', view='run', editor_text='class Main {}', lexer='java', ansi=True)
        self.assertEqual(self.one(defaults, {'plain_text': False}), {**defaults, 'plain_text': False})
        self.assertEqual(self.one(defaults, {'mode': 'plain'}),
                         {k: v for k, v in defaults.items() if k != 'ansi'} | {'plain_text': True})

    def test_editor_lexer_is_independent_of_the_paired_log_mode(self):
        for preset, view in [('vscode-dark', 'terminal'), ('vscode-light', 'problems'),
                             ('devcpp', 'build'), ('keil', 'build'), ('pycharm', 'run')]:
            with self.subTest(preset=preset, view=view):
                defaults = dict(preset=preset, view=view, frame='workspace', editor_text='x', lexer='c', ansi=True)
                row = self.one(defaults, {'mode': 'plain'})
                self.assertEqual((row['view'], row['lexer'], row['plain_text']), (view, 'c', True))
                self.assertNotIn('ansi', row)

    def test_switching_debug_source_resets_previous_snapshot(self):
        defaults = dict(preset='keil', view='debug', text='a\nb', current_line=2, breakpoints=[1],
                        register=['R0=0'], memory=['2000: FF'], variable=['a=1'])
        self.assertEqual(self.one(defaults, {'text': 'c'}), dict(preset='keil', view='debug', text='c'))

    def test_switch_between_java_ides_resets_only_inherited_project_tree(self):
        for old, new in (('idea', 'eclipse'), ('eclipse', 'idea')):
            with self.subTest(old=old, new=new):
                defaults = dict(preset=old, view='editor', frame='workspace', project_tree=['Old.java'],
                                text='class Main {}')
                switched, explicit, original = self.jobs(
                    defaults, dict(preset=new, view='editor'),
                    dict(preset=new, view='editor', project_tree=['New.java']), {})
                self.assertNotIn('project_tree', switched[1])
                self.assertEqual(explicit[1]['project_tree'], ['New.java'])
                self.assertEqual(explicit[2]['project_tree'], 'item')
                self.assertEqual(original[1], defaults)
        defaults = dict(preset='idea', view='editor', frame='workspace', text='class Main {}',
                        project_tree=[{'path': 'src/', 'expanded': False}])
        self.assertNotIn('project_tree', self.one(defaults, {'preset': 'eclipse'}))

    def test_projects_belong_to_the_application_even_when_both_accept_project(self):
        display = dict(width=1320, scale=1.25, ui_scale=1.1, dpi=144, font_size=16)
        defaults = dict(app='idea', project='MyCode', output='unused.png', **display)
        jobs = self.jobs(defaults, dict(app='jy', text='{"project":"Ocean"}'),
                         dict(app='jy'), dict(app='jy', project='Local'), {})
        scene, demo, explicit, unchanged = jobs

        def project(row):
            _, values, origins = row
            plan = next(make_plans(request.Request.from_values(values, origins=origins)))
            return plan.spec.template.configure(plan)['project']

        self.assertNotIn('project', scene[1])
        self.assertNotIn('project', demo[2])
        self.assertEqual(project(scene), 'Ocean')
        self.assertEqual(project(demo), project(next(self.jobs({}, dict(app='jy', output='unused.png')))))
        self.assertEqual(project(explicit), 'Local')
        self.assertEqual(explicit[2]['project'], 'item')
        self.assertEqual(unchanged[1]['project'], 'MyCode')
        for key, value in display.items():
            self.assertEqual(scene[1][key], value)
            self.assertEqual(scene[2][key], 'defaults')

    def test_shared_declarations_do_not_transfer_selections_to_another_owner(self):
        cases = [
            (dict(app='jy', project='Ocean', node='clip1', panel='media'), dict(app='idea'), {'project', 'node', 'panel'}),
            (dict(app='access', database='School', catalog_file='a.json'), dict(app='ssms'), {'database', 'catalog_file'}),
            (dict(app='ssms', view='plan', query_id=2), dict(app='spark', view='sql'), {'query_id'}),
            (dict(app='pt', show_ports=True, node='PC0'), dict(app='ensp'), {'show_ports', 'node'}),
            (dict(app='idea', current_line=3, project='Old'), dict(app='eclipse'), {'current_line', 'project'}),
        ]
        for defaults, item, discarded in cases:
            with self.subTest(item=item):
                self.assertFalse(discarded.intersection(self.one(defaults, item)))
        self.assertEqual(self.one(dict(app='jy', project='Ocean'), dict(app='jianying'))['project'], 'Ocean')
        self.assertEqual(self.one(dict(app='pt', show_ports=True), dict(app='cisco'))['show_ports'], True)

    def test_real_inputs_keep_their_explicit_reset_contract_on_app_switch(self):
        for defaults, key in [(dict(app='idea', view='run', editor_text=''), 'editor_text'),
                              (dict(app='xshell', right_text=''), 'right_text')]:
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, rf'defaults\.{key}.*{key}:null'):
                    self.one(defaults, dict(app='jy'))
                self.assertNotIn(key, self.one(defaults, {'app': 'jy', key: None}))

    def test_gui_fields_follow_application_and_engine(self):
        marks = [{'target': 'editor', 'type': 'arrow', 'label': 'SQL'}]
        defaults = dict(preset='navicat', view='query', locale='zh-CN', ui_version='16', region='editor',
                        ui_scale=1.25, annotations=marks)
        same, other, plain, reset, override = self.jobs(
            defaults, {'preset': 'navicat-dark'}, {'preset': 'eclipse'}, {'view': 'editor'},
            {'annotations': None, 'region': None}, {'preset': 'eclipse', 'locale': 'en-US', 'annotations': []})
        self.assertEqual((same[1]['locale'], same[1]['ui_version'], same[1]['region']), ('zh-CN', '16', 'editor'))
        self.assertIsInstance(same[1]['annotations'], tuple)
        cli = self.parser.parse_args(['--annotations', json.dumps(marks)])
        self.assertEqual(same[1]['annotations'], cli.annotations)
        self.assertEqual(same[2]['annotations'], 'defaults')
        self.assertEqual(other[1], {'preset': 'eclipse', 'ui_scale': 1.25})
        self.assertEqual(plain[1], {'preset': 'navicat', 'view': 'editor'})
        self.assertNotIn('annotations', reset[1])
        self.assertNotIn('region', reset[1])
        self.assertEqual(override[1], {'preset': 'eclipse', 'ui_scale': 1.25, 'locale': 'en-US', 'annotations': ()})
        self.assertEqual(override[2]['annotations'], 'item')

    def test_gui_fields_require_v2_and_gui(self):
        fields = dict(ui_scale=1.25, locale='en-US', ui_version='16', region='editor',
                      annotations=[{'target': 'editor'}])
        for key, value in fields.items():
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, f'invalid option {key}'):
                    self.one({'preset': 'xshell'}, {key: value}, legacy=True)
                with self.assertRaisesRegex(ValueError, rf'item\.{key} .*GUI'):
                    self.one({'preset': 'cmd'}, {key: value})
        for scale in (0.5, 3):
            typed = self.one({'preset': 'xshell'}, {'ui_scale': scale})
            self.assertEqual(typed['ui_scale'], scale)
            self.assertIsInstance(typed['ui_scale'], float)
        for scale in (0.499, 3.001, '1', False, float('nan'), float('inf')):
            with self.subTest(scale=scale), self.assertRaisesRegex(ValueError, r'defaults\.ui_scale'):
                self.one({'ui_scale': scale}, {'ui_scale': None})
        for key, invalid in (('annotations', [{'target': '.title'}]), ('locale', 'xx'),
                             ('region', True), ('ui_version', 16)):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, rf'item\.{key}'):
                self.one({'preset': 'xshell'}, {key: invalid})

    def test_inferred_apps_and_external_tab_lists(self):
        notebook = dict(input='demo.ipynb', ui_scale=1.5, locale='en-US', region='notebook')
        for item in ({'preset': 'eclipse', 'text': 'class Main {}'}, {'view': 'query', 'text': 'SELECT 1'}):
            self.assertEqual(self.one(notebook, item), {**item, 'ui_scale': 1.5})
        vm = dict(preset='vm', input='guest.json', active_tab=3)
        self.assertEqual(self.one(vm, {'view': 'summary'})['active_tab'], 3)
        with self.assertRaisesRegex(ValueError, r'item\.active_tab'):
            self.one(vm, {'tabs': ['One'], 'active_tab': 3})

    def test_mixed_batch_isolated_by_view_and_units(self):
        common = {'scale': 2, 'dpi': 144, 'font': 'Mono'}
        defaults = {**common, 'preset': 'cmd', 'split_lines': 35, 'max_columns': 100}
        jobs = self.jobs(defaults, {'text': 'OK'}, {'preset': 'xshell', 'ui_os': 'windows', 'input': 'a.log'},
                         {'preset': 'navicat-dark', 'view': 'result', 'input': 'b.csv'},
                         {'preset': 'navicat', 'view': 'messages', 'text': 'OK'}, {'text': 'last'})
        first, gui, grid, message, last = list(jobs)
        self.assertEqual(first[1], {**defaults, 'text': 'OK'})
        self.assertEqual(gui[1], {**common, 'preset': 'xshell', 'ui_os': 'windows', 'input': self.root / 'a.log'})
        self.assertEqual(grid[1], {**common, 'preset': 'navicat-dark', 'view': 'result', 'input': self.root / 'b.csv'})
        self.assertEqual(message[1]['split_lines'], 35)
        self.assertEqual(last, (5, {**defaults, 'text': 'last'}, {**dict.fromkeys(defaults, 'defaults'), 'text': 'item'}))

    def test_grid_alias_style_switch_and_record_units(self):
        defaults = {'preset': 'navicat', 'view': 'result', 'mode': 'grid', 'select_cell': '2,1',
                    'split_lines': 4, 'max_columns': 9}
        self.assertEqual(self.one(defaults, {'preset': 'cmd'}), {'preset': 'cmd'})
        self.assertEqual(self.one(defaults, {'theme': 'light'}), {'theme': 'light'})
        self.assertEqual(self.one(defaults, {'preset': 'navicat-dark', 'view': 'structure'}),
                         {'preset': 'navicat-dark', 'view': 'structure', 'select_cell': '2,1',
                          'split_lines': 4, 'max_columns': 9})
        self.assertEqual(self.one(defaults, {'preset': 'mysql', 'mode': 'mysql_table'}),
                         {'preset': 'mysql', 'mysql_table': True, 'split_lines': 4, 'max_columns': 9})
        self.assertEqual(self.one(defaults, {'view': 'messages', 'split_lines': 8}),
                         {'preset': 'navicat', 'view': 'messages', 'split_lines': 8})
        self.assertEqual(self.one({'preset': 'vscode-light', 'view': 'editor'}, {'preset': 'vscode-dark'}),
                         {'preset': 'vscode-dark', 'view': 'editor'})

    def test_gui_ignores_only_inherited_unsupported_platforms(self):
        defaults = {'preset': 'idea', 'ui_os': 'macos'}
        for gui in ({'preset': 'xshell'}, {'preset': 'navicat', 'view': 'terminal'}):
            with self.subTest(gui=gui):
                self.assertEqual(self.one(defaults, gui), gui)
                for platform in ('linux', 'macos'):
                    _, values, origins = next(self.jobs(defaults, {**gui, 'ui_os': platform}))
                    self.assertEqual(values['ui_os'], platform)
                    self.assertEqual(origins['ui_os'], 'item')
        self.assertEqual(self.one(defaults, {'preset': 'navicat', 'view': 'editor'})['ui_os'], 'macos')

    def test_idle_terminal_drops_inherited_mysql_format(self):
        defaults = {'preset': 'mysql', 'mysql_table': True, 'max_columns': 10, 'split_lines': 2}
        idle = {'preset': 'python-idle', 'view': 'terminal'}
        self.assertEqual(self.one(defaults, idle), idle)
        with self.assertRaisesRegex(ValueError, 'item 1: item.mysql_table'):
            self.one(defaults, {**idle, 'mysql_table': True})

    def test_prompt_cancellation_and_literal_windows_path(self):
        defaults = {'preset': 'idea', 'text': 'a', 'command': 'echo', 'username': 'student',
                    'cwd': r'C:\new\test', 'shell': 'cmd', 'hostname': 'pc', 'os': 'windows'}
        self.assertEqual(self.one(defaults, {'text': 'b'}), {**defaults, 'text': 'b'})
        ordinary = {'preset': 'idea', 'text': 'a', 'os': 'windows'}
        self.assertEqual(self.one(defaults, {'command': None}), ordinary)
        self.assertEqual(self.one(defaults, {'view': 'editor'}), {**ordinary, 'view': 'editor'})
        with self.assertRaisesRegex(ValueError, 'item.username.*command'):
            self.one(defaults, {'command': None, 'username': 'me'})

    def test_second_pane_cancellation_replacement_and_lists(self):
        defaults = {'preset': 'xshell', 'clock': True, 'right_tabs': ['vm1', 'vm2'], 'right_active_tab': 2,
                    'right_box': 'title', 'focus': 'right', 'split': 70, 'tabs': ['left'], 'box': ['old']}
        first, second, third = self.jobs(defaults, {'clock': False}, {'right_input': 'date.txt', 'box': ['1', '2']}, {})
        self.assertEqual(first[1], {'preset': 'xshell', 'clock': False, 'tabs': 'left', 'box': ['old']})
        self.assertEqual(first[2]['clock'], 'item')
        self.assertNotIn('clock', second[1])
        self.assertEqual(second[1]['right_input'], self.root / 'date.txt')
        self.assertEqual(second[1]['right_tabs'], 'vm1,vm2')
        self.assertEqual(second[1]['box'], ['1', '2'])
        first[1]['box'].append('changed')
        self.assertEqual(third[1]['box'], ['old'])
        self.assertEqual(third[1]['right_box'], ['title'])
        self.assertEqual(self.one(defaults, {'preset': 'cmd'}), {'preset': 'cmd'})
        shorter = self.one(defaults, {'right_tabs': ['single']})
        self.assertNotIn('right_active_tab', shorter)
        with self.assertRaisesRegex(ValueError, 'item.right_active_tab'):
            self.one(defaults, {'right_tabs': ['single'], 'right_active_tab': 2})

    def test_real_transcripts_must_be_cleared_by_name(self):
        for key, value in (('right_input', 'log'), ('right_text', '')):
            defaults = {'preset': 'xshell', key: value, 'right_tabs': 'vm', 'rows': 12}
            for override in ({}, {'clock': False}, {'clock': None}):
                with self.subTest(key=key, override=override), self.assertRaisesRegex(ValueError, rf'defaults.{key}.*{key}:null'):
                    self.one(defaults, {'preset': 'cmd', **override})
            self.assertEqual(self.one(defaults, {'preset': 'cmd', key: None}), {'preset': 'cmd'})

    def test_navicat_terminal_shared_gui_settings_and_raw_session(self):
        shared = {'width': 900, 'font_size': 18, 'line_gap': 0, 'tab_size': 8, 'font': 'Mono',
                  'scale': 2, 'dpi': 300, 'frame': 'session', 'ui_os': 'windows'}
        defaults = {**shared, 'preset': 'xshell', 'clock': True, 'rows': 10, 'os': 'linux',
                    'tabs': 'vm', 'command': 'pwd', 'username': 'me', 'decode_escapes': True}
        terminal = {'preset': 'navicat-dark', 'view': 'terminal', 'text': r'\n', 'plain_text': True}
        self.assertEqual(self.one(defaults, terminal), {**shared, **terminal})
        for key, value in (('os', 'linux'), ('decode_escapes', True), ('command', 'dir'),
                           ('rows', 10), ('tabs', 'host'), ('ansi', True), ('clock', True)):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, f'item.{key}'):
                self.one({'preset': 'navicat', 'view': 'terminal'}, {'text': 'mysql>', key: value})

    def test_sql_explicit_repair_or_cancellation(self):
        defaults = {'input': 'a.sql', 'layout': 'query-result', 'result': 'old.csv', 'view': 'result',
                    'grid': True, 'select_cell': '1,1', 'split_lines': 20}
        for item in ({'input': 'a.sql'}, {'sql_file': 'b.sql'}, {'text': 'SELECT 1'}):
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, 'defaults.result.*item.result'):
                self.one(defaults, item)
            values = self.one(defaults, {**item, 'result': 'new.csv'})
            self.assertEqual(values['result'], [self.root / 'new.csv'])
            self.assertEqual(values['split_lines'], 20)
        self.assertEqual(self.one(defaults, {'text': 'SELECT 1', 'layout': None}), {'text': 'SELECT 1'})
        with self.assertRaisesRegex(ValueError, 'defaults.result.*SQL source'):
            self.one(defaults, {'input': None})
        self.assertEqual(self.one({'result': None, 'lexer': 'sql'}, {'grid': None, 'text': 'SELECT 1'}),
                         {'lexer': 'sql', 'text': 'SELECT 1'})
        with self.assertRaisesRegex(ValueError, 'layout'):
            self.one(defaults, {'preset': 'cmd'})
        with self.assertRaisesRegex(ValueError, 'defaults.sql_file'):
            self.one({'sql_file': 'a.sql'}, {'preset': 'xshell'})
        with self.assertRaisesRegex(ValueError, 'defaults.output_dir'):
            self.one({'sql_file': 'a.sql', 'output_dir': 'out'}, {'input': 'a.txt'})
