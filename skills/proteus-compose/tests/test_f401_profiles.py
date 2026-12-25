"""F401 封装、型号与时钟的离线交叉检查，有 8.17 库时再逐脚核对符号。"""

import json
from pathlib import Path
import sys
import unittest

from proteus_compose.manifest_v2 import validate_v2
from proteus_compose.profiles import canonical_pin, is_f401, profile_for


ROOT = Path(__file__).resolve().parents[1]
MODELS = ('CBU6', 'CCU6', 'CDU6', 'CEU6', 'RBT6', 'RCT6', 'RDT6', 'RET6', 'VBT6', 'VCT6', 'VDT6', 'VET6')
MEMORY_KIB = {'B': (128, 64), 'C': (256, 64), 'D': (384, 96), 'E': (512, 96)}
PACKAGES = {'C': ('QFN50P700X700X60-49', 49, 36), 'R': ('SQFP64-10X10', 64, 50), 'V': ('SQFP100-14X14', 100, 81)}

# DS9716 / DS10086 表 8，按脚号递增。PH0/1 和共脚 VDDA/VREF+ 使用 CM4_STM32.LIB 名称。
PADS = {
    'C': '''VBAT PC13 PC14-OSC32_IN PC15-OSC32_OUT PH0/OSC_IN PH1/OSC_OUT NRST VSSA/VREF- VREF+ PA0 PA1 PA2
            PA3 PA4 PA5 PA6 PA7 PB0 PB1 PB2 PB10 VCAP_1 VSS VDD
            PB12 PB13 PB14 PB15 PA8 PA9 PA10 PA11 PA12 PA13 VSS VDD
            PA14 PA15 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 VSS VDD'''.split(),
    'R': '''VBAT PC13 PC14-OSC32_IN PC15-OSC32_OUT PH0/OSC_IN PH1/OSC_OUT NRST PC0 PC1 PC2 PC3 VSSA/VREF- VREF+ PA0 PA1 PA2
            PA3 VSS VDD PA4 PA5 PA6 PA7 PC4 PC5 PB0 PB1 PB2 PB10 VCAP_1 VSS VDD
            PB12 PB13 PB14 PB15 PC6 PC7 PC8 PC9 PA8 PA9 PA10 PA11 PA12 PA13 VSS VDD
            PA14 PA15 PC10 PC11 PC12 PD2 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 VSS VDD'''.split(),
    'V': '''PE2 PE3 PE4 PE5 PE6 VBAT PC13 PC14-OSC32_IN PC15-OSC32_OUT VSS VDD PH0/OSC_IN PH1/OSC_OUT NRST
            PC0 PC1 PC2 PC3 VDD VSSA/VREF- VREF+ VDDA PA0 PA1 PA2
            PA3 VSS VDD PA4 PA5 PA6 PA7 PC4 PC5 PB0 PB1 PB2 PE7 PE8 PE9 PE10 PE11 PE12 PE13 PE14 PE15 PB10 VCAP_1 VSS VDD
            PB12 PB13 PB14 PB15 PD8 PD9 PD10 PD11 PD12 PD13 PD14 PD15 PC6 PC7 PC8 PC9 PA8 PA9 PA10 PA11 PA12 PA13 VCAP_2 VSS VDD
            PA14 PA15 PC10 PC11 PC12 PD0 PD1 PD2 PD3 PD4 PD5 PD6 PD7 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 PE0 PE1 VSS VDD'''.split(),
}


def manifest(model='CCU6', **fields):
    mcu = dict(ref='U7', device='STM32F401' + model[:2], profile='stm32f401' + model.lower(),
               clockHz=16_000_000, minimalSystem=True, firmware='firmware/main.hex')
    mcu.update(fields)
    return dict(schemaVersion=2, name='f401', mcu=mcu)


class F401Profiles(unittest.TestCase):
    def test_all_models_and_package_positions(self):
        for model in MODELS:
            with self.subTest(model=model):
                data = manifest(model)
                validate_v2(data, ROOT)
                profile = profile_for(data)
                package, count, gpio = PACKAGES[model[0]]
                flash, sram = MEMORY_KIB[model[1]]
                self.assertTrue(is_f401(data['mcu']['device']))
                self.assertEqual(profile['id'], data['mcu']['profile'])
                self.assertEqual(profile['device'], data['mcu']['device'])
                self.assertEqual(profile['architecture'], 'cortex-m4')
                self.assertEqual((profile['package'], profile['pinCount']), (package, count))
                self.assertEqual((profile['flashBase'], profile['programBytes']), (0x08000000, flash * 1024))
                self.assertEqual((profile['sramBase'], profile['sramBytes']), (0x20000000, sram * 1024))
                self.assertEqual(profile['ncPins'], [49] if model[0] == 'C' else [])
                if model[0] == 'C':
                    self.assertEqual(profile['exposedPad'], {'number': 49, 'recommendedPcbNet': 'GND'})
                self.assertEqual(profile['hiddenPowerPins'], ['VDD', 'VSS'])
                pads = PADS[model[0]]
                self.assertEqual(len(pads) + len(profile['ncPins']), count)
                self.assertEqual(sum(n is not None for p in profile['ports'].values() for n in p['pins']), gpio)
                self.assertEqual(set(profile['systemPins']), {pin for pin in pads if not pin.startswith('P')})
                for number, label in enumerate(pads, 1):
                    base = label.partition('-')[0].partition('/')[0] if label.startswith('P') else label
                    expected = f'{base[:2]}.{base[2:]}' if base.startswith('P') else base
                    for spelling in (str(number), label):
                        self.assertEqual(canonical_pin(data, f'U7.{spelling}', strict=True), f'U7.{expected}')
                for name, numbers in profile['systemPins'].items():
                    self.assertEqual(str(numbers), '/'.join(str(i) for i, p in enumerate(pads, 1) if p == name))

    def test_system_aliases_and_hse_reservations(self):
        for model in ('CCU6', 'RET6', 'VBT6'):
            data = manifest(model)
            aliases = {'VSSA': 'VSSA/VREF-', 'VREF-': 'VSSA/VREF-', 'VCAP1': 'VCAP_1',
                       'PA13/SWDIO': 'PA.13', 'PA14/SWCLK': 'PA.14', 'PB2/BOOT1': 'PB.2', 'BOOT1': 'PB.2'}
            if model[0] == 'V':
                aliases.update({'VDDA': 'VDDA', 'VCAP2': 'VCAP_2'})
                with self.assertRaises(ValueError):
                    canonical_pin(data, 'U7.VDDA/VREF+', strict=True)
            else:
                aliases.update({'VDDA': 'VREF+', 'VDDA/VREF+': 'VREF+'})
            for label, name in aliases.items():
                self.assertEqual(canonical_pin(data, f'U7.{label}', strict=True), f'U7.{name}')
            reserved = set(aliases)
            for number, label in enumerate(PADS[model[0]], 1):
                if not label.startswith('P') or label in ('PA13', 'PA14', 'PB2'):
                    reserved.update((label, str(number)))
            for label in sorted(reserved):
                with self.subTest(model=model, pin=label), self.assertRaisesRegex(ValueError, '/mcu/minimalSystem'):
                    validate_v2(dict(data, nets=[[f'U7.{label}', '3V3']]), ROOT)
            validate_v2(dict(data, nets=[['U7.PH0', 'U7.PH.1']]), ROOT)
            external = manifest(model, clockSource='HSE', clockHz=25_000_000)
            for pin in ('PH0', 'PH.1', 'PH0-OSC_IN', 'PH1/OSC_OUT', 'PH.0/RCC_OSC_IN', 'PH1/RCC_OSC_OUT',
                        *(['12', '13'] if model[0] == 'V' else ['5', '6'])):
                with self.subTest(model=model, pin=pin), self.assertRaisesRegex(ValueError, '/mcu/minimalSystem'):
                    validate_v2(dict(external, nets=[['GND', f'U7.{pin}']]), ROOT)
            if model[0] == 'V':
                validate_v2(dict(external, nets=[['U7.PD0', 'U7.PD1']]), ROOT)

    def test_alternate_functions_and_unbonded_pins(self):
        for model, extra in [('CBU6', ('49', 'PC0', 'PD2', 'PB8/SDIO_D4', 'VCAP_2')),
                             ('RDT6', ('65', 'PE0', 'PD1', 'VCAP2')), ('VET6', ('101', 'PD0/USART2_TX', 'PE1/'))]:
            data = manifest(model)
            for label, expected in [('PA0-WKUP', 'PA.0'), ('pc13-anti_tamp', 'PC.13'), ('pa5/spi1_sck', 'PA.5'),
                                    ('PB.3/I2C2_SDA', 'PB.3'), ('PA11/USB_OTG_FS_DM', 'PA.11')]:
                self.assertEqual(canonical_pin(data, f'U7.{label}', strict=True), f'U7.{expected}')
            for label in ('0', 'PB11', 'PB.11', 'PH2', 'PA16', 'PA0/USART1_TX', 'PF0', *extra):
                with self.subTest(model=model, pin=label), self.assertRaisesRegex(ValueError, '^/nets/0/0:'):
                    validate_v2(dict(data, nets=[[f'U7.{label}', 'GND']]), ROOT)
            number = PADS[model[0]].index('PA5') + 1
            with self.assertRaisesRegex(ValueError, '^/nets/1/1:.*U7.PA.5'):
                validate_v2(dict(data, nets=[['U7.PA5/SPI1_SCK', 'GND'], ['GND', f'U7.{number}']]), ROOT)
        validate_v2(dict(manifest('RBT6'), nets=[['U7.PD2/SDIO_CMD', 'U7.PB8/SDIO_D4']]), ROOT)
        validate_v2(dict(manifest('VCT6'), nets=[['U7.PE6/SPI4_MOSI', 'U7.PD12/TIM4_CH1']]), ROOT)

    def test_clock_sources_and_cache_isolation(self):
        for hz in (4_000_000, 8_000_000, 12_345_678, 25_000_000, 26_000_000):
            data = manifest(clockSource='HSE', clockHz=hz)
            validate_v2(data, ROOT)
            profile = profile_for(data)
            self.assertEqual(profile['clockSources'], {'HSI': 16_000_000, 'HSE': hz})
            profile['clockSources']['HSI'] = 0
            profile['ports']['PA']['pins'][5] = -1
        defaults = profile_for(manifest())
        self.assertEqual(defaults['clockSources'], {'HSI': 16_000_000, 'HSE': 8_000_000})
        self.assertEqual(defaults['ports']['PA']['pins'][5], 15)
        self.assertEqual(defaults['hseRangeHz'], [4_000_000, 26_000_000])
        for source, invalid in [('HSI', (8_000_000, 84_000_000, 16_000_000.0)),
                                ('HSE', (3_999_999, 26_000_001, 84_000_000, '8000000', 8_000_000.0, True))]:
            for hz in invalid:
                with self.subTest(source=source, hz=hz), self.assertRaisesRegex(ValueError, '^/mcu/clockHz:'):
                    validate_v2(manifest(clockSource=source, clockHz=hz), ROOT)
        with self.assertRaisesRegex(ValueError, '^/mcu/clockHz:'):
            validate_v2(manifest(clockHz=8_000_000), ROOT)

    def test_only_registered_models_and_arm_manifests(self):
        for name in ('STM32F401', 'STM32F401CA', 'STM32F401CCU6', 'stm32f401cc', 'STM32F103C8', 'BLUEPILL', 'AT89C51'):
            self.assertFalse(is_f401(name))
        missing = manifest()
        del missing['mcu']['profile']
        with self.assertRaisesRegex(ValueError, '^/mcu/profile:'):
            validate_v2(missing, ROOT)
        for bad in ('stm32f401cc', 'stm32f401cct6', 'stm32f401ceu6', 'stm32f401rct6', 'stm32f103c8t6', '../file'):
            with self.assertRaisesRegex(ValueError, '^/mcu/profile:'):
                validate_v2(manifest(profile=bad), ROOT)
        for ext in ('hex', 'ELF', 'AxF'):
            validate_v2(manifest(firmware=f'fw/test.{ext}'), ROOT)
        for key, value in [('clockSource', 'PLL'), ('firmware', 'test.bin'), ('ref', 'SYS1'), ('minimalSystem', False)]:
            with self.assertRaisesRegex(ValueError, f'^/mcu/{key}:'):
                validate_v2(manifest(**{key: value}), ROOT)
        for field in ('modules', 'peripherals'):
            with self.assertRaisesRegex(ValueError, f'^/{field}:'):
                validate_v2(dict(manifest(), **{field: [{}]}), ROOT)
        with self.assertRaisesRegex(ValueError, '^/components/0/ref:'):
            validate_v2(dict(manifest(), components=[dict(ref='SYSY', device='RES')]), ROOT)

    def test_schema_matches_model_pairs_and_clock_constraints(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest('未安装可选 jsonschema')
        schema = json.loads((ROOT / 'schemas/manifest.v2.schema.json').read_text(encoding='utf-8'))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for model in MODELS:
            data = manifest(model)
            self.assertTrue(validator.is_valid(dict(data, nets=[['U7.PA0', '3V3']])), model)
            for other in MODELS:
                if other != model:
                    self.assertFalse(validator.is_valid(manifest(model, profile='stm32f401' + other.lower())))
        for hz in (4_000_000, 8_000_000, 25_000_000, 26_000_000):
            self.assertTrue(validator.is_valid(manifest(clockSource='HSE', clockHz=hz)))
        for hz in (3_999_999, 26_000_001, 8_000_000.5, True):
            self.assertFalse(validator.is_valid(manifest(clockSource='HSE', clockHz=hz)))
        for data in (manifest(clockHz=8_000_000), manifest(clockSource='HSI', clockHz=25_000_000),
                     manifest(clockSource='PLL'), manifest(profile='bluepill'), manifest(firmware='test.bin'),
                     dict(manifest(), components=[dict(ref='SYSR', device='RES')])):
            self.assertFalse(validator.is_valid(data), data)

    def test_real_f401_pinout(self):
        sys.path.insert(0, str(ROOT / 'vendor/proteus-auto'))
        self.addCleanup(sys.path.pop, 0)
        from core.lib_scanner import DEFAULT_LIB_DIR, ProteusLibScanner
        if not (Path(DEFAULT_LIB_DIR) / 'CM4_STM32.LIB').is_file():
            self.skipTest('缺少 Proteus CM4_STM32.LIB')
        scanner = ProteusLibScanner()
        for model in MODELS:
            with self.subTest(model=model):
                profile = profile_for(manifest(model))
                fp = scanner.scan_device(profile['device'], package=profile['package'])
                pads = PADS[model[0]]
                self.assertEqual(fp.library, 'CM4_STM32.LIB')
                self.assertEqual([fp.get_pin(str(i)).name for i in range(1, len(pads) + 1)], pads)
                self.assertEqual(set(fp.hidden_power_pins), set(profile['hiddenPowerPins']))
                self.assertEqual(sum(map(len, fp.package_pins.values())), len(pads))
                for number in profile['ncPins']:
                    with self.assertRaises(KeyError):
                        fp.get_pin(str(number))


if __name__ == '__main__':
    unittest.main()
