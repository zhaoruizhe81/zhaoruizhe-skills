"""Offline tests against the original F401 project and the two saved Proteus instruments."""

import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import warnings
from zipfile import ZipFile

from proteus_compose import instrument_data as native
from proteus_compose.pipeline import ROOT, digest


DATA = ROOT / 'build/native'
PLANS = ROOT / 'examples/stm32f401/native'
PROJECT = 'f401-native.pdsprj'
BASE = DATA / 'base' / PROJECT


def members(project):
    with ZipFile(project) as z:
        return {name: z.read(name) for name in z.namelist()}


class InstrumentDataTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.base = members(BASE)

    def repack(self, changes, *, source=BASE):
        dest = self.tmp / PROJECT
        with ZipFile(dest, 'w') as z:
            for name, raw in (members(source) | changes).items():
                if raw is not None:
                    z.writestr(name, raw)
        return dest

    def make(self, kind, mode='direct', **options):
        return native.generate_instrument(BASE, PLANS / f'{kind}.json', self.tmp / mode / kind,
                                          mode=mode, **options)

    def test_measured_differences_and_sdf(self):
        for kind, count, offset, added, removed in (
            ('terminal', 93, 108258, [108746, 108812], []),
            ('scope', 94, 108192, [108981, 109031, 109097], [97271]),
        ):
            with self.subTest(kind=kind):
                project = DATA / kind / PROJECT
                plan = PLANS / f'{kind}.json'
                sdf = project.with_suffix('.SDF')
                hashes = {p: digest(p) for p in (BASE, project, plan, sdf)}
                report = native.analyze_instrument_data(BASE, project, plan, sdf=sdf)
                self.assertEqual('pass', report['status'])
                self.assertEqual('recorded', report['sdfSource'])
                self.assertEqual(hashes[sdf], report['sdfSha256'])
                self.assertEqual(hashes, {p: digest(p) for p in hashes})
                diff = report['structure']
                self.assertEqual(21, diff['base']['instances'])
                self.assertEqual(42, diff['base']['mcuCdbPins'])
                self.assertEqual(92, diff['project']['mcuCdbPins'])
                self.assertEqual(22, diff['instrument']['uid'])
                self.assertEqual(13, len(diff['embeddedInstruments']))
                self.assertIn('$II2C DEBUGGER', diff['embeddedInstruments'])
                self.assertEqual('', diff['instrument']['cdbRef'])
                self.assertEqual(0, diff['instrument']['cdbPinCount'])
                self.assertEqual(1639, diff['instrument']['cdbOffset'])
                self.assertEqual(offset, diff['instrument']['dsnOffset'])
                self.assertEqual(added, diff['wiresAdded'])
                self.assertEqual(removed, diff['wiresRemoved'])
                self.assertEqual(['$TERRETURN'], diff['symbolsAdded'])
                self.assertEqual(['CAP', 'RES'], diff['devicesChanged'])
                self.assertEqual({'OLED1': {'base': [8, 0, 16, 0], 'project': [8, 0, 0, 0]}},
                                 diff['instanceFlagsChanged'])
                self.assertEqual(count, diff['actualNets'])
                self.assertEqual(count, report['comparison']['actualNets'])
                self.assertEqual({'ROOT.CDB', 'ROOT.DSN', 'PROJECT.XML'},
                                 {k for k, v in diff['members'].items() if v['changed']})
                json.dumps(report)

    def test_direct_reconstructs_native_records_without_templates(self):
        for kind, nets in (('terminal', 93), ('scope', 94)):
            with self.subTest(kind=kind):
                with patch.object(native, '_NATIVE', self.tmp / 'absent'):
                    result = self.make(kind)
                self.assertEqual(('direct', 'untested', 'untested'),
                                 (result['mode'], result['sdfStatus'], result['openStatus']))
                self.assertEqual(nets, result['comparison']['actualNets'])
                self.assertEqual(22, result['comparison']['actualParts'])
                self.assertEqual({}, result['structure']['instanceFlagsChanged'])
                self.assertEqual(1365, result['structure']['instrument']['cdbOffset'])
                self.assertNotIn('sdfSha256', result)
                project = Path(result['project'])
                self.assertEqual(digest(project), result['projectSha256'])
                self.assertNotEqual(digest(DATA / kind / PROJECT), digest(project))
                rebuilt = members(project)
                self.assertEqual({'ROOT.CDB', 'ROOT.DSN'}, {k for k in rebuilt if rebuilt[k] != self.base[k]})
                measured = members(DATA / kind / PROJECT)
                # The component up to the absolute pointers must be byte-for-byte identical.
                inst = native.load_plan(PLANS / f'{kind}.json').instruments[0]

                def records(archive):
                    sheet = native._sheet(archive, inst)
                    component = next(o for o in sheet.objects if o.offset == sheet.instrument['dsnOffset'])
                    return component.body, [o.points for o in sheet.objects if o.points], sheet.info['junctionCount']

                self.assertEqual(records(measured), records(rebuilt))
                comparison = native.analyze_instrument_data(BASE, project, PLANS / f'{kind}.json')
                self.assertEqual(result['structure'], comparison['structure'])

    def test_passive_i2c_taps_two_existing_signals(self):
        result = self.make('i2c-only')
        diff = result['structure']
        self.assertEqual(92, diff['actualNets'])
        self.assertEqual(55, diff['project']['wireCount'])
        self.assertEqual(7, diff['project']['junctionCount'])
        self.assertEqual([107443, 107658], diff['wiresRemoved'])
        self.assertEqual(6, len(diff['wiresAdded']))
        instrument = diff['instrument']
        self.assertEqual(['SDA', 'SCL', 'TRIG'], instrument['pinOrder'])
        self.assertEqual(0, instrument['wireOffsets']['TRIG'])
        self.assertEqual({'SCL': ['I2C.SCL', 'OLED1.SCL', 'R3.2', 'U1.PB6'],
                          'SDA': ['I2C.SDA', 'OLED1.SDA', 'R4.2', 'U1.PB7'],
                          'TRIG': ['I2C.TRIG']}, instrument['networks'])
        self.assertEqual('0', instrument['properties']['AUTOLOAD'])
        self.assertFalse({'ADDRESS1', 'ADDRESS2'} & instrument['properties'].keys())
        with self.assertRaisesRegex(ValueError, '模板'):
            self.make('i2c-only', mode='template')

    def test_new_board_zip_metadata_and_replacement_firmware(self):
        xml = self.base['PROJECT.XML'].replace(b'MODIFIED="1798170640"', b'MODIFIED="1800000000"')
        base = self.repack({'PROJECT.XML': xml})
        fw = self.tmp / 'native.hex'
        fw.write_bytes((PLANS.parent / 'firmware/blink.hex').read_bytes())
        source, program = digest(base), digest(fw)
        self.assertNotEqual(source, digest(BASE))
        self.assertNotEqual(program, digest(BASE.with_name('native.hex')))
        for mode in ('direct', 'template'):
            with self.subTest(mode=mode):
                report = native.generate_instrument(base, PLANS / 'terminal.json', self.tmp / mode, mode=mode)
                self.assertEqual(program, report['firmwareSha256'])
                self.assertEqual(program, digest(Path(report['firmware'])))
                self.assertEqual(source, report['sourceSha256'])
                self.assertEqual('sameMembersExceptModified', report['sourceMatch'])
                self.assertEqual(source, digest(base))
                self.assertEqual(program, digest(fw))
                if mode == 'template':
                    self.assertEqual(digest(DATA / 'terminal' / PROJECT), report['projectSha256'])
                    self.assertEqual('recorded', report['sdfSource'])
                else:
                    self.assertEqual(xml, members(report['project'])['PROJECT.XML'])
                self.assertEqual('untested', report['executionStatus'])

    def test_rejects_unrelated_or_ambiguous_archive_before_publication(self):
        xml = self.base['PROJECT.XML']
        target = self.tmp / 'out'
        for change in ({'PROJECT.XML': xml.replace(b'RELEASE="817"', b'RELEASE="818"')},
                       {'PROJECT.XML': xml.replace(b'FILEVER="847"', b'FILEVER="846"')},
                       {'PROJECT.XML': xml.replace(b' MODIFIED="1798170640"', b'')},
                       {'PROJECT.XML': xml.replace(b'<VARIANTS/>', b'<UNKNOWN/>')},
                       {'ROOT.DSN': self.base['ROOT.DSN'][:-1]}, {'ROOT.CDB': b'new'},
                       {'SCRIPTS/PWRRAILS.DAT': b'wrong'}, {'GRAPHS.DAT': None}, {'untouched.bin': b'x'}):
            with self.subTest(member=list(change)):
                base = self.repack(change)
                before = digest(base)
                with self.assertRaises(ValueError):
                    native.generate_instrument(base, PLANS / 'scope.json', target, mode='direct',
                                               firmware=BASE.with_name('native.hex'))
                self.assertEqual(before, digest(base))
                self.assertFalse(target.exists())
        duplicate = self.repack({})
        with warnings.catch_warnings(), ZipFile(duplicate, 'a') as z:
            warnings.simplefilter('ignore', UserWarning)
            z.writestr('ROOT.DSN', self.base['ROOT.DSN'])
        with self.assertRaisesRegex(ValueError, '重复'):
            native.analyze_instrument_data(duplicate, DATA / 'scope' / PROJECT, PLANS / 'scope.json')

    def test_unrecognized_archive_bytes_are_never_discarded(self):
        project = self.tmp / PROJECT
        original = BASE.read_bytes()
        for raw in (b'prefix' + original, original + b'unexpected'):
            project.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'ZIP'):
                native.generate_instrument(project, PLANS / 'terminal.json', self.tmp / 'out',
                                           mode='direct', firmware=BASE.with_name('native.hex'))
            self.assertEqual(raw, project.read_bytes())
            self.assertFalse((self.tmp / 'out').exists())

    def test_wrong_pin_settings_supply_or_uid_never_published(self):
        path = self.tmp / 'wrong.json'
        out = self.tmp / 'new'
        for case, error in (('pin', '接线'), ('baud', 'BAUDRATE'), ('rail', '基准'), ('uid', 'sdfRef')):
            data = native.read_json(PLANS / 'terminal.json')
            device = data['instruments'][0]
            if case == 'pin':
                device['pins']['RXD'] = 'U1.PA3'
            elif case == 'baud':
                device['config']['BAUDRATE'] = 115200
            elif case == 'rail':
                data['base']['nets'][-1].remove('@RAIL.3V3')
            else:
                device['sdfRef'] = '$IVIRTUAL TERMINAL#0015'
            path.write_text(json.dumps(data), encoding='utf-8')
            with self.subTest(case=case):
                with self.assertRaisesRegex(ValueError, error):
                    native.generate_instrument(BASE, path, out, mode='direct')
                with self.assertRaisesRegex(ValueError, 'SHA-256'):
                    native.generate_instrument(BASE, path, out, mode='template')
                self.assertFalse(out.exists())

    def test_existing_directory_and_bad_firmware(self):
        plan = PLANS / 'scope.json'
        existing = self.tmp / 'existing'
        existing.mkdir()
        sentinel = existing / PROJECT
        sentinel.write_bytes(b'original')
        with self.assertRaisesRegex(ValueError, '全新'):
            native.generate_instrument(BASE, plan, existing)
        self.assertEqual(b'original', sentinel.read_bytes())
        for name in ('other.hex', 'native.hex'):
            fw = self.tmp / name
            fw.write_bytes(b'not HEX')
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.make('scope', firmware=fw)
            self.assertFalse((self.tmp / 'direct' / 'scope').exists())

    def test_tampered_project_and_mismatched_sdf(self):
        plan = PLANS / 'terminal.json'
        terminal = DATA / 'terminal' / PROJECT
        with self.assertRaisesRegex(ValueError, 'SDF SHA-256'):
            native.analyze_instrument_data(BASE, terminal, plan, sdf=DATA / 'scope/f401-native.SDF')
        with self.assertRaisesRegex(ValueError, '工程 SHA-256'):
            native.analyze_instrument_data(BASE, self.repack({}, source=terminal), plan)
        direct = self.make('terminal')
        with self.assertRaisesRegex(ValueError, 'SDF'):
            native.analyze_instrument_data(BASE, direct['project'], plan, sdf=DATA / 'scope/f401-native.SDF')
        files = members(direct['project'])
        dsn = bytearray(files['ROOT.DSN'])
        pointer = direct['structure']['instrument']['wireOffsets']['RXD']
        struct.pack_into('<I', dsn, pointer - 16, pointer + 1)
        corrupt = self.repack({'ROOT.DSN': dsn}, source=direct['project'])
        with self.assertRaisesRegex(ValueError, 'ROOT.DSN'):
            native.analyze_instrument_data(BASE, corrupt, plan)
        with self.assertRaisesRegex(ValueError, 'WIRE'):
            native._difference(self.base, members(corrupt), native.load_plan(plan))

    def test_repeated_builds_preserve_zip_timestamps_and_leave_sources_intact(self):
        before = digest(BASE)
        one = self.make('scope')
        two = native.generate_instrument(BASE, PLANS / 'scope.json', self.tmp / 'again', mode='direct')
        self.assertEqual(before, digest(BASE))
        self.assertEqual(one['projectSha256'], two['projectSha256'])
        with ZipFile(BASE) as original, ZipFile(two['project']) as rebuilt:
            for name in self.base:
                self.assertEqual(original.getinfo(name).date_time, rebuilt.getinfo(name).date_time)

    def test_sdf_identity_is_separate_from_network_equivalence(self):
        plan = PLANS / 'terminal.json'
        project = self.make('terminal')['project']
        retained = DATA / 'terminal/f401-native.SDF'
        with self.assertRaisesRegex(ValueError, 'SDF 报告'):
            native.analyze_instrument_data(BASE, project, plan, sdf=retained)
        detached = self.tmp / 'detached.SDF'
        detached.write_bytes(retained.read_bytes())
        result = native.analyze_instrument_data(BASE, project, plan, sdf=detached)
        self.assertTrue(result['comparison']['matched'])
        self.assertFalse(result['sdfBound'])
        self.assertEqual('untested', result['sdfStatus'])
        detached.write_bytes(retained.read_bytes().replace(b'#0016', b'#0017'))
        with self.assertRaisesRegex(ValueError, 'SDF'):
            native.analyze_instrument_data(BASE, project, plan, sdf=detached)

    def test_template_receipt_and_project_are_independently_pinned(self):
        fake = self.tmp / 'native/terminal'
        fake.mkdir(parents=True)
        receipt = 'instrument.report.json'
        (fake / receipt).write_bytes((DATA / 'terminal' / receipt).read_bytes())
        (fake / PROJECT).write_bytes(BASE.read_bytes())
        with patch.object(native, '_NATIVE', fake.parent):
            with self.assertRaisesRegex(ValueError, '工程 SHA-256'):
                self.make('terminal', mode='template')
            data = native.read_json(fake / receipt)
            data['projectSha256'] = digest(fake / PROJECT)
            (fake / receipt).write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '模板报告摘要'):
                self.make('terminal', mode='template')
        self.assertFalse((self.tmp / 'template/terminal').exists())

    def test_reopen_receipt_requires_matching_source_project_plan_and_sdf(self):
        plan = PLANS / 'scope.json'
        project = Path(self.make('scope')['project'])
        sdf = project.with_suffix('.SDF')
        sdf.write_bytes((DATA / 'scope' / sdf.name).read_bytes())
        receipt = project.with_name('instrument.report.json')
        # Synthetic receipt for the reader only. No native process runs in this test.
        fixture = dict(stage='compare', status='pass', originalsUnchanged=True, verificationPid=123,
                       sourceSha256=digest(project), projectSha256=digest(project), planSha256=digest(plan),
                       sdfSha256=digest(sdf), comparison=native.read_json(DATA / 'scope' / receipt.name)['comparison'])
        receipt.write_text(json.dumps(fixture), encoding='utf-8')
        result = native.analyze_instrument_data(BASE, project, plan, sdf=sdf)
        self.assertEqual('reopen', result['sdfSource'])
        self.assertEqual('pass', result['sdfStatus'])
        self.assertEqual(digest(receipt), result['evidenceSha256'])
        for key, value in (('sourceSha256', digest(BASE)), ('projectSha256', digest(BASE)), ('planSha256', ''),
                           ('sdfSha256', ''), ('stage', 'export'), ('status', 'error'), ('verificationPid', 0),
                           ('placementPid', 123), ('originalsUnchanged', False), ('comparison', {})):
            with self.subTest(key=key):
                receipt.write_text(json.dumps(fixture | {key: value}), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'SDF'):
                    native.analyze_instrument_data(BASE, project, plan, sdf=sdf)
