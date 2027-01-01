import json
from pathlib import Path
import unittest

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.content.ensp import pc_config, snapshot, topology
from scripts.core.plan import make_plans
from scripts.core.request import Request


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def configure(request):
    plan = next(make_plans(request))
    return plan.spec.template.configure(plan)


def config(*args):
    argv = ['--app', 'ensp', *args, '--output', 'unused.png']
    return configure(next(read_requests(argv, make_parser())))


class EnspTest(unittest.TestCase):
    def test_manifest_and_native_equivalence(self):
        requests = manifest_requests(EXAMPLES / 'ensp.json', make_parser())
        items = [configure(request) for request in requests]
        self.assertEqual([row['view'] for row in items], ['topology'] * 3 + ['config'] * 2 +
                         ['terminal', 'terminal', 'console', 'client'])
        plan, ports, native = items[:3]
        self.assertEqual((plan['frame'], plan['width'], plan['locale']), ('workspace', 1230, 'zh-CN'))
        self.assertEqual((ports['palette'], ports['showPorts'], native['selected']), ('orange', True, 'AR1'))
        self.assertEqual(plan['devices'], native['devices'])
        self.assertEqual([dict(link, status='unknown') for link in plan['links']], native['links'])
        self.assertEqual(len(native['links']), 8)
        self.assertEqual([link['sourcePort'] for link in native['links'][:2]], ['GE0/0/0', 'GE0/0/1'])
        self.assertEqual(native['links'][1]['targetPort'], 'GE0/0/1')  # S3700, flat index 22
        self.assertEqual(native['links'][4]['targetPort'], 'Ethernet0/0/0')
        self.assertEqual(native['links'][5]['targetPort'], 'Ethernet0/0/1')
        self.assertNotIn('simpc', json.dumps(native))
        self.assertNotIn('network', native['devices'][3])
        self.assertTrue(items[-1]['client']['download'])

    def test_native_and_cidr_address_fields(self):
        for ext in ('json', 'topo'):
            args = ('--view', 'config', '--input', str(EXAMPLES / 'ensp' / ('campus.' + ext)))
            data = config(*args, '--node', 'PC1')['network']
            self.assertEqual((data['ip'], data['mask'], data['gateway'], data['dns1']),
                             ('192.168.10.11', '255.255.255.0', '192.168.10.1', '192.168.20.53'))
            self.assertEqual((data['ipv6'], data['prefix'], data['gatewayv6']),
                             ('2001:db8:10::11', '64', '2001:db8:10::1'))
            self.assertFalse(data['dhcp'])
            self.assertTrue(config(*args, '--node', 'PC2')['network']['dhcp'])
            for selection in ((), ('--node', 'AR1'), ('--node', 'missing')):
                with self.assertRaisesRegex(ValueError, '--node'):
                    config(*args, *selection)

    def test_single_terminal_and_custom_icon(self):
        data = {'devices': [{'name': 'A', 'model': 'FutureAP', 'kind': 'ap'},
                            {'name': 'B', 'model': 'STA', 'terminal': {'ip': '192.0.2.9/30'}}]}
        self.assertEqual(pc_config(data, None)['network']['mask'], '255.255.255.252')
        self.assertEqual([dev['kind'] for dev in topology(data, Request())['devices']], ['ap', 'sta'])
        self.assertEqual(pc_config({'device': 'PC5', 'ip': '192.0.2.9'}, None)['device'], 'PC5')
        xml = '''<topo><devices><dev id="s" name="S" model="Server" cx="30" cy="40"
                   settings="-ipaddr 192.0.2.8 -ipmask 255.255.255.0 -ipv4dns 192.0.2.1 -ignored omit"/>
                 </devices></topo>'''
        server = pc_config(snapshot(xml), None)['network']
        self.assertEqual((server['ip'], server['dns1'], server['dhcp']), ('192.0.2.8', '192.0.2.1', False))
        self.assertNotIn('omit', server.values())

    def test_saved_wireless_station(self):
        xml = '''<topo><devices><dev id="a" name="STA1" model="STA" cx="0" cy="0"
                   settings=" -simsta_ip 0.0.0.0 -simsta_mask 0.0.0.0 -simsta_gateway  -simsta_mac 54-89-98-00-00-01 -simsta_check 0"/>
                 </devices></topo>'''
        station = pc_config(snapshot(xml), None)['network']
        self.assertEqual((station['ip'], station['mac'], station['gateway'], station['dhcp']),
                         ('0.0.0.0', '54-89-98-00-00-01', '', True))

    def test_native_pair_groups_and_missing_boards(self):
        xml = '''<?xml version="1.0" encoding="UNICODE"?><topo><devices>
          <dev id="a" name="AR1" model="AR1220" cx="-50.5" cy="0"><slot>
          <interface interfacename="GE" count="2"/><interface interfacename="Ethernet" count="8"/>
          </slot></dev><dev id="b" name="PC1" model="PC" cx="240" cy="0"/></devices>
          <lines><line srcDeviceID="a" destDeviceID="b"><interfacePair srcIndex="1" tarIndex="0"/>
          <interfacePair srcIndex="2" tarIndex="1"/></line></lines></topo>'''
        links = topology(snapshot(xml), Request())['links']
        self.assertEqual([(l['sourcePort'], l['targetPort']) for l in links], [('GE0/0/1', ''), ('Ethernet0/0/0', '')])
        ar201 = (xml.replace('AR1220', 'AR201').replace('count="8"', 'count="1"')
                 .replace('"GE" count="2"', '"Ethernet" count="8"').replace('srcIndex="2"', 'srcIndex="8"'))
        self.assertEqual(topology(snapshot(ar201), Request())['links'][1]['sourcePort'], 'Ethernet0/0/0')
        for bad in (xml.replace('id="b"', 'id="a"'), xml.replace('destDeviceID="b"', 'destDeviceID="q"'),
                    xml.replace('srcIndex="1"', 'srcIndex="-1"'), xml.replace('count="8"', 'count="any"'),
                    '<!DOCTYPE topo><topo><devices/></topo>', '<topo>', '<empty/>', '{}[]', '[]'):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'eNSP'):
                snapshot(bad)

    def test_invalid_or_overlarge_topologies(self):
        a, b = {'name': 'A', 'model': 'PC'}, {'name': 'B', 'model': 'S5700'}
        for extra in ({'devices': [a, a]}, {'devices': [a] * 257}, {'devices': [dict(a, pos=[True, 2])]},
                      {'devices': [dict(a, x=0, y=float('nan'))]}, {'selected': 'C'}, {'palette': 'green'},
                      {'show_ports': 1}, {'links': [{}] * 513}, {'links': [{'a': 'A', 'b': 'C'}]},
                      {'links': [{'a': 'A', 'b': 'B', 'status': 'ok'}]}, {'labels': [{'text': 'no position'}]}):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, 'eNSP'):
                topology({'devices': [a, b]} | extra, Request())

    def test_transcripts_and_incompatible_options(self):
        transcript = 'PC>dir C:\\temp\r\nA\rB'
        pc = config('--text', transcript, '--view', 'terminal', '--rows', '5', '--box', '1')
        self.assertEqual(pc['panes'][0], {'text': transcript.replace('\r\n', '\n'), 'boxes': ('1',)})
        self.assertEqual(config('--view', 'console', '--decode-escapes', '--text', r'one\ntwo')['panes'][0]['text'],
                         'one\ntwo')
        for args in (('--rows', '1'), ('--view', 'console', '--rows', '513'), ('--view', 'client', '--node', 'C'),
                     ('--view', 'terminal', '--show-ports'), ('--view', 'config', '--icon-color', 'blue'),
                     ('--width', '479'), ('--ui-os', 'linux'), ('--ui-version', '1.2'), ('--ansi',)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                config('--text', '{"devices":[]}', *args)
        with self.assertRaisesRegex(ValueError, 'download'):
            config('--view', 'client', '--text', '{"download":1}')
        with self.assertRaisesRegex(ValueError, 'dhcp'):
            config('--view', 'config', '--text', '{"dhcp":"no"}')
        args = make_parser().parse_args(['--i', 'lab.txt', '--sh', 'cmd'])
        self.assertEqual((args.input, args.shell), (Path('lab.txt'), 'cmd'))

    def test_batch_drops_inapplicable_selections(self):
        data = {'version': 2, 'defaults': {'preset': 'ensp', 'node': 'PC1', 'show_ports': True,
                                           'text': '{"devices": [{"name":"PC1","model":"PC"}],"show_ports":true}'},
                'items': [{'view': 'config', 'output': 'a.png'}, {'input': 'b.topo', 'output': 'b.png'},
                          {'preset': 'hadoop', 'view': 'datanode', 'output': 'c.png'},
                          {'show_ports': False, 'output': 'd.png'}]}
        rows = [values for _, values, _ in batch_items(Path('batch.json'), make_parser(), data=data)]
        self.assertNotIn('show_ports', rows[0])
        self.assertEqual(rows[0]['node'], 'PC1')
        self.assertNotIn('node', rows[1])
        self.assertNotIn('node', rows[2])
        self.assertFalse(configure(Request.from_values(rows[3]))['showPorts'])
