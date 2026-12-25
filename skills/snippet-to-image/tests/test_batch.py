import json
import tempfile
import unittest
from pathlib import Path

from scripts.batch import batch_items
from scripts.cli import make_parser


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
                   'preset': 'unknown', 'view': 'console'}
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
