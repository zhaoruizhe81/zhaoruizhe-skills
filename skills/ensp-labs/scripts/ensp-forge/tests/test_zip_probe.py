import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from ensp_forge.driver.acceptance import Check, _matches
from ensp_forge.lib.serializer import stable_dev_id
from tools.zip_probe import build
from tools.extract_efz import scan


class ZipProbeTest(unittest.TestCase):
    def test_fresh_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'lab'
            build(root)
            with self.assertRaises(FileExistsError):
                build(root)
            self.assertFalse((root / stable_dev_id('ZipProbe', 'Control')).exists())
            for device, marker in [('Router', 'ZipAR'), ('Switch', 'ZipSW'), ('Control', 'GuiSW')]:
                folder = 'import' if device == 'Control' else stable_dev_id('ZipProbe', device)
                with ZipFile(root / folder / 'vrpcfg.zip') as archive:
                    self.assertEqual(archive.namelist(), ['vrpcfg.cfg'])
                    self.assertIn(f' sysname {marker}\r\n'.encode(), archive.read('vrpcfg.cfg'))

    def test_saved_name_echo(self):
        cmd = 'display saved-configuration | include sysname'
        check = Check('saved', 'ZipAR', cmd, 'sysname', 'sysname ZipAR')
        for line in ['sysname ZipAR', cmd + ' sysname ZipAR\r\n\r\n<ZipAR>']:
            self.assertTrue(_matches(check, line))
        for line in [cmd, cmd + ' ZipAR', cmd + ' sysname ZipAR2', 'description sysname ZipAR']:
            self.assertFalse(_matches(check, line))

    def test_windows_samples(self):
        evidence = Path(__file__).resolve().parents[3] / 'evidence'
        if not (evidence / 'zip-probe').is_dir():
            self.skipTest('独立工具包未附 Windows 样本')
        cmd = 'display saved-configuration | include sysname'
        for file, names in [('zip-first', ['ZipAR', 'ZipSW', 'GuiSW']), ('zip-cold', ['GuiSW'])]:
            records = json.loads((evidence / (file + '.json')).read_text('utf-8'))
            for record, name in zip(records, names, strict=True):
                check = Check('saved', name, cmd, 'sysname', 'sysname ' + name)
                self.assertEqual(_matches(check, record['outputs'][cmd]), name != 'ZipSW')
        samples = evidence / 'zip-probe'
        self.assertEqual(scan(samples / '160A.efz')['candidates'], [])
        for file in ['cold.efz', 'FE3E.efz']:
            item, = scan(samples / file)['candidates']
            self.assertEqual((item['start'], item['end'], item['sysname']), (3948, 4147, 'GuiSW'))
            self.assertIn(item['zip_sha256'].upper(), (samples / 'before.txt').read_text('utf-8'))
