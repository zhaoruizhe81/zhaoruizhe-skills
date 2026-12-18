"""离线构造抓包，核对时间戳、隧道边界与命令行输出。"""

import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import unwrap_pcap


def classic(endian, magic, fraction, packet):
    header = struct.pack(endian + 'IHHIIII', magic, 2, 4, 0, 0, 65535, 1)
    return header + struct.pack(endian + 'IIII', 123, fraction, len(packet), len(packet)) + packet


def block(kind, body, endian='<'):
    size = len(body) + 12
    return struct.pack(endian + 'II', kind, size) + body + struct.pack(endian + 'I', size)


def section(endian='<'):
    return block(0x0A0D0D0A, struct.pack(endian + 'IHHq', 0x1A2B3C4D, 1, 0, -1), endian)


def interface(options=b'', endian='<'):
    return block(1, struct.pack(endian + 'HHI', 1, 0, 65535) + options, endian)


def enhanced(ticks, packet, iface=0, endian='<'):
    header = struct.pack(endian + 'IIIII', iface, ticks >> 32, ticks & 0xffffffff,
                         len(packet), len(packet))
    return block(6, header + packet + bytes(-len(packet) % 4), endian)


def udp(payload, ports=(10000, 54321), tags=(), options=b'', fragment=0):
    eth = bytes.fromhex('ffffffffffff001122334455')
    eth += b''.join(struct.pack('!HH', tag, 10) for tag in tags) + b'\x08\x00'
    datagram = struct.pack('!HHHH', *ports, 8 + len(payload), 0) + payload
    ip = struct.pack('!BBHHHBBHII', 0x45 + len(options) // 4, 0,
                     20 + len(options) + len(datagram), 0, fragment, 64, 17, 0,
                     0xc0000201, 0xc0000202)
    return eth + ip + options + datagram


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name) / 'raw.pcap'
        self.out = Path(tmp.name) / 'out'

    def read(self, data):
        self.raw.write_bytes(data)
        return unwrap_pcap.read_pcap(self.raw)

    def cli(self, *args):
        return subprocess.run([sys.executable, unwrap_pcap.__file__, *args],
                              text=True, capture_output=True, timeout=10)

    def test_classic_both_byte_orders_and_resolutions(self):
        for endian in '<>':
            for magic, fraction in [(0xa1b2c3d4, 999999), (0xa1b23c4d, 999999999)]:
                with self.subTest(endian=endian, magic=magic):
                    self.assertEqual(self.read(classic(endian, magic, fraction, b'abc')),
                                     [(123, 999999, b'abc')])

    def test_interface_clocks_and_section_reset(self):
        nano = struct.pack('<HHB3x', 9, 1, 9)
        binary = struct.pack('<HHB3xHHq', 9, 1, 0x8a, 14, 8, -5)
        data = (section() + interface(nano) + interface(binary) + interface()
                + enhanced(1_700_000_000_123_456_999, b'a')
                + enhanced(10 * 1024 + 1, b'bb', 1)
                + enhanced(1_700_000_001_234_567, b'ccc', 2)
                + enhanced(1_700_000_001_000_000_001, b'dddd')
                + section('>') + interface(struct.pack('>HHB3x', 9, 1, 3), '>')
                + enhanced(5_000_000_001, b'e', endian='>'))
        self.assertEqual(self.read(data), [(1700000000, 123456, b'a'), (5, 976, b'bb'),
                                           (1700000001, 234567, b'ccc'), (1700000001, 0, b'dddd'),
                                           (5000000, 1000, b'e')])

    def test_malformed_records_never_return_partial_results(self):
        pcap = classic('<', 0xa1b2c3d4, 1, b'abc')
        ng = section() + interface()
        packet = enhanced(1, b'abc')
        for data in (b'', pcap[:23], b'????' + pcap[4:], pcap[:-1], pcap + b'x',
                     section()[:10], section()[:8] + bytes(4) + section()[12:],
                     ng + block(1, b''), ng + block(6, b''), ng + packet[:-1],
                     ng + packet[:-4] + bytes(4), ng + packet + b'x',
                     ng + block(6, struct.pack('<IIIII', 0, 0, 1, 5, 5) + b'abcd'),
                     ng + block(6, packet[8:-4] + struct.pack('<HH', 1, 100)),
                     ng + enhanced(1, b'abc', 1), ng + section() + packet,
                     section() + interface(struct.pack('<HH', 9, 1))):
            with self.subTest(size=len(data), tail=data[-10:]), self.assertRaises(SystemExit):
                self.read(data)

    def test_valid_snapshot_truncation_keeps_captured_bytes_only(self):
        pcap = classic('<', 0xa1b2c3d4, 456, b'abc')
        pcap = pcap[:36] + struct.pack('<I', 100) + b'abc'
        epb = struct.pack('<IIIII', 0, 0, 123000456, 3, 100) + b'abc\x00'
        comment = struct.pack('<HH', 1, 4) + b'test' + bytes(4)
        ng = section() + interface() + block(6, epb + comment)
        for data in (pcap, ng):
            self.assertEqual(self.read(data), [(123, 456, b'abc')])

    def test_cli_bad_input_and_usage(self):
        self.raw.write_bytes(section() + interface() + enhanced(1, b'abc')[:-1])
        failed = self.cli(self.raw, self.out)
        self.assertEqual(failed.returncode, 1)
        self.assertIn('pcapng', failed.stderr)
        self.assertNotIn('Traceback', failed.stderr)
        self.assertFalse(list(self.out.glob('*.pcap')))
        self.assertEqual(self.cli().returncode, 2)

    def test_cli_vlan_ip_options_padding_and_dedup_across_seconds(self):
        bootp = bytes(4) + bytes.fromhex('12345678') + bytes(228) + bytes.fromhex('63825363')
        inner = udp(bootp + b'\x00\x35\x01\x01\xff', (68, 67), (0x88a8, 0x8100))
        outer = udp(inner, tags=(0x8100,), options=b'\x01\x01\x00\x00')
        ticks = 1_700_000_000_999_998
        self.raw.write_bytes(section() + interface() + enhanced(ticks, outer + b'pad')
                             + enhanced(ticks + 1, udp(inner)) + enhanced(ticks + 2, outer))
        topo = self.raw.with_suffix('.topo')
        topo.write_text('<dev name="R1" system_mac="00-11-22-33-44-55"/>')
        result = self.cli(self.raw, self.out, topo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('unique frames=2', result.stdout)
        self.assertIn('DISCOVER', result.stdout)
        self.assertIn('via=R1', result.stdout)
        output = (self.out / 'dhcp.pcap').read_bytes()
        self.assertEqual(output[:4], b'\xd4\xc3\xb2\xa1')
        self.assertEqual(output[24:], b''.join(
            struct.pack('<IIII', sec, usec, len(inner), len(inner)) + inner
            for sec, usec in [(1700000000, 999998), (1700000001, 0)]))

    def test_cli_skips_fragmented_or_short_udp_and_bounds_dhcp_options(self):
        inner = udp(bytes(236) + bytes.fromhex('638253633501'), (67, 68))
        packets = [udp(inner, fragment=1), udp(inner, fragment=0x2000), udp(inner)[:-1],
                   udp(inner)[:38] + b'\xff\xff' + udp(inner)[40:], udp(inner)]
        self.raw.write_bytes(section() + interface() + b''.join(
            enhanced(i * 1_000_000, p) for i, p in enumerate(packets)))
        result = self.cli(self.raw, self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('unique frames=1', result.stdout)
        self.assertEqual(unwrap_pcap.read_pcap(self.out / 'dhcp.pcap'), [(4, 0, inner)])

    def test_cli_filters_host_udp_before_counting_or_dedup(self):
        inner = udp(b'valid', (68, 67))
        packets = [udp(inner, (137, 137)), udp(bytes(40), (5353, 5353)),
                   udp(b'short', (54321, 5355)), udp(bytes(24), (9999, 10010)),
                   udp(inner, (10000, 54321)), udp(b'ping', (54321, 10009))]
        self.raw.write_bytes(section() + interface() + b''.join(
            enhanced(i, p) for i, p in enumerate(packets)))
        result = self.cli(self.raw, self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('raw packets=6 heartbeat=1 unique frames=1', result.stdout)
        self.assertIn('192.0.2.1:10000', result.stdout)
        self.assertIn('192.0.2.2:10009', result.stdout)
        self.assertEqual(result.stdout.count(' n='), 2)
        self.assertFalse((self.out / 'other.pcap').exists())
        self.assertEqual(unwrap_pcap.read_pcap(self.out / 'dhcp.pcap'), [(0, 4, inner)])

    def test_cli_uses_vm_direction_on_both_copies_before_dedup(self):
        src = bytes.fromhex('001122334455')
        dst = bytes.fromhex('0066778899aa')
        inner = dst + src + udp(b'hello')[12:]
        self.raw.write_bytes(section() + interface() + enhanced(1, udp(inner))
                             + enhanced(2, udp(inner, (54321, 10009)))
                             + enhanced(3, udp(udp(b'broadcast'), (54321, 10008))))
        topo = self.raw.with_suffix('.topo')
        topo.write_text('<dev name="AR1" system_mac="00-11-22-33-44-55"/>'
                        '<dev name="AR2" settings="-eth 00:66:77:88:99:AA"/>')
        result = self.cli(self.raw, self.out, topo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('unique frames=2', result.stdout)
        self.assertRegex(result.stdout, r'192\.0\.2\.1:10000\s+n=\s*1\s+AR1\s')
        self.assertRegex(result.stdout, r'192\.0\.2\.2:10009\s+n=\s*1\s+AR2\s')
        self.assertRegex(result.stdout, r'192\.0\.2\.2:10008\s+n=\s*1\s+\?\s')

    def test_cli_reports_sorted_candidates_for_ambiguous_vm(self):
        inner = udp(bytes(240), (68, 67))
        other = inner[:6] + bytes.fromhex('0066778899aa') + inner[12:]
        self.raw.write_bytes(section() + interface() + enhanced(1, udp(inner))
                             + enhanced(2, udp(other)))
        topo = self.raw.with_suffix('.topo')
        topo.write_text('<dev name="R3" system_mac="00-11-22-33-44-55"/>'
                        '<dev name="R2" settings="-simpc_mac 00:11:22:33:44:55"/>'
                        '<dev name="R1" system_mac="00-66-77-88-99-AA"/>')
        result = self.cli(self.raw, self.out, topo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('候选[R1, R2, R3]', result.stdout)
        self.assertEqual(result.stdout.count('via=候选[R1, R2, R3]'), 2)
