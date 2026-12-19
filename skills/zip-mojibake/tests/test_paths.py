import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from path_safety import PathPlan, UnsafePath


class PathTests(unittest.TestCase):
    def test_unsafe_entries_never_claim_a_parent(self):
        for mode in ('rename', 'error'):
            plan = PathPlan(mode)
            for bad in ('', './', '/x', r'\x', r'\\server\share', '//server/share',
                        'C:foo', 'c:/x', './D:/x', 'parent/Z:foo', '../x',
                        r'parent\..\x', 'parent/.. ', 'parent/x\0y', 'parent/\udc80'):
                with self.subTest(mode=mode, bad=bad):
                    for claim in (plan.claim, plan.reserve_dir):
                        with self.assertRaises(UnsafePath):
                            claim(bad)
            self.assertEqual(plan.claim('parent'), 'parent')

    def test_explicit_and_implicit_parents(self):
        plan = PathPlan('error')
        self.assertEqual(plan.claim(r'.\资料\\./甲.txt'), '资料/甲.txt')
        self.assertEqual(plan.claim('资料//', is_dir=True), '资料')
        self.assertEqual(plan.claim('资料/乙.txt'), '资料/乙.txt')
        self.assertEqual(plan.claim('空目录/', True), '空目录')
        with self.assertRaises(ValueError):
            plan.claim('资料/', True)

    def test_file_directory_conflicts_both_orders(self):
        plan = PathPlan()
        self.assertEqual(plan.claim('a.b'), 'a.b')
        self.assertEqual(plan.claim('a.b/c'), 'a.b (2)/c')
        self.assertEqual(plan.claim('a.b/', True), 'a.b (2)')
        self.assertEqual(plan.claim('a.b/d'), 'a.b (2)/d')
        self.assertEqual(plan.claim('x.txt/y'), 'x.txt/y')
        self.assertEqual(plan.claim('x.txt'), 'x (2).txt')

    def test_counters_skip_occupied_names(self):
        plan = PathPlan()
        plan.claim('文件名.txt')
        self.assertEqual(plan.claim('文件名.txt'), '文件名 (2).txt')
        plan.claim('文件名 (3).TXT')
        self.assertEqual(plan.claim('文件名.TXT'), '文件名 (4).TXT')
        plan.claim('.env')
        self.assertEqual(plan.claim('.env'), '.env (2)')

    def test_windows_names_and_sanitized_subtrees(self):
        plan = PathPlan()
        for device in ('con', 'NUL.txt', 'PrN .doc', 'aux', 'COM1', 'lpt9', 'COM²', 'CONOUT$'):
            self.assertEqual(plan.claim(device), '_' + device)
        self.assertEqual(plan.claim('com10'), 'com10')
        self.assertEqual(plan.claim('a?b/name.  '), 'a_b/name')
        self.assertEqual(plan.claim('a*b/abc:<|>"\x01'), 'a_b (2)/abc______')
        self.assertEqual(plan.claim('a*b/next'), 'a_b (2)/next')
        self.assertEqual(plan.claim('a_b/next'), 'a_b (3)/next')
        self.assertEqual(plan.claim('.../  '), '_/_')

    def test_case_and_unicode_collisions(self):
        plan = PathPlan()
        self.assertEqual(plan.claim('Cafe\u0301/a'), 'Café/a')
        self.assertEqual(plan.claim('Café/a'), 'Café (2)/a')
        self.assertEqual(plan.claim('CAFÉ/b'), 'CAFÉ (3)/b')
        self.assertEqual(plan.claim('Cafe\u0301/c'), 'Café/c')
        plan.claim('é.txt')
        self.assertEqual(plan.claim('E\u0301.txt'), 'É (2).txt')

    def test_nested_reservation_uses_assigned_parent_and_fresh_leaf(self):
        plan = PathPlan()
        plan.claim('X/first')
        self.assertEqual(plan.claim('x/包.zip'), 'x (2)/包.zip')
        plan.claim('x/包_extracted/data')
        plan.claim('x/包_extracted (2)')
        plan.claim('x (2)/other')
        for n in (3, 4):
            self.assertEqual(plan.reserve_dir('x (2)/包_extracted'),
                             f'x (2)/包_extracted ({n})')
        self.assertEqual(plan.reserve_dir('X/包_extracted'), 'X/包_extracted')

    def test_multibyte_limits(self):
        plan = PathPlan()
        long = '字' * 120
        first = plan.claim(f'{long}/{long}.zip')
        second = plan.claim(f'{long}/{long}.zip')
        self.assertEqual(first.split('/')[0], second.split('/')[0])
        self.assertTrue(first.endswith('.zip'))
        self.assertTrue(second.endswith(' (2).zip'))
        self.assertTrue(plan.reserve_dir(long + '_extracted').endswith('_extracted'))
        clipped = plan.claim('CON' + ' ' * 255 + 'x.txt')
        self.assertNotEqual(clipped.partition('.')[0].rstrip(), 'CON')
        for path in (first, second, plan.claim('a.' + long), plan.claim('a' * 254 + ' .b')):
            for part in path.split('/'):
                self.assertLessEqual(len(part.encode()), 255)
                self.assertFalse(part.endswith((' ', '.')))

    def test_strict_errors_are_distinct_from_unsafe_paths(self):
        with self.assertRaises(ValueError):
            PathPlan('overwrite')
        plan = PathPlan('error')
        plan.claim('A/file')
        plan.claim('é')
        for name in ('A/file', 'A', 'a/b', 'e\u0301', 'é/x', 'CON', 'bad*', 'bad. ',
                     'x' * 256, 'new/bad?'):
            with self.subTest(name=name), self.assertRaises(ValueError) as exc:
                plan.claim(name)
            self.assertIs(type(exc.exception), ValueError)
        self.assertEqual(plan.claim('new'), 'new')
        for name in ('A', 'A/file', 'é'):
            with self.assertRaises(ValueError) as exc:
                plan.reserve_dir(name)
            self.assertIs(type(exc.exception), ValueError)
