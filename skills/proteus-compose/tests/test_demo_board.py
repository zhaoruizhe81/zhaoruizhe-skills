"""Offline board, native annotations, geometry and electrical equivalence checks."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import build_demo
from scripts.build_demo import demo_layout as layout
from proteus_compose import injection, injection_binary, inspection, instrument_data
from proteus_compose.instruments import load_plan


class BoardTests(unittest.TestCase):
    def test_control_groups_and_links(self):
        a = build_demo.make_board()
        b = build_demo.make_board('b')
        self.assertEqual(a['nets'], b['nets'])
        self.assertEqual(a['instrument']['pins'], dict(RXD='U1.PA2', TXD='U1.PA3', RTS=None, CTS=None))
        self.assertEqual(a['instrument']['config'], dict(BAUDRATE=9600, DATABITS=8, PARITY='NONE', STOPBITS=1))
        self.assertEqual([n['firmware'] for n in a['nodes']], ['Master.hex', 'Slave.hex'])
        positions = [{c['ref']: c['at'] for c in board['components']} for board in (a,b)]
        nets = {n['name']: set(n['pins']) for n in a['nets'] if isinstance(n, dict)}
        for axis in (1,2):
            k, led = 4*axis - 3, 2*axis - 1
            for name, pin, key, res in [('HOME','PB3',f'K{k}.2',k), ('LIMIT','PB4',f'K{k+1}.2',k+1),
                                        ('CLAMP_OK','PB5',f'SW{axis}.NO',k+2), ('OPEN_OK','PB8',f'SW{axis}.NC',k+3)]:
                self.assertEqual(nets[f'{name}{axis}'], {f'U{axis}.{pin}', key, f'R{res}.2'})
            p, q = positions
            self.assertGreater(p[f'K{k}'][1], p[f'D{led}'][1])
            self.assertLess(q[f'K{k}'][1], q[f'D{led}'][1])
            self.assertEqual(q[f'K{k}'][1], q[f'SW{axis}'][1])
            self.assertIn(['GND', f'SW{axis}.COM'], a['nets'])
        self.assertEqual(nets['OLED_SCL'], {'OLED1.SCL','R13.2','U1.PB13'})
        self.assertEqual(nets['OLED_SDA'], {'OLED1.SDA','R14.2','U1.PB14'})

    def test_fixture_only_removes_drivers_for_stimulated_pins(self):
        for variant in ('a', 'b'):
            for pull in ('digital','resistor'):
                with self.subTest(layout=variant, pull=pull):
                    board = build_demo.make_board(variant, pull, fixture=True)
                    self.assertNotIn('instrument', board)
                    parts = {p['ref']:p for p in board['components']}
                    self.assertFalse(parts.keys() & {'SW1','SW2','R3','R4','R7','R8'})
                    self.assertTrue({'M1','M2','K1','K2','K5','K6','D1','D2','D3','D4','OLED1'} <= parts.keys())
                    nets = [set(n['pins'] if isinstance(n,dict) else n) for n in board['nets']]
                    self.assertIn({'U1.PA3','U2.PA3'}, nets)
                    pins = set().union(*nets)
                    for axis in (1,2):
                        for pin in ('PA2','PB5','PB8','PA4','PA5','PA7','PB12'):
                            self.assertNotIn(f'U{axis}.{pin}', pins)
                    for r in ('R13','R14'):
                        self.assertIn({'3V3', r+'.1'}, nets)
                        if pull == 'digital':
                            self.assertEqual(parts[r]['device'], 'PULLUP')
                        else:
                            self.assertEqual((parts[r]['device'],parts[r]['value']), ('RES','4.7k'))

    def test_existing_output_is_untouched(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):
                build_demo.build(Path(tmp), Path(tmp))
            self.assertEqual(list(Path(tmp).iterdir()), [])


class ReadbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = layout.ROOT / 'build/220/e1_key.pdsprj'
        cls.data, cls.files = injection._read(cls.path)

    def test_native_text_readback_and_reserialization(self):
        for variant in ('a','b'):
            labels = layout.captions(variant)
            files = layout.annotate(self.files, labels)
            self.assertEqual([n for n in files if files[n] != self.files[n]], ['ROOT.DSN'])
            data = inspection._inspect(self.path, files, list(files), detailed=True)
            self.assertTrue(layout.compare(self.data, data)['equivalent'])
            self.assertEqual([(*row['position'],row['text']) for row in data['annotations']], labels)
            dsn = files['ROOT.DSN']
            scanner, sheet, _, _ = injection_binary._read(dsn, files['ROOT.CDB'])
            objects = injection_binary._objects(dsn, scanner, sheet)
            self.assertEqual(injection_binary._write_dsn(dsn,scanner.root_offset,sheet.object_offsets,objects),dsn)

    def test_invalid_native_text_does_not_skip_unknown_objects(self):
        files = layout.annotate(self.files, [(0,0,'HOME')])
        dsn = files['ROOT.DSN']
        pos = dsn.index(layout.text_record(0,0,'HOME'))
        for offset in (13,17,21,72,109,112):
            with self.subTest(offset=offset):
                bad = bytearray(dsn)
                bad[pos + offset] = 0 if offset == 109 else 1
                result = inspection._inspect(self.path, files | {'ROOT.DSN': bytes(bad)}, list(files), detailed=True)
                self.assertFalse(result['complete'])

    def test_text_survives_instrument_insertion(self):
        source = layout.ROOT / 'build/native/base/f401-native.pdsprj'
        _, files = injection._read(source)
        plan = load_plan(layout.ROOT / 'examples/stm32f401/native/terminal.json')
        annotated = layout.annotate(files, [(0, 59, 'HOST')])
        result = injection_binary.inject(annotated, list(plan.instruments), instrument_data._route)
        data = inspection._inspect(source, result, list(result), detailed=True)
        self.assertTrue(data['complete'])
        self.assertEqual(data['annotations'][0]['text'], 'HOST')
        self.assertEqual(len(data['instruments']), 1)

    def test_wire_crossings_contacts_and_overlaps(self):
        paths = [('a', [0, 1, 8, 1]), ('b', [2, 0, 2, 4]), ('c', [8, 1, 10, 1])]
        self.assertEqual(layout.collisions({}, {}, {}, {}, paths), [])
        self.assertEqual(layout.collisions({'U1': [3, 0, 5, 3]}, {}, {}, {}, paths), [['body:U1', 'a']])
        paths.append(('d', [4, 1, 7, 1]))
        self.assertEqual(layout.collisions({}, {}, {}, {}, paths), [['a', 'd']])

    def test_comparison_ignores_order_not_connections(self):
        other = deepcopy(self.data)
        other['nets'].reverse()
        for net in other['nets']:
            net['id'] = 'renamed_' + net['id']
            net['pins'].reverse()
        for wire in other['wires']:
            wire['points'].reverse()
        self.assertEqual(layout.compare(self.data,other)['rerouted'], [])
        for key, change in [('pins', lambda d: d['nets'][0]['pins'].pop()),
                            ('terminal', lambda d: next(n for n in d['nets'] if n['terminals'])['terminals'].pop()),
                            ('rail', lambda d: d['power']['rails'].update(GND='5,POWER')),
                            ('value', lambda d: d['components'][0]['properties'].update(PROGRAM='Other.hex')),
                            ('ref', lambda d: d['components'][0].update(ref='MISSING'))]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                broken = deepcopy(other)
                change(broken)
                layout.compare(self.data, broken)

    def test_white_box_crossing_wire_and_display(self):
        dsn = self.files['ROOT.DSN']
        clean = layout.audit(self.data, dsn)
        self.assertEqual(clean['issues'], [])
        case = json.loads((layout.ROOT / 'examples/demo/board/white-box.json').read_text(encoding='utf-8'))
        controls = {'SW1': [-109.5, -24, -106, -20]}
        issues = layout.collisions({}, controls, {}, {'white:0': case['boxes'][0]}, [])
        self.assertIn(case['expected'], issues)
        bad = layout.audit(self.data, dsn, case['boxes'])
        self.assertIn(['white:0','control:K1'], bad['issues'])
        self.assertTrue(any(issue[1].startswith('wire:') for issue in bad['issues']))
        display = layout.audit(self.data, dsn, [clean['displays']['LED1']])
        self.assertIn(['white:0','display:LED1'], display['issues'])
        overlay = self.data | {'annotations':[dict(position=[-38,20], text='BUTTON', dsnOffset=1)]}
        self.assertIn(['text:1','control:K1'], layout.audit(overlay, dsn)['issues'])


if __name__ == '__main__':
    unittest.main()
