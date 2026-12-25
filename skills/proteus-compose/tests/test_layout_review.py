from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from proteus_compose.layout_review import review
from proteus_compose.snapshots import fingerprint, load, read_json
from proteus_compose.svg import render


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / 'build/offline/330/e1_key.scene.json'
CONFIG = ROOT / 'examples/layout/e1-key-330.config.json'


def scene(components=(), routes=()):
    return dict(name='版面复核 <样例>', designId='layout', components=dict(components), routes=routes)


def part(bbox, *, device='BUZZER', pins=None, module='m', rotation=0):
    return dict(bbox=bbox, device=device, pins=pins or {}, module=module, rotation=rotation,
                kind='component', properties={})


def pin(root, tip, net=''):
    return dict(hidden=False, root=root, tip=tip, number='', net=net)


def route(*paths, net='N', pins=()):
    return dict(net=net, polylines=paths, pins=pins, junctions=[])


class ReviewTests(unittest.TestCase):
    def test_crosses_only_other_body_strict_interior(self):
        doc = scene({'U1': part([-1, -1, 1, 1]), 'U2': part([3, -1, 5, 1], rotation=90)}, [
            route([(-2, 0), (6, 0)], pins=['U2.P']),
            route([(-2, 1), (2, 1)]),
            route([(-2, -1), (-1, -1), (-1, -2)]),
            route([(-1, 0), (-1, 0)]),
            route([(0, 2), (0, -2)], net='V'),
        ])
        original = deepcopy(doc)
        clean, marked, report = review(doc, {'schemaVersion': 1, 'inferRegions': False})
        self.assertEqual(doc, original)
        self.assertEqual(clean, render(doc)[0])
        self.assertEqual(report['status'], 'fail')
        horizontal, vertical = report['verified']
        self.assertEqual(horizontal['evidence'], dict(ref='U1', net='N', route=0, polyline=0))
        self.assertEqual(horizontal['segments'], [((-20, 0), (20, 0))])
        self.assertEqual(vertical['segments'], [((0, -20), (0, 20))])
        before, after = ET.fromstring(clean), ET.fromstring(marked)
        for key in ('components', 'wires', 'crossings', 'junctions'):
            self.assertEqual(ET.tostring(before.find(f"./*[@id='{key}']")).rstrip(),
                             ET.tostring(after.find(f"./*[@id='{key}']")).rstrip())
        self.assertIsNotNone(after.find(".//*[@id='V1']"))
        self.assertIsNotNone(after.find(".//*[@href='#V1']"))

    def test_text_overlaps_are_suggestions_and_pin_names_may_fill_own_body(self):
        chip = part([-3, -3, 3, 3], device='AT89C51', pins={
            'LONG_A': pin((3, 1), (4, 1)),
            'LONG_B': pin((3, .95), (4, .95)),
        })
        doc = scene({'U1': chip}, [route([(-1, .95), (1, .95)], pins=['U1.LONG_B'])])
        report = review(doc)[2]
        self.assertEqual(report['status'], 'pass')
        self.assertFalse(report['verified'])
        text_overlap = [entry['evidence'] for entry in report['suggestions'] if entry['rule'] == 'text-overlap']
        pin_b = next(entry for entry in text_overlap if entry['text'] == 'LONG_B')
        self.assertIn('LONG_A', [hit.get('text') for hit in pin_b['overlaps']])
        self.assertIn('wire', {entry['kind'] for entry in pin_b['overlaps']})
        self.assertTrue(all(hit['kind'] != 'body' for entry in text_overlap for hit in entry['overlaps']))

    def test_configured_regions_keepouts_and_pin_preferences(self):
        a = part([-1, -1, 1, 1], pins={'A': pin((1, 0), (2, 0), 'R')})
        b = part([5, -1, 7, 1], module='other', rotation=90)
        c = part([10, -1, 12, 1], module='other')
        doc = scene({'X1': a, 'X2': b, 'X3': c}, [route([(2, 0), (3, 0)], net='R', pins=['X1.A'])])
        config = {
            'schemaVersion': 1,
            'regions': [{'id': 'left', 'refs': ['X1'], 'box': [-2, -2, 6, .5]}],
            'instrumentKeepouts': [
                {'id': 'free', 'box': [30, -5, 37, 5]},
                {'id': 'allowed', 'box': [-2, -5, 3.2, 5], 'allowRefs': ['X1'], 'allowNets': ['R']},
                {'id': 'busy', 'box': [1.4, -.2, 2.8, .2], 'allowNets': ['R']},
            ],
            'orientations': [
                {'id': 'face', 'refs': ['X1'], 'pin': 'A', 'direction': 'left'},
                {'id': 'angle', 'refs': ['X2'], 'rotation': 0},
                {'id': 'matching', 'refs': ['X3'], 'rotation': 0},
            ],
        }
        _, marked, report = review(doc, config)
        self.assertEqual([r['id'] for r in report['regions']], ['left', 'module:other'])
        self.assertEqual(report['regions'][1]['refs'], ['X2', 'X3'])
        self.assertEqual([z['box'] for z in report['instrumentKeepouts']][:1], [(600, -100, 740, 100)])
        self.assertEqual([len(z['occupied']) for z in report['instrumentKeepouts']], [0, 0, 1])
        busy = report['instrumentKeepouts'][2]['occupied'][0]
        self.assertEqual((busy['kind'], busy['pin']), ('pin', 'A'))
        findings = report['suggestions']
        self.assertEqual({x['rule'] for x in findings},
                         {'region-outside', 'region-intrusion', 'instrument-clearance', 'orientation'})
        orientations = [x['evidence']['actual'] for x in findings if x['rule'] == 'orientation']
        self.assertEqual(orientations, ['right', 90])
        x, y, w, h = map(float, ET.fromstring(marked).get('viewBox').split())
        self.assertGreater(x + w, 740)
        self.assertLess(y, -100)
        self.assertGreater(y + h, 100)

    def test_invalid_configuration_has_precise_context(self):
        doc = scene({'U1': part([-1, -1, 1, 1])})
        for field, rows, match in (
            ('regions', [{'id': 'x', 'refs': ['ghost']}], '/regions/0/refs'),
            ('regions', [{'id': 'x', 'refs': ['U1']}, {'id': 'y', 'refs': ['U1']}], '/regions/1'),
            ('instrumentKeepouts', [{'id': 'x', 'box': [0, 0, True, 2]}], '/instrumentKeepouts/0/box'),
            ('orientations', [{'id': 'x', 'refs': ['U1'], 'pin': 'P', 'direction': 'down'}], '/orientations/0/pin'),
            ('orientations', [{'id': 'x', 'refs': ['U1'], 'rotation': 90, 'pin': 'P'}], '/orientations/0'),
        ):
            with self.subTest(field=field, rows=rows), self.assertRaisesRegex(ValueError, match):
                review(doc, {'schemaVersion': 1, field: rows})


@unittest.skipUnless(SAMPLE.is_file(), '需要仓库的四键八灯场景')
class CliTests(unittest.TestCase):
    @staticmethod
    def run_cli(scene_file, out, config=CONFIG):
        return subprocess.run([sys.executable, '-B', '-S', str(ROOT / 'scripts/review_layout.py'),
                               str(scene_file), '--config', str(config), '-o', str(out)],
                              capture_output=True, text=True, encoding='utf-8', timeout=15)

    def test_example_and_all_cli_exit_codes(self):
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            out = tmp / 'sample'
            result = self.run_cli(SAMPLE, out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({p.name for p in out.iterdir()}, {'layout.svg', 'layout.marked.svg', 'layout.report.json'})
            report = read_json(out / 'layout.report.json')
            self.assertEqual(report['verified'], [])
            self.assertEqual([x['rule'] for x in report['suggestions']], ['instrument-clearance', 'orientation'])
            self.assertEqual(report['sceneDigest'], load(SAMPLE, 'scene')['digest'])
            pristine = (out / 'layout.svg').read_bytes()
            self.assertEqual(pristine, render(load(SAMPLE, 'scene'))[0].encode('utf-8'))
            self.assertEqual(self.run_cli(SAMPLE, out).returncode, 2)
            self.assertEqual((out / 'layout.svg').read_bytes(), pristine)

            broken = tmp / 'crossing.scene.json'
            doc = read_json(SAMPLE)
            track = next(r for r in doc['routes'] if not any(p.startswith('U1.') for p in r['pins']))
            track['polylines'].append([[-1, -15], [15, -15]])
            doc.pop('digest')
            doc['digest'] = fingerprint(doc)
            broken.write_text(json.dumps(doc), encoding='utf-8')
            failed = tmp / 'crossing'
            result = self.run_cli(broken, failed)
            self.assertEqual(result.returncode, 1, result.stderr)
            report = read_json(failed / 'layout.report.json')
            self.assertIn('U1', [x['target'] for x in report['verified']])

            doc['digest'] = 'old'
            broken.write_text(json.dumps(doc), encoding='utf-8')
            invalid = tmp / 'invalid'
            result = self.run_cli(broken, invalid)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse(invalid.exists())


if __name__ == '__main__':
    unittest.main()
