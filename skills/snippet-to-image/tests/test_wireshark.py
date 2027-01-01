import json
import tempfile
import unittest
from pathlib import Path

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def configure(request):
    plan = next(make_plans(request))
    return plan.spec.template.configure(plan)


def scene(*args):
    argv = ['--app', 'wireshark', *args, '--output', 'unused.png']
    return configure(next(read_requests(argv, make_parser())))


class PacketViews(unittest.TestCase):
    def test_batch_switches_packet_and_opens_collapsed_answer(self):
        requests = manifest_requests(EXAMPLES / 'wireshark.json', make_parser())
        response, query, summary, details, octets = map(configure, requests)
        self.assertEqual(response['frame'], 'workspace')
        self.assertEqual(response['highlight'], [42, 44])
        self.assertEqual(response['bytes'][42:44], [0x4a, 0x72])
        self.assertFalse(next(d for d in response['details'] if d['text'] == 'Answers')['expanded'])
        self.assertEqual(query['highlight'], [54, 67])
        self.assertEqual(bytes(query['bytes'][54:67]), b'\x07example\x03org\x00')
        self.assertEqual([p['no'] for p in query['packets'] if p['selected']], [7])
        self.assertEqual([p['no'] for p in summary['packets'] if p['selected']], [18])
        self.assertTrue(next(d for d in details['details'] if d['text'] == 'Answers')['expanded'])
        self.assertEqual([d['text'] for d in details['details'] if d['selected']], ['Address: 203.0.113.8'])
        self.assertEqual(octets['highlight'], [83, 87])
        self.assertEqual(octets['bytes'][83:], [203, 0, 113, 8])
        self.assertEqual(octets['width'], 760)

    def test_export_uses_header_and_preserves_text(self):
        for sep in (',', '\t'):
            raw = '\ufeff' + sep.join(['Protocol', 'Info', 'Destination', 'Source', 'No.', 'Time', 'Length'])
            raw += '\r\n' + sep.join(['TCP', '"响应, 数据"', 'b', 'a', '37', '0.120000', '77'])
            data = scene('--view', 'list', '--text', raw)
            self.assertEqual(data['frame'], 'none')
            self.assertEqual((data['displayed'], data['total']), (1, 37))
            self.assertEqual(data['packets'][0], dict(no=37, source='a', destination='b', time='0.120000',
                             protocol='TCP', length=77, info='响应, 数据', marker='', color='tcp', selected=True))

    def test_missing_panes_and_literal_bytes(self):
        data = scene('--text', '[{"no":55,"info":"only summary"}]')
        self.assertEqual((data['details'], data['bytes'], data['highlight']), ([], [], None))
        data = scene('--view', 'bytes', '--text', 'AB:cd:00\n7f 41')
        self.assertEqual(data['bytes'], [171, 205, 0, 127, 65])
        data = scene('--view', 'details', '--text', '[{"details":["摘要",{"field":"x","text":"值"}]}]',
                     '--packet-field', 'x')
        self.assertIsNone(data['highlight'])
        self.assertEqual(data['status'], '值 (x)')

    def test_batch_inherits_selection_only_for_same_packet_and_input(self):
        defaults = dict(preset='wireshark', input=str(EXAMPLES / 'wireshark/dns.json'),
                        packet_number=8, packet_field='dns.a')
        items = [dict(output='a.png'), dict(output='b.png', packet_number=7),
                 dict(output='c.png', view='list', input=str(EXAMPLES / 'wireshark/summary.csv')),
                 dict(output='d.png', preset='cmd', text='abc')]
        with tempfile.TemporaryDirectory() as folder:
            manifest = Path(folder) / 'demo.json'
            manifest.write_text(json.dumps(dict(version=2, defaults=defaults, items=items)), encoding='utf-8')
            first, other, csv, cmd = manifest_requests(manifest, make_parser())
            self.assertEqual(configure(first)['highlight'], [83, 87])
            self.assertEqual(configure(other)['highlight'], [42, 44])
            self.assertTrue(configure(csv)['packets'][0]['selected'])
            self.assertIsNone(cmd.packet_number)
            self.assertIsNone(cmd.packet_field)

    def test_reject_bad_selection_and_byte_ranges(self):
        for record, error in [({'no': 0}, 'positive no'), ({'no': True}, 'requires int'),
                              ({'length': 1, 'bytes': '0001'}, 'byte count'), ({'bytes': 'ABC'}, 'hex pairs'),
                              ({'field': 'missing'}, 'not found'), ({'details': [{'text': 'a', 'length': 1}]}, 'range'),
                              ({'details': [{'text': 'a', 'offset': 1, 'length': 1}], 'bytes': 'aa'}, 'range'),
                              ({'field': 'f', 'details': [{'text': 'a', 'field': 'f'}] * 2}, 'ambiguous')]:
            with self.subTest(record=record), self.assertRaisesRegex(ValueError, error):
                scene('--text', json.dumps([record]))

    def test_reject_incompatible_input(self):
        for args, error in [(('--input', 'example.pcapng'), 'binary capture'),
                            (('--view', 'list', '--text', 'foo,bar'), 'headers'),
                            (('--text', '[{}, {"no":1}]'), 'duplicate'),
                            (('--text', '[{}]', '--packet-number', '9'), 'not in'),
                            (('--text', '{"packets":[{"no":9}],"total":1}'), 'counts'),
                            (('--view', 'details', '--text', '[{}]'), 'no details'),
                            (('--view', 'bytes', '--text', '[{}]'), 'no bytes'),
                            (('--view', 'list', '--text', '[{}]', '--packet-field', 'a'), 'not supported'),
                            (('--ansi', '--text', 'x'), 'literal'), (('--ui-os', 'linux', '--text', 'x'), 'windows')]:
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, error):
                scene(*args)
