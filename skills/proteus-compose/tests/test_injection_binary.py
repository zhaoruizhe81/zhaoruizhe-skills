"""8.17 原生仪表写入，使用归档工程和固定图元验证，不依赖本地器件库。"""

from collections import Counter
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from proteus_compose import injection_binary as binary, inspection, instrument_data as native
from proteus_compose.instruments import DEVICES, Instrument, load_plan, read_json
from proteus_compose.pipeline import ROOT, digest


BUILD = ROOT / 'build'
ARCHIVE = BUILD / 'execution-tools'
BASE = BUILD / 'native/base/f401-native.pdsprj'
COUNTER = BUILD / 'general/out/counter/counter.pdsprj'
PLANS = ROOT / 'examples/stm32f401/native'
VT = Instrument('VT_ADD', 'virtualTerminal', dict(RXD=None, RTS=None, TXD=('@LOCAL', 'OUT'), CTS=None),
                dict(BAUDRATE=115200), None)
SCOPE = Instrument('SCOPE_ADD', 'oscilloscope', dict(A=('@LOCAL', 'OUT'), B=None, C=None, D=None),
                   dict(HORIZVAL='2.5e-4', TRIGAUTO=False, CHAPOS=-25), None)


def members(path):
    with ZipFile(path) as archive:
        return {key: archive.read(key) for key in archive.namelist()}


def fixed_pair(objects, inst, device, uid):
    """固定的 TXD → A 样件。放在原器件和端子之间，强制后方 WIRE 整体移动。"""
    at = max((i for i, obj in enumerate(objects) if obj.pins and obj.body[0] in (0, 8)), default=-1) + 1
    while at < len(objects) and objects[at].points:
        at += 1
    if inst.kind == 'virtualTerminal':
        obj = native._instrument(inst, device, uid, (80, 20), dict(RXD=0, RTS=0, TXD=-1, CTS=0))
        objects.insert(at, obj)
    else:
        obj = native._instrument(inst, device, uid, (78, 8), dict(A=-1, B=0, C=0, D=0))
        points = [native._point(*p) for p in ((71, 21), (69, 21), (69, 11), (71, 11))]
        objects[at:at] = [obj, native._wire(-1, points)]


def net_sets(nets):
    return Counter((n['rail'], tuple(sorted(n['pins'])), tuple(sorted(n['terminals']))) for n in nets)


def wire_records(dsn, wires):
    return Counter(dsn[w['dsnOffset']:w['dsnOffset'] + 34 + 8 * len(w['points'])] for w in wires)


class BinaryInjectionTests(unittest.TestCase):
    def inspect(self, path, files):
        result = inspection._inspect(path, files, list(files), detailed=True)
        self.assertTrue(result['complete'], result['omissions'])
        return result

    def test_all_audited_projects_relocate_without_changing_existing_nets(self):
        audit = read_json(ARCHIVE / 'inspection-audit.json')
        self.assertEqual(len(audit['projects']), audit['totals']['projects'])
        for entry in audit['projects']:
            path = ROOT / entry['file']
            with self.subTest(project=entry['file']):
                files = members(path)
                original = files.copy()
                before = self.inspect(path, files)
                result = binary.inject(files, [VT, SCOPE], fixed_pair)
                after = self.inspect(path, result)
                self.assertEqual(files, original)
                self.assertEqual(digest(path), entry['sha256'])
                self.assertEqual(set(result), set(files))
                self.assertEqual({k for k in files if files[k] != result[k]}, {'ROOT.DSN', 'ROOT.CDB'})
                self.assertEqual(after['instruments'][:-2], before['instruments'])
                terminal, scope = after['instruments'][-2:]
                self.assertEqual(terminal['properties']['BAUDRATE'], '115200')
                self.assertEqual(terminal['properties']['PARITY'], 'NONE')
                self.assertEqual(scope['properties']['HORIZVAL'], '0.00025')
                self.assertEqual(scope['properties']['TRIGAUTO'], 'FALSE')
                self.assertEqual(scope['properties']['CHAPOS'], '-25')
                self.assertEqual(scope['properties']['CHAVAL'], '5.')
                self.assertEqual(terminal['pins']['TXD'], scope['pins']['A'])
                old, new = net_sets(before['nets']), net_sets(after['nets'])
                self.assertFalse(old - new)
                self.assertEqual(sum((new - old).values()), 7)
                self.assertEqual(after['counts']['wires'], before['counts']['wires'] + 1)
                self.assertEqual(after['counts']['junctions'], before['counts']['junctions'])
                self.assertFalse(wire_records(files['ROOT.DSN'], before['wires'])
                                 - wire_records(result['ROOT.DSN'], after['wires']))
                # 两条匿名行插在封装表之前，旧行、带引脚表的仪表、封装和尾部均按原字节保留。
                cdb, updated = files['ROOT.CDB'], result['ROOT.CDB']
                rows, _ = native.ProteusProjectInspector.read_cdb(updated)
                first, end = rows[0]['offset'], rows[-2]['offset']
                self.assertEqual(updated[first:end], cdb[first:end])
                self.assertEqual(updated[end + 66:], cdb[end:])

    def test_existing_layouts_equal_native_validated_direct_archives(self):
        for kind in ('terminal', 'scope', 'i2c-only'):
            with self.subTest(kind=kind):
                plan = load_plan(PLANS / f'{kind}.json')
                result = binary.inject(members(BASE), list(plan.instruments), native._route)
                self.assertEqual(result, members(ARCHIVE / 'direct' / kind / BASE.name))

    def test_reinjecting_into_previous_output_retains_all_three_signal_taps(self):
        files = members(BASE)
        for kind in ('terminal', 'scope', 'i2c-only'):
            plan = load_plan(PLANS / f'{kind}.json')
            files = binary.inject(files, list(plan.instruments), native._route)
        result = self.inspect(BASE, files)
        self.assertEqual(result['counts']['nets'], 97)
        nets = [set(row['pins']) for row in result['nets']]
        self.assertIn({'U1.PA2', '$IVIRTUAL TERMINAL#0016.RXD'}, nets)
        self.assertIn({'M1.CTRL', 'U1.PA6', '$IOSCILLOSCOPE#0017.A'}, nets)
        self.assertIn({'OLED1.SCL', 'R3.2', 'U1.PB6', '$II2C DEBUGGER#0018.SCL'}, nets)
        self.assertIn({'OLED1.SDA', 'R4.2', 'U1.PB7', '$II2C DEBUGGER#0018.SDA'}, nets)

    def test_registered_model_uses_its_embedded_pin_order_and_requires_matching_dll(self):
        files = members(COUNTER)
        pins = {'TRIG': 'IP', 'DIN': 'IP', 'SCK': 'IO', 'DOUT': 'OP', '$SS$': 'IO'}
        inst = Instrument('SPI', 'testSpi', dict.fromkeys(pins), {}, None)

        def place(objects, item, device, uid):
            objects.append(native._instrument(item, device, uid, (40, 30), dict.fromkeys(pins, 0)))

        with patch.dict(DEVICES, testSpi=('$ISPI DEBUGGER', 'SPIDEBUG.DLL', pins)):
            result = binary.inject(files, [inst], place)
            added, = self.inspect(COUNTER, result)['instruments']
            self.assertEqual(list(added['pins']), ['DIN', 'DOUT', 'SCK', '$SS$', 'TRIG'])
            self.assertEqual(added['properties']['MODE'], 'Monitor')
            damaged = files['ROOT.DSN'].replace(b'spidebug.dll', b'otherdll.dll', 1)
            with self.assertRaisesRegex(ValueError, 'MODDLL'):
                binary.inject(files | {'ROOT.DSN': damaged}, [inst], place)

    def test_sparse_uid_and_existing_anonymous_rows(self):
        path = ARCHIVE / 'combined' / BASE.name
        files = members(path)
        terminal, debugger = self.inspect(path, files)['components'][-2:]
        self.assertEqual((terminal['cdbPinCount'], debugger['cdbPinCount']), (4, 0))
        # 给倒数第二个实例一个大 ID，保持最后一个 ID 和行数不动。
        scanner, sheet, _, _ = binary._read(files['ROOT.DSN'], files['ROOT.CDB'])
        objects = binary._objects(files['ROOT.DSN'], scanner, sheet)
        row = next(o for o in objects if o.offset == terminal['dsnOffset'])
        uid_at = row.offset + len(row.body) - struct.calcsize('<IIBI')
        dsn, cdb = bytearray(files['ROOT.DSN']), bytearray(files['ROOT.CDB'])
        struct.pack_into('<I', dsn, uid_at, 0x73)
        struct.pack_into('<4I', cdb, terminal['cdbOffset'], 0x73, 1, 0, 0x73)
        files.update({'ROOT.DSN': bytes(dsn), 'ROOT.CDB': bytes(cdb)})
        seen = []

        def check(objects, inst, device, uid):
            seen.append((inst.ref, uid))
            pins = {pin for obj in objects for pin in obj.pins}
            self.assertIn(('$IVIRTUAL TERMINAL#0073', 'RXD'), pins)
            self.assertIn(('$II2C DEBUGGER#0017', 'SDA'), pins)
            self.assertIn(('U1', 'VDD'), pins)
            self.assertIn(('PWR1', 'POWER'), pins)
            if inst == SCOPE:
                self.assertIn((VT.ref, 'TXD'), pins)
            self.assertIn(device, files['ROOT.DSN'])
            fixed_pair(objects, inst, device, uid)

        result = binary.inject(files, [VT, SCOPE], check)
        self.assertEqual(seen, [(VT.ref, 0x74), (SCOPE.ref, 0x75)])
        rows = self.inspect(path, result)['components']
        self.assertEqual(len(rows), 25)
        self.assertEqual([row['uid'] for row in rows[-4:]], [0x73, 23, 0x74, 0x75])
        self.assertEqual([row['cdbPinCount'] for row in rows[-4:]], [4, 0, 0, 0])

    def test_empty_database_and_variable_length_directory_names(self):
        files = members(COUNTER)
        dsn, cdb = files['ROOT.DSN'], files['ROOT.CDB']
        scanner, sheet, rows, _ = binary._read(dsn, cdb)
        empty = binary._write_dsn(dsn, scanner.root_offset, sheet.object_offsets, [])
        directory, = struct.unpack_from('<I', empty, scanner.root_offset - 4)
        tail = empty[directory:].replace(b'\x06CCT000', b'\x0aINPUT_ROOT', 1)
        files['ROOT.DSN'] = empty[:directory] + tail.replace(b'\x0b__DEFAULT__', b'\x06MASTER', 1)
        files['ROOT.CDB'] = cdb[:rows[0]['offset'] - 4] + struct.pack('<IIIHIII', 0, 1, 1, 0, 1, 0, 0)
        self.assertEqual(self.inspect(COUNTER, files)['components'], [])
        result = binary.inject(files, [VT, SCOPE], fixed_pair)
        added = self.inspect(COUNTER, result)['components']
        self.assertEqual([c['ref'] for c in added], ['$IVIRTUAL TERMINAL#0001', '$IOSCILLOSCOPE#0002'])
        self.assertIn(b'\x0aINPUT_ROOT', result['ROOT.DSN'])
        self.assertIn(b'\x06MASTER', result['ROOT.DSN'])

    def test_counter_and_generator_pointer_with_fixed_trailer(self):
        # 留存工程使用 CLOCK。在内存中以同一端点的 DCLOCK 记录和等长占位符号测试 0xBB 布局。
        files = members(COUNTER)
        dsn = files['ROOT.DSN'].replace(b'\x08$MKRGRID', b'\x08$DCLOCK0', 1)
        cdb = files['ROOT.CDB']
        scanner, sheet, rows, records = binary._read(dsn, cdb)
        objects = binary._objects(dsn, scanner, sheet)
        self.assertIn(('U2:A', 'A'), {pin for obj in objects for pin in obj.pins})
        clock = next(obj for obj in objects if ('CLK1', '*') in obj.pins)
        engine = inspection._engine()
        x, y = native._point(-20, 6)
        props = engine._dclock_properties('2Hz')
        clock.body = (struct.pack('<BiiHHHB', 0xbb, x, y, 0, 0, 0x30, 9) + b'M37B34900\x08$DCLOCK0'
                      + engine._dclock_labels('CLK1', '2Hz', x, y) + struct.pack('<I', len(props)) + props + b'\0\1')
        clock.suffix = bytes(5) + struct.pack('<I', 4)
        files['ROOT.DSN'] = binary._write_dsn(dsn, scanner.root_offset, sheet.object_offsets, objects)
        first = rows[0]['offset']
        files['ROOT.CDB'] = (cdb[:first - 4] + struct.pack('<I', 3) + cdb[first:rows[-1]['offset']]
                             + cdb[records[0]['offset'] - 18:])
        original, = self.inspect(COUNTER, files)['generators']
        output = binary.inject(files, [VT, SCOPE], fixed_pair)
        updated, = self.inspect(COUNTER, output)['generators']
        self.assertEqual(original['properties'], updated['properties'])
        shift = len(output['ROOT.DSN']) - len(files['ROOT.DSN'])
        self.assertGreater(shift, 0)
        self.assertEqual(updated['pins'][0]['wireOffset'], original['pins'][0]['wireOffset'] + shift)

    def test_rejects_missing_definition_before_callbacks_and_forbidden_settings(self):
        files = members(COUNTER)
        name = DEVICES['oscilloscope'][0].encode('ascii')
        missing = files['ROOT.DSN'].replace(bytes([len(name)]) + name, bytes([len(name)]) + b'!' + name[1:], 1)
        with self.assertRaisesRegex(ValueError, 'DEVICE'):
            binary.inject(files | {'ROOT.DSN': missing}, [VT, SCOPE], lambda *args: self.fail('提前调用路由'))
        for inst, message in ((replace(VT, config={'MODDLL': 'OTHER.DLL'}), 'config|MODDLL'),
                              (replace(VT, config={'BAUDRATE': 0}), 'BAUDRATE'),
                              (replace(SCOPE, config={'HORIZVAL': '1\n{MODDLL=OTHER.DLL}'}), 'decimal'),
                              (replace(SCOPE, config={'TRIGAUTO': 1}), 'TRIGAUTO'),
                              (replace(SCOPE, ref='U1'), '重复'),
                              (replace(SCOPE, sdf_ref='$IOSCILLOSCOPE#FFFF'), 'sdfRef')):
            with self.subTest(inst=inst), self.assertRaisesRegex(ValueError, message):
                pair = [inst, SCOPE] if inst.kind == VT.kind else [VT, inst]
                binary.inject(files, pair, fixed_pair)
        self.assertEqual(files, members(COUNTER))

    def test_corruption_and_ambiguous_wire_ids_are_not_serialized(self):
        files = members(COUNTER)
        for changes in ({'ROOT.CDB': files['ROOT.CDB'][:-1]}, {'ROOT.DSN': files['ROOT.DSN'][:100]},
                        {'ROOT.DSN': files['ROOT.DSN'].replace(b'\x02U1', b'\x02Q9', 1)}):
            with self.subTest(member=list(changes)), self.assertRaises(ValueError):
                binary.inject(files | changes, [VT, SCOPE], fixed_pair)
        with self.assertRaisesRegex(ValueError, 'WIRE 引用缺失'):
            binary.inject(files, [VT], fixed_pair)

        def duplicate(objects, inst, device, uid):
            fixed_pair(objects, inst, device, uid)
            objects.append(next(obj for obj in objects if obj.points))

        with self.assertRaisesRegex(ValueError, 'WIRE 偏移重复'):
            binary.inject(files, [VT], duplicate)
        self.assertEqual(files, members(COUNTER))
