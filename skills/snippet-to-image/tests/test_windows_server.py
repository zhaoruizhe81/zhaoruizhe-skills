import json
import unittest
from importlib import import_module
from pathlib import Path

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans


snapshot = import_module('gui.windows-server.content').snapshot


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
SCHOOL = (EXAMPLES / 'windows-server/school.json').read_text(encoding='utf-8')


def configure(request):
    plan = next(make_plans(request))
    return plan.spec.template.configure(plan)


class WindowsServer(unittest.TestCase):
    def test_manifest_and_aliases(self):
        requests = manifest_requests(EXAMPLES / 'windows-server.json', make_parser())
        scenes = [configure(request) for request in requests]
        self.assertEqual(len(scenes), 19)
        self.assertEqual({s['view'] for s in scenes},
                         {'dashboard', 'roles', 'dns', 'dhcp', 'ad', 'gpo', 'iis', 'ipv4', 'sharing'})
        for alias in ('winserver', 'windows-server', 'server'):
            request = next(read_requests(['--app', alias, '--text', SCHOOL, '--output', 'a.png'], make_parser()))
            self.assertEqual(configure(request), scenes[0])
        self.assertEqual(scenes[0]['fqdn'], 'LAB-DC01.school.example')
        self.assertNotIn('sites', scenes[0])
        self.assertNotIn('folder', scenes[0])

    def test_installed_roles_and_missing_counters(self):
        data = {'roles': ['file', 'gpmc'], 'install': ['dns'], 'cards': [{'key': 'file', 'services': 0}]}
        config = snapshot(json.dumps(data), 'roles')
        self.assertEqual(config['focus'], 'dns')
        self.assertEqual([c['key'] for c in config['cards']], ['local', 'all', 'file'])
        self.assertEqual(config['cards'][-1]['services'], 0)
        self.assertIsNone(config['cards'][-1]['events'])
        for change in (dict(install=['file']), dict(roles=['file', 'file']), dict(roles=['other']),
                       dict(cards=[{'key': 'dns'}]), dict(cards=[{'key': 'file', 'services': -1}])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                snapshot(json.dumps({**data, **change}), 'roles')

    def test_powershell_and_event_viewer_exports(self):
        csv = ('\ufeff#TYPE System.Diagnostics.Eventing.Reader.EventLogRecord\r\n'
               'TimeCreated,Id,ProviderName,LevelDisplayName,Message\r\n'
               '08:23,0,Service,Information,"a,b\r\nsecond line"\r\n')
        item = snapshot(csv, 'dashboard', 'events')['events'][0]
        self.assertEqual((item['id'], item['message']), ('0', 'a,b\r\nsecond line'))
        literal = 'TimeCreated,Id,ProviderName,Message\n08:24,1,Service,NULL\n08:25,2,Service,\\N'
        self.assertEqual([e['message'] for e in snapshot(literal, 'dashboard', 'events')['events']],
                         ['NULL', r'\N'])
        tsv = '日期和时间\t事件ID\t来源\t级别\n09:42\t007\t源\t信息'
        self.assertEqual(snapshot(tsv, 'dashboard', 'events')['events'], [
            dict(time='09:42', id='007', source='源', level='信息')])
        events = '[{"Date and Time":"12:00","Event ID":42,"Source":"DNS"}]'
        self.assertEqual(snapshot(events, 'dashboard', 'events')['events'][0]['id'], '42')
        for raw in ('TimeCreated,Id\n10:00,100', 'TimeCreated,Id,ProviderName\n' + '1,2,3\n' * 501):
            with self.assertRaises(ValueError):
                snapshot(raw, 'dashboard', 'events')

    def test_dns_and_scope_are_selected_in_the_active_panel(self):
        self.assertEqual(snapshot(SCHOOL, 'dns')['zone'], 'school.example')
        reverse = snapshot(SCHOOL, 'dns', 'reverse', '10.20.30.10')
        self.assertEqual(reverse['zone'], '30.20.10.in-addr.arpa')
        self.assertEqual(reverse['records'][2]['type'], 'PTR')
        for panel, key in [('leases', '10.20.30.101'), ('pool', '10.20.30.200'), ('options', '006')]:
            data = snapshot(SCHOOL, 'dhcp', panel, key)
            self.assertEqual(data['scope']['network'], '10.20.30.0')
            self.assertEqual(data['selected'], key)
        for view, panel, key in [('dns', 'reverse', 'www'), ('dns', 'forward', '@'), ('dhcp', 'pool', '006')]:
            with self.assertRaisesRegex(ValueError, '--node'):
                snapshot(SCHOOL, view, panel, key)

    def test_directory_policy_order_and_types(self):
        directory = {'ou': 'Lab', 'objects': [{'name': 'Guest', 'disabled': True}],
                     'policies': [{'name': 'Last', 'order': 2}, {'name': 'First', 'order': 1}]}
        raw = json.dumps({'directory': directory})
        self.assertTrue(snapshot(raw, 'ad', node='Guest')['objects'][0]['disabled'])
        data = snapshot(raw, 'gpo', node='First')
        self.assertEqual(data['ous'], ['Lab'])
        self.assertEqual([p['name'] for p in data['policies']], ['First', 'Last'])
        for order in (0, 1, True):
            directory['policies'][0]['order'] = order
            with self.assertRaises(ValueError):
                snapshot(json.dumps({'directory': directory}), 'gpo')

    def test_sites_adapters_and_folder(self):
        self.assertEqual(snapshot(SCHOOL, 'iis', 'home')['selected'], 'Default Web Site')
        site = snapshot(SCHOOL, 'iis', 'bindings', 'School Portal')['sites'][1]
        self.assertEqual([b['port'] for b in site['bindings']], [80, 443])
        self.assertEqual(site['path'], r'D:\Sites\Portal')
        self.assertTrue(snapshot(SCHOOL, 'ipv4', node='以太网 2')['adapter']['dnsAuto'])
        folder = snapshot(SCHOOL, 'sharing', 'security', 'SYSTEM')['folder']
        self.assertEqual(folder['unc'], r'\\LAB-DC01\课程资料')
        self.assertTrue(folder['principals'][0]['inherited'])
        self.assertNotIn('write', folder['principals'][2]['allow'])

    def test_invalid_snapshot_fields(self):
        for view, data in [('iis', {'sites': [{'name': 'web', 'bindings': [{'port': 65536}]}]}),
                           ('iis', {'sites': [{'name': 'a', 'id': 1}, {'name': 'b', 'id': 1}]}),
                           ('dns', {'domain': 'test', 'dns': {'records': [{}] * 501}}),
                           ('dhcp', {'dhcp': {'scope': {'active': 'true'}}}),
                           ('ipv4', {'adapters': [{'name': 'A', 'ip': '10.0.0.256'}]}),
                           ('ad', {'directory': {'objects': [{'kind': 'unknown'}]}}),
                           ('sharing', {'folder': {'principals': [{'name': 'test', 'deny': ['unknown']}]}}),
                           ('dashboard', {'server': 'x', 'unknown': 'field'})]:
            with self.subTest(view=view), self.assertRaises(ValueError):
                snapshot(json.dumps(data), view)

    def test_view_specific_options(self):
        for args in (('--view', 'sharing', '--node', 'SYSTEM'), ('--panel', 'pool'), ('--node', 'www'),
                     ('--view', 'dns', '--panel', 'options'), ('--view', 'gpo', '--panel', 'security'),
                     ('--ui-version', '2022'), ('--width', '479'), ('--view', 'ipv4', '--width', '399'),
                     ('--ui-os', 'linux'), ('--ansi',), ('--decode-escapes',)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                configure(next(read_requests(['--app', 'server', '--text', SCHOOL, *args,
                                              '--output', 'a.png'], make_parser())))

    def test_batch_selector_inheritance(self):
        data = {'version': 2, 'defaults': dict(preset='server', text=SCHOOL, view='dhcp', panel='options', node='006'),
                'items': [dict(output='a.png'), dict(view='dns', output='b.png'),
                          dict(panel='leases', output='c.png'), dict(text='{}', output='d.png'),
                          dict(preset='pt', view='desktop', output='e.png'),
                          dict(view='dns', panel='reverse', node='10.20.30.10', output='f.png')]}
        rows = [values for _, values, _ in batch_items(Path('batch.json'), make_parser(), data=data)]
        self.assertEqual(rows[0]['node'], '006')
        for row in rows[1:5]:
            self.assertNotIn('node', row)
        for i in (1, 4):
            self.assertNotIn('panel', rows[i])
        self.assertEqual(rows[3]['panel'], 'options')
        self.assertEqual(rows[5]['node'], '10.20.30.10')
