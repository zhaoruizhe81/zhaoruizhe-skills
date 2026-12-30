"""同工程三次实采的离线复判，所有反例仅改临时副本。"""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts.joint_session import replay
from proteus_compose.digital_wave import read_vcd
from proteus_compose.pipeline import digest


ROOT = Path(__file__).resolve().parents[1]
SESSION = ROOT / 'build/joint/cycle1'


class JointSessionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = shutil.copytree(SESSION, Path(tmp.name) / 'session')
        self.receipt = self.folder / 'session.json'
        self.log = json.loads(self.receipt.read_bytes())
        self.runs = self.log['runs']

    def reject(self, reason):
        self.receipt.write_bytes(json.dumps(self.log).encode())
        with self.assertRaisesRegex(ValueError, reason):
            replay(self.folder)

    def test_raw_matches_three_vcds_without_writing(self):
        def inventory():
            return {p: (p.stat().st_mtime_ns, digest(p)) for p in self.folder.rglob('*') if p.is_file()}
        original = inventory()
        runs = replay(self.folder)
        self.assertEqual(list(runs), ['cycle', 'restart', 'reopen'])
        for name, signals in runs.items():
            expected, *_ = read_vcd((self.folder / name / 'wave.vcd').read_text(encoding='ascii'))
            self.assertEqual(signals, expected)
            self.assertEqual(len(signals), 13)
        self.assertEqual(inventory(), original)

    def test_direct_script_outside_repository(self):
        result = subprocess.run([sys.executable, '-BS', str(ROOT / 'scripts/joint_session.py'), '--replay',
                                 str(self.folder)], cwd=self.folder, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([line.split()[0] for line in result.stdout.splitlines()], ['cycle', 'restart', 'reopen'])

    def test_order_windows_and_processes(self):
        for i, key, value, reason in ((0, 'pid', True, 'PID'), (1, 'pid', 1, 'PID'),
                                      (2, 'pid', self.runs[0]['pid'], 'PID'), (0, 'window', False, '窗口'),
                                      (1, 'window', 1, '窗口'), (2, 'name', 'restart', '顺序'),
                                      (0, 'elapsed', float('nan'), '耗时'), (2, 'input', self.runs[0]['input'], '输入'),
                                      (1, 'sdf', None, 'SDF')):
            with self.subTest(i=i, key=key):
                old = self.runs[i][key]
                self.runs[i][key] = value
                self.reject(reason)
                self.runs[i][key] = old
        self.runs.pop()
        self.reject('三次')

    def test_model_input_and_plan_bindings(self):
        for key in ('driver', 'recorder'):
            with self.subTest(key=key):
                old = self.log[key]
                self.log[key] = None
                self.reject('模型')
                self.log[key] = old
        for name in ('input.txt', 'wave.json', 'capture/PRQ_JOINT.DLL', 'capture/PRQ_WAVE.DLL'):
            with self.subTest(name=name):
                path = self.folder / name
                path.write_bytes(b'wrong')
                self.reject('摘要')
                if (SESSION / name).exists():
                    shutil.copyfile(SESSION / name, path)
                else:
                    path.unlink()

    def test_exact_files_and_digests(self):
        for name in ('active.txt', 'capture/group-00.raw'):
            path = self.folder / name
            path.write_bytes(b'')
            self.reject('未归档')
            path.unlink()
        path = self.folder / 'restart/group-04.raw'
        path.write_bytes(b'')
        self.runs[1]['files'][path.name] = digest(path)
        self.reject('文件集合')
        path.unlink()
        self.reject('采集摘要')
        self.runs[1]['files'].pop(path.name)
        (self.folder / 'reopen/group-03.raw').unlink()
        self.reject('文件集合')

    def test_rehashed_truncated_raw_and_wrong_vcd(self):
        path = self.folder / 'cycle/group-00.raw'
        original = path.read_bytes()
        path.write_bytes(original[:-1])
        self.runs[0]['files'][path.name] = digest(path)
        self.reject('PRQ1')
        path.write_bytes(original)
        self.runs[0]['files'][path.name] = digest(path)
        vcd = self.folder / 'reopen/wave.vcd'
        shutil.copyfile(self.folder / 'restart/wave.vcd', vcd)
        self.runs[2]['files'][vcd.name] = digest(vcd)
        self.reject('VCD')

    def test_substituted_run_with_matching_files(self):
        shutil.copytree(self.folder / 'restart', self.folder / 'cycle', dirs_exist_ok=True)
        self.runs[0]['files'] = self.runs[1]['files']
        self.reject('RX')

    def test_hex_must_match_fixed_template(self):
        for stage in ('bench', 'capture'):
            path = self.folder / stage / 'Joint.hex'
            path.write_bytes(b'wrong')
            self.reject('固件')
            shutil.copyfile(SESSION / stage / path.name, path)
        self.log['firmware'] = '0' * 64
        self.reject('固件')

    def test_project_digest_is_bound_to_capture(self):
        self.log['project'] = digest(self.folder / 'bench/Servo.pdsprj')
        self.reject('采集工程摘要')

    def test_rebuilt_zip_includes_non_schematic_members(self):
        for stage in ('bench', 'capture'):
            with self.subTest(stage=stage):
                project = self.folder / stage / 'Servo.pdsprj'
                with ZipFile(project, 'a') as archive:
                    archive.writestr('extra.dat', b'changed')
                if stage == 'capture':
                    self.log['project'] = digest(project)
                self.reject('ZIP 成员')
                shutil.copyfile(SESSION / stage / project.name, project)

    def test_rehashed_sdf_wiring_and_program(self):
        for window, old, new, reason in ((0, b'U2,PS,OUT1', b'U2,PS,OUT9', '网络'),
                                         (1, b'PROGRAM=Joint.hex', b'PROGRAM=Other.hex', 'PROGRAM')):
            with self.subTest(window=window):
                path = self.folder / f'window-{window}.SDF'
                original = path.read_bytes()
                path.write_bytes(original.replace(old, new))
                for row in self.runs:
                    row['sdf'] = digest(self.folder / f'window-{row["window"]}.SDF')
                self.reject(reason)
                path.write_bytes(original)
