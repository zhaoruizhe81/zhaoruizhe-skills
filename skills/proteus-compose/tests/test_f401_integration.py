"""F401 image boundaries, clock evidence, Cortex-M4 startup and replay isolation."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import unittest

from proteus_compose.arm_backend import ArmEngine, FLASH, Machine, SRAM
from proteus_compose.arm_image import load_arm_image
from proteus_compose.arm_review import review, validate
from proteus_compose.arm_scenario import compile_plan
from proteus_compose.engine import Incomplete
from proteus_compose.manifest import load_manifest
from proteus_compose.profiles import profile_for

BASE = Path(__file__).resolve().parents[1] / 'examples' / 'stm32f401'


def target(density):
    doc = load_manifest(BASE/'button.json')
    doc['mcu'].update(device='STM32F401C'+density, profile='stm32f401c'+density.lower()+'u6')
    return profile_for(doc)


def image_at(address, top):
    def row(offset, kind, value):
        raw = struct.pack('>BHB', len(value), offset, kind) + value
        return ':'+(raw+bytes([-sum(raw) & 255])).hex()+'\n'
    return (row(0, 4, b'\x08\x00') + row(0, 0, struct.pack('<II',top,FLASH+9)+b'\xfe\xe7')
            + row(0, 4, struct.pack('>H', address >> 16))
            + row(address & 65535, 0, b'\x55') + row(0, 1, b'')).encode()


def project(name, scenario):
    doc = load_manifest(BASE/(name+'.json'))
    path = BASE/doc['mcu']['firmware']
    spec = json.loads((BASE/'scenarios'/(scenario+'.json')).read_text(encoding='utf-8'))
    image = load_arm_image(path.read_bytes(), path.suffix, profile_for(doc))
    mapping, plan = compile_plan(doc, spec, image)
    return spec, mapping, plan


class ImageTests(unittest.TestCase):
    def test_exact_flash_and_ram_limits(self):
        for density, flash, ram in [('B',128,64), ('C',256,64), ('D',384,96), ('E',512,96)]:
            with self.subTest(density=density):
                end, top = FLASH+flash*1024, SRAM+ram*1024
                profile = target(density)
                self.assertEqual(load_arm_image(image_at(end-1,top), '.hex', profile)[end-1], 85)
                with self.assertRaisesRegex(ValueError, 'Flash'):
                    load_arm_image(image_at(end,top), '.hex', profile)
                with self.assertRaisesRegex(ValueError, 'SP'):
                    load_arm_image(image_at(end-1,top+4), '.hex', profile)

    def test_images_match_across_formats_and_reject_f103_stack(self):
        for name in ('button','blink','pll','pll25'):
            images = []
            for suffix in ('.hex','.elf','.axf'):
                raw = (BASE/'firmware'/(name+suffix)).read_bytes()
                images.append(load_arm_image(raw, suffix, target('B')))
                with self.assertRaises(ValueError):
                    load_arm_image(raw, suffix)
            self.assertEqual(images[0], images[1])
            self.assertEqual(images[0], images[2])

    def test_hse_and_reserved_pins(self):
        spec, mapping, plan = project('pll25','pll')
        self.assertEqual((plan.hse, plan.ram_bytes), (25000000, 96*1024))
        self.assertTrue(plan.pads.isdisjoint({'PH0','PH1','PB2','PA13','PA14','PB11'}))
        for pin in ('PH0','PA13','PB11'):
            spec['actions'][0]['pin'] = 'U1.'+pin
            with self.subTest(pin=pin), self.assertRaises(ValueError):
                compile_plan(mapping.manifest, spec, plan.image)

    def test_m3_engine_rejects_m4_before_starting(self):
        _, _, plan = project('button', 'button')
        with self.assertRaisesRegex(Incomplete, '芯片'):
            ArmEngine().capture(plan, None, {})


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            ArmEngine(target('C')).identify()
        except OSError as exc:
            raise unittest.SkipTest(str(exc)) from exc

    def test_pendstclr_leaves_other_interrupts_pending(self):
        import unicorn
        from unicorn import arm_const
        _, _, plan = project('button', 'button')
        machine = Machine(plan, unicorn, arm_const)
        machine.pending.update([15,22])
        machine._write(0xe000ed04, 1 << 25, 4)
        self.assertEqual(machine.pending, {22})

    def test_rcc_trace_cross_checks(self):
        spec, mapping, plan = project('pll', 'pll')
        events = ArmEngine(mapping.profile).capture(plan, None, {})
        self.assertEqual(review(spec, mapping, plan, events)['status'], 'pass')
        for kind, field in [('clock','pclk1Hz'), ('clock','tim2Hz'), ('clock','pllcfgr'),
                            ('timer','tim2Hz'), ('systick','hclkHz')]:
            bad = deepcopy(events)
            next(e for e in reversed(bad) if e['kind'] == kind)[field] += 1
            with self.subTest(field=field, kind=kind), self.assertRaises(Incomplete):
                validate(bad, plan)
        with self.assertRaises(Incomplete):
            validate([r for r in events if r['kind'] != 'clock'], plan)

    def test_missing_hse_never_enables_pwm(self):
        for name in ('pll', 'pll25'):
            spec, mapping, plan = project(name, 'no-hse')
            events = ArmEngine(mapping.profile).capture(plan, None, {})
            self.assertEqual(review(spec, mapping, plan, events)['status'], 'pass')
            self.assertFalse(any(e['kind']=='timer' or e.get('source')=='PLL' for e in events))


if __name__ == '__main__':
    unittest.main()
