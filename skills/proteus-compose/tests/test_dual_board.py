"""Check the dual board with the archived Proteus 8.17 device records."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import build_dual as dual
from core.project_inspector import EmbeddedScanner


class DualBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ZipFile(dual.ROOT / 'build/stm32f401/joint-servo/base/Servo.pdsprj') as project:
            cls.scanner = EmbeddedScanner(project.read('ROOT.DSN'))

    def setUp(self):
        self.board = json.loads(dual.BOARD.read_bytes())
        scanner = patch('core.schematic.ProteusLibScanner', return_value=self.scanner)
        scanner.start()
        self.addCleanup(scanner.stop)

    def test_isolated_axes_and_bidirectional_links(self):
        sch = dual.schematic(self.board)
        signals = {frozenset(map(str, n.pins)) for n in sch.nets if not sch.rail(n)}
        rails = {str(p): sch.rail(n) for n in sch.nets if sch.rail(n) for p in n.pins}
        expected = set()
        for i, role, prefix in [(1, 'Master', 'A'), (2, 'Slave', 'B')]:
            cpu, peer, driver, motor = f'U{i}', f'U{3-i}', f'U{i+2}', f'M{i}'
            device = sch.components[cpu]
            self.assertEqual(device.device, 'STM32F401CC')
            self.assertEqual(device.properties, dict(PROGRAM=role + '.hex', OSC='0', VDD='VCC',
                                                     PACKAGE='QFN50P700X700X60-49'))
            for pin, number in [('PB6', 42), ('PB7', 43), ('PA15', 38), ('PB15', 28)]:
                self.assertEqual(device.footprint.get_pin(str(number)).name, pin)
            self.assertEqual(sch.components[driver].device, 'L293D')
            self.assertEqual(sch.components[driver].footprint.package, 'DIL16')
            self.assertEqual(sch.components[motor].device, 'MOTOR-ENCODER')
            self.assertEqual(sch.components[motor].properties,
                             dict(VNOM='5V', PPR='90', RPM='180', LOAD='10', MASS='0.0001'))
            for pin in ('VS', 'VSS'):
                self.assertEqual(rails[f'{driver}.{pin}'], '5V')
            for pin in ('GND', 'IN3', 'IN4', 'EN2'):
                self.assertEqual(rails[f'{driver}.{pin}'], 'GND')
            for pin in ('VBAT', 'VREF+'):
                self.assertEqual(rails[f'{cpu}.{pin}'], '3V3')
            self.assertEqual(rails[f'{cpu}.VSSA/VREF-'], 'GND')
            for line in (
                f'{cpu}.PB6 {peer}.PB7', f'{cpu}.PA15 {peer}.PB15',
                f'{cpu}.BOOT0 {prefix}SYSB.1', f'{cpu}.PB2 {prefix}SYSB1.2',
                f'{cpu}.NRST {prefix}SYSR.1 {prefix}SYSC.1', f'{cpu}.VCAP_1 {prefix}SYSV1.1',
                f'{cpu}.PA6 {driver}.EN1', f'{cpu}.PB0 {driver}.IN1', f'{cpu}.PB1 {driver}.IN2',
                f'{driver}.OUT1 {motor}.+', f'{driver}.OUT2 {motor}.-',
                f'{cpu}.PA8 {motor}.Q1', f'{cpu}.PA9 {motor}.Q2',
            ):
                expected.add(frozenset(line.split()))
            for k, pin in enumerate(('PB3', 'PB4', 'PB5', 'PB8'), 4*i - 3):
                expected.add(frozenset((f'{cpu}.{pin}', f'K{k}.2', f'R{k}.2')))
                self.assertEqual(sch.components[f'K{k}'].device, 'BUTTON')
                self.assertEqual(sch.components[f'R{k}'].properties['VALUE'], '10k')
                self.assertEqual(rails[f'K{k}.1'], 'GND')
                self.assertEqual(rails[f'R{k}.1'], '3V3')
            for pin in 'PA2 PA3 PB9 PB10 PA4 PA5 PB12 PA7'.split():
                self.assertNotIn(f'{cpu}.{pin}', rails)
        self.assertEqual(signals, expected)

    def test_minimal_system_preserves_single_board_layout(self):
        sch = dual.schematic(self.board)
        mcu = dict(self.board['controller'], ref='U1')
        original = dual.ManifestSchematic(dict(name='Single', mcu=mcu, vccRail='3V3'))
        dual.add_system(original, mcu, 'Joint.hex')
        self.assertEqual(original.components['U1'].pos, (0, 0))
        self.assertEqual(original.components['SYSR'].pos, (30, -40))
        for node in self.board['nodes']:
            dx, dy = node['at']
            self.assertEqual(sch.components[node['ref']].pos, (dx, dy))
            for ref, component in original.components.items():
                if ref.startswith('SYS'):
                    placed = sch.components[node['prefix'] + ref]
                    x, y = component.pos
                    self.assertEqual(placed.pos, (x + dx, y + dy))
                    self.assertEqual(placed.properties, component.properties)

    def test_reject_local_loopback(self):
        for net in self.board['nets']:
            if isinstance(net, dict) and net['name'].endswith('_USART1_TX'):
                net['pins'][1] = net['pins'][0].replace('PB6', 'PB7')
        with self.assertRaisesRegex(ValueError, 'U1.PB6 -> U2.PB7'):
            dual.schematic(self.board)

    def test_reject_occupied_fault_input(self):
        self.board['nets'].append(['GND', 'U2.PB12'])
        with self.assertRaisesRegex(ValueError, 'U2.PB12 must remain open'):
            dual.schematic(self.board)

    def test_missing_or_bad_slave_image_does_not_publish(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            out = directory / 'new'
            sample = dual.ROOT / 'examples/stm32f401/firmware/button.hex'
            (directory / 'Master.hex').write_bytes(sample.read_bytes())
            with self.assertRaisesRegex(FileNotFoundError, 'Slave.hex'):
                dual.build(directory, out)
            (directory / 'Slave.hex').write_bytes(b':00000001FF\n')
            with self.assertRaises(ValueError):
                dual.build(directory, out)
            self.assertFalse(out.exists())
            out.mkdir()
            with self.assertRaises(FileExistsError):
                dual.build(directory, out)
