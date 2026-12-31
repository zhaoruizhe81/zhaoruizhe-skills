"""只在临时目录复判、改动六件原生证据，不依赖双轴采集进度。"""

import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from proteus_compose.instruments import read_json
from proteus_compose.pipeline import ROOT, digest
from scripts.dual_replay import _replay, replay


class DualReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / 'e1_key.pdsprj'
        self.scenario = self.root / 'e1.json'
        self.archive = self.root / 'capture'
        for name in ('e1_key.pdsprj', 'e1_key.hex'):
            shutil.copyfile(ROOT / 'build/220' / name, self.root / name)
        shutil.copyfile(ROOT / 'examples/run/e1.json', self.scenario)
        for name in ('project/e1_key.pdsprj', 'raw/0.raw', 'raw/project.SDF',
                     'replay.json', 'report.json', 'wave.vcd'):
            dest = self.archive / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / 'build/run/e1' / name, dest)
        # 旧版 e1 尚无 source 字段，临时副本按当前采集格式补齐。
        self.report = self.archive / 'report.json'
        native = read_json(self.report)
        native.setdefault('source', 'vsm')
        self.report.write_bytes(json.dumps(native).encode())

    def run_case(self, firmware=('e1_key.hex',)):
        return _replay(self.project, self.scenario, self.archive, firmware)

    def test_rebuild_from_six_files_and_include_quiet_tail(self):
        def snapshot():
            return {p: digest(p) for p in self.root.rglob('*') if p.is_file()}

        before = snapshot()
        signals, end = self.run_case()
        self.assertEqual(signals['K1'], [[0, '1'], [5000000702, '0'], [45000000702, '1']])
        self.assertEqual(signals['LED'][-1], [444922225, '0'])
        self.assertEqual(end, 50000000000)
        self.assertEqual(snapshot(), before)

    def test_require_native_source_and_execution(self):
        for key, value in [('source', 'replay'), ('source', None), ('exitCode', False),
                           ('diagnostics', [{'severity': 'error'}]),
                           ('checks', dict(read_json(self.report)['checks'], execution='untested'))]:
            with self.subTest(key=key, value=value):
                original = self.report.read_bytes()
                self.report.write_bytes(json.dumps(dict(json.loads(original), **{key: value})).encode())
                with self.assertRaises(ValueError):
                    self.run_case()
                self.report.write_bytes(original)

    def test_wave_is_required_and_must_match_byte_for_byte(self):
        wave = self.archive / 'wave.vcd'
        wave.write_bytes(wave.read_bytes().replace(b'\n', b'\r\n'))
        with self.assertRaisesRegex(ValueError, 'wave.vcd'):
            self.run_case()
        wave.unlink()
        with self.assertRaisesRegex(ValueError, 'wave.vcd'):
            self.run_case()

    def test_receipt_must_match_even_when_json_values_compare_equal(self):
        receipt = self.archive / 'replay.json'
        receipt.write_bytes(receipt.read_bytes().replace(b'"version": 1', b'"version": true'))
        with self.assertRaisesRegex(ValueError, '回执'):
            self.run_case()

    def test_raw_directory_enumeration_order_can_differ(self):
        receipt = self.archive / 'replay.json'
        record = read_json(receipt)
        record['files'] = dict(reversed(list(record['files'].items())))
        receipt.write_bytes((json.dumps(record, indent=2) + '\n').encode())
        self.assertEqual(self.run_case()[1], 50000000000)

    def test_recheck_input_and_sdf_even_with_updated_digests(self):
        receipt = self.archive / 'replay.json'
        for name, old, new, error in [
            ('raw/0.raw', b'I 5000000002 0 0', b'I 5000000002 0 1', '实际输入'),
            ('raw/project.SDF', b'PRQTICK=5', b'PRQTICK=6', 'SDF'),
        ]:
            with self.subTest(name=name):
                path = self.archive / name
                before, saved = path.read_bytes(), receipt.read_bytes()
                self.assertIn(old, before)
                path.write_bytes(before.replace(old, new))
                record = json.loads(saved)
                record['files'][name] = digest(path)
                receipt.write_bytes((json.dumps(record, indent=2) + '\n').encode())
                with self.assertRaisesRegex(ValueError, error):
                    self.run_case()
                path.write_bytes(before)
                receipt.write_bytes(saved)

    def test_exact_firmware_set_and_input_binding(self):
        shutil.copyfile(self.root / 'e1_key.hex', self.root / 'Slave.hex')
        with self.assertRaisesRegex(ValueError, '固件集合'):
            self.run_case(('e1_key.hex', 'Slave.hex'))
        for path in (self.project, self.root / 'e1_key.hex', self.scenario,
                     self.archive / 'project/e1_key.pdsprj'):
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(original + b'\n')
                with self.assertRaises(ValueError):
                    self.run_case()
                path.write_bytes(original)

    def test_public_entry_rejects_missing_case_and_traversal(self):
        with self.assertRaisesRegex(ValueError, 'cases.*jog.json'):
            replay(self.root, 'jog')
        with self.assertRaisesRegex(ValueError, '场景名'):
            replay(self.root, '../e1')
