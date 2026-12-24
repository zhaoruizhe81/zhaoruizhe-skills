"""Snapshot integrity and command boundaries, without an installed device library."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from test_circuit import PinTable, example
from proteus_compose import cli, snapshots as s
from proteus_compose.circuit import build_circuit
from proteus_compose.pipeline import dump


class Board(PinTable):
    def scan_device(self, device):
        fp = super().scan_device(device)
        if device == 'AT89C51':
            fp.hidden_power_pins.update(VCC='40', GND='20')
        return fp


def invoke(*args):
    with redirect_stdout(StringIO()) as stream:
        code = cli.main(list(map(str, args)))
    result = json.loads(stream.getvalue())
    assert code == result['exitCode']
    return result


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / 'manifest.json'
        self.manifest = example()
        dump(self.source, self.manifest)
        for obj in (patch('core.schematic.ProteusLibScanner', Board),
                    patch('proteus_compose.pipeline.environment'),
                    patch.object(s, '_library', return_value={'SYSTEM.LIB': 'a'*64})):
            obj.start()
            self.addCleanup(obj.stop)
        self.path = self.root / 'data.json'
        self.data = s.electrical(self.manifest, *build_circuit(self.manifest))
        dump(self.path, self.data)

    def test_electrical_without_firmware_template_or_router(self):
        out = self.root / '快照'
        args = ('snapshot', self.source, '-o', out, '--electrical-only')
        with patch('core.schematic.Schematic.layout_and_route') as route:
            result = invoke(*args)
            route.assert_not_called()
        self.assertEqual(result['exitCode'], 0, result)
        self.assertEqual(len(list(out.iterdir())), 1)
        data = s.load(out / 'e1_key.electrical.json', 'electrical', self.manifest)
        self.assertEqual(data, self.data)
        self.assertEqual(invoke(*args)['exitCode'], 1)
        pins = data['components']['U1']['pins']
        self.assertEqual(pins['P1.0/ALT']['use'], 'keys')
        self.assertEqual(pins['P3.0/ALT']['use'], 'led_bar')
        self.assertTrue(pins['VCC']['hidden'])
        self.assertEqual(pins['GND']['net'], 'GND')
        self.assertEqual(sum(len(n['pins']) == 1 for n in data['nets']), 20)
        self.assertIn('VCC/VDD', next(n for n in data['nets'] if n['id'] == 'VCC')['aliases'])

    def test_reject_changed_inputs_unknown_versions_and_missing_fields(self):
        revised = deepcopy(self.manifest)
        revised['modules'][1]['resistanceOhm'] = 330
        with self.assertRaisesRegex(ValueError, '不同版'):
            s.load(self.path, 'electrical', revised)
        for change in ({'schemaVersion': True}, {'generatorVersion': '0'}, {'kind': 'scene'}, {'name': 'other'}):
            dump(self.path, {**self.data, **change})
            with self.assertRaises(ValueError):
                s.load(self.path, 'electrical')
        for key in ('type', 'number', 'net', 'use'):
            data = deepcopy(self.data)
            del data['components']['R1']['pins']['1'][key]
            del data['digest']
            dump(self.path, dict(data, digest=s.fingerprint(data)))
            with self.assertRaisesRegex(ValueError, '字段缺失'):
                s.load(self.path, 'electrical')
        self.path.write_text('{"kind":"scene","kind":"electrical"}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '重复'):
            s.load(self.path, 'electrical')

    def test_scene_rejects_missing_shifted_and_diagonal_wires(self):
        doc = dict(units='grid', yAxis='up', components={}, routes=[])
        pins = {p: dict(net='n', tip=(i, 0)) for i, p in enumerate(('a', 'b'))}
        with self.assertRaisesRegex(ValueError, '不完整'):
            s._geometry(doc, pins, pins.keys())
        line = [(0, 0), (1, 0)]
        doc['routes'].append(dict(net='n', pins=['a', 'b'], polylines=[line], junctions=[]))
        s._geometry(doc, pins, pins.keys())
        for point, message in [((2, 0), '错位'), ((2, 1), '非正交'), ((float('inf'), 0), '无效')]:
            line[1] = point
            with self.assertRaisesRegex(ValueError, message):
                s._geometry(doc, pins, pins.keys())

    def test_cli_report_and_existing_artifact_protection(self):
        out = self.root / 'board.erc.json'
        args = ('check', self.path, '-o', out, '--manifest', self.source)
        with patch('proteus_compose.erc.check') as checker:
            for status, code in [('pass', 0), ('fail', 1), ('untested', 3)]:
                checker.return_value = dict(status=status, issues=[])
                result = invoke(*args)
                self.assertEqual(result['exitCode'], code, result)
                self.assertEqual(result['checks']['erc']['status'], 'untested')
                self.assertEqual(result['checks']['offlineErc']['status'], status)
                self.assertEqual(s.load(out, 'erc')['electricalDigest'], self.data['digest'])
                before = out.read_bytes()
                self.assertIn('已存在', invoke(*args)['error'])
                self.assertEqual(before, out.read_bytes())
                out.unlink()

    def test_no_partial_directory_on_failed_export(self):
        out = self.root / 'export'
        with patch('core.schematic.Schematic.layout_and_route'), patch.object(s, 'scene', side_effect=ValueError('bad route')):
            result = invoke('snapshot', self.source, '-o', out)
        self.assertEqual(result['exitCode'], 1)
        self.assertFalse(out.exists())

    def test_bad_capacitor_report_marks_both_real_pins(self):
        sample = Path(__file__).resolve().parents[1] / 'build/offline/220'
        if not sample.exists():
            self.skipTest('需要四键八灯样例快照')
        elec = s.load(sample / 'e1_key.electrical.json', 'electrical')
        scene = s.load(sample / 'e1_key.scene.json', 'scene')
        for doc in (elec, scene):
            doc['components']['C2']['properties']['VALUE'] = '22nF'
            del doc['digest']
        body = {k: elec[k] for k in ('name', 'manifest', 'inputs', 'libraries', 'nets', 'components')}
        scene['designId'] = elec['designId'] = s.fingerprint(body)
        scene['electricalDigest'] = elec['digest'] = s.fingerprint(elec)
        scene['digest'] = s.fingerprint(scene)
        model, diag, svg = (self.root / f'bad.{ext}' for ext in ('scene.json', 'erc.json', 'svg'))
        dump(self.path, elec)
        dump(model, scene)
        result = invoke('check', self.path, '-o', diag)
        self.assertEqual(result['exitCode'], 1)
        self.assertEqual(result['checks']['offlineErc']['active'], {'error': 1, 'warning': 18})
        self.assertEqual(invoke('render', model, '--erc', diag, '-o', svg)['exitCode'], 0)
        tree = ET.parse(svg)
        errors = tree.findall(".//*[@data-severity='error']")
        self.assertEqual({e.get('data-endpoint') for e in errors}, {'C2.1', 'C2.2'})
        for mark in errors:
            pin = tree.find(f".//*[@data-pin='{mark.get('data-endpoint')}']")
            self.assertIn('MCU.CAP_VALUE', mark.find('{*}title').text)
            dot = mark.find('{*}circle')
            self.assertEqual((dot.get('cx'), dot.get('cy')), (pin.get('x2'), pin.get('y2')))


if __name__ == '__main__':
    unittest.main()
