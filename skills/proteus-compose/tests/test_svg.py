"""只依赖标准库。快照存在时额外逐点比对 Windows 的四键八灯场景。"""

from copy import deepcopy
import json
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from proteus_compose.svg import render


NS = '{http://www.w3.org/2000/svg}'
OFFLINE = Path(__file__).resolve().parents[1] / 'build/offline'


def scene(components=None, routes=()):
    return dict(name='图纸 & <样例>', designId='v1', components=components or {}, routes=routes)


def route(net, *paths, dots=()):
    return dict(net=net, polylines=paths, junctions=dots)


def pin(root, tip, number='', net=''):
    return dict(root=root, tip=tip, number=number, net=net, hidden=False)


def part(device, bbox, pins, value=''):
    return dict(device=device, kind='component', pins=pins, bbox=bbox, properties={'VALUE': value})


def draw(doc, issues=None):
    svg, report = render(doc, issues)
    return ET.fromstring(svg), report


class GeometryTests(unittest.TestCase):
    def test_tee_crossing_and_four_way(self):
        horizontal = [(-2, 0), (0, 0), (2, 0)]
        vertical = [(0, 1), (0, -1)]
        for branch in (vertical, [(0, 0), (0, 1)]):
            root, report = draw(scene(routes=[route('A', horizontal, branch, dots=[(0, 0)])]))
            self.assertEqual(report['warnings'], [])
            self.assertEqual(report['crossings'], 0)
            dot, = root.find("./*[@id='junctions']")
            self.assertEqual((dot.get('cx'), dot.get('cy')), ('0', '0'))
        root, report = draw(scene(routes=[route('A', horizontal), route('B', vertical)]))
        self.assertEqual(report['junctions'], 0)
        self.assertEqual(report['crossings'], 1)
        self.assertEqual(len(root.findall(f"./*[@id='crossings']/{NS}path")), 1)
        self.assertEqual([p.get('points') for p in root.iter(NS + 'polyline')],
                         ['-40,0 0,0 40,0', '0,-20 0,20'])

    def test_separate_rails_and_broken_paths(self):
        a, b = [(0, 0), (0, 1)], [(10, 11), (12, 11)]
        _, report = draw(scene(routes=[route('VCC', a), route('VCC', b)]))
        self.assertEqual(report['warnings'], [])
        root, report = draw(scene(routes=[route('VCC', a, b)]))
        self.assertIn('断开', str(report['warnings']))
        self.assertEqual([p.get('points') for p in root.iter(NS + 'polyline')],
                         ['0,0 0,-20', '200,-220 240,-220'])

    def test_zero_length_bad_coordinate_and_diagonal(self):
        a, b = (1, 1), (1, -1)
        root, report = draw(scene(routes=[route('A', [a, a, b], [a, a])]))
        self.assertIn('零长度', str(report['warnings']))
        polyline, = root.iter(NS + 'polyline')
        self.assertEqual(polyline.get('points'), '20,-20 20,20')
        for p in ((float('nan'), 1), (float('inf'), 1), (2, 2)):
            with self.subTest(p=p), self.assertRaisesRegex(ValueError, 'routes/0'):
                render(scene(routes=[route('A', [a, p])]))

    def test_long_text_clears_wire_and_expands_frame(self):
        value = '实验室高精度限流电阻 <上拉> & 测试端' * 3
        resistor = part('RES', [-1.5, -.4, 1.5, .4], {
            '1': pin((-1.5, 0), (-2.5, 0)), '2': pin((1.5, 0), (2.5, 0)),
        }, value)
        root, report = draw(scene({'R1': resistor}, [route('X', [(-3, 1), (3, 1)])]))
        self.assertEqual(report['warnings'], [])
        label = root.find(".//*[@data-role='value']")
        self.assertEqual(label.text, value)
        x0, y0, w, h = report['viewBox']
        x = float(label.get('x'))
        half_width = sum(1 for c in value if ord(c) > 127) * float(label.get('font-size')) / 2
        self.assertTrue(x0 < x - half_width < x + half_width < x0 + w)
        for text in root.iter(NS + 'text'):
            baseline = float(text.get('y'))
            self.assertTrue(y0 < baseline < y0 + h)
            self.assertGreater(abs(baseline - .34 * float(text.get('font-size')) + 20), 11)

    def test_unknown_symbol_and_misaligned_endpoint(self):
        unknown = part('温度计', [-1, -1, 1, 1], {'Q': pin((1, 0), (2, 0), net='A')})
        root, report = draw(scene({'X1': unknown}, [route('A', [(1, 0), (-1, 0)])]))
        self.assertEqual(report['unknownSymbols'], [{'ref': 'X1', 'device': '温度计'}])
        self.assertIn('X1.Q', str(report['warnings']))
        self.assertIn('穿过器件 X1', str(report['warnings']))
        self.assertIn('? 温度计', [el.text for el in root.iter(NS + 'text')])

    def test_led_polarity_follows_world_pins(self):
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            with self.subTest(cathode=(dx, dy)):
                led = part('LED-GREEN', [-1.2, -1.2, 1.2, 1.2], {
                    'K': pin((dx, dy), (2 * dx, 2 * dy)),
                    'A': pin((-dx, -dy), (-2 * dx, -2 * dy)),
                })
                led.update(rotation=90, mirrored=True)
                root, report = draw(scene({'D1': led}))
                self.assertEqual(report['warnings'], [])
                symbol = root.find('.//*[@transform]')
                a, b, _, _, _, _ = map(float, symbol.get('transform')[7:-1].split())
                cathode = symbol.find("./*[@data-role='cathode']")
                self.assertGreater(float(cathode.get('x1')), 0)
                self.assertEqual((a, b), (dx, -dy))
                for text in root.findall(".//*[@data-role='polarity']"):
                    projection = float(text.get('x')) * dx - float(text.get('y')) * dy
                    self.assertEqual(projection > 0, text.text == 'K')

    def test_rotated_dense_pin_labels_and_active_low(self):
        pins = {f'P3.{i}/$INT{i}$': pin((i + 1, 0), (i + 1, 2), str(10 + i))
                for i in range(8)}
        chip = part('AT89C51', [0, -14, 9, 0], pins)
        chip['rotation'] = 90
        root, report = draw(scene({'U1': chip}))
        self.assertEqual(report['warnings'], [])
        names = root.findall(".//*[@data-role='pin-name']")
        self.assertEqual([el.text for el in names], [key.replace('$', '') for key in pins])
        self.assertEqual(len(root.findall(".//*[@data-role='pin-number']")), 8)
        for i, el in enumerate(names):
            self.assertEqual(float(el.get('x')), (i + 1) * 20)
            self.assertLess(float(el.get('font-size')), 20)
            self.assertTrue(el.get('transform').startswith('rotate(-90 '))

    def test_erc_overlay_is_independent_and_exact(self):
        chip = part('AT89C51', [0, -9, 14, 0], {
            'P3.0/RXD': pin((14, -1), (16, -1), '10'),
            'P3.1/TXD': pin((14, -2), (16, -2), '11'),
            'VCC': {'hidden': True},
        })
        doc = scene({'U1': chip})
        original = deepcopy(doc)
        endpoint = 'U1.P3.0/RXD'
        issues = [dict(pins=[endpoint, 'U1.VCC'], severity='warning', message='负载 & 电源', rule='E1'),
                  dict(pins=[endpoint], severity='error', message='冲突', rule='E2')]
        bare, before = draw(doc)
        annotated, after = draw(doc, issues)
        layer = annotated.find("./*[@id='erc']")
        marker, = layer
        self.assertEqual(marker.get('data-endpoint'), endpoint)
        self.assertEqual(marker.get('data-severity'), 'error')
        self.assertIn('负载 & 电源', marker.find(NS + 'title').text)
        for circle in marker.iter(NS + 'circle'):
            self.assertEqual((circle.get('cx'), circle.get('cy')), ('320', '20'))
        self.assertEqual(after['unplacedIssues'], ['U1.VCC'])
        self.assertEqual(before['viewBox'], after['viewBox'])
        annotated.remove(layer)
        self.assertEqual(ET.tostring(bare), ET.tostring(annotated))
        self.assertEqual(doc, original)


@unittest.skipUnless(all((OFFLINE / v / 'e1_key.scene.json').is_file()
                         for v in ('220', '330', 'repeat')), '未导出三份 Windows 场景')
class ExampleTests(unittest.TestCase):
    def test_wire_pin_and_revision_fidelity(self):
        def load(version):
            return json.loads((OFFLINE / version / 'e1_key.scene.json').read_text(encoding='utf-8'))

        doc = load('220')
        svg, report = render(doc)
        self.assertEqual((svg, report), render(load('repeat')))
        self.assertEqual(report['warnings'], [])
        expected = dict(components=28, terminals=19, visiblePins=111, routes=41,
                        polylines=48, crossings=22, junctions=7)
        for key, value in expected.items():
            self.assertEqual(report[key], value, key)
        root = ET.fromstring(svg)
        symbols = {g.get('data-ref'): g for g in root.findall('.//*[@data-ref]')}
        self.assertEqual(symbols.keys(), doc['components'].keys())
        for ref, group in symbols.items():
            comp = doc['components'][ref]
            if comp['kind'] != 'terminal':
                self.assertEqual(group.find("./*[@data-role='ref']").text, ref)
            pins = {p.get('data-pin'): p for p in group.findall('./*[@data-pin]')}
            for name, pin_info in comp['pins'].items():
                ep = f'{ref}.{name}'
                if pin_info['hidden']:
                    self.assertNotIn(ep, pins)
                    continue
                line = pins[ep]
                for n, field in enumerate(('root', 'tip'), 1):
                    x, y = pin_info[field]
                    self.assertEqual((float(line.get(f'x{n}')), float(line.get(f'y{n}'))),
                                     (20 * x, -20 * y), ep)
        traces = root.find("./*[@id='wires']")
        for group, source in zip(traces, doc['routes'], strict=True):
            self.assertEqual(group.get('data-net'), source['net'])
            for pl, points in zip(group, source['polylines'], strict=True):
                actual = [tuple(map(float, p.split(','))) for p in pl.get('points').split()]
                self.assertEqual(actual, [(20 * x, -20 * y) for x, y in points])
        changed = {ref for ref, g in symbols.items() if '220 Ω' in [t.text for t in g.iter(NS + 'text')]}
        self.assertEqual(changed, {f'R{i}' for i in range(1, 9)})
        self.assertEqual((svg.replace('>220 Ω<', '>330 Ω<'), report), render(load('330')))
