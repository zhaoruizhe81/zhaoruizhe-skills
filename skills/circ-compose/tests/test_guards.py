import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import guards
import models
import verification
sys.path.pop(0)


def example(name):
    return json.loads((ROOT / 'examples' / f'{name}.json').read_text(encoding='utf-8'))


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # models loads template-specific modules lazily while building fixtures.
        cls.addClassCleanup(setattr, sys, 'path', sys.path[:])
        sys.path.insert(0, str(SCRIPTS))
        cls.env = verification.tools()

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def cli(self, *args, script='circq', status=0):
        run = subprocess.run([sys.executable, '-B', SCRIPTS / script, *args], cwd=self.work,
                             capture_output=True, text=True, timeout=180)
        self.assertEqual(run.returncode, status, run.stderr or run.stdout)
        if status:
            self.assertFalse(run.stdout)
            return run.stderr
        return json.loads(run.stdout)

    def reject(self, design, steps=None):
        spec = {'design': design}
        if steps:
            spec['steps'] = steps
        path = self.work / 'case.json'
        path.write_text(json.dumps(spec), encoding='utf-8')
        source = self.work / design.get('file', path.name)
        before = source.read_bytes()
        error = self.cli('compose', path, '-o', 'out.circ', '--png', 'out.png', status=1)
        self.assertEqual(source.read_bytes(), before)
        self.assertFalse((self.work / 'out.circ').exists())
        self.assertFalse((self.work / 'out.png').exists())
        return error

    def test_disconnected_outputs_with_partial_or_unknown_expectation(self):
        for kind, label, row in [('adder', 'Cout', {'in': {'A': 5, 'B': 1, 'Cin': 0}, 'expect': {'S': 6}}),
                                 ('xor', 'Y', {'in': {'A': 0, 'B': 1}, 'expect': {'Y': 'U'}})]:
            with self.subTest(kind=kind):
                path = self.work / f'{kind}.circ'
                models.build(example(kind)['design'], self.work, path)
                tree = ET.parse(path)
                name = tree.find('main').get('name')
                main = tree.find(f"circuit[@name='{name}']")
                pin = main.find(f"comp[@name='Pin']/a[@val='{label}']/..")
                loc = pin.get('loc')
                wires = [w for w in main.findall('wire') if loc in (w.get('from'), w.get('to'))]
                self.assertEqual(len(wires), 1)
                main.remove(wires[0])
                tree.write(path, encoding='utf-8')
                error = self.reject({'kind': 'source', 'file': path.name}, [row])
                for detail in (name, 'floating-input', loc, f"output pin '{label}'"):
                    self.assertIn(detail, error)

    def test_reserved_inputs_and_constant_expressions(self):
        for name in ('True', 'faLSE', 'anD', 'OR', 'xOr', 'not'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, name):
                guards.check_logic_inputs(['B', name])
        design = dict(kind='logic', name='Negate', inputs=['True', 'B'], outputs={'Y': 'True ^ B'})
        self.assertIn("'True' is a reserved", self.reject(design))
        good = dict(design, inputs=['B'], outputs={'Y': 'True ^ B or False'})
        rows = [{'in': {'B': b}, 'expect': {'Y': 1 - b}} for b in (0, 1)]
        path = self.work / 'constants.json'
        path.write_text(json.dumps({'design': good, 'steps': rows}), encoding='utf-8')
        self.assertEqual(self.cli('compose', path, '-o', 'ok.circ')['simulation'], 'passed')

    def test_parent_cli_and_source_protect_independent_outputs(self):
        from logisim.builder import Circuit, Project
        cell, top = Circuit('Mem'), Circuit('Top')
        a, b, sel = cell.inputs('A', 'B', 'SEL')
        for n, data, ctrl in ((0, a, cell.not_(sel)), (1, b, sel)):
            buf = cell.component('#Gates', 'Controlled Buffer', {'width': 1}, **{'in': data, 'ctrl': ctrl})
            cell.output(f'Dout{n}', buf)
        project = Project(cell, top, main='Top')
        instance = top.instance(cell, A=top.input('A'), B=top.input('B'), SEL=top.input('SEL'))
        for n in range(2):
            top.output(f'O{n}', instance[f'Dout{n}'])
        source = self.work / 'top.circ'
        project.save(source)
        before = source.read_bytes()
        loc = ET.fromstring(before).find("circuit[@name='Top']/comp[@name='Mem']").get('loc')
        rows = [{'in': dict(A=1, B=0, SEL=0), 'expect': dict(O0=1, O1='U')},
                {'in': dict(A=1, B=0, SEL=1), 'expect': dict(O0='U', O1=0)}]
        steps = self.work / 'outputs.json'
        steps.write_text(json.dumps(rows), encoding='utf-8')
        self.assertEqual(self.cli('verify', source, '--steps', steps)['simulation'], 'passed')
        bus = dict(circuit='Mem', prefix='Dout', count=2, label='DOUT', width=1)
        error = self.reject(dict(kind='source', file=source.name, bus=bus))
        self.assertIn(f'Top at {loc}', error)
        for options in (['--out', 'merged.circ'], ['--in-place']):
            error = self.cli(source, '--circuit', 'Mem', '--count', '2', '--width', '1', *options,
                             script='merge_pins.py', status=1)
            for detail in ('Mem', 'Top', loc):
                self.assertIn(detail, error)
            self.assertEqual(source.read_bytes(), before)
            self.assertFalse((self.work / 'merged.circ').exists())

    def test_ram_address_bit_stuck_low(self):
        from logisim.builder import Circuit
        spec = example('ram')
        original = Circuit.input

        def masked_input(cell, label, width=1, **kwargs):
            signal = original(cell, label, width, **kwargs)
            if cell.name == 'Bank' and label == 'Addr':
                return cell.and_(signal, cell.const((1 << width) - 2, width))
            return signal

        source = self.work / 'alias.circ'
        with patch.object(Circuit, 'input', masked_input):
            models.build(spec['design'], self.work, source)
        error = self.reject(dict(kind='source', file=source.name), spec['steps'])
        self.assertIn('step 22 ', error)
        self.assertIn('Dout expected 165, got 7', error)

    def test_wiring_and_layout_severity(self):
        from logisim.lint import Issue
        findings = [Issue(code, 'warning', 'Top', 'layout') for code in
                    ('wire-spacing', 'label-overlap', 'crossings', 'too-close')]
        guards.check_findings(findings)
        for code, severity in [('multiple-drivers', 'error'), ('dangling-wire', 'warning'),
                               ('merged-junction', 'warning'), ('unlabeled-tunnel', 'warning')]:
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, code):
                guards.check_findings(findings + [Issue(code, severity, 'Top', 'fault')])

    def test_doctor_checks_selected_paths_and_distinguishes_unknown(self):
        from logisim import io
        report = self.cli('doctor')
        self.assertEqual(Path(report['toolkit']).resolve(), Path(io.__file__).resolve().parent)
        self.assertEqual(report['jdk_status'], 'match')
        for key in ('java_version', 'javac_version'):
            self.assertGreaterEqual(int(report[key].split('.')[0].split('-')[0]), 21)
        self.assertEqual(report['jar_sha256'], guards.JAR_SHA256)
        self.assertEqual(report['jar_status'], 'match')
        checkout = Path(io.__file__).resolve().parents[1]
        if (checkout / '.git').exists():
            commit = subprocess.run(['git', '-C', checkout, 'rev-parse', 'HEAD'], text=True,
                                    capture_output=True, check=True).stdout.strip()
            self.assertEqual(report['toolkit_commit'], commit)
            pinned = report['toolkit_commit'] == guards.TOOLKIT_COMMIT and not report['toolkit_dirty']
            self.assertEqual(report['toolkit_status'], 'match' if pinned else 'mismatch')
        else:
            self.assertEqual(report['toolkit_status'], 'unknown')

        package = self.work / 'logisim'
        package.mkdir()
        jar = self.work / 'alternate.jar'
        jar.write_bytes(b'other jar')
        env = dict(self.env, toolkit=str(package), jar=str(jar))
        report = guards.dependencies(env)
        self.assertEqual(report['jar_sha256'], hashlib.sha256(jar.read_bytes()).hexdigest())
        self.assertEqual(report['jar_status'], 'mismatch')
        self.assertEqual(report['toolkit_status'], 'unknown')
        self.assertIsNone(report['toolkit_commit'])
        self.assertIsNone(report['toolkit_version'])
        for revision in [('0' * 40, False), (guards.TOOLKIT_COMMIT, True)]:
            with self.subTest(revision=revision), patch.object(guards, '_revision', return_value=revision):
                self.assertEqual(guards.dependencies(env)['toolkit_status'], 'mismatch')
