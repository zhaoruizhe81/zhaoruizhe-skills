"""手工驱动开漏线、ADC1 寄存器及三种协议的无引擎复判。"""

import json
import unittest
from pathlib import Path

from proteus_compose.arm_sensors import Sensors, evaluate, validate_rule


SCENE = Path(__file__).resolve().parents[1] / 'examples/stm32/lab/sensors.json'
LAB = json.loads(SCENE.read_text(encoding='utf-8'))
INPUTS = LAB['sensors']
ADC, DS, DHT = LAB['expect'][:3]
BASE, CLOCK = 0x40012400, 8000000


class Master:
    """1-Wire 主机使用独立的时隙，逐位读回电平。"""

    def __init__(self, **settings):
        self.model = Sensors({'ds18b20': INPUTS['ds18b20'] | settings})
        self.at = 0

    def pulse(self, low, period):
        at = self.at
        self.model.edge('PA1', 0, at)
        self.model.edge('PA1', None, at + low)
        self.at += period
        return at

    def reset(self):
        at = self.pulse(480, 960)
        return [self.model.drive('PA1', at + 480 + delay) for delay in (29, 30, 70, 149, 150)]

    def write(self, *data):
        for byte in data:
            for i in range(8):
                self.pulse(6 if byte & (1 << i) else 65, 70)

    def read_bit(self):
        return self.model.drive('PA1', self.pulse(3, 70) + 12)

    def scratchpad(self):
        self.reset()
        self.write(0xCC, 0xBE)
        return [sum(self.read_bit() << i for i in range(8)) for _ in range(9)]


def dht(fault='none', start=19000):
    device = Sensors({'dht11': INPUTS['dht11'] | dict(fault=fault)})
    device.edge('PA2', 0, 0)
    device.edge('PA2', 1, start)
    return device


def conversions(config=INPUTS['adc'], channel=0, times=(0, 1000, 2000, 3000)):
    model = Sensors({'adc': config})
    model.write(BASE + 0x34, 4, channel, 0, CLOCK)
    model.write(BASE + 0x10, 4, 5 << (3 * channel), 0, CLOCK)
    model.write(BASE + 8, 4, 0x1E0001, 0, CLOCK)
    for at in times:
        model.write(BASE + 8, 4, 0x5E0001, at, CLOCK)
        model.read(BASE + 0x4C, 2, at + 20, CLOCK)
    return model.events


class SensorTests(unittest.TestCase):
    def check(self, rule, events, status='pass', kind=None):
        times = [e['atUs'] for e in events]
        self.assertEqual(times, sorted(times))
        raw = json.dumps([rule, events], allow_nan=False)
        report = evaluate(*json.loads(raw))
        self.assertEqual(report, json.loads(json.dumps(report, allow_nan=False)))
        self.assertEqual(report['status'], status, report)
        if status == 'fail':
            self.assertEqual(report['firstDifference']['kind'], kind, report)
        else:
            self.assertIsNone(report['firstDifference'])
        if status == 'untested':
            self.assertTrue(report['reason'])
        return report

    def test_configuration_and_unbound_io(self):
        model = Sensors({})
        model.edge('PA1', 0, 0)
        model.edge('PA1', 1, 480)
        self.assertIsNone(model.drive('PA1', 550))
        self.assertIsNone(model.read(0x40013800, 4, 550, CLOCK))
        self.assertFalse(model.write(0x40012800, 4, 1, 550, CLOCK))
        self.assertEqual(model.events, [])
        for rule in (ADC, DS, DHT):
            self.check(rule, [], 'untested')
        invalid = [('ds18b20', dict(temperatureC=23.1)), ('ds18b20', dict(conversionUs=-1)),
                   ('dht11', dict(humidityPct=True)), ('dht11', dict(fault='wrong')),
                   ('dht11', dict(pin='PA1')), ('dht11', dict(pin='PC0')), ('adc', dict(channel=1)),
                   ('adc', dict(vrefMv=0)), ('adc', dict(steps=[dict(atUs=50, mv=0), dict(atUs=40, mv=0)]))]
        for kind, change in invalid:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '/sensors/'):
                Sensors(INPUTS | {kind: INPUTS[kind] | change})

    def test_rule_validation_before_capture(self):
        for rule in (ADC, DS, DHT):
            validate_rule(rule, '/expect/0')
        for rule in (ADC | dict(samples=[]), ADC | dict(tolerance=True), ADC | dict(vrefMv=0),
                     ADC | dict(samples=[ADC['samples'][0] | dict(untilUs=0)]),
                     DS | dict(fault='absent'), DS | dict(conversionUs=0), DHT | dict(humidityPct=101)):
            with self.subTest(rule=rule), self.assertRaisesRegex(ValueError, '/expect/0/'):
                validate_rule(rule, '/expect/0')
            self.check(rule, [], 'fail', 'rule')

    def test_onewire_presence_conversion_crc_and_negative_temperature(self):
        boot = Master().scratchpad()
        self.assertEqual(boot, [0x50, 0x05, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10, 0x1C])
        for celsius, pair in ((23.5, [0x78, 1]), (-10.125, [0x5E, 0xFF])):
            master = Master(temperatureC=celsius)
            self.assertEqual(master.reset(), [1, 0, 0, 0, 1])
            master.write(0xCC, 0x44)
            self.assertEqual(master.read_bit(), 0)
            master.at += 750000
            self.assertEqual(master.read_bit(), 1)
            data = master.scratchpad()
            self.assertEqual(data[:2], pair)
            if celsius == 23.5:
                self.assertEqual(data[8], 0x6A)
            actual = self.check(DS | dict(temperatureC=celsius), master.model.events)['actual']
            self.assertEqual(actual['scratchpad'], data)
            self.assertEqual(actual['commands'], [0xCC, 0x44, 0xCC, 0xBE])
            self.assertEqual(actual['polls'], 2)

    def test_onewire_absence_timeout_bad_bytes_and_truncation(self):
        master = Master(fault='absent')
        self.assertEqual(master.reset(), [1] * 5)
        self.check(DS, master.model.events, 'fail', 'absent')
        master = Master(fault='timeout')
        master.reset()
        master.write(0xCC, 0x44)
        master.at += 750000
        self.assertEqual(master.read_bit(), 0)
        self.check(DS, master.model.events, 'fail', 'timeout')
        master = Master(fault='badChecksum')
        master.reset()
        master.write(0xCC, 0x44)
        master.at += 750000
        master.read_bit()
        self.assertEqual(master.scratchpad()[-1], 0x6B)
        rows = master.model.events
        self.check(DS, rows, 'fail', 'crc')
        self.check(DS, rows[:-1], 'untested')
        self.check(DS, rows[:-1] + [rows[-1] | dict(level=None)], 'untested')
        for index, change, kind in ((0, dict(lowUs=479), 'resetLowUs'), (1, dict(lowUs=250), 'presenceLowUs'),
                                    (2, dict(lowUs=19), 'writeLowUs'), (2, dict(lowUs=6), 'slotStartUs'),
                                    (2, dict(lowUs=6, atUs=966), 'command')):
            copy = [r.copy() for r in rows]
            copy[index].update(change)
            self.check(DS, copy, 'fail', kind)

    def test_dht_response_edges_and_wire_bytes(self):
        model = dht()
        self.assertEqual(len(model.events), 1)
        self.assertEqual([model.drive('PA2', 19000 + t) for t in (29, 30, 109, 110, 189, 190)],
                         [1, 0, 0, 1, 1, 0])
        self.check(DHT, model.events, 'untested')
        at = 19190
        for byte in [61, 0, 24, 0, 85]:
            for i in range(7, -1, -1):
                bit = (byte >> i) & 1
                self.assertEqual(model.drive('PA2', at + 49), 0)
                self.assertEqual(model.drive('PA2', at + 50), 1)
                self.assertEqual(model.drive('PA2', at + 90), bit)
                at += 120 if bit else 76
        self.assertEqual(model.drive('PA2', at + 50), 1)
        rows = model.events
        self.assertEqual(self.check(DHT, rows)['actual']['frame'], [61, 0, 24, 0, 85])
        self.check(DHT, rows[:-1], 'untested')
        self.check(DHT | dict(humidityPct=62), rows, 'fail', 'humidityPct')
        rows[5]['atUs'] += 14
        diff = self.check(DHT, rows, 'fail', 'bitHighUs')['firstDifference']
        self.assertEqual((diff['bit'], diff['actual']), (0, 40))

    def test_dht_faults_and_short_start(self):
        for fault, reason in (('absent', 'absent'), ('timeout', 'timeout'), ('badChecksum', 'checksum')):
            model = dht(fault)
            self.assertEqual(model.drive('PA2', 19100), int(fault == 'absent'))
            self.assertEqual(model.drive('PA2', 24500), int(fault != 'timeout'))
            self.check(DHT, model.events, 'fail', reason)
        model = dht(start=17999)
        self.assertEqual(model.drive('PA2', 18069), 1)
        self.check(DHT, model.events, 'fail', 'startLowUs')

    def test_adc_zero_midpoint_near_full_step_and_tolerance(self):
        rows = conversions()
        samples = self.check(ADC, rows)['actual']['samples']
        self.assertEqual([s['sampleUs'] for s in samples], [14, 1014, 2014, 3014])
        self.assertEqual([s['value'] for s in samples], [0, 2048, 4094, 1024])
        rows[3]['value'] = 2047
        self.check(ADC, rows)
        rows[3]['value'] = 2046
        diff = self.check(ADC, rows, 'fail', 'value')['firstDifference']
        self.assertEqual(diff['index'], 1)

    def test_adc_sampling_window_clock_and_data_register(self):
        for hz, capture, ready in ((8000000, 14, 17), (4000000, 28, 34)):
            steps = [dict(atUs=0, mv=0), dict(atUs=capture, mv=3300), dict(atUs=capture + 1, mv=825)]
            model = Sensors({'adc': INPUTS['adc'] | dict(steps=steps)})
            model.write(BASE + 0x10, 4, 5, 0, hz)
            model.write(BASE + 8, 4, 1, 0, hz)
            self.assertEqual(model.events, [])
            model.write(BASE + 8, 4, 1, 0, hz)
            self.assertEqual(model.read(BASE, 4, ready - 1, hz) & 2, 0)
            self.assertEqual(model.read(BASE, 4, ready, hz) & 2, 2)
            self.assertEqual(model.read(BASE + 0x4C, 4, ready + 1, hz), 4095)
            self.assertEqual(model.read(BASE, 4, ready + 1, hz) & 2, 0)
            self.assertEqual(model.read(BASE + 0x4C, 2, ready + 1, hz), 4095)
            self.assertEqual(len(model.events), 2)
            self.assertEqual(model.events[-1]['sampleUs'], capture)

    def test_adc_wrong_channel_reference_time_and_missing_evidence(self):
        self.check(ADC, conversions(channel=2), 'fail', 'channel')
        self.check(ADC, conversions(INPUTS['adc'] | dict(channel=2)), 'fail', 'channel')
        self.check(ADC, conversions(INPUTS['adc'] | dict(vrefMv=3400)), 'fail', 'vrefMv')
        self.check(ADC, conversions(times=[0, 100]), 'fail', 'sampleUs')
        rows = conversions()
        self.check(ADC | dict(bits=10), rows, 'fail', 'bits')
        missing = self.check(ADC, rows[:-1], 'untested')
        self.assertIn('missingSample', missing['reason'])
        self.check(ADC, rows[1:], 'untested')
        self.check(ADC, rows[:3] + rows[4:], 'untested')


class FirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from proteus_compose.arm_backend import ArmEngine, ArmPlan
        from proteus_compose.arm_image import load_arm_image
        cls.engine, cls.plan = ArmEngine(), ArmPlan
        try:
            cls.engine.identify()
        except OSError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        cls.image = load_arm_image(SCENE.with_suffix('.hex').read_bytes(), '.hex')

    def test_real_hex_and_independent_faults(self):
        variants = [(None, None, None, 0)]
        for device in ('ds18b20', 'dht11'):
            variants.extend([(device, 'absent', 'absent', 1), (device, 'timeout', 'timeout', 2),
                             (device, 'badChecksum', 'crc' if device == 'ds18b20' else 'checksum', 3)])
        for device, fault, kind, code in variants:
            with self.subTest(device=device, fault=fault):
                settings = INPUTS.copy()
                expected = [0, 2048, 4094, 1024, 376, 0, 24, 61, 0, 0xA55A]
                if device:
                    settings[device] = settings[device] | dict(fault=fault)
                    if device == 'ds18b20':
                        expected[4:6] = [32768, code]
                    else:
                        expected[6:9] = [32768, 32768, code]
                watch = [0x20000100 + 4 * i for i in range(10)]
                plan = self.plan(self.image, LAB['durationMs'], 0, {'PA0', 'PA1', 'PA2'},
                                 {}, [], None, {}, settings, watch)
                rows = self.engine.capture(plan, None, {})
                for rule in (ADC, DS, DHT):
                    result = evaluate(rule, rows)
                    if rule['type'] == device:
                        self.assertEqual(result['status'], 'fail', result)
                        self.assertEqual(result['firstDifference']['kind'], kind, result)
                    else:
                        self.assertEqual(result['status'], 'pass', result)
                ram = [e['value'] for e in rows if e['kind'] == 'ram' and e['written']]
                self.assertEqual(ram, expected)
                if device is None:
                    self.assertEqual(ram, [r['value'] for r in LAB['expect'][3:]])
