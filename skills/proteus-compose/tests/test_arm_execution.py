"""STM32 cold starts, event integrity and CPU-independent checks."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proteus_compose.arm_backend import ArmEngine, FLASH, Machine, SRAM, flash_data
from proteus_compose.arm_clocks import Clocks, RCC, SECOND, SYSTICK, TIM, US, tree
from proteus_compose.arm_gpio import BASE
from proteus_compose.arm_image import load_arm_image
from proteus_compose.arm_review import review, validate
from proteus_compose.arm_scenario import compile_plan
from proteus_compose.engine import Incomplete, save, sha
from proteus_compose.manifest import load_manifest
from proteus_compose.simulation import simulate

BASE_DIR = Path(__file__).resolve().parents[1]/'examples'/'stm32'


def read(name):
    return json.loads((BASE_DIR/name).read_text(encoding='utf-8'))


def case(manifest='bare.json', scenario='scenarios/button.json'):
    source = BASE_DIR/manifest
    doc = load_manifest(source)
    path = source.parent/doc['mcu']['firmware']
    spec = read(scenario)
    image = load_arm_image(path.read_bytes(), path.suffix)
    mapping, plan = compile_plan(doc, spec, image)
    return spec, mapping, plan


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.edges, self.irqs = [], []
        self.model = Clocks(8000000, lambda *a,**kw: None, self.irqs.append,
                            lambda pin,v:self.edges.append((self.model.now//US,pin,v)))

    def test_pll_apb_prescaler_and_double_rate(self):
        cfgr = (7<<18) | (1<<16) | (4<<8) | 8
        for rate in (4000000,8000000):
            f = tree(cfgr, rate)
            self.assertEqual((f['hclkHz'], f['pclk1Hz'], f['tim2Hz']), (rate*9,rate*9//2,rate*9))
        self.assertEqual(tree(0,0)['tim2Hz'], 8000000)
        for bad in (12, (15<<18) | (1<<16) | 8):
            with self.assertRaises(Incomplete):
                tree(bad,8000000)

    def test_missing_crystal_never_acknowledges_switch(self):
        m = self.model
        m.hse = 0
        m.write(RCC, 1|(1<<16))
        m.write(RCC+4, 1)
        self.assertFalse(m.read(RCC) & (1<<17))
        self.assertEqual(m.read(RCC+4)&12, 0)

    def test_systick_divide_and_clear_on_read(self):
        m = self.model
        m.write(SYSTICK+4, 999)
        m.write(SYSTICK, 3)
        m.advance(999*US)
        self.assertFalse(self.irqs)
        m.advance(1000*US)
        self.assertEqual(self.irqs, [15])
        self.assertEqual(m.read(SYSTICK), 65539)
        self.assertEqual(m.read(SYSTICK), 3)

    def test_timer_pwm_clock_gate_and_edges(self):
        m = self.model
        with self.assertRaises(Incomplete):
            m.write(TIM,1)
        for addr,v in [(RCC+28,1),(TIM+40,7),(TIM+44,999),(TIM+56,250),
                       (TIM+24,6<<12),(TIM+32,16),(TIM+12,1),(TIM,1)]:
            m.write(addr,v)
        m.advance(SECOND//500)
        self.assertEqual(self.edges, [(0,'PA1',1),(250,'PA1',0),(1000,'PA1',1),
                                      (1250,'PA1',0),(2000,'PA1',1)])
        self.assertEqual(self.irqs, [44,44])
        with self.assertRaises(Incomplete):
            m.write(RCC+4, 5<<8)


class PlanTests(unittest.TestCase):
    def test_unavailable_reserved_and_alias_collision(self):
        doc = load_manifest(BASE_DIR/'bare.json')
        for name in ('PC1','PD2','PA13','PA14','PB2','PA16'):
            spec = read('scenarios/multiple.json')
            spec['actions'][0]['pin'] = 'U1.'+name
            with self.subTest(name=name), self.assertRaises(ValueError):
                compile_plan(doc,spec,{})
        spec = read('scenarios/multiple.json')
        spec['actions'][1].update(pin='U1.10',state='high')
        with self.assertRaises(ValueError):
            compile_plan(doc,spec,{})

    def test_16_bit_and_watch_limits(self):
        doc = load_manifest(BASE_DIR/'bare.json')
        for rule in [dict(type='port',port='PC',mask=1,value=0,fromMs=0,untilMs=2),
                     dict(type='port',port='PA',mask=65536,value=0,fromMs=0,untilMs=2),
                     dict(type='ram', address=SRAM+20480,value=0),
                     dict(type='ram', address=SRAM+1,value=0)]:
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                compile_plan(doc,dict(name='bad', durationMs=2, expect=[rule]),{})

    def test_pads_conflict_and_crystal(self):
        spec = read('lab/bus.json')
        spec['actions'] = [dict(atMs=1,pin='U1.PB6',state='low')]
        with self.assertRaisesRegex(ValueError, '重复'):
            compile_plan(load_manifest(BASE_DIR/'lab/bus.manifest.json'),spec,{})
        spec = read('lab/sensors.json')
        spec['sensors']['adc']['channel'] = 1
        with self.assertRaisesRegex(ValueError,'PA1.*占用'):
            compile_plan(load_manifest(BASE_DIR/'lab/sensors.manifest.json'),spec,{})
        with self.assertRaisesRegex(ValueError,'hseHz'):
            compile_plan(load_manifest(BASE_DIR/'bare.json'),read('scenarios/button.json')|dict(hseHz=8000000),{})

    def test_flash_boundary(self):
        for a in (FLASH-1, FLASH+65536):
            with self.assertRaises(Incomplete):
                flash_data({a:0})
        self.assertEqual(flash_data({FLASH+65535:42})[-2:], b'\xff*')


class CoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = ArmEngine()
        try:
            cls.engine.identify()
        except OSError as exc:
            raise unittest.SkipTest(str(exc)) from exc

    def test_firmware_exception_and_invalid_memory(self):
        # UDF, or LDR r0, literal; LDR r1, [r0]; B .; NOP; .word address
        _,_,plan = case()
        for address in (None,SRAM+20480,FLASH+65536,0x40002000):
            code = b'\x00\xde' if address is None else b'\x01\x48\x01\x68\xfe\xe7\x00\xbf'+struct.pack('<I',address)
            data = struct.pack('<II', SRAM+20480,FLASH+9)+code
            plan.image = dict(enumerate(data, FLASH))
            with self.subTest(address=address), self.assertRaisesRegex(Incomplete,'异常停机|未建模 MMIO'):
                self.engine.capture(plan,None,{})

    def test_byte_and_halfword_gpio_stores_preserve_other_pins(self):
        import unicorn as u
        from unicorn import arm_const
        _,_,plan = case()
        m = Machine(plan,u,arm_const)
        m.time.write(RCC+24,4)
        m._mmio(m.uc, 1, BASE+12, 2, 0xff01, 1)
        m._mmio(m.uc, 1, BASE+12, 1, 0x3a, 1)
        self.assertEqual(m.gpio.read(BASE+12), 0xff3a)

    def test_unconfirmed_input_cannot_pass(self):
        spec,mapping,plan = case()
        events = self.engine.capture(plan,None,{})
        self.assertEqual(review(spec,mapping,plan,events)['status'],'pass')
        missing = [e for e in events if not (e['kind']=='gpio' and e['pin']=='PA0' and e['atUs']==24000)]
        self.assertEqual(review(spec,mapping,plan,missing)['status'],'untested')
        for k,v in [('requestedUs',200),('index',1),('pin','PB0')]:
            bad = deepcopy(events)
            next(e for e in bad if e['kind']=='input')[k] = v
            with self.assertRaisesRegex(Incomplete,'动作'):
                review(spec,mapping,plan,bad)

    def test_gpio_high_bits_and_floating_release(self):
        spec,mapping,plan = case(scenario='scenarios/multiple.json')
        events = self.engine.capture(plan,None,{})
        self.assertEqual(review(spec,mapping,plan,events)['status'],'pass')
        plan.pulls.clear()
        events = self.engine.capture(plan,None,{})
        self.assertEqual(review(spec,mapping,plan,events)['status'],'untested')

    def test_clock_counter_and_interrupt_independent_evidence(self):
        spec,mapping,plan = case('pll.manifest.json','scenarios/pll.json')
        events = self.engine.capture(plan,None,{})
        self.assertEqual(review(spec,mapping,plan,events)['status'],'pass')
        for kind,index,status in [('irq',10,'fail'),('systick',8,'untested'),('overflow',9,'untested')]:
            result = review(spec,mapping,plan,[r for r in events if r['kind']!=kind])
            self.assertEqual(result['results'][index]['status'], status)
        for kind,field,value in [('clock','cr',0),('timer','ccr',750)]:
            changed = deepcopy(events)
            next(r for r in reversed(changed) if r['kind']==kind)[field] = value
            self.assertEqual(review(spec,mapping,plan,changed)['status'],'fail')

    def test_missing_matrix_read(self):
        spec,mapping,plan = case('lab/digital.manifest.json','lab/digital.json')
        events = self.engine.capture(plan,None,{})
        result = review(spec,mapping,plan,events)
        self.assertTrue(result['inputs'][1]['readUs'] > result['inputs'][1]['atUs'])
        no_read = [r for r in events if not (r['kind']=='idr' and r['port']=='PB')]
        self.assertEqual(review(spec,mapping,plan,no_read)['status'],'untested')

    def test_invalid_reset_truncation_and_ram_replacement(self):
        _,_,plan = case('lab/bus.manifest.json','lab/bus.json')
        events = self.engine.capture(plan,None,{})
        validate(events,plan)
        for kind,field in [('reset','sp'),('reset','pc'),('end','pc'),('ram','value'),('end','atUs')]:
            bad = deepcopy(events)
            next(e for e in bad if e['kind']==kind)[field] += 1
            with self.subTest(kind=kind,field=field), self.assertRaises(Incomplete):
                validate(bad,plan)
        for kind in ('reset','end','store','ram'):
            with self.assertRaises(Incomplete):
                validate([e for e in events if e['kind']!=kind],plan)

    def test_replay_no_engine_and_wrong_binding(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            args = SimpleNamespace(manifest=BASE_DIR/'bare.json',scenario=BASE_DIR/'scenarios/button.json',
                                   output=base/'run',hex=None,electrical=None,replay=None,sim=None)
            first = simulate(args)
            self.assertEqual(first['exitCode'],0)
            args.replay = args.output
            args.output = base/'review'
            with patch.object(ArmEngine,'identify',side_effect=AssertionError):
                replay = simulate(args)
            self.assertEqual(first['evaluation'],replay['evaluation'])
            self.assertEqual(replay['checks']['execution'],'untested')
            args.output = base/'different'
            args.scenario = BASE_DIR/'scenarios/idle.json'
            self.assertEqual(simulate(args)['exitCode'],3)
            args.scenario = BASE_DIR/'scenarios/button.json'
            trace = args.replay/'trace.jsonl'
            trace.write_bytes(b'\n'.join(trace.read_bytes().splitlines()[:-1])+b'\n')
            args.output = base/'bad'
            self.assertIn('摘要',simulate(args)['reason'])
            first['traceSha256'] = sha(trace.read_bytes())
            save(args.replay/'simulate.report.json',first)
            args.output = base/'short'
            self.assertIn('提前',simulate(args)['reason'])


if __name__ == '__main__':
    unittest.main()
