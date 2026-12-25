import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from test_circuit import PinTable, ROOT
from proteus_compose import cli, verify
from proteus_compose.pipeline import EvidenceMissing


class VerifyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = ROOT / 'examples/e1_key/manifest.json'
        self.project = self.root / 'e1_key.pdsprj'
        self.hex = self.project.with_suffix('.hex')
        self.project.write_bytes(b'original')
        self.hex.write_bytes((self.source.parent / 'firmware/e1_key.hex').read_bytes())

    def run_verify(self, code, desktop):
        with patch('proteus_compose.pipeline.environment'), patch('core.schematic.ProteusLibScanner', PinTable), \
                patch('proteus_compose.pipeline.generate', side_effect=AssertionError('unexpected rebuild')), \
                patch('proteus_compose.verify.readback', return_value={}), \
                patch('proteus_compose.verify.desktop', side_effect=desktop), redirect_stdout(io.StringIO()) as log:
            result = cli.main(['verify', str(self.project), '--manifest', str(self.source), '--out', str(self.root)])
        report = json.loads(log.getvalue())
        self.assertEqual(result, code, report)
        self.assertEqual(json.loads(Path(report['reportPath']).read_text(encoding='utf-8')), report)
        self.assertEqual(self.project.read_bytes(), b'original')
        return report

    def test_copy_only(self):
        def desktop(project, sch, report, frames):
            self.assertEqual(project.parent, self.root / report['runId'])
            self.assertEqual(project.read_bytes(), b'original')
            project.write_bytes(b'changed')
        self.assertTrue(self.run_verify(0, desktop)['originalsUnchanged'])
        self.assertTrue(self.run_verify(3, EvidenceMissing('画面遮挡'))['originalsUnchanged'])

    def test_firmware_guard(self):
        self.hex.unlink()
        for value in (None, b'other'):
            if value:
                self.hex.write_bytes(value)
            report = self.run_verify(1, AssertionError('unexpected launch'))
            self.assertEqual(report['checks']['firmware']['status'], 'fail')
            self.assertEqual(report['checks']['open']['status'], 'untested')

    def test_erc_requires_explicit_result(self):
        with self.assertRaisesRegex(ValueError, '未给出数量'):
            verify.parse_erc('ERC errors found.')
        for text in ('UNDRIVEN: U1,CLK (Input)\nERC errors found.',
                     'No ERC errors found.\nUND RIVEN: U1,VCAP_2 (Input)'):
            with self.assertRaisesRegex(ValueError, '未驱动'):
                verify.parse_erc(text)
        for text in ['Netlist generated OK.\nNo ERC errors found.', '0 ERC errors found ·']:
            self.assertEqual(verify.parse_erc(text), 0)
        with self.assertRaisesRegex(ValueError, '12'):
            verify.parse_erc('12 ERC errors found.')
        for text in ['', '未知', 'Netlist generated OK.', '10 ERC errors found\nNo ERC errors found',
                     'unreadable0 ERC errors found']:
            with self.assertRaises(EvidenceMissing):
                verify.parse_erc(text)

    def test_stale_or_wrong_design(self):
        path = self.project.with_suffix('.SDF')
        path.write_text('Design: e1_key.pdsprj\n', encoding='ascii')
        with self.assertRaisesRegex(EvidenceMissing, '已有 SDF'):
            verify.export_sdf(None, None, self.project, None, {})
        with self.assertRaisesRegex(EvidenceMissing, '新 SDF'):
            verify.inspect_sdf(self.project, None, {}, time.time_ns()+2_000_000_000)
        path.write_text('ISIS SCHEMATIC DESCRIPTION FORMAT\nDesign: other.pdsprj\n', encoding='ascii')
        with self.assertRaisesRegex(EvidenceMissing, 'Design'):
            verify.inspect_sdf(self.project, None, {}, 0)

    def test_same_package_wrong_gate(self):
        from core.schematic import Schematic
        with patch('core.schematic.ProteusLibScanner', PinTable):
            sch = Schematic('e1_key')
        sch.add('U2', 'RES')
        self.project.with_suffix('.SDF').write_text(
            'ISIS SCHEMATIC DESCRIPTION FORMAT\nDesign: e1_key.pdsprj\n*PARTLIST\nU2:B,RES\n'
            '*NETLIST\n#0,1\nU2:B,PS,1\n', encoding='ascii')
        with self.assertRaisesRegex(ValueError, '子件不符'):
            verify.inspect_sdf(self.project, sch, {}, 0)

    def test_same_name_wrong_net(self):
        from core.schematic import Schematic
        with patch('core.schematic.ProteusLibScanner', PinTable):
            sch = Schematic('e1_key')
        sch.add('R1', 'RES')
        sch.add('R2', 'RES')
        sch.connect('R1.1', 'R2.1')
        self.project.with_suffix('.SDF').write_text(
            'ISIS SCHEMATIC DESCRIPTION FORMAT\nDesign: e1_key.pdsprj\n*PARTLIST\nR1,RES\nR2,RES\n'
            '*NETLIST\n#0,2\nR1,PS,1\nR2,PS,2\n\n#1,1\nR1,PS,2\n\n#2,1\nR2,PS,1\n', encoding='ascii')
        report = {}
        with self.assertRaisesRegex(ValueError, 'MISMATCH'):
            verify.inspect_sdf(self.project, sch, report, 0)
        self.assertTrue(report['sdf']['missing'])
        self.assertTrue(report['sdf']['extra'])
