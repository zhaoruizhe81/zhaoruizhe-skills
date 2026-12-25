"""通用仪表注入。所有工程与原生 SDF 来自留存样例，桌面路径只测试副本边界。"""

from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from proteus_compose import injection, injection_binary, inspection, instrument_data, wave
from proteus_compose.cli import main
from proteus_compose.instruments import read_json
from proteus_compose.pipeline import ROOT, digest


BUILD = ROOT / 'build'
DATA = BUILD / 'execution-tools'
BASE = BUILD / 'native/base/f401-native.pdsprj'
COMBINED = DATA / 'combined' / BASE.name
KEY = BUILD / '220/e1_key.pdsprj'
COUNTER = BUILD / 'general/out/counter/counter.pdsprj'
PLANS = ROOT / 'examples/stm32f401/native'
SCOPE_SDF = DATA / 'native/scope/f401-native.SDF'


def scope(a, b=None, c=None, d=None, **options):
    row = dict(ref='VIEW', kind='oscilloscope', config=dict(HORIZVAL='0.002', TRIGAUTO=False),
               pins=dict(A=a, B=b, C=c, D=d))
    return row | options


def extract(project):
    return inspection._inspect(project, *inspection._archive(project), detailed=True)


def coincident_ground(directory):
    """将四键八灯副本的 GND1 引脚移到原结点，保留其它两条分支。"""
    before, files = injection._read(KEY)
    ground = next(t for t in before['terminals'] if t['ref'] == 'GND1')
    pin, = ground['pins']
    ptr = pin['wireOffset']
    node = next(j for j in before['junctions'] if ptr in j['wireOffsets'])
    tip = instrument_data._point(*node['position'])
    pos = instrument_data._point(*(a + b - c for a, b, c in zip(ground['position'], node['position'], pin['tip'])))
    dsn = files['ROOT.DSN']
    scanner, sheet, _, _ = injection_binary._read(dsn, files['ROOT.CDB'])
    objects = injection_binary._objects(dsn, scanner, sheet)
    for i, obj in enumerate(objects):
        if obj.offset == ground['dsnOffset']:
            obj.body = obj.body[:1] + struct.pack('<ii', *pos) + obj.body[9:]
        elif obj.offset == ptr:
            objects[i] = instrument_data._wire(ptr, (tip, tip))
    files['ROOT.DSN'] = injection_binary._write_dsn(dsn, scanner.root_offset, sheet.object_offsets, objects)
    project = directory / KEY.name
    with ZipFile(project, 'x') as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    shutil.copyfile(KEY.with_suffix('.hex'), project.with_suffix('.hex'))
    return project


class InjectionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / 'new'

    def plan(self, *rows, **options):
        path = self.root / 'plan.json'
        path.write_text(json.dumps(dict(schemaVersion=1, instruments=list(rows), **options)), encoding='utf-8')
        return path

    def run_cli(self, source, plan, *extra, code=0, out=None):
        out = out or self.out
        originals = {path: digest(path) for path in (source, plan)}
        args = ['instrument', 'inject', source, '--plan', plan, '-o', out, *extra]
        with redirect_stdout(StringIO()) as text:
            actual = main(list(map(str, args)))
        report = json.loads(text.getvalue())
        self.assertEqual((actual, report['exitCode']), (code, code), report)
        self.assertEqual(originals, {path: digest(path) for path in originals})
        if 'reportPath' in report:
            self.assertEqual(out / 'instrument.report.json', Path(report['reportPath']))
            self.assertEqual(read_json(report['reportPath']), report)
        if not code:
            result = report['result']
            self.assertIn('reportPath', report)
            self.assertEqual(report['checks']['readback'], 'pass')
            self.assertEqual(report['checks']['execution'], 'untested')
            self.assertEqual(result['projectSha256'], digest(out / source.name))
            self.assertEqual(result['sourceSha256'], originals[source])
            self.assertTrue(result['originalsUnchanged'])
        return report

    def test_coincident_ground_instrument_and_wave_preserve_wire_and_nets(self):
        source = coincident_ground(self.root)
        before = extract(source)
        self.assertCountEqual(map(injection._network, before['nets']), map(injection._network, extract(KEY)['nets']))

        def link(path):
            data, files = injection._read(path)
            ground = next(t for t in data['terminals'] if t['ref'] == 'GND1')
            pin, = ground['pins']
            ptr = pin['wireOffset']
            wire = next(w for w in data['wires'] if w['dsnOffset'] == ptr)
            self.assertEqual(wire['points'], [pin['tip'], pin['tip']])
            self.assertIn(pin['tip'], [j['position'] for j in data['junctions'] if ptr in j['wireOffsets']])
            return files['ROOT.DSN'][ptr:ptr + 34 + 2 * 8]

        original = link(source)
        plans = ROOT / 'examples/wave'
        scope_plan = read_json(plans / 'e1_key.inject.json')
        scope_plan['instruments'][0]['pins']['D'] = 'GND1'
        report = self.run_cli(source, self.plan(*scope_plan['instruments']), '--sdf',
                              BUILD / 'wave/e1_key-injection/e1_key.SDF')
        self.assertEqual(report['checks']['sdfComparison'], 'pass')
        self.assertEqual(link(self.out / KEY.name), original)

        args = Namespace(project=source, plan=plans / 'e1_key.json', out=self.root / 'wave')
        _, end, channels = wave._settings(args.plan)
        paths = dict(project=source, plan=args.plan)
        report = dict(command='wave', checks={}, inputs={k: digest(v) for k, v in paths.items()})
        recorded, plan, after, unchanged = injection._prepare(
            args, report, paths, lambda _, data: wave._taps(data, channels, end))
        injection._compare_sdf(BUILD / 'wave/e1_key/e1_key.SDF', KEY.name, after, plan)
        self.assertTrue(unchanged())
        self.assertEqual(link(recorded), original)

    def test_full_v1_plans_match_retained_sdfs_without_claiming_a_desktop_run(self):
        for name, parts, nets in (('terminal', 22, 93), ('scope', 22, 94), ('i2c-only', 22, 92), ('i2c', 23, 94)):
            with self.subTest(name=name):
                sdf = COMBINED.with_suffix('.SDF') if name == 'i2c' else DATA / 'native' / name / SCOPE_SDF.name
                out = self.root / name
                report = self.run_cli(BASE, PLANS / f'{name}.json', '--sdf', sdf, out=out)
                result = report['result']
                self.assertEqual(report['checks']['sdfComparison'], 'pass')
                self.assertEqual(report['checks']['nativeSdf'], 'untested')
                self.assertEqual(report['checks']['firmwareCopy'], 'pass')
                self.assertEqual((result['sdfStatus'], result['sdfBound']), ('untested', False))
                self.assertEqual(result['sdfSha256'], digest(sdf))
                self.assertEqual((result['after']['components'], result['after']['nets']), (parts, nets))
                self.assertEqual(digest(out / 'native.hex'), digest(BASE.with_name('native.hex')))
                self.assertEqual(result['instruments'][0]['uid'], 22)
                self.assertTrue(result['instruments'][0]['sdfRef'].endswith('#0016'))
                self.assertFalse((out / sdf.name).exists())

    def test_multiple_scopes_existing_instruments_local_pair_and_distinct_free_pins(self):
        plan = self.plan(scope('$IVIRTUAL TERMINAL#0016.RXD', '@LOCAL.LINK'),
                         scope('$II2C DEBUGGER#0017.SCL', '@local.link', ref='SECOND'))
        report = self.run_cli(COMBINED, plan)
        result = report['result']
        self.assertEqual(report['checks']['sdfComparison'], 'untested')
        self.assertEqual(result['comparison']['instruments'],
                         {'VIEW': '$IOSCILLOSCOPE#0018', 'SECOND': '$IOSCILLOSCOPE#0019'})
        first, second = (i['targets'] for i in result['instruments'])
        self.assertEqual(first['A']['endpoint'], '$IVIRTUAL TERMINAL#0016.RXD')
        self.assertEqual(second['A']['endpoint'], '$II2C DEBUGGER#0017.SCL')
        self.assertEqual(first['B']['net'], second['B']['net'])
        self.assertIsNone(first['B']['sourceNet'])
        after = extract(self.out / COMBINED.name)
        self.assertEqual(after['instruments'][:2], extract(COMBINED)['instruments'])
        nets = {n['id']: n['pins'] for n in after['nets']}
        self.assertCountEqual(nets[first['B']['net']], ['$IOSCILLOSCOPE#0018.B', '$IOSCILLOSCOPE#0019.B'])
        for pins in (first, second):
            for pin in 'CD':
                self.assertEqual(len(nets[pins[pin]['net']]), 1)
        self.assertEqual(len(nets), 99)

    def test_other_boards_net_id_multi_unit_dotted_pin_and_hex_uid(self):
        for source, row, expected, endpoint in (
                (KEY, scope('NET_0015', 'U1.P1.4', sdfRef='$IOSCILLOSCOPE#001D'), 29, 'U1.P1.0'),
                (COUNTER, scope('U2:A.A', 'NET_0008'), 5, 'U2:A.A')):
            with self.subTest(project=source):
                report = self.run_cli(source, self.plan(row), out=self.root / source.stem)
                inst, = report['result']['instruments']
                self.assertEqual((inst['uid'], inst['targets']['A']['endpoint']), (expected, endpoint))
                self.assertEqual(inst['properties']['TRIGAUTO'], 'FALSE')
                self.assertEqual(float(inst['properties']['HORIZVAL']), .002)
                self.assertEqual(report['result']['warnings'], [])

    def test_terminal_rail_and_hidden_power_select_real_anchors(self):
        result = self.run_cli(BASE, self.plan(scope('PWR1', 'U1.VSS', '+5V')))['result']
        self.assertEqual(result['comparison']['addedTerminals'], {})
        targets = result['instruments'][0]['targets']
        self.assertEqual([targets[k]['rail'] for k in 'ABC'], ['VCC/VDD', 'GND', '+5V'])
        self.assertEqual(targets['A']['endpoint'], 'PWR1.POWER')
        self.assertNotEqual(targets['B']['endpoint'], 'U1.VSS')
        nets = {n['id']: n for n in extract(self.out / BASE.name)['nets']}
        for pin in 'ABC':
            net = nets[targets[pin]['net']]
            self.assertEqual(net['rail'], targets[pin]['rail'])
            self.assertIn('$IOSCILLOSCOPE#0016.' + pin, net['pins'])

    def test_one_new_terminal_per_hidden_only_supply_across_instruments(self):
        board = next((BUILD / 'stm32/native/board_blink').glob('*/board_blink.pdsprj'))
        for source, pin, rail, ref, label in ((KEY, 'U1.VCC', 'VCC/VDD', 'PWR14', 'VDD'),
                                             (board, 'U1.VSS', 'GND', 'GND1', '')):
            with self.subTest(source=source):
                out = self.root / source.stem
                before = extract(source)
                net = next(n for n in before['nets'] if n['rail'] == rail)
                self.assertEqual(net['terminals'], [])
                plan = self.plan(scope(pin, net['id']), scope('@RAIL.' + rail, ref='SECOND'))
                result = self.run_cli(source, plan, out=out)['result']
                after = extract(out / source.name)
                self.assertEqual(len(after['terminals']), len(before['terminals']) + 1)
                self.assertEqual([r['ref'] for r in after['terminals']], [r['ref'] for r in before['terminals']] + [ref])
                self.assertEqual(after['terminals'][-1]['properties'], {'LABEL': label})
                self.assertEqual(result['comparison']['addedTerminals'][rail]['ref'], ref)
                actual = next(n for n in after['nets'] if n['rail'] == rail)
                self.assertEqual(actual['terminals'], [ref])
                first, second = result['instruments']
                self.assertCountEqual(actual['pins'], [*net['pins'], first['sdfRef'] + '.A', first['sdfRef'] + '.B',
                                                       second['sdfRef'] + '.A'])
                for target in (first['targets']['A'], first['targets']['B'], second['targets']['A']):
                    self.assertEqual((target['endpoint'], target['terminal']), ('@RAIL.' + rail, ref))
                    self.assertEqual((target['sourceNet'], target['net']), (net['id'], actual['id']))

    def test_hidden_terminal_count_label_order_and_binding_are_verified(self):
        inspect = inspection._inspect
        plan = self.plan(scope('U1.VCC'))
        for fault in ('duplicate', 'label', 'order', 'binding'):
            def tamper(path, *args, **kwargs):
                data = inspect(path, *args, **kwargs)
                if path != KEY:
                    terminals = data['terminals']
                    if fault == 'duplicate':
                        terminals.append(terminals[-1])
                    elif fault == 'label':
                        terminals[-1]['properties']['LABEL'] = '+5V'
                    elif fault == 'order':
                        terminals[0], terminals[1] = terminals[1], terminals[0]
                    else:
                        terminals[-1]['pins'][0]['net'] = terminals[0]['pins'][0]['net']
                return data

            with self.subTest(fault=fault), patch.object(inspection, '_inspect', side_effect=tamper):
                self.assertEqual(self.run_cli(KEY, plan, code=1)['stage'], 'readback')
                self.assertFalse(self.out.exists())

    def test_fixed_position_opaque_members_and_missing_firmware(self):
        source = self.root / '另存.pdsprj'
        source.write_bytes(BASE.read_bytes())
        with ZipFile(source, 'a') as z:
            z.comment = b'preserve project notes'
            z.writestr('PCB/user-data.bin', b'\x00\xff\x00')
        report = self.run_cli(source, self.plan(scope('U1.PA6', at=[6, 16])))
        result = report['result']
        self.assertEqual(result['instruments'][0]['position'], [6, 16])
        self.assertEqual(result['firmware'][0]['status'], 'missing')
        self.assertIn('native.hex', result['warnings'][0])
        self.assertEqual(report['checks']['firmwareCopy'], 'untested')
        self.assertFalse((self.out / 'native.hex').exists())
        with ZipFile(source) as a, ZipFile(result['project']) as b:
            self.assertEqual((a.comment, a.namelist()), (b.comment, b.namelist()))
            self.assertEqual({n for n in a.namelist() if a.read(n) != b.read(n)}, {'ROOT.CDB', 'ROOT.DSN'})
        original = digest(self.out / 'instrument.report.json')
        self.run_cli(source, self.plan(scope('U1.PA5')), code=1)
        self.assertEqual(original, digest(self.out / 'instrument.report.json'))

    def test_invalid_plans_and_unusable_targets_do_not_publish(self):
        for row in (scope(None), scope('U1.UNKNOWN'), scope('U1.VDDA'), scope('NET_0001', ref='U1'),
                    scope('@LOCAL.ALONE'), scope('U1.PA6', at=[0]), scope('U1.PA6', at=[1, False]),
                    scope('U1.PA6', at=[16, 24]), scope('U1.PA6', sdfRef='$IOSCILLOSCOPE#0022')):
            with self.subTest(row=row):
                self.run_cli(BASE, self.plan(row), code=1)
                self.assertFalse(self.out.exists())
        for sda, scl in [('U1.PB7', 'R4.2'), ('NET_0004', 'U1.PA6'), ('U1.VDD', 'U1.PB6'),
                         ('U1.PB6', 'U1.PB7'), ('PWR1', 'GND'), ('@LOCAL.Q', 'NET_0009')]:
            row = dict(kind='i2cDebugger', ref='BUS', config={}, pins=dict(SDA=sda, SCL=scl, TRIG=None))
            with self.subTest(sda=sda, scl=scl):
                self.assertEqual(self.run_cli(BASE, self.plan(row), code=1)['stage'], 'plan')
                self.assertFalse(self.out.exists())

    def test_base_must_match_even_unrelated_singletons_and_supply_markers(self):
        for fault in ('rail', 'singleton', 'duplicate', 'part'):
            base = read_json(PLANS / 'scope.json')['base']
            if fault == 'rail':
                base['nets'][-1].remove('@RAIL.3V3')
            elif fault == 'singleton':
                base['nets'].remove(['U1.PC3'])
            elif fault == 'duplicate':
                base['nets'].append(['U1.PC3'])
            else:
                base['parts'].pop()
            with self.subTest(fault=fault):
                report = self.run_cli(BASE, self.plan(scope('U1.PA6'), base=base), code=1)
                self.assertIn('base.', report['error'])
                self.assertFalse(self.out.exists())

    def test_incomplete_source_and_corrupt_readback_never_published(self):
        source = self.root / BASE.name
        source.write_bytes(BASE.read_bytes())
        with ZipFile(source, 'a') as z:
            z.writestr('CHILD.DSN', b'unsupported')
        plan = self.plan(scope('U1.PA6'))
        self.assertIn('CHILD.DSN', self.run_cli(source, plan, code=3)['error'])
        self.assertFalse(self.out.exists())
        inspect = inspection._inspect
        for fault in ('component', 'terminal', 'rail', 'pin', 'config'):
            def tamper(path, *args, **kwargs):
                result = inspect(path, *args, **kwargs)
                if path != BASE:
                    if fault == 'component':
                        result['components'][0]['properties']['VALUE'] = '99k'
                    elif fault == 'terminal':
                        result['terminals'][0]['position'][0] += 1
                    elif fault == 'rail':
                        result['nets'][0]['rail'] = '+5V'
                    elif fault == 'pin':
                        result['nets'][-1]['pins'] = result['nets'][-2]['pins'][:]
                    else:
                        result['components'][-1]['properties']['HORIZVAL'] = '0.1'
                return result

            with self.subTest(fault=fault), patch.object(inspection, '_inspect', side_effect=tamper):
                self.assertEqual(self.run_cli(BASE, plan, code=1)['stage'], 'readback')
                self.assertFalse(self.out.exists())

    def test_sdf_identity_type_config_and_entire_circuit_are_checked(self):
        sdf = self.root / 'review.SDF'
        for i, (old, new) in enumerate([(b'f401-native.pdsprj', b'other.pdsprj'), (b'EID=16,', b'EID=22,'),
                (b'#0016,IP,A', b'#0016,OP,A'), (b'HORIZVAL=1.e-003', b'HORIZVAL=2.e-003'),
                (b'CHDPOS=-120', b'CHDPOS=-119'), (b'R1,RES,', b'R1,CAP,'), (b'U1,PS,PC3', b'U1,PS,PC33')]):
            with self.subTest(change=old):
                data = SCOPE_SDF.read_bytes()
                self.assertIn(old, data)
                sdf.write_bytes(data.replace(old, new, 1))
                report = self.run_cli(BASE, PLANS / 'scope.json', '--sdf', sdf, code=1, out=self.root / str(i))
                self.assertEqual(report['checks']['readback'], 'pass')
                self.assertEqual(report['checks']['sdfComparison'], 'fail')
                self.assertEqual(report['checks']['nativeSdf'], 'untested')
                self.assertEqual(report['inputs']['sdf'], digest(sdf))

    def test_recheck_both_existing_terminal_and_new_passive_i2c_settings(self):
        source = BUILD / 'native/terminal' / BASE.name
        plan = self.plan(*read_json(PLANS / 'i2c-only.json')['instruments'])
        sdf = self.root / 'pair.SDF'
        original = COMBINED.with_suffix('.SDF').read_bytes()
        for index, (old, new) in enumerate(((b'BAUDRATE=9600', b'BAUDRATE=19200'),
                                           (b'AUTOLOAD=0', b'AUTOLOAD=0,ADDRESS1=0x78'))):
            with self.subTest(change=old):
                sdf.write_bytes(original.replace(old, new))
                report = self.run_cli(source, plan, '--sdf', sdf, code=1, out=self.root / str(index))
                self.assertEqual(report['checks']['sdfComparison'], 'fail')
                self.assertEqual(report['checks']['nativeSdf'], 'untested')

    def test_verify_only_opens_the_new_copy_and_checks_export_digest(self):
        # 不启动 Windows 或 Proteus。复用实测 SDF 检查桌面调用顺序及副本完整性。
        exe = self.root / 'PDS.EXE'
        for alter in (False, True):
            out = self.root / str(alter)
            with self.subTest(alter=alter), patch('proteus_compose.instrument_cli.desktop_path', return_value=exe), \
                    patch('scripts.verify_instruments.Desktop') as desktop:
                instance = desktop.return_value
                instance.open.return_value.__enter__.return_value = (42, 321)

                def export(hwnd, pid, path):
                    self.assertEqual((hwnd, pid, path), (42, 321, out / SCOPE_SDF.name))
                    path.write_bytes(SCOPE_SDF.read_bytes())
                    if alter:
                        (out / 'native.hex').write_bytes(b'changed')

                instance.export.side_effect = export
                report = self.run_cli(BASE, PLANS / 'scope.json', '--verify', '--pds', exe,
                                      code=1 if alter else 0, out=out)
                desktop.assert_called_once_with(exe)
                instance.open.assert_called_once_with(out / BASE.name)
                instance.place.assert_not_called()
                self.assertEqual(report['checks']['nativeSdf'], 'fail' if alter else 'pass')
                self.assertEqual(report['result']['sdfBound'], not alter)
        for options in (('--sdf', SCOPE_SDF, '--verify'), ('--pds', exe)):
            self.run_cli(BASE, PLANS / 'scope.json', *options, code=1)
            self.assertFalse(self.out.exists())
