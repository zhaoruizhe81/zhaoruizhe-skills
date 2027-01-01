import json
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans
from scripts.core.request import Request


pt = import_module('gui.packet-tracer.content')


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
BRANCH = EXAMPLES / 'packet-tracer' / 'branch.json'


def configure(request):
    plan = next(make_plans(request))
    return plan.spec.template.configure(plan)


def render(*args):
    return configure(next(read_requests(['--app', 'pt', *args, '--output', 'unused.png'], make_parser())))


class PacketTracerTest(unittest.TestCase):
    def test_all_views_with_no_optional_packages(self):
        with patch.object(pt, 'import_module', side_effect=AssertionError('unexpected dependency')):
            items = [configure(r) for r in manifest_requests(EXAMPLES / 'packet-tracer.json', make_parser())]
        self.assertEqual([item['view'] for item in items], ['topology'] * 3 + ['desktop', 'config', 'config',
                         'terminal', 'terminal', 'console', 'browser', 'setup'])
        self.assertEqual((items[0]['locale'], items[1]['showPorts'], items[2]['selected']), ('en-US', True, 'R1'))
        self.assertEqual((len(items[0]['devices']), len(items[0]['links']), len(items[0]['pdus'])), (9, 8, 1))
        self.assertNotIn('wireless', items[0]['devices'][7])
        self.assertEqual(items[4]['network']['mask'], '255.255.255.0')
        self.assertEqual(items[4]['network']['prefix'], '64')
        self.assertEqual(items[7]['rows'], 12)
        self.assertEqual(items[-1]['router']['pool']['count'], '50')

    def test_binary_input_delegation_and_nic_metadata(self):
        data = {'devices': [{'id': 'D1', 'name': 'PC 1', 'model': 'Laptop-PT', 'kind': 'host',
                             'x': 0, 'y': -1, 'ip': 'dhcp', 'config': ['omit']}],
                'source': {'devices': {'D1': {'nic': 0, 'ports': [{'index': 0, 'name': 'Wireless0',
                            'ip': '192.0.2.2', 'subnet': '255.255.255.0', 'ipv6_auto': 'true'}]}}}}
        before = sys.path.copy()
        with tempfile.TemporaryDirectory() as temp, patch.object(pt, 'import_module') as module:
            path = Path(temp) / 'sample.PKT'
            path.write_bytes(b'\xff\x00\xff\xfe')
            module.return_value.read_packet.return_value = data
            topo = render('--input', str(path), '--node', 'PC 1')
            module.assert_called_once_with('pkt_compose.native')
            module.return_value.read_packet.assert_called_once_with(path)
            self.assertEqual(topo['selected'], 'D1')
            self.assertEqual(topo['devices'][0]['kind'], 'laptop')
            self.assertNotIn('omit', json.dumps(topo))
            net = render('--view', 'config', '--input', str(path))['network']
            self.assertEqual((net['interface'], net['ip'], net['dhcp'], net['automatic']),
                             ('Wireless0', '192.0.2.2', True, True))
            module.side_effect = ModuleNotFoundError('pkt_compose')
            with self.assertRaisesRegex(ValueError, 'packet-compose'):
                render('--input', str(path))
            with self.assertRaisesRegex(ValueError, 'does not use'):
                render('--input', str(path), '--view', 'terminal')
            with self.assertRaisesRegex(ValueError, 'activity'):
                render('--input', str(path.with_suffix('.pka')))
        self.assertEqual(sys.path, before)

    def test_plan_expansion_is_conditional(self):
        with patch.object(pt, 'import_module') as module:
            module.return_value.expand.return_value = {'devices': [{'id': 'sw', 'model': '3560', 'x': 1, 'y': 2}]}
            for raw in ('{"schema":1,"devices":[{"id":"sw","model":"3560"}]}', '{"design":{}}'):
                self.assertEqual(render('--text', raw)['devices'][0]['kind'], 'multilayer')
                module.assert_called_with('pkt_compose.plan')
                module.return_value.expand.assert_called_with(json.loads(raw))

    def test_cable_inference_and_independent_endpoint_state(self):
        data = {'devices': [{'id': key, 'model': m, 'x': i * 50, 'y': 0} for i, (key, m) in enumerate(
                [('r', 'IR1101'), ('s', '2960'), ('w', 'HomeRouter-PT'), ('p', 'PC-PT')])],
                'links': [{'a': 'r:Serial0', 'b': 's:Serial1'},
                          {'a': 's:Fa0/1', 'b': 'w:Ethernet 1', 'a_status': 'pending', 'b_status': 'up'},
                          {'a': 'w:Ethernet 2', 'b': 'p:Fa0', 'down': True},
                          {'a': 's:Gi0/1', 'b': 'r:Gi1/1', 'type': 'eFiber'}],
                'notes': [{'text': ''}, {'text': 'Lab\nA', 'x': 1, 'y': 2}]}
        scene = pt.topology(data, Request())
        self.assertEqual([d['medium'] for d in scene['links']], ['serial', 'cross', 'straight', 'fiber'])
        self.assertEqual([(d['sourceStatus'], d['targetStatus']) for d in scene['links'][:3]],
                         [('unknown', 'unknown'), ('pending', 'up'), ('down', 'down')])
        self.assertEqual(scene['notes'], data['notes'][1:])

    def test_select_host_or_wireless_router(self):
        data = json.loads(BRANCH.read_text(encoding='utf-8'))
        for node in (None, 'R1', 'missing'):
            with self.subTest(node=node), self.assertRaisesRegex(ValueError, '--node'):
                pt.network(data, node)
        net = pt.network(data, 'Laptop0')
        self.assertTrue(net['dhcp'])
        self.assertEqual((net['ip'], net['mask'], net['interface']), ('', '', 'Wireless0'))
        self.assertFalse(pt.router(data, None)['auto'])
        settings = {'lan': '192.0.2.1/24', 'wan': 'dhcp'}
        self.assertTrue(pt.router(settings, None)['auto'])
        for addr in ('192.0.2.5', '192.0.3.12'):
            with self.assertRaisesRegex(ValueError, 'DHCP range'):
                pt.router(dict(settings, dhcp={'start': '192.0.2.10', 'end': addr}), None)

    def test_malformed_or_oversized_scenes(self):
        d = {'id': 'pc', 'x': 0, 'y': 0, 'model': 'PC-PT'}
        base = {'devices': [d, dict(d, id='peer')]}
        link = {'a': 'pc:Fa0', 'b': 'peer:Fa0'}
        for changes in ({'devices': [d, d]}, {'devices': [d] * 257}, {'devices': [dict(d, x=True)]},
                        {'devices': [dict(d, y=float('inf'))]}, {'devices': [dict(d, model='unlisted')]},
                        {'links': [link] * 513}, {'links': [dict(link, status='green')]},
                        {'links': [dict(link, b='missing:Fa0')]}, {'links': [dict(link, type='other')]},
                        {'notes': [{'text': 'a\n' * 33}]}, {'pdus': [{'color': 'url(file:)'}]}, {'show_ports': 1}):
            with self.subTest(change=next(iter(changes))), self.assertRaises(ValueError):
                pt.topology({**base, **changes}, Request())

    def test_view_constraints(self):
        for args in (('--view', 'desktop'), ('--view', 'console', '--rows', '513'), ('--view', 'terminal', '--node', 'PC'),
                     ('--icon-color', 'blue'), ('--view', 'config', '--show-ports'), ('--width', '479'),
                     ('--ui-os', 'linux'), ('--ui-version', '9.0.1'), ('--view', 'browser', '--node', 'R1')):
            with self.subTest(args=args), self.assertRaises(ValueError):
                render('--input', str(BRANCH), *args)

    def test_batch_replaces_source_or_switches_application(self):
        data = {'version': 2, 'defaults': {'preset': 'cisco', 'node': 'PC0', 'show_ports': True,
                                           'text': '{"devices":[{"id":"PC0","model":"PC","x":0,"y":0}],"show_ports":true}'},
                'items': [{'view': 'config', 'output': 'a.png'}, {'input': 'new.pkt', 'output': 'b.png'},
                          {'preset': 'ensp', 'view': 'topology', 'output': 'c.png'},
                          {'show_ports': False, 'output': 'd.png'}]}
        rows = [values for _, values, _ in batch_items(Path('batch.json'), make_parser(), data=data)]
        self.assertNotIn('show_ports', rows[0])
        self.assertEqual(rows[0]['node'], 'PC0')
        self.assertNotIn('node', rows[1])
        self.assertNotIn('node', rows[2])
        self.assertFalse(configure(Request.from_values(rows[3]))['showPorts'])
