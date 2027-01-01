import json
import tempfile
import unittest
from datetime import datetime
from importlib import import_module
from pathlib import Path

from PIL import Image

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.output import Output, Page
from scripts.core.plan import make_plans


_content = import_module('gui.windows-client.content')
PANELS, snapshot = _content.PANELS, _content.snapshot


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
SCHOOL = (EXAMPLES / 'windows-client/school.json').read_text(encoding='utf-8')


def configure(request):
    plan = next(make_plans(request))
    return plan.spec.template.configure(plan)


def render(preset, *args):
    return configure(next(read_requests(['--app', preset, *args, '--output', 'unused.png'], make_parser())))


class WindowsClient(unittest.TestCase):
    def test_examples_cover_every_panel(self):
        requests = manifest_requests(EXAMPLES / 'windows-client.json', make_parser())
        scenes = [configure(req) for req in requests]
        self.assertEqual(len(scenes), 37)
        views = {'login', 'browser', 'disks', 'registry', 'events', 'policy', *PANELS}
        expected = {(v, p) for v in views for p in PANELS.get(v, (None,))}
        self.assertEqual({(c['view'], c['panel']) for c in scenes}, expected)
        self.assertEqual(len(expected), 33)
        self.assertNotIn('adapters', scenes[0])
        self.assertFalse(scenes[0]['wireless'])
        self.assertTrue(snapshot('{"adapters":[{"name":"Wi-Fi"}]}', 'login')['wireless'])

    def test_versions_and_invalid_view_options(self):
        for name in ('windows-client', 'windows', 'win11'):
            self.assertEqual(render(name)['version'], '11')
        self.assertEqual(render('windows', '--ui-version', '10'), render('win10'))
        for args in [('win10', '--ui-version', '11'), ('win11', '--ui-version', '10'),
                     ('windows', '--ui-version', '7'), ('windows', '--width', '639'),
                     ('win11', '--view', 'tasks', '--panel', 'performance', '--node', 'x'),
                     ('win11', '--view', 'settings', '--node', '以太网'),
                     ('win11', '--view', 'ipv4', '--panel', 'join'), ('win10', '--ui-os', 'linux'),
                     ('win11', '--view', 'terminal', '--os', 'linux'),
                     ('win10', '--view', 'terminal', '--panel', 'cmd', '--shell', 'powershell', '--command', 'pwd')]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                render(*args, '--text', SCHOOL)

    def test_terminal_prompt_is_optional_and_keeps_literal_paths(self):
        text = r'C:\Users\zhou\notes\test.txt'
        session = render('win11', '--view', 'terminal', '--text', text)
        self.assertEqual(session['panes'][0]['text'], text)
        for shell, prefix in [('powershell', 'PS C:\\Lab>'), ('cmd', 'C:\\Lab>')]:
            scene = render('win10', '--view', 'terminal', '--panel', shell, '--command', 'hostname',
                           '--cwd', 'C:\\Lab', '--text', 'PC-101', '--rows', '3', '--box', 'PC-101')
            self.assertEqual(scene['panel'], shell)
            self.assertEqual(scene['rows'], 3)
            pane = scene['panes'][0]
            self.assertTrue(pane['text'].startswith(prefix))
            self.assertTrue(pane['text'].endswith('hostname\nPC-101'))
            self.assertEqual(pane['boxes'], ('PC-101',))

    def test_school_client_matches_server_and_share(self):
        server = json.loads((EXAMPLES / 'windows-server/school.json').read_text(encoding='utf-8'))
        client = snapshot(SCHOOL, 'ipv4')
        nic = client['adapter']
        self.assertEqual(nic['dns'], server['ip'])
        self.assertEqual(nic['dhcp'], server['ip'])
        self.assertEqual(client['domain'], server['domain'])
        fqdn = f'{client["computer"]}.{client["domain"]}'
        lease = next(row for row in server['dhcp']['leases'] if row['name'] == fqdn)
        self.assertEqual(nic['ip'], lease['ip'])
        self.assertEqual(nic['mac'].replace('-', ''), lease['mac'])
        self.assertEqual(datetime.strptime(nic['expires'], '%Y年%m月%d日 %H:%M:%S'),
                         datetime.strptime(lease['expires'], '%Y/%m/%d %H:%M:%S'))
        self.assertEqual(nic['gateway'], server['dhcp']['scope']['router'])
        self.assertIn((client['computer'], 'A', nic['ip']),
                      [(r.get('name'), r['type'], r['data']) for r in server['dns']['records']])
        self.assertTrue(nic['automatic'])
        self.assertFalse(snapshot(SCHOOL, 'ipv4', 'properties', '以太网 2')['adapter']['automatic'])
        self.assertIsNone(snapshot('{"adapters":[{"name":"LAN"}]}', 'ipv4')['adapter']['automatic'])
        mapped = snapshot(SCHOOL, 'explorer', 'map')['mapping']
        self.assertEqual(mapped['path'], rf'\\{server["server"]}\{server["folder"]["share"]}')
        self.assertEqual(mapped['path'], snapshot(SCHOOL, 'sharing')['folder']['unc'])
        self.assertEqual(snapshot(SCHOOL, 'explorer', 'pc', mapped['letter'])['selected'], 'Z:')
        self.assertNotIn('files', snapshot(SCHOOL, 'explorer', 'map'))

    def test_exported_and_embedded_events_and_registry(self):
        values = snapshot(SCHOOL, 'registry', node='HideFileExt')['values']
        self.assertEqual(next(v['data'] for v in values if v['name'] == 'HideFileExt'), '0x00000000 (0)')
        csv = (EXAMPLES / 'windows-client/events.csv').read_text(encoding='utf-8')
        scene = snapshot(csv, 'events', node='7036')
        self.assertEqual(scene['current'], 1)
        self.assertEqual(scene['events'][1]['source'], 'Service Control Manager')
        tsv = '日期和时间\t事件 ID\t来源\t任务类别\t消息\n8:00\t0\tTest\tA\tNULL'
        item = snapshot(tsv, 'events')['events'][0]
        self.assertEqual((item['category'], item['message']), ('A', 'NULL'))
        raw = json.dumps({'events': [item, item]})
        self.assertEqual(snapshot(raw, 'events')['events'][0], item)
        with self.assertRaisesRegex(ValueError, 'one id'):
            snapshot(raw, 'events', node='0')
        exported = '[{"TimeCreated":"8:00","Id":0,"ProviderName":"Example","TaskDisplayName":"Task"}]'
        self.assertEqual(snapshot(exported, 'events', node='0')['events'][0]['category'], 'Task')

    def test_missing_and_zero_task_readings_are_different(self):
        raw = json.dumps({'stats': {'cpu': 0, 'history': [0, 1.5, 100]}, 'processes': [{'name': 'x', 'disk': 0}],
                          'startup': [{'name': 'app'}, {'name': 'other', 'enabled': False}]})
        scene = snapshot(raw, 'tasks')
        self.assertEqual(scene['stats']['cpu'], 0)
        self.assertIsNone(scene['stats']['memory'])
        self.assertIsNone(scene['processes'][0]['cpu'])
        self.assertEqual(scene['processes'][0]['disk'], 0)
        self.assertEqual(snapshot(raw, 'tasks', 'performance')['stats']['history'], [0, 1.5, 100])
        self.assertEqual([v['enabled'] for v in snapshot(raw, 'tasks', 'startup')['startup']], [None, False])

    def test_disk_map_and_volume_letters(self):
        disk = {'size': 16, 'partitions': [{'size': 14.5, 'letter': 'c:'}, {'size': 1.5, 'kind': 'unallocated'}]}
        state = snapshot(json.dumps({'disks': [disk]}), 'disks', node='C:')
        self.assertEqual(state['disks'][0]['partitions'][0]['letter'], 'C:')
        for bad in (dict(size=2), dict(size=1, free=2), dict(size=1, letter='C:'),
                    dict(size=1, kind='unallocated', letter='D:'), dict(size=1, letter='Z')):
            disk['partitions'][1] = bad
            with self.subTest(part=bad), self.assertRaises(ValueError):
                snapshot(json.dumps({'disks': [disk]}), 'disks')

    def test_reject_bad_data_for_visible_rows(self):
        for view, panel, data in [('domain', 'welcome', {}), ('domain', 'name', {'member': True}),
                                  ('ipv4', 'details', {'adapters': [{'name': 'x', 'ipv6': 'bad'}]}),
                                  ('devices', 'properties', {}), ('devices', 'tree', {'devices': [{'status': 'bad'}]}),
                                  ('browser', None, {'screen': 'a.png', 'browser': {'body': 'b'}}),
                                  ('tasks', None, {'stats': {'history': [0] * 61}}),
                                  ('tasks', None, {'processes': [{'cpu': 101}]}),
                                  ('tasks', None, {'stats': {'cpu': True}}), ('events', None, {'events': [{}] * 501}),
                                  ('registry', None, {'values': [{'data': 0}]}), ('login', None, {'password': 'x'})]:
            with self.subTest(view=view, panel=panel), self.assertRaises(ValueError):
                snapshot(json.dumps(data), view, panel)

    def test_browser_scene_uses_local_protected_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'scene.json'
            image = path.with_name('page.png')
            Image.new('RGB', (10, 5), 'green').save(image)
            path.write_text('{"screen":"page.png"}', encoding='utf-8')
            req = next(read_requests(['--app', 'win11', '--view', 'browser', '--input', str(path),
                                      '--output', str(image)], make_parser()))
            self.assertTrue(configure(req)['screen'].startswith('data:image/png;base64,'))
            output = Output()
            output.protect(req)
            with self.assertRaisesRegex(ValueError, 'overwrite an input'):
                output.save(next(make_plans(req)), Page(None, lambda: None))
            path.write_text('{"screen":"https://example.org/page.png"}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'local PNG'):
                configure(req)

    def test_inherit_only_compatible_client_options(self):
        def merge(defaults, *items):
            data = dict(version=2, defaults=dict(preset='windows', text=SCHOOL, **defaults),
                        items=[dict(row, output=f'{i}.png') for i, row in enumerate(items)])
            return [v for _, v, _ in batch_items(Path('batch.json'), make_parser(), data=data)]

        rows = merge(dict(view='explorer', ui_version='11', panel='pc', node='Z:'),
                     {}, dict(view='tasks'), dict(panel='files'), dict(text='{}'), dict(preset='win10'))
        self.assertEqual(rows[0]['node'], 'Z:')
        self.assertNotIn('panel', rows[1])
        for row in rows[1:4]:
            self.assertNotIn('node', row)
        self.assertNotIn('ui_version', rows[4])
        first = merge(dict(view='terminal', panel='powershell', command='pwd'), dict(shell='cmd'))
        second = merge(dict(view='terminal', shell='cmd', command='pwd'), dict(panel='powershell'))
        self.assertNotIn('panel', first[0])
        self.assertNotIn('shell', second[0])
