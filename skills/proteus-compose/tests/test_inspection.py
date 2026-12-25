"""已有工程回读，与另存的 Proteus SDF 对照，不依赖本地安装。"""

import argparse
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from proteus_compose import inspection
from proteus_compose.instruments import _parse_sdf
from proteus_compose.pipeline import ROOT, digest


BUILD = ROOT / 'build'
BASE, TERM, SCOPE = (BUILD / 'native' / kind / 'f401-native.pdsprj' for kind in ('base', 'terminal', 'scope'))
COMBINED = BUILD / 'execution-tools/combined/f401-native.pdsprj'
KEY = BUILD / '220/e1_key.pdsprj'


class InspectionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / '已有 工程.pdsprj'
        self.output = self.root / '导出.json'
        self.parser = argparse.ArgumentParser()
        inspection.register(self.parser.add_subparsers(dest='command', required=True))

    def read(self, project, command='extract', code=0):
        options = [command, str(project)]
        if command == 'extract':
            options += ['-o', str(self.output)]
        args = self.parser.parse_args(options)
        report = {'inputs': {}}
        actual = inspection.execute(args, report)
        result = report['result']
        self.assertEqual(actual, code, result['omissions'])
        self.assertEqual(result['complete'], code == 0)
        self.assertFalse(result['rebuildable'])
        self.assertTrue(result['source']['unchanged'])
        self.assertEqual(report['inputs']['project'], digest(project))
        self.assertEqual(result['source']['sha256'], report['inputs']['project'])
        self.assertFalse(self.output.exists(), '文件由主 CLI 写入')
        return json.loads(json.dumps(result, allow_nan=False))

    def archive(self, change, source=BASE):
        with ZipFile(source) as z:
            files = {n: z.read(n) for n in z.namelist()}
        change(files)
        with ZipFile(self.project, 'w') as z:
            for name, data in files.items():
                z.writestr(name, data)

    def test_subcommands(self):
        self.assertIsNone(self.parser.parse_args(['inspect', str(BASE)]).output)
        for name in ('inspect', 'extract'):
            args = self.parser.parse_args([name, str(BASE), '--output', str(self.output)])
            self.assertEqual((args.project, args.output), (BASE, self.output))
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            self.parser.parse_args(['extract', str(BASE)])

    def test_cli_creates_only_the_requested_json_and_refuses_overwrite(self):
        from proteus_compose.cli import main

        self.project.write_bytes(BASE.read_bytes())
        args = ['extract', str(self.project), '-o', str(self.output)]
        before = digest(self.project)
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(args), 0)
        self.assertEqual(set(self.root.iterdir()), {self.project, self.output})
        result = json.loads(self.output.read_text(encoding='utf-8'))
        self.assertEqual(result, json.loads(out.getvalue()))
        self.assertEqual(result['inputs']['project'], before)
        self.assertEqual(result['result']['counts']['nets'], 91)
        saved = digest(self.output)
        with redirect_stdout(StringIO()):
            self.assertEqual(main(args), 1)
            self.assertEqual(main(['extract', str(self.project), '-o', str(self.project)]), 1)
        self.assertEqual((digest(self.output), digest(self.project)), (saved, before))

    def test_native_partlist_and_every_net_including_one_pin_and_power(self):
        paths = [BASE, TERM, SCOPE, COMBINED, BUILD / 'edit/edited470.pdsprj']
        for pattern in ('verification/*/e1_key', 'general/out/native/counter/*/counter',
                        'stm32/native/bare/*/bare', 'stm32/native/board/*/board',
                        'stm32f401/native/pll/*/pll', 'digital/native/matrix/*/matrix'):
            paths.append(next(BUILD.glob(pattern + '.pdsprj')))
        engine = inspection._engine()
        with patch.object(engine.ProteusLibScanner, '__init__', side_effect=AssertionError('禁止扫描本机库')):
            for path in paths:
                with self.subTest(project=path):
                    result = self.read(path)
                    self.assertTrue(all(result['coverage'].values()))
                    _, parts, nets = _parse_sdf(path.with_suffix('.SDF'))
                    self.assertEqual({d['ref']: d['device'] for d in result['components']},
                                     {ref: p[0] for ref, p in parts.items()})
                    expected = Counter()
                    for name, entries in nets.items():
                        rail = name if any(kind == 'PR' for _, kind, _ in entries) else None
                        endpoints = tuple(sorted(f'{ref}.{pin}' for ref, _, pin in entries if pin))
                        expected[rail, endpoints] += 1
                    actual = Counter((n['rail'], tuple(sorted(n['pins']))) for n in result['nets'])
                    self.assertEqual(expected, actual)
                    self.assertCountEqual((w['dsnOffset'] for w in result['wires']),
                                          (offset for n in result['nets'] for offset in n['wireOffsets']))

    def test_instrument_instances_properties_and_connections(self):
        for source, device, count, key, value, pin, peers in (
                (TERM, '$IVIRTUAL TERMINAL', 93, 'BAUDRATE', '9600', 'RXD', ['U1.PA2']),
                (SCOPE, '$IOSCILLOSCOPE', 94, 'HORIZVAL', '1.e-003', 'A', ['U1.PA6', 'M1.CTRL'])):
            with self.subTest(device=device):
                result = self.read(source)
                self.assertEqual(result['counts']['components'], 22)
                self.assertEqual(result['counts']['nets'], count)
                inst, = result['instruments']
                self.assertEqual(inst['ref'], f'{device}#0016')
                self.assertEqual(inst['properties'][key], value)
                nets = {n['id']: n['pins'] for n in result['nets']}
                self.assertCountEqual(nets[inst['pins'][pin]], peers + [inst['ref'] + '.' + pin])
                summary = self.read(source, 'inspect')
                self.assertIn(nets[inst['pins'][pin]], [net['pins'] for net in summary['instrumentNets']])
                if source == TERM:
                    self.assertEqual(inst['pins']['RTS'], inst['pins']['CTS'])
                    self.assertEqual(inst['properties']['PARITY'], 'NONE')
        summary = self.read(BASE, 'inspect')
        self.assertEqual(summary['instruments'], [])  # 基础模板本身也嵌有仪表定义。
        self.assertEqual((summary['counts']['components'], summary['counts']['nets']), (21, 91))
        self.assertNotIn('wires', summary)
        self.assertNotIn('nets', summary)

    def test_combined_native_instrument_rows_and_summary(self):
        evidence = json.loads(COMBINED.with_name('instrument.report.json').read_text(encoding='utf-8'))
        self.assertTrue(evidence['comparison']['matched'])
        self.assertEqual(evidence['sourceSha256'], digest(TERM))
        self.assertEqual(evidence['projectSha256'], digest(COMBINED))
        self.assertEqual(evidence['sdfSha256'], digest(COMBINED.with_suffix('.SDF')))
        # 仅复制工程，确保无库回读不借用 SDF 或原生报告。
        self.project.write_bytes(COMBINED.read_bytes())
        result = self.read(self.project)
        summary = self.read(self.project, 'inspect')
        self.assertEqual(summary['counts'], result['counts'])
        self.assertEqual(summary['instruments'], result['instruments'])
        self.assertEqual([result['counts'][k] for k in ('components', 'instruments', 'nets')], [23, 2, 94])
        vt, i2c = result['instruments']
        self.assertEqual({'VT': vt['ref'], 'I2C': i2c['ref']}, evidence['comparison']['instruments'])
        parts = {c['ref']: c for c in result['components']}
        terminal, debugger = parts[vt['ref']], parts[i2c['ref']]
        self.assertEqual((terminal['cdbPinCount'], debugger['cdbPinCount']), (4, 0))
        self.assertEqual([(p['name'], p['cdbNumber']) for p in terminal['pins']],
                         [('RXD', ''), ('RTS', ''), ('TXD', ''), ('CTS', '')])
        self.assertTrue(all('cdbNumber' not in p for p in debugger['pins']))
        self.assertEqual(vt['properties']['BAUDRATE'], '9600')
        self.assertEqual(i2c['properties']['CLOCKFREQ'], '100000')
        nets = {n['id']: n['pins'] for n in summary['instrumentNets']}
        self.assertIn('U1.PA2', nets[vt['pins']['RXD']])
        self.assertIn('U1.PB6', nets[i2c['pins']['SCL']])
        self.assertIn('U1.PB7', nets[i2c['pins']['SDA']])

    def test_combined_rejects_inconsistent_instrument_rows(self):
        # 维持 CDB 长度字段及 ZIP 校验，单独验证 DSN 与每个仪表实例的对应关系。
        def row(uid, pins=(), *, ref='', package=0, part=-1):
            def text(s):
                return bytes([len(s)]) + s.encode('ascii')

            return (struct.pack('<4I', uid, 1, 0, uid) + text(ref) + struct.pack('<I', len(pins))
                    + b''.join(text(name) + text(number) for name, number in pins)
                    + struct.pack('<IIi', 0, package, part))

        pins = [('RXD', ''), ('RTS', ''), ('TXD', ''), ('CTS', '')]
        for fault, replacement in (
                ('name', row(22, [('BAD', '')] + pins[1:])),
                ('order', row(22, pins[::-1])),
                ('missing', row(22, pins[:-1])),
                ('extra', row(22, pins + [('NEW', '')])),
                ('number', row(22, [('RXD', '1')] + pins[1:])),
                ('ref', row(22, pins, ref='VT')),
                ('package', row(22, pins, package=1)),
                ('part', row(22, pins, part=0)),
                ('other', row(23, pins))):
            with self.subTest(fault=fault):
                original = row(23) if fault == 'other' else row(22, pins)
                self.archive(lambda d: d.update({'ROOT.CDB': d['ROOT.CDB'].replace(original, replacement, 1)}),
                             COMBINED)
                result = self.read(self.project, code=3)
                self.assertEqual(result['omissions'][0]['code'], 'CDB_MISMATCH')
                self.assertIn('$II2C DEBUGGER#0017' if fault == 'other' else '$IVIRTUAL TERMINAL#0016',
                              result['reason'])
                self.assertFalse(result['coverage']['componentDatabase'])
                self.assertTrue(result['coverage']['networks'])

    def test_firmware_package_slots_and_geometry(self):
        result = self.read(BASE)
        self.assertEqual(result['firmware'], [dict(ref='U1', program='native.hex', status='present',
                                                   sha256=digest(BASE.parent / 'native.hex'))])
        parts = {obj['ref']: obj for obj in result['components']}
        mcu = parts['U1']
        self.assertEqual(mcu['position'], [16, 24])
        self.assertEqual(parts['M1']['rotation'], 180)
        self.assertEqual(mcu['ncPads'], ['49'])
        pins = {p['name']: p for p in mcu['pins']}
        self.assertEqual(len(pins), 92)
        self.assertEqual(pins['VDD']['role'], 'hiddenPower')
        self.assertEqual(pins['VDD']['pads'], ['24', '36', '48'])
        self.assertEqual(pins['VDDA']['role'], 'unbonded')
        self.assertFalse(pins['VDDA']['pads'])
        self.assertEqual(pins['VBAT']['role'], 'visible')
        wires = {w['dsnOffset']: w['points'] for w in result['wires']}
        self.assertIn(pins['PA6']['tip'], wires[pins['PA6']['wireOffset']])
        self.assertEqual(parts['R1']['properties']['VALUE'], '10k')
        edited = self.read(BUILD / 'edit/edited470.pdsprj')
        self.assertEqual(next(c for c in edited['components'] if c['ref'] == 'R1')['properties']['VALUE'], '470')

    def test_unknown_graphic_preserves_valid_prefix_database_and_originals(self):
        from proteus_compose.cli import main

        with ZipFile(BASE) as z:
            dsn = z.read('ROOT.DSN')
        position = dsn.index(b'\x08\xff\x02M1', dsn.index(b'OBJECT DATA\0'))
        self.archive(lambda files: files.update({'ROOT.DSN': dsn[:position] + b'\xee' + dsn[position + 1:]}))
        self.project.with_suffix('.png').write_bytes(b'original')
        self.project.with_suffix('.SDF').write_text('stale', encoding='ascii')
        before = {p: digest(p) for p in self.root.iterdir()}
        inspector = inspection._engine().ProteusProjectInspector
        with patch.object(inspector, '_render_annotated_png', side_effect=AssertionError('禁止写诊断图')):
            result = self.read(self.project, code=3)
        self.assertEqual({p: digest(p) for p in self.root.iterdir()}, before)
        self.assertEqual([c['ref'] for c in result['components']], ['RV1'])
        self.assertEqual(result['omissions'][0]['offset'], position)
        self.assertIn('0xEE', result['reason'])
        self.assertEqual(result['database']['instanceCount'], 21)
        self.assertTrue(any(rec['ref'] == 'U1' for rec in result['database']['records']))
        self.assertEqual(result['firmware'][0]['source'], 'ROOT.CDB')
        self.assertIsNone(result['nets'])
        with redirect_stdout(StringIO()):
            self.assertEqual(main(['extract', str(self.project), '-o', str(self.output)]), 3)
        exported = json.loads(self.output.read_text(encoding='utf-8'))
        self.assertEqual(exported['result'], result)
        self.assertEqual(exported['status'], 'untested')
        self.assertEqual({p: digest(p) for p in self.root.iterdir() if p != self.output}, before)

    def test_missing_definition_truncated_database_and_unknown_version_are_partial(self):
        for mutation, code in (
                (lambda d: d.update({'ROOT.CDB': d['ROOT.CDB'][:-1]}), 'CDB'),
                (lambda d: d.update({'ROOT.DSN': d['ROOT.DSN'].replace(b'\x06POT-HG', b'\x06NOT-HG', 1)}), 'SHEET'),
                (lambda d: d.update({'PROJECT.XML': d['PROJECT.XML'].replace(b'"817"', b'"820"')}), 'VERSION'),
                (lambda d: d.update({'PROJECT.XML': d['PROJECT.XML'].replace(b'PWRRAILS', b'OLD')}), 'POWER_SCRIPT'),
                (lambda d: d.update({'CHILD.DSN': b'unknown'}), 'EXTRA_SHEETS'),
                (lambda d: d.pop('SCRIPTS/PWRRAILS.DAT'), 'CONNECTIVITY')):
            with self.subTest(code=code):
                self.archive(mutation)
                result = self.read(self.project, code=3)
                self.assertEqual(result['omissions'][0]['code'], code)
                self.assertTrue(result['components'] or result['database']['records'])
                if code in ('CONNECTIVITY', 'POWER_SCRIPT'):
                    self.assertIsNone(result['nets'])
                    self.assertTrue(all('net' not in pin for obj in result['components'] for pin in obj['pins']))

    def test_dangling_pointer_does_not_create_a_false_network(self):
        def corrupt(files):
            dsn = bytearray(files['ROOT.DSN'])
            pos = dsn.index(b'\x03\0\x06POT-HG', dsn.index(b'OBJECT DATA\0')) + 9 + 25
            struct.pack_into('<I', dsn, pos, 0xDEADBEEF)
            files['ROOT.DSN'] = dsn
        self.archive(corrupt)
        result = self.read(self.project, code=3)
        self.assertFalse(result['coverage']['wireLinks'])
        self.assertIn('RV1.1', result['reason'])
        self.assertIsNone(result['nets'])
        self.assertEqual(result['firmware'][0]['status'], 'missing')

    def test_cdb_disagreement_retains_both_values(self):
        def corrupt(files):
            files['ROOT.CDB'] = files['ROOT.CDB'].replace(b'\x02R1\x03220', b'\x02R1\x03330', 1)
        self.archive(corrupt, KEY)
        result = self.read(self.project, code=3)
        self.assertFalse(result['coverage']['componentDatabase'])
        self.assertTrue(result['coverage']['networks'])
        self.assertIn('R1', result['reason'])
        for rows, value in ((result['components'], '220'), (result['database']['records'], '330')):
            self.assertEqual(next(c for c in rows if c['ref'] == 'R1')['properties']['VALUE'], value)

    def test_bad_containers_and_missing_path(self):
        with self.assertRaises(OSError):
            self.read(self.project)
        self.project.write_bytes(b'invalid zip')
        with self.assertRaisesRegex(ValueError, 'ZIP'):
            self.read(self.project)
        for change, message in ((lambda d: d.pop('ROOT.CDB'), 'ROOT.CDB'),
                                (lambda d: d.update({'root.dsn': d['ROOT.DSN']}), '重复'),
                                (lambda d: d.update({'ROOT.DSN': b'garbage'}), 'ROOT.DSN')):
            self.archive(change)
            with self.assertRaisesRegex(ValueError, message):
                self.read(self.project)
        self.archive(lambda d: d.update({'other': b'crc-sentinel'}))
        self.project.write_bytes(self.project.read_bytes().replace(b'crc-sentinel', b'crc-mismatch'))
        with self.assertRaisesRegex(ValueError, 'ZIP'):
            self.read(self.project)

    def test_no_sidecar_dependencies_or_diagnostics(self):
        self.project.write_bytes(TERM.read_bytes())
        self.project.with_suffix('.png').write_bytes(b'original')
        self.project.with_suffix('.SDF').write_text('stale', encoding='ascii')
        before = {p: digest(p) for p in self.root.iterdir()}
        result = self.read(self.project)
        self.assertEqual(result['counts']['nets'], 93)
        self.assertEqual(result['firmware'][0]['status'], 'missing')
        self.assertEqual({p: digest(p) for p in self.root.iterdir()}, before)
        with patch.object(inspection, 'digest', side_effect=['before', 'after']), self.assertRaisesRegex(ValueError, '摘要'):
            self.read(self.project)
