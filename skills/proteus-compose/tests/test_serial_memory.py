"""J3 · 原生采集复判及独立产生的数字总线反例。"""

from pathlib import Path
import unittest

from proteus_compose.digital_wave import read_vcd
from proteus_compose.serial_memory import decode_i2c, review_memory


ROOT = Path(__file__).resolve().parents[1]
EMPTY = b'\xff' * 8
# 校验字节由七字节异或 FF000000000000、左移八位后对 0x107 多项式长除得到。
ZERO = bytes.fromhex('a501000000005a6d')
POS = bytes.fromhex('a502015900005a2e')  # 1 圈 + 89°
NEG = bytes.fromhex('a503fe6401005a02')  # -2 圈 + 356°
CLEAR = bytes.fromhex('c103000000005aae')
LAST = bytes.fromhex('a5ff015900005ad3')
WRAP = bytes.fromhex('a500fe6401005a79')


class Bus:
    def __init__(self):
        self.now = 0
        self.signals = {'SCL': [[0, '1']], 'SDA': [[0, '1']]}

    def set(self, line, value, delay=5_000_000):
        self.now += delay
        edges = self.signals[line]
        if edges[-1][1] != str(value):
            edges.append([self.now, str(value)])

    def transfer(self, data, nack=(), stop=True):
        self.set('SDA', 1)
        self.set('SCL', 1)
        self.set('SDA', 0)
        self.set('SCL', 0)
        for i, value in enumerate(data):
            for bit in f'{value:08b}' + ('1' if i in nack else '0'):
                self.set('SDA', bit)
                self.set('SCL', 1)
                self.set('SCL', 0)
        if stop:
            self.set('SDA', 0)
            self.set('SCL', 1)
            self.set('SDA', 1)

    def read(self, address, page):
        self.transfer([0xa0, address], stop=False)
        self.transfer([0xa1, *page], nack=[8])

    def boot(self, a=EMPTY, b=EMPTY):
        self.read(0, a)
        self.read(8, b)

    def write(self, address, page, *, polls=(False, True), readback=None):
        self.transfer([0xa0, address, *page])
        for ack in polls:
            self.transfer([0xa0], nack=[] if ack else [0])
        self.read(address, page if readback is None else readback)


class DecodeTests(unittest.TestCase):
    def test_original_cold_start(self):
        path = ROOT / 'build/stm32f401/joint-servo/capture/wave.vcd'
        channels = read_vcd(path.read_text(encoding='utf-8'))[0]
        frames = decode_i2c(channels['SCL'], channels['SDA'])
        self.assertEqual(len(frames), 4)
        for pointer, read, address in [(frames[0], frames[1], 0), (frames[2], frames[3], 8)]:
            self.assertEqual(pointer['bytes'], [0xa0, address])
            self.assertEqual(pointer['acks'], [True, True])
            self.assertFalse(pointer['repeated'] or pointer['stop'])
            self.assertEqual(pointer['endPs'], read['startPs'])
            self.assertTrue(read['repeated'] and read['stop'])
            self.assertEqual(read['bytes'], [0xa1] + [255] * 8)
            self.assertEqual(read['acks'], [True] * 8 + [False])
        result = review_memory(channels)
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['startupStop'], dict(atPs=354575699, setupPs=0,
                                                    minimumPs=4_000_000, status='fail'))
        self.assertEqual(result['writes'], [])
        boot, = result['boots']
        self.assertEqual((boot['startPs'], boot['endPs']), (36363575703, 40419825699))
        self.assertIsNone(boot['slot'])
        self.assertFalse(boot['restored'])
        self.assertTrue(all(s['empty'] for s in boot['slots']))

    def test_oled_writes_are_independent_of_eeprom(self):
        path = ROOT / 'build/oled/capture/wave.vcd'
        channels = read_vcd(path.read_text(encoding='utf-8'))[0]
        frames = decode_i2c(channels['SCL'], channels['SDA'])
        self.assertEqual((len(frames), sum(len(f['bytes']) for f in frames)), (24, 1515))
        self.assertTrue(all(f['stop'] and not f['repeated'] and not f['errors'] and
                            all(f['acks']) and f['bytes'][0] == 0x78 for f in frames))
        self.assertEqual(frames[-1]['bytes'], [0x78, 0, 0xaf])

    def test_startup_stop_setup_and_release_order(self):
        for delay, status in [(3_999_999, 'fail'), (4_000_000, 'pass'), (None, 'absent')]:
            with self.subTest(delay=delay):
                bus = Bus()
                bus.set('SCL', 0)
                bus.set('SDA', 0)
                if delay is None:
                    bus.set('SDA', 1)
                    bus.set('SCL', 1)
                else:
                    bus.set('SCL', 1)
                    bus.set('SDA', 1, delay)
                bus.boot()
                result = review_memory(bus.signals)
                self.assertEqual(result['errors'], [])
                timing = result['startupStop']
                self.assertEqual((timing['status'], timing['setupPs']), (status, delay))

    def test_unknown_sample_coincident_edges_truncated_ack_and_stop(self):
        for fault in ('x', 'z', 'same', 'ninth', 'stop'):
            with self.subTest(fault=fault):
                bus = Bus()
                bus.transfer([0xa0])
                scl, sda = bus.signals.values()
                if fault in ('x', 'z'):
                    sda[2][1] = fault
                elif fault == 'same':
                    sda[2][0] = scl[2][0]
                elif fault == 'ninth':
                    del scl[-3:-1]
                else:
                    sda.pop()
                frame, = decode_i2c(scl, sda)
                self.assertTrue(frame['errors'])
                if fault == 'stop':
                    self.assertFalse(frame['stop'])
                    self.assertIn('STOP', frame['errors'][0])

    def test_random_read_requires_repeated_start_and_final_nack(self):
        for address, stop, nack in [(0xa3, False, [8]), (0xa1, True, [8]),
                                    (0xa1, False, []), (0xa1, False, [7, 8])]:
            with self.subTest(address=address, stop=stop, nack=nack):
                bus = Bus()
                bus.transfer([0xa0, 0], stop=stop)
                bus.transfer([address, *ZERO], nack=nack)
                bus.read(8, POS)
                self.assertIn('随机读', review_memory(bus.signals)['errors'][0])

    def test_orphan_clock_and_truncated_suffix(self):
        bus = Bus()
        bus.boot()
        bus.write(0, ZERO)
        bus.signals['SDA'].pop()
        result = review_memory(bus.signals)
        self.assertIn('STOP', result['errors'][0])
        self.assertEqual(len(result['boots']), 1)
        self.assertEqual(result['writes'], [])
        bus = Bus()
        bus.boot()
        bus.set('SCL', 0)
        bus.set('SCL', 1)
        self.assertIn('START', review_memory(bus.signals)['errors'][0])


class MemoryTests(unittest.TestCase):
    def test_injected_fault_must_survive_both_readbacks(self):
        bad = NEG[:-1] + b'\x03'
        seeds = (POS.hex(), bad.hex())
        for fault in ('none', 'seed', 'readback', 'boot', 'missing boot'):
            with self.subTest(fault=fault):
                bus = Bus()
                bus.write(0, POS)
                bus.write(8, NEG if fault == 'seed' else bad, readback=NEG if fault == 'readback' else None)
                if fault != 'missing boot':
                    bus.boot(POS, NEG if fault == 'boot' else bad)
                self.assertTrue(review_memory(bus.signals)['errors'])
                result = review_memory(bus.signals, seeds=seeds)
                if fault == 'none':
                    self.assertEqual(result['errors'], [])
                    self.assertEqual(result['boots'][0]['position'], 449)
                    self.assertTrue(result['boots'][0]['fallback'])
                else:
                    self.assertTrue(result['errors'])

    def test_verified_save_then_reboot(self):
        bus = Bus()
        bus.boot()
        bus.write(0, ZERO, polls=(True,))
        bus.write(8, POS, polls=(False, False, True))
        bus.boot(ZERO, POS)
        bus.write(0, NEG)
        bus.boot(NEG, POS)
        result = review_memory(bus.signals)
        self.assertEqual(result['errors'], [])
        self.assertEqual([b['position'] for b in result['boots']], [None, 449, -364])
        self.assertEqual([w['slot'] for w in result['writes']], [0, 1, 0])
        self.assertEqual([w['seq'] for w in result['writes']], [1, 2, 3])
        self.assertEqual(result['writes'][1]['polls'], [False, False, True])
        for write in result['writes']:
            self.assertTrue(write['verified'])
            self.assertFalse(write['unchanged'])
            self.assertLess(write['startPs'], write['stopPs'])
            self.assertLess(write['stopPs'], write['readyPs'])
            self.assertLess(write['readyPs'], write['endPs'])

    def test_all_single_bit_errors_fall_back_without_accepting_newer_slot(self):
        for i in range(64):
            with self.subTest(bit=i):
                bad = bytearray(NEG)
                bad[i // 8] ^= 1 << (i % 8)
                bus = Bus()
                bus.boot(bad, POS)
                result = review_memory(bus.signals)
                self.assertEqual(result['errors'], [])
                boot, = result['boots']
                self.assertEqual(boot['badSlots'], [0])
                self.assertIn('crc', boot['slots'][0]['faults'])
                self.assertTrue(boot['fallback'])
                self.assertEqual((boot['slot'], boot['seq'], boot['position']), (1, 2, 449))

    def test_reject_invalid_records_even_with_correct_crc(self):
        for fault, raw in [('degrees', 'a502006801005a98'), ('travel', 'a502030100005aa6'),
                           ('offset', 'a502000000015a03'), ('ppr', 'a50200000000591f'),
                           ('magic', '0002000000005a97')]:
            with self.subTest(fault=fault):
                bus = Bus()
                bus.boot(EMPTY, bytes.fromhex(raw))
                boot, = review_memory(bus.signals)['boots']
                self.assertEqual(boot['slots'][1]['faults'], [fault])
                self.assertIsNone(boot['slot'])
                self.assertFalse(boot['restored'] or boot['fallback'])

    def test_sequence_wrap_in_both_directions(self):
        for target in (0, 1):
            with self.subTest(target=target):
                bus = Bus()
                pages = [LAST, LAST]
                pages[target] = EMPTY
                bus.boot(*pages)
                bus.write(target * 8, WRAP)
                pages[target] = WRAP
                bus.boot(*pages)
                result = review_memory(bus.signals)
                self.assertEqual(result['errors'], [])
                self.assertTrue(result['writes'][0]['wrapped'])
                boot = result['boots'][-1]
                self.assertEqual((boot['slot'], boot['position'], boot['seq']), (target, -364, 0))

    def test_sequence_tie_and_half_range(self):
        for raw, slot in [('a501015900005a55', 1), ('a580015900005a90', 1), ('a581015900005ab9', 0)]:
            with self.subTest(seq=raw[2:4]):
                bus = Bus()
                bus.boot(ZERO, bytes.fromhex(raw))
                boot, = review_memory(bus.signals)['boots']
                self.assertTrue(all(p['valid'] for p in boot['slots']))
                self.assertEqual(boot['slot'], slot)

    def test_clear_blocks_stale_restore_and_continues_sequence(self):
        bus = Bus()
        bus.boot(ZERO, POS)
        bus.write(0, CLEAR)
        bus.boot(CLEAR, POS)
        bus.write(8, bytes.fromhex('a504000000005ae0'))
        result = review_memory(bus.signals)
        self.assertEqual(result['errors'], [])
        boot = result['boots'][-1]
        self.assertTrue(boot['clear'])
        self.assertIsNone(boot['position'])
        self.assertFalse(boot['restored'])
        self.assertEqual(boot['seq'], 3)
        self.assertEqual(result['writes'][-1]['seq'], 4)

    def test_protected_write_reads_old_bytes_and_retry_uses_same_slot(self):
        bus = Bus()
        bus.boot(ZERO, POS)
        bus.write(0, NEG, polls=(True,), readback=ZERO)
        bus.write(0, NEG, polls=(True,), readback=ZERO)
        bus.boot(ZERO, POS)
        result = review_memory(bus.signals)
        self.assertEqual(len(result['errors']), 2)
        self.assertTrue(all('写后回读不符' in e for e in result['errors']))
        self.assertEqual(result['boots'][-1]['position'], 449)
        for write in result['writes']:
            self.assertFalse(write['verified'])
            self.assertTrue(write['changedRequest'])
            self.assertTrue(write['unchanged'])
            self.assertEqual(write['readback']['raw'], ZERO.hex())
            self.assertEqual(write['raw'], NEG.hex())

    def test_changed_but_corrupt_readback_is_not_an_unchanged_page(self):
        bus = Bus()
        bus.boot(ZERO, POS)
        bus.write(0, NEG, readback=NEG[:-1] + b'\0')
        result = review_memory(bus.signals)
        self.assertIn('写后回读不符', result['errors'][0])
        write, = result['writes']
        self.assertFalse(write['verified'] or write['unchanged'])
        self.assertEqual(write['readback']['faults'], ['crc'])

    def test_write_faults(self):
        for fault in ('slot', 'seq', 'crc', 'nack', 'no poll', 'no ack', 'wrong read', 'missing read'):
            with self.subTest(fault=fault):
                bus = Bus()
                bus.boot(ZERO)
                page = {'seq': NEG, 'crc': POS[:-1] + b'\0'}.get(fault, POS)
                bus.transfer([0xa0, 0 if fault == 'slot' else 8, *page], nack=[9] if fault == 'nack' else [])
                if fault != 'no poll':
                    bus.transfer([0xa0], nack=[0] if fault == 'no ack' else [])
                if fault != 'missing read':
                    bus.read(0 if fault == 'wrong read' else 8, page)
                result = review_memory(bus.signals)
                self.assertTrue(result['errors'])
                self.assertEqual(result['writes'], [])

    def test_missing_evidence_or_unexplained_page_change(self):
        self.assertTrue(review_memory({})['errors'])
        bus = Bus()
        bus.read(0, ZERO)
        self.assertTrue(review_memory(bus.signals)['errors'])
        bus.read(8, POS)
        bus.boot(NEG, POS)
        self.assertIn('重启读数', review_memory(bus.signals)['errors'][0])
