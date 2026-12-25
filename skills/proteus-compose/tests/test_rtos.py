"""STM32F401CCU6 原生启动、抢占、队列与延时控制组。"""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from proteus_compose.arm_image import load_arm_image
from proteus_compose.digital_wave import read_vcd
from proteus_compose.manifest import load_manifest
from proteus_compose.profiles import profile_for
from scripts.review_rtos import verify, MS


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'build/rtos'
PROJECT = BASE / 'queue/f401-rtos.pdsprj'
PLAN = ROOT / 'examples/stm32f401/rtos/wave.json'
PASS = dict(probe='probe', unmask='simple', constant='simple', queue='queue',
            zero='queue', bytes='queue')
BLOCKED = ('simple', 'priority', 'masked')
NEGATIVE = (*BLOCKED, 'runtime', 'wide')
INCOMPLETE = ('fp', 'cm4f', 'earlyfp', 'earlycm4f')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def trace(tag):
    return read_vcd((BASE / tag / 'capture/wave.vcd').read_text(encoding='utf-8'))


class RtosTests(unittest.TestCase):
    def test_evidence_identity(self):
        for name in (*PASS, *NEGATIVE, *INCOMPLETE):
            with self.subTest(name=name):
                root = BASE / name
                capture = root / 'capture'
                r = json.loads((capture / 'wave.report.json').read_text(encoding='utf-8'))
                self.assertEqual(r['inputs'], dict(project=digest(PROJECT), plan=digest(PLAN)))
                self.assertEqual(r['result']['projectSha256'], digest(capture / PROJECT.name))
                self.assertEqual(r['result']['firmware'][0]['sha256'], digest(root / 'rtos.hex'))
                self.assertEqual(digest(root / 'rtos.hex'), digest(capture / 'rtos.hex'))
                self.assertEqual(r['checks']['sdfComparison'], 'pass')
                self.assertEqual(r['checks']['function'], 'untested')
                if name in INCOMPLETE:
                    self.assertEqual((r['stage'], r['exitCode']), ('sample', 3))
                    self.assertNotEqual(r['checks']['capture'], 'pass')
                    self.assertFalse((capture / 'wave.vcd').exists())
                else:
                    self.assertEqual(r['exitCode'], 0)
                    self.assertEqual(r['checks']['capture'], 'pass')

    def test_replay_all_complete_recordings(self):
        for name in (*PASS, *NEGATIVE):
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                folder = Path(tmp)
                capture = BASE / name / 'capture'
                copyfile(PROJECT, folder / PROJECT.name)
                copyfile(BASE / name / 'rtos.hex', folder / 'rtos.hex')
                dest = folder / 'replay'
                p = subprocess.run([sys.executable, '-S', 'prq.py', 'wave', str(folder / PROJECT.name),
                                    '--plan', str(PLAN), '--replay', str(capture), '-o', str(dest)],
                                   cwd=ROOT, capture_output=True, timeout=30)
                self.assertEqual(p.returncode, 0, p.stdout[-800:] + p.stderr[-800:])
                self.assertEqual(digest(dest / 'wave.vcd'), digest(capture / 'wave.vcd'))

    def test_single_flash_byte(self):
        profile = profile_for(load_manifest(PLAN.with_name('rtos.json')))
        mask, clear = [load_arm_image((BASE / name / 'rtos.hex').read_bytes(), '.hex', profile)
                       for name in ('masked', 'unmask')]
        self.assertEqual(mask.keys(), clear.keys())
        self.assertEqual([(p, mask[p], clear[p]) for p in mask if mask[p] != clear[p]],
                         [(0x08000118, 0x80, 0)])
        self.assertEqual((mask[0x0800011e], mask[0x0800011f]), (0, 0xdf))

    def test_success(self):
        for name, mode in PASS.items():
            with self.subTest(name=name):
                self.assertEqual(verify(*trace(name), mode)['function'], 'pass')

    def test_no_svc(self):
        for name in BLOCKED:
            c, s, e = trace(name)
            for pin in ('SVC', 'PEND', 'FAST', 'SLOW', 'TICK'):
                self.assertFalse(any(v == '1' for _, v in c[pin]))
            with self.assertRaises(ValueError):
                verify(c, s, e, 'simple')

    def test_delay_and_queue_failures(self):
        with self.assertRaisesRegex(ValueError, 'SLOW .*实测 1'):
            verify(*trace('runtime'), 'simple')
        with self.assertRaisesRegex(ValueError, 'FAIL'):
            verify(*trace('wide'), 'queue')

    def test_malformed_or_misphased_markers(self):
        for pin, index, row in [('FAIL', 1, [100, '1']), ('TICK', 3, [3 * MS, '0']),
                                ('FAST', 1, [MS, '1']), ('QUEUE', 2, [5_266_600_000, '1']),
                                ('SLOW', 2, [11 * MS, '0']), ('PEND', 2, [280_000_000, '1']),
                                ('PREEMPT', 2, [5_267_637_500, 'x'])]:
            with self.subTest(pin=pin):
                c, s, e = trace('queue')
                c[pin][index] = row
                with self.assertRaises(ValueError):
                    verify(c, s, e, 'queue')

    def test_incomplete_data(self):
        c, s, e = trace('queue')
        with self.assertRaises(ValueError):
            verify(c, s, e - 1, 'queue')
        c['TICK'].pop()
        with self.assertRaisesRegex(ValueError, 'TICK'):
            verify(c, s, e, 'queue')
        del c['FAIL']
        with self.assertRaises(ValueError):
            verify(c, s, e, 'queue')
