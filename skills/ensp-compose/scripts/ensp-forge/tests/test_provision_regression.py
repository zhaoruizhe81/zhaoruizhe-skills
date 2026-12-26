"""用临时工程和模拟 console 验证下发结果，全程离线。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ensp_forge.driver import provision
from ensp_forge.driver.topology import TopoEntry


class TestProvisionPlan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.topo = self.root / 'lab.topo'
        console = patch.object(provision, 'ConsoleSession', side_effect=AssertionError('意外连接'))
        self.console = console.start()
        self.addCleanup(console.stop)

    def batch(self, *devices, dry_run=True):
        nodes = ''.join(f'<dev name="{name}" model="{model}" com_port="{port}"/>'
                        for port, (name, model) in enumerate(devices, 2000))
        self.topo.write_text(f'<topo><devices>{nodes}</devices></topo>', encoding='utf-8')
        return provision.provision_all(str(self.topo), str(self.root), dry_run=dry_run)

    def config(self, name, text='vlan 10'):
        path = self.root / f'{name}.cfg'
        path.write_text(text, encoding='utf-8')
        return path

    def test_ap_is_neither_a_failure_nor_a_sent_config(self):
        for dry in (True, False):
            with self.subTest(dry=dry):
                results = self.batch(('AP1', 'AP6050'), ('AP2', 'R250D'), dry_run=dry)
                self.assertEqual(len(results), 2)
                self.assertTrue(all(r.ok and r.skipped and not r.saved for r in results))
                summary = provision.report(results)
                self.assertEqual(summary.count('SKIP'), 2)
                self.assertNotIn('FAIL', summary)
                self.assertNotIn('2/2', summary)
        self.console.assert_not_called()

    def test_chinese_names_and_punctuation_are_distinct(self):
        self.config('总部')
        west = self.config('西区-核心')
        self.assertIsNone(provision.find_config(self.root, '东区'))
        self.assertEqual(provision.find_config(self.root, '西区_核心'), west)
        self.config('西区_核心')
        self.assertEqual(provision.find_config(self.root, '西区-核心'), west)
        self.assertIsNone(provision.find_config(self.root, '西区核心'))
        self.config('---')
        self.assertIsNone(provision.find_config(self.root, '!!!'))

    def test_ambiguous_files_never_reach_console(self):
        self.config('HQ-Core')
        self.config('HQ_Core')
        for dry in (True, False):
            with self.subTest(dry=dry):
                result, = self.batch(('HQCore', 'S5700'), dry_run=dry)
                self.assertFalse(result.ok)
                self.assertIn('冲突', result.error)
        self.console.assert_not_called()

    def test_exact_match_cannot_be_reused_for_another_device(self):
        self.config('AR-1')
        devices = (('AR-1', 'AR2220'), ('AR1', 'AR2220'))
        results = {r.device: r for r in self.batch(*devices)}
        self.assertTrue(results['AR-1'].ok)
        self.assertFalse(results['AR1'].ok)
        self.config('AR1')
        self.assertTrue(all(r.ok for r in self.batch(*devices)))

    def test_every_explicit_sysname_is_checked_before_connecting(self):
        text = '# sysname Old\nsysname AR1\n  SYSNAME\tAR10\nsysname AR1'
        self.config('AR1', text)
        for dry in (True, False):
            with self.subTest(dry=dry):
                result, = self.batch(('AR1', 'AR2220'), dry_run=dry)
                self.assertFalse(result.ok)
                self.assertEqual(result.sent, 0)
                self.assertIn('第 3 行', result.error)
                self.assertIn('AR10', result.error)
        entry = TopoEntry('AR1', 'AR2220', 2000, 'A')
        self.assertFalse(provision.provision_device(entry, text, save=False).ok)
        self.console.assert_not_called()

    def test_delta_and_exact_sysname_are_valid(self):
        self.config('总部核心', '# sysname Old\n  SYSNAME\t总部核心')
        self.config('AR1', 'description sysname Old\nvlan 10')
        results = self.batch(('总部核心', 'S5700'), ('AR1', 'AR2220'))
        self.assertEqual([r.ok for r in results], [True, True])
        self.console.assert_not_called()

    def test_duplicate_mapping_aborts_batch_before_connecting(self):
        self.config('AR1')
        for dry in (True, False):
            with self.subTest(dry=dry):
                with self.assertRaises(ValueError):
                    self.batch(('AR1', 'AR2220'), ('ar1', 'AR2220'), dry_run=dry)
                self.topo.write_text('<topo><dev name="AR1" com_port="2000"/>'
                                     '<dev name="AR2" com_port="2000"/></topo>', encoding='utf-8')
                with self.assertRaises(ValueError):
                    provision.provision_all(str(self.topo), str(self.root), dry_run=dry)
        self.console.assert_not_called()

    def test_dry_run_reports_valid_missing_and_empty_configs(self):
        self.config('Good', '# comment\nvlan 10\nquit')
        self.config('Blank', '\ufeff! comment\n  # remark\n')
        self.config('Empty', '')
        results = self.batch(*[(name, 'S5700') for name in ('Good', 'Blank', 'Empty', 'Missing')],
                             ('AP1', 'AP6050'))
        by_name = {r.device: r for r in results}
        self.assertEqual({r.device for r in results if not r.ok}, {'Blank', 'Empty', 'Missing'})
        self.assertTrue(by_name['Good'].ok)
        self.assertEqual(by_name['Good'].sent, 0)
        self.assertFalse(by_name['Good'].saved)
        summary = provision.report(results)
        self.assertIn('1/4', summary)
        self.assertIn('2 条', summary)
        self.assertIn('配置为空', summary)
        self.assertIn('.cfg', summary)
        self.console.assert_not_called()

    def test_empty_topology_has_explicit_diagnostic(self):
        for dry in (True, False):
            results = self.batch(dry_run=dry)
            self.assertFalse(results)
            self.assertIn('没有可达设备', provision.report(results))
        self.console.assert_not_called()


class TestProvisionSession(unittest.TestCase):
    def setUp(self):
        console = patch.object(provision, 'ConsoleSession')
        self.session = console.start().return_value.__enter__.return_value
        self.addCleanup(console.stop)
        self.session.view = 'system'
        self.session.read_until.return_value = '<AR1>'
        self.session.save.return_value = 'The configuration was saved successfully.'
        self.entry = TopoEntry('AR1', 'AR2220', 2000, 'A')

    def test_first_error_or_mixed_errors_stop_commands_and_save(self):
        benign = 'Error: VLAN already exists.'
        fatal = 'Error: Wrong parameter found at ^ position.'
        for out in (fatal, f'vlan 10\r\n{benign}\r\n{fatal}', f'{fatal}\n{benign}'):
            with self.subTest(out=out):
                self.session.run.reset_mock()
                self.session.run.return_value = out + '\r\n[AR1]'
                result = provision.provision_device(self.entry, 'vlan 10\nvlan 20')
                self.assertFalse(result.ok)
                self.assertEqual(result.failed_step.line_no, 1)
                self.assertEqual(self.session.run.call_count, 1)
                self.session.save.assert_not_called()

    def test_benign_error_and_actual_echo_are_ignored(self):
        self.session.run.side_effect = ['Error: VLAN already exists.\n[AR1]',
                                        'description Error: lab\n[AR1]']
        result = provision.provision_device(self.entry, 'vlan 10\ndescription Error: lab', save=False)
        self.assertTrue(result.ok, result.error)

    def test_view_commands_require_fresh_matching_prompt(self):
        for cmd, view, output in (
            ('system-view', 'user', 'Info: [busy]\r\n<AR1>'),
            ('system-view', 'user', 'Continue? [Y/N]'),
            ('system-view', 'user', 'Error: denied\n[AR1]'),
            ('return', 'system', 'return\n[AR1]'),
            ('return', 'sub', 'return\r\n'),
            ('return', 'system', 'Error: denied\n<AR1>'),
        ):
            with self.subTest(command=cmd, output=output):
                self.session.view = view
                self.session.read_until.side_effect = ['<AR1>', output]
                result = provision.provision_device(self.entry, f'# header\n{cmd}\nvlan 20')
                self.assertFalse(result.ok)
                self.assertEqual(result.failed_step.line_no, 2)
                self.assertEqual(result.failed_step.command, cmd)
                self.session.run.assert_not_called()
                self.session.save.assert_not_called()

    def test_view_changes_accept_real_prompts_before_rename(self):
        for cmd, view, output in (('system-view', 'user', 'system-view\r\n[Huawei]\r\n[Huawei]'),
                                  ('return', 'sub', 'return\r\n<AR1>\r\n')):
            with self.subTest(command=cmd):
                self.session.view = view
                self.session.read_until.side_effect = ['<Huawei>', output]
                result = provision.provision_device(self.entry, cmd, save=False)
                self.assertTrue(result.ok, result.error)
                self.session.send_line.assert_called_with(cmd)

    def test_save_requires_exact_persisted_sysname(self):
        for output in ('', 'display saved-configuration | include sysname\r\n<AR1>',
                       'display saved-configuration | include sysname\nsysname AR1\n<Other>',
                       'display saved-configuration | include sysname sysname AR1\nsysname Other\n<AR1>',
                       'display current-configuration | include sysname\nsysname AR1\n<AR1>',
                       'sysname AR10', 'description sysname AR1', 'sysname AR1-old'):
            with self.subTest(output=output):
                self.session.run.side_effect = ['[AR1]', output]
                result = provision.provision_device(self.entry, 'sysname AR1')
                self.assertFalse(result.ok)
                self.assertFalse(result.saved)
                self.assertIn('sysname', result.error)

    def test_delta_checks_saved_name_after_save_in_same_session(self):
        query = 'display saved-configuration | include sysname'
        self.session.run.side_effect = ['[AR1]', f'{query}\r\n sysname AR1 \r\n<AR1>']
        result = provision.provision_device(self.entry, 'vlan 10')
        self.assertTrue(result.ok and result.saved, result.error)
        self.assertEqual(result.sent, 1)
        self.assertEqual(self.session.run.call_args.args, (query,))
        self.assertEqual([c[0] for c in self.session.method_calls if c[0] in ('run', 'save')],
                         ['run', 'save', 'run'])

    def test_no_save_skips_verification(self):
        self.session.run.return_value = '[AR1]'
        result = provision.provision_device(self.entry, 'vlan 10', save=False)
        self.assertTrue(result.ok)
        self.assertFalse(result.saved)
        self.session.save.assert_not_called()
        self.assertEqual(self.session.run.call_count, 1)
