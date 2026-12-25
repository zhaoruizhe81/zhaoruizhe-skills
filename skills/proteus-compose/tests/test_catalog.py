"""P0.1 使用合成的库索引和 DEVICE 字节，通过真实扫描器验证查询。"""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from proteus_compose import catalog
from proteus_compose.pipeline import EvidenceMissing


def device(text='', pins=(('1', '1', 0, 14), ('2', '2', 0, 14))):
    body = bytearray(28)
    struct.pack_into('<HHIII', body, 8, len(pins), 0, 1, 12, 0)
    for name, number, kind, flags in pins:
        body += struct.pack('<BBHiihH', kind, flags, 0, 0, 0, 0, 0)
        body += f'$PINDEFAULT\0{name}\0{number}\0'.encode('latin1')
    pos = len(body)
    fields = ('{*DEVICE}\n' + text + '\n\0').encode('latin1')
    body += struct.pack('<I', len(fields)) + fields
    struct.pack_into('<II', body, 0, len(body), pos)
    return bytes(body)


def library(path, entries):
    count = len(entries)
    data = bytearray(struct.pack('<16s4I', b'DEVICE LIBRARY\x1a', 1, count, count, 0))
    data += bytes(count * 80)
    for i, (name, record) in enumerate(entries.items()):
        struct.pack_into('<64s4I', data, 32 + 80 * i, name.encode('latin1'), len(data), 1, 0, 0)
        data += record
    path.write_bytes(data)
    return path


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / 'DATA/LIBRARY'
        self.root.mkdir(parents=True)
        self.parser = argparse.ArgumentParser()
        catalog.register(self.parser.add_subparsers(dest='command', required=True))

    def query(self, *args, path=None):
        if path is not None:
            args = (*args, '--library', str(path))
        self.args = self.parser.parse_args(args)
        self.report = {'inputs': {'existing': 1}}
        code = catalog.execute(self.args, self.report)
        self.assertIn(code, (None, 0))
        self.assertEqual(self.report['inputs']['existing'], 1)
        self.assertEqual(json.loads(json.dumps(self.report, allow_nan=False)), self.report)
        return self.report['result']

    def test_search_uses_index_only_and_paginates_across_case_and_library_boundaries(self):
        (self.root / 'SYSTEM.LIB').write_bytes(b'SYMBOL LIBRARY')
        library(self.root / 'B.LIB', {'RES': b'?', 'PRES': b'?', '[RES]': b'?'})
        library(self.root / 'a.lib', {'ReS': b'?', 'Resistor': b'?', 'OTHER': b'?'})
        first = self.query('search', ' res ', '--limit', '2', path=self.root)
        self.assertEqual((first['total'], first['count'], first['nextOffset']), (4, 2, 2))
        self.assertEqual([(m['name'], m['library']) for m in first['matches']], [('ReS', 'a.lib'), ('RES', 'B.LIB')])
        self.assertEqual(self.report['inputs']['libraryCount'], 2)
        second = self.query('search', 'RES', '--offset', '2', path=self.root)
        self.assertEqual([m['name'] for m in second['matches']], ['Resistor', 'PRES'])
        self.assertIsNone(second['nextOffset'])
        self.assertEqual(self.query('search', '*', path=self.root)['total'], 5)
        self.assertEqual(self.query('search', '*', '--offset', '5', path=self.root)['matches'], [])
        self.assertEqual(self.query('search', 'ABSENT', path=self.root)['matches'], [])
        with self.assertRaisesRegex(ValueError, '未找到型号'):
            self.query('device', 'resist', path=self.root)
        self.assertEqual(self.report['result']['candidates'], [])

    def test_exact_lookup_reports_all_sources_and_honors_single_file(self):
        library(self.root / 'ACTIVE.LIB', {'POWER': device('{PREFIX=A}')})
        other = library(self.root / '自定义.LiB', {'Power': device('{PREFIX=P}')})
        with self.assertRaisesRegex(ValueError, '--library'):
            self.query('device', 'POWER', path=self.root)
        candidates = self.report['result']['candidates']
        self.assertEqual({m['library'] for m in candidates}, {'ACTIVE.LIB', other.name})
        (self.root / 'UNRELATED.LIB').write_bytes(b'DEVICE LIBRARY')
        out = self.home / 'details.json'
        with patch.dict(os.environ, {'PROTEUS_HOME': str(self.home / 'absent')}):
            result = self.query('device', ' power ', '-o', str(out), path=other)
        self.assertEqual((result['name'], result['prefix']), ('Power', 'P'))
        self.assertEqual(result['source']['path'], str(other))
        self.assertEqual(len(result['pins']), 2)  # 不得替换成扫描器内建电源终端。
        self.assertEqual(self.args.output, out)
        self.assertFalse(out.exists())
        self.query('search', 'Power', '--output', str(out), path=other)
        self.assertEqual(self.args.output, out)
        self.assertFalse(out.exists())
        self.assertEqual(self.query('device', 'POWER', path=other.with_suffix('.lib'))['prefix'], 'P')

    def test_search_and_ambiguity_have_bounded_results(self):
        library(self.root / 'parts.lib', {f'X{i:03}': b'?' for i in range(150)})
        for i in range(30):
            library(self.root / f'{i}.lib', {'A': b'?'})
        self.assertEqual(self.query('search', 'X', path=self.root)['count'], 25)
        self.assertEqual(self.query('search', 'X', '--limit', '100', path=self.root)['count'], 100)
        with self.assertRaises(ValueError):
            self.query('device', 'A', path=self.root)
        self.assertEqual(self.report['result']['total'], 30)
        self.assertEqual(len(self.report['result']['candidates']), 25)
        for args in (('search', ' '), ('device', ' '), ('device', 'A', '--package', ' '),
                     ('search', 'X', '--offset', '-1'), ('search', '*', '--limit', '0'),
                     ('search', 'X', '--limit', '101')):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.query(*args, path=self.root)

    def test_home_default_model_files_and_definitions_have_independent_evidence(self):
        data = device('''{PREFIX=LCD}
ACTIVE=DISPLAY,2,DLL
{*PROPDEFS}
MODDLL=Model DLL,HIDDEN STRING
{MODEL="Model, name",READONLY STRING}
{BRIGHT="Brightness",INT,0,12}
{*INDEX}
{DESC=Example display}
{MFR=Test}
{*COMPONENT}
{MODDLL=DISPLAY.DLL}
{MODFILE=SCREEN}
{BRIGHT=2}
{PACKAGE=NULL}''', [('VCC', '2', 7, 14), ('GND', '1', 7, 14), ('SDA', '', 3, 14)])
        path = library(self.root / 'display.lib', {'OLED12864I2C': data})
        model = self.home / 'DATA/MODELS/display.dll'
        model.parent.mkdir()
        model.write_bytes(b'file only')
        with patch.dict(os.environ, {'PROTEUS_HOME': str(self.home)}):
            result = self.query('device', 'oled12864i2c')
        self.assertEqual(self.report['inputs']['librarySha256'], sha256(path.read_bytes()).hexdigest())
        source = result['source']
        self.assertEqual((source['path'], source['offset'], source['bytes']), (str(path), 112, len(data)))
        self.assertEqual(source['sha256'], sha256(data).hexdigest())
        self.assertEqual(source['fields']['number'], 'DEVICE.$PIN')
        self.assertEqual(result['description'], 'Example display')
        self.assertEqual(result['propertyDefinitions']['MODEL']['label'], 'Model, name')
        self.assertEqual(result['propertyDefinitions']['BRIGHT']['raw'], '"Brightness",INT,0,12')
        self.assertEqual(result['properties']['BRIGHT'], '2')
        self.assertEqual(result['package']['declared'], 'NULL')
        self.assertIsNone(result['package']['selected'])
        self.assertTrue(all(not p['hidden'] for p in result['pins']))
        self.assertEqual([(p['type'], p['number']) for p in result['pins']], [('POWER', '2'), ('POWER', '1'), ('BIDIR', '')])
        info = result['model']
        self.assertEqual([m['key'] for m in info['declarations']], ['ACTIVE', 'MODDLL', 'MODFILE'])
        self.assertEqual(info['files'][0]['paths'], [str(model)])
        self.assertTrue(info['files'][0]['exists'])
        self.assertFalse(info['files'][0]['inferredExtension'])
        self.assertEqual(info['files'][1]['value'], 'SCREEN')
        self.assertTrue(info['files'][1]['inferredExtension'])
        self.assertFalse(info['files'][1]['exists'])
        self.assertEqual(info['execution'], 'untested')

    def test_unverified_model_paths_are_not_followed(self):
        path = library(self.root / 'model.LIB', {'TEST': device('{*COMPONENT}\n{MODFILE=../secret.MDF}')})
        item = self.query('device', 'TEST', path=path)['model']['files'][0]
        self.assertEqual(item['status'], 'untested')
        self.assertNotIn('exists', item)

    def test_pinout_numbers_come_from_selected_package_and_not_symbol_slots(self):
        data = device('''PREFIX=U
{*PROPDEFS}
{PACKAGE="PCB Package",PACKAGE,2,DIP,QFP}
{*COMPONENT}
{PACKAGE=DIP}
*PINOUT DIP
{PIN "IN" = 1}
{PP (VDD) = 2/3}
{PIN OUT = *}
{NC=4}
*PINOUT QFP
PIN "IN" = B2}
{PP (VDD) = B1}
{OP OUT = A1}''', [('IN', '61', 1, 14), ('VDD', '61', 7, 12), ('OUT', '62', 2, 14)])
        path = library(self.root / 'test.lib', {'CONTROLLER': data})
        result = self.query('device', 'controller', path=path)
        self.assertEqual(result['package']['selected'], 'DIP')
        self.assertEqual(result['source']['fields']['number'], '*PINOUT DIP')
        self.assertEqual(result['propertyDefinitions']['PACKAGE']['choices'], ['DIP', 'QFP'])
        self.assertEqual(result['ncPads'], ['4'])
        self.assertEqual(result['pins'][1]['numbers'], ['2', '3'])
        self.assertTrue(result['pins'][1]['hidden'])
        self.assertFalse(result['pins'][1]['unavailable'])
        self.assertTrue(result['pins'][2]['unavailable'])
        self.assertEqual(result['pins'][2]['number'], '')
        self.assertNotIn('PIN OUT', result['properties'])
        alt = self.query('device', 'CONTROLLER', '--package', 'qfp', path=path)
        self.assertEqual(alt['package']['declared'], 'DIP')
        self.assertEqual(alt['package']['source'], '--package')
        self.assertEqual([p['number'] for p in alt['pins']], ['B2', 'B1', 'A1'])
        with self.assertRaisesRegex(ValueError, 'UNKNOWN'):
            self.query('device', 'CONTROLLER', '--package', 'unknown', path=path)

    def test_scanner_default_package_is_not_mistaken_for_library_default(self):
        selected = 'QFP50P900X900X160-48'
        text = f'{{*COMPONENT}}\n{{PACKAGE=OTHER}}\n*PINOUT {selected}\n{{PIN 1 = 12}}\n{{PIN 2 = 10}}'
        path = library(self.root / 'mcu.LIB', {'STM32F103C8': device(text)})
        result = self.query('device', 'stm32f103c8', path=path)
        self.assertEqual((result['package']['declared'], result['package']['selected']), ('OTHER', selected))
        self.assertEqual([p['number'] for p in result['pins']], ['12', '10'])

    def test_linked_multi_unit_table_keeps_hidden_power_and_per_unit_numbers(self):
        table = b'*PINOUT GATE\nELEMENTS=2\nIP IN = 1,4\nOP OUT = 2,3\nPP (VCC) = 5\n\0'
        pins = [('IN', '', 1, 14), ('OUT', '', 2, 14)]
        path = library(self.root / 'gate.lib', {'GATE': device('PINOUT=GATE', pins),
                                               '[GATE]': struct.pack('<I', len(table) + 4) + table})
        result = self.query('device', 'GATE', path=path)
        self.assertEqual(result['elements'], 2)
        self.assertEqual(result['subpartPins'], {'A': {'IN': '1', 'OUT': '2'}, 'B': {'IN': '4', 'OUT': '3'}})
        self.assertEqual(result['source']['pinout']['name'], '[GATE]')
        self.assertEqual([(p['name'], p['type'], p['hidden']) for p in result['pins']],
                         [('IN', 'INPUT', False), ('OUT', 'OUTPUT', False), ('VCC', 'POWER', True)])
        self.assertIsNone(result['prefix'])
        self.assertEqual(result['model']['declarations'], [])

    def test_wrong_or_incomplete_linked_pinout_is_not_used(self):
        pins = [('IN', '', 1, 14)]
        for table in (b'*PINOUT OTHER\nELEMENTS=1\nIP IN = 1\n\0',
                      b'*PINOUT GATE\nELEMENTS=2\nIP IN = 2\n\0',
                      b'*PINOUT GATE\nELEMENTS=123456789\n\0'):
            path = library(self.root / 'gate.lib', {'GATE': device('PINOUT=GATE', pins),
                                                   '[GATE]': struct.pack('<I', len(table) + 4) + table})
            with self.subTest(table=table), self.assertRaisesRegex(EvidenceMissing, 'GATE'):
                self.query('device', 'GATE', path=path)

    def test_missing_library_is_environment_error(self):
        for path in (self.root, self.home / 'missing.LIB'):
            with self.subTest(path=path), self.assertRaises(OSError):
                self.query('search', 'X', path=path)
        with patch.dict(os.environ, {'PROTEUS_HOME': str(self.home / 'no such installation')}), self.assertRaises(OSError):
            self.query('device', 'X')
        self.assertEqual(self.report['stage'], 'library')

    def test_corrupt_evidence_does_not_look_like_empty_search_or_complete_device(self):
        path = self.root / 'broken.lib'
        for bad in (b'not a library', b'DEVICE LIBRARY', struct.pack('<16s4I', b'DEVICE LIBRARY', 1, 2**32 - 1, 1, 0)):
            path.write_bytes(bad)
            with self.subTest(header=bad), self.assertRaises(EvidenceMissing):
                self.query('search', 'X', path=path)
        for record in (device()[:-1], device().replace(b'$PIN', b'$BAD'), device('PINOUT=MISSING'),
                       device('{*COMPONENT}\n{PACKAGE=BAD}\n*PINOUT BAD\n{PIN 1 = 1}'),
                       device('{*COMPONENT}\n{VALUE=2}\n{VALUE=3}')):
            library(path, {'X': record})
            with self.subTest(record=record[-50:]), self.assertRaises(EvidenceMissing):
                self.query('device', 'X', path=path)
            self.assertEqual(self.report['stage'], 'device')


if __name__ == '__main__':
    unittest.main()
