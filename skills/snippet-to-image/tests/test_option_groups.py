import pickle
import unittest
from dataclasses import FrozenInstanceError, fields
from importlib import import_module
from pathlib import Path
from typing import get_type_hints

from scripts.batch import batch_items
from scripts.cli import ALIASES, SECTIONS, make_parser
from scripts.content.project import ProjectEntry
from scripts.core import options, request
from scripts.core.request import Request


class OptionGroups(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = make_parser()

    def test_section_order_matches_active_request(self):
        groups = (options.InputOptions, options.StyleOptions, options.WindowOptions, options.TerminalOptions,
                  request.XshellOptions, request.DatabaseOptions, request.JavaOptions, request.NotebookOptions,
                  request.PacketOptions, request.MachineOptions, request.NetworkOptions, request.ClusterOptions,
                  request.PythonOptions, request.KeilOptions, request.JianyingOptions)
        self.assertEqual(tuple(SECTIONS), groups)
        self.assertEqual(tuple(SECTIONS), Request.__bases__)
        self.assertEqual(list(self.parser.option_specs), [f.name for group in SECTIONS for f in fields(group)])
        help_text = self.parser.format_help()
        positions = [help_text.index(heading) for heading in SECTIONS.values() if heading]
        self.assertEqual(positions, sorted(positions))

    def test_original_declarations_and_pickle_paths(self):
        modules = {'xshell': 'XshellOptions', 'jupyter': 'NotebookOptions', 'wireshark': 'PacketOptions',
                   'vmware': 'MachineOptions', 'spark': 'ClusterOptions', 'pycharm': 'PythonOptions', 'keil': 'KeilOptions',
                   'jianying': 'JianyingOptions'}
        for folder, name in modules.items():
            path = f'gui.{folder}.options'
            original = getattr(import_module(path), name)
            current = getattr(request, name)
            with self.subTest(group=name):
                self.assertEqual(original.__module__, path)
                self.assertEqual(original.cli_heading, current.cli_heading)
                self.assertEqual(get_type_hints(original), get_type_hints(current))
                self.assertEqual([(f.name, f.default, f.metadata) for f in fields(original)],
                                 [(f.name, f.default, f.metadata) for f in fields(current)])
                self.assertIs(pickle.loads(pickle.dumps(original)), original)
                self.assertIs(pickle.loads(pickle.dumps(current)), current)
                self.assertEqual(pickle.loads(pickle.dumps(current())), current())
        item = Request.from_values({'register': ['R0=0'], 'job_id': 0, 'vm_device': 'cpu'})
        self.assertEqual(pickle.loads(pickle.dumps(item)), item)

    def test_typed_frozen_fields_and_empty_cli(self):
        hints = get_type_hints(Request)
        self.assertEqual(hints['project_tree'], tuple[str | ProjectEntry, ...])
        self.assertEqual(hints['result'], tuple[Path, ...])
        self.assertEqual(hints['job_id'], int | None)
        self.assertEqual(vars(self.parser.parse_args([])), {})
        self.assertTrue(all(f.kw_only for f in fields(Request)))
        req = Request()
        self.assertEqual((req.right_box, req.result, req.project_tree, req.variable), ((), (), (), ()))
        self.assertEqual((req.clock, req.show_ports, req.job_id), (False, False, None))
        with self.assertRaises(FrozenInstanceError):
            req.job_id = 0

    def test_exact_aliases_are_cli_only(self):
        cases = [('username', 'u', 'sam'), ('view', 'v', 'editor'),
                 ('command', 'co', 'pwd'), ('project', 'pro proj proje projec', 'Demo'),
                 ('split_lines', 'split-', '12'), ('active_tab', 'ac act acti activ active active-', '2'),
                 ('ansi', 'an', None), ('result', 're', 'a.csv'), ('ui_os', 'ui ui-', 'linux'),
                 ('notebook_name', 'n no', 'a.ipynb'), ('structure', 'st', None),
                 ('input', 'i in', 'a.txt'), ('shell', 'sh', 'cmd'), ('region', 'reg regi', 'editor'),
                 ('messages', 'me', None)]
        for name, aliases, value in cases:
            self.assertEqual(ALIASES[name], tuple(aliases.split()))
            flag = '--' + name.replace('_', '-')
            args = [] if value is None else [value]
            expected = self.parser.parse_args([flag, *args])
            for alias in aliases.split():
                with self.subTest(alias=alias):
                    self.assertNotIn(alias, self.parser.option_specs)
                    self.assertEqual(self.parser.parse_args(['--' + alias, *args]), expected)
                    if value is not None:
                        self.assertEqual(self.parser.parse_args([f'--{alias}={value}']), expected)

    def test_v2_uses_group_choices_and_exclusions(self):
        from gui.vmware.plugin import DEVICES

        self.assertEqual(self.parser.option_specs['vm_device'].choices, DEVICES)
        for item, error in (({'vm_device': 'unknown'}, 'vm_device'), ({'pro': 'demo'}, 'invalid option pro'),
                            ({'editor_input': 'A.java', 'editor_text': 'a'}, 'mutually exclusive'),
                            ({'right_text': 'log', 'clock': True}, 'mutually exclusive')):
            data = {'version': 2, 'items': [item]}
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, error):
                next(batch_items(Path('batch.json'), self.parser, data=data))

    def test_builtin_and_shared_namespaces_follow_the_consuming_app(self):
        for app, key, argument, expected in [('jy', 'jianying.playhead', '3.5', 3.5),
                                             ('ssms18', 'ssms.query_id', '2', 2),
                                             ('cmd', 'cmd.right_text', 'log', 'log')]:
            with self.subTest(key=key):
                args = self.parser.parse_args(['--app', app, '--' + key.replace('_', '-'), argument])
                self.assertEqual(vars(args), {'preset': app, key.split('.')[1]: expected})
        data = dict(version=2, defaults={'app': 'jy', 'jianying.playhead': 3.5},
                    items=[{}, {'jianying.playhead': None}])
        first, reset = batch_items(Path('batch.json'), self.parser, data=data)
        self.assertEqual(first[1]['playhead'], 3.5)
        self.assertEqual(first[2]['playhead'], 'defaults')
        self.assertNotIn('playhead', reset[1])
        for app, key in [('cmd', 'xshell.right_text'), ('ssms18', 'spark.query_id'),
                         ('ssms18', 'ssms.job_id'), ('idea', 'jianying.playhead')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.parser.parse_args(['--app', app, '--' + key.replace('_', '-'), '2'])
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                next(batch_items(Path('batch.json'), self.parser, data=dict(version=2, items=[{'app': app, key: 2}])))
