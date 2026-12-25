"""Check the wiring and linked image of the F401 native desktop example."""
import hashlib
from pathlib import Path
import struct
import unittest

from proteus_compose.arm_image import load_arm_image
from proteus_compose.manifest import load_manifest
from proteus_compose.profiles import profile_for


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'stm32f401' / 'native'
FLASH = 0x08000000


class F401NativeExampleTests(unittest.TestCase):
    def test_signal_and_supply_connections(self):
        manifest = load_manifest(EXAMPLE / 'native.json')
        mcu = manifest['mcu']
        self.assertEqual((mcu['profile'], mcu['clockSource'], mcu['clockHz'], mcu['minimalSystem']),
                         ('stm32f401ccu6', 'HSI', 16000000, True))
        nets = {net['name']: set(net['pins']) for net in manifest['nets'] if isinstance(net, dict)}
        self.assertEqual(nets, {
            'POT_ADC': {'U1.PA0', 'RV1.3'},
            'SERVO_PWM': {'U1.PA6', 'M1.CTRL'},
            'PROTECT_N': {'U1.PB4', 'K1.2', 'R1.2'},
            'PROTECT_LED': {'U1.PB0', 'R2.1'},
            'OLED_SCL': {'U1.PB6', 'R3.2', 'OLED1.SCL'},
            'OLED_SDA': {'U1.PB7', 'R4.2', 'OLED1.SDA'},
        })
        rails = {rail: {pin for net in manifest['nets'] if isinstance(net, list) and net[0] == rail
                        for pin in net[1:]} for rail in ('3V3', '5V', 'GND')}
        self.assertEqual(rails['3V3'], {'RV1.2', 'R1.1'})
        self.assertEqual(rails['5V'], {'M1.VCC', 'OLED1.VCC', 'R3.1', 'R4.1'})
        self.assertEqual(rails['GND'], {'RV1.1', 'M1.GND', 'K1.1', 'D1.K', 'OLED1.GND'})
        parts = {part['ref']: part for part in manifest['components']}
        self.assertEqual((parts['R1']['device'], parts['R1']['value']), ('RES', '10k'))
        for net in manifest['nets']:
            self.assertNotIn('U1.PA2', net['pins'] if isinstance(net, dict) else net)

    def test_armcc_image_and_build_inputs_match(self):
        manifest = load_manifest(EXAMPLE / 'native.json')
        firmware = EXAMPLE / manifest['mcu']['firmware']
        data = firmware.read_bytes()
        image = load_arm_image(data, firmware.suffix, profile_for(manifest))
        stack, reset = struct.unpack('<II', bytes(image[FLASH + i] for i in range(8)))
        self.assertEqual(stack, 0x20010000)
        self.assertGreaterEqual(reset & ~1, FLASH + 64)
        self.assertIn(b'F401 NATIVE HSI16\r\n', bytes(image.get(addr, 0) for addr in range(FLASH, max(image) + 1)))
        log = (EXAMPLE / 'build.txt').read_text(encoding='utf-8').lower()
        self.assertIn('arm compiler 5.', log)
        for path in (firmware, EXAMPLE / 'native.c', EXAMPLE / 'native.sct'):
            with self.subTest(file=path.name):
                raw = path.read_bytes()
                if path != firmware:
                    raw = raw.replace(b'\r\n', b'\n')
                self.assertIn(f'{hashlib.sha256(raw).hexdigest()}  {path.name}', log)


if __name__ == '__main__':
    unittest.main()
