import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def configure(request):
    plan = next(make_plans(request))
    return plan.spec.template.configure(plan)


def scene(*args, preset='vmware'):
    argv = ['--app', preset, *args, '--output', 'unused.png']
    return configure(next(read_requests(argv, make_parser())))


class Workstation(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'scene.json'

    def data(self, data, *args):
        self.path.write_text(json.dumps(data), encoding='utf-8')
        return scene('--input', str(self.path), *args)

    def test_reference_and_device_consistency(self):
        items = manifest_requests(EXAMPLES / 'vmware.json', make_parser())
        start, summary, desktop, tty, *settings = map(configure, items)
        self.assertEqual((start['name'], start['state']), ('Ubuntu 64 位', 'off'))
        self.assertTrue(start['annotateStart'])
        self.assertFalse(start['showLibrary'])
        devices = {r['id']: r['value'] for r in start['devices']}
        self.assertEqual([devices[k] for k in ('memory', 'cpu', 'disk', 'network')], ['6.0 GB', '4', '35 GB', 'NAT'])
        self.assertIn('autoinst.flp', devices['floppy'])
        self.assertIn('ubuntu-22.04.5', devices['cdrom2'])
        self.assertEqual([s['device'] for s in settings], ['memory', 'cpu', 'disk', 'cdrom', 'network'])
        for cfg in settings:
            self.assertEqual(cfg['devices'], summary['devices'])
            self.assertEqual((cfg['frame'], cfg['width']), ('session', 880))
        self.assertEqual(desktop['state'], 'running')
        self.assertTrue(desktop['connected'])
        self.assertIn('\033[1;32m', desktop['text'])
        self.assertEqual(tty['boxes'], ['python3 grades.py..Average'])

    def test_alias_commands_and_literal_paths(self):
        args = ('--username', 'student', '--cwd', '/home/student/lab', '--command', 'pwd', '--text', '/home/student/lab')
        linux = scene(*args, preset='vm')
        self.assertEqual(linux, scene(*args))
        self.assertEqual(linux['text'], 'student@ubuntu:~/lab$ pwd\n/home/student/lab')
        windows = scene('--os', 'windows', '--shell', 'cmd', '--cwd', r'C:\tmp', '--command', 'dir',
                        '--text', r'\033[32mC:\test\new\033[0m')
        self.assertEqual(windows['text'], 'C:\\tmp>dir\n\033[32mC:\\test\\new\033[0m')
        self.assertEqual(windows['name'], 'Windows 11 x64')

    def test_power_state_library_and_display_paths(self):
        data = dict(library=['A', {'name': 'B', 'state': 'suspended'}], tabs=['B', 'A'],
                    config_path=r'D:\Lab\guest.vmx', network='custom', vmnet='VMnet3',
                    processors=2, cores=4, memory_mb=1536)
        cfg = self.data(data, '--view', 'summary', '--active-tab', '1')
        self.assertEqual((cfg['name'], cfg['state'], cfg['connected']), ('B', 'suspended', False))
        self.assertEqual(cfg['diskPath'], r'D:\Lab\guest.vmdk')
        self.assertEqual([row['value'] for row in cfg['devices'][:2]], ['1536 MB', '8'])
        self.assertEqual(cfg['devices'][4]['value'], '自定义 (VMnet3)')
        self.assertEqual(cfg['library'][1], cfg['tabs'][0])

    def test_screen_and_preview_resolve_local_images(self):
        for suffix, mime in [('PNG', 'png'), ('jpg', 'jpeg')]:
            image = self.path.with_name('客户机.' + suffix)
            Image.new('RGB', (80, 45), '#2255aa').save(image)
            screen = scene('--input', str(image))['screen']
            self.assertTrue(screen.startswith(f'data:image/{mime};base64,'))
            self.assertEqual(self.data({'screen': image.name}, '--view', 'summary')['screen'], screen)
        with self.assertRaisesRegex(ValueError, 'local PNG'):
            self.data({'screen': 'https://example.org/screen.png'})

    def test_version_two_switches_machine_and_view(self):
        defaults = dict(preset='vm', tabs=['One', 'Two'], vm_name='One', active_tab=1,
                        text='line 1\nline 2', rows=3, box='line 2', command='echo', username='test')
        items = [dict(output='a.png', active_tab=2), dict(output='b.png', vm_name='Two'),
                 dict(output='c.png', view='summary', tabs=['Guest']),
                 dict(output='d.png', view='settings', vm_device='cpu'),
                 dict(output='e.png', preset='xshell', text='log')]
        self.path.write_text(json.dumps(dict(version=2, defaults=defaults, items=items)), encoding='utf-8')
        a, b, c, d, e = manifest_requests(self.path, make_parser())
        self.assertEqual(configure(a)['name'], 'Two')
        self.assertEqual(configure(a), configure(b))
        self.assertEqual(configure(c)['name'], 'Guest')
        self.assertEqual(configure(d)['device'], 'cpu')
        self.assertFalse(any((c.text, c.command, c.username, c.rows, c.box, e.vm_name, e.tabs)))

    def test_conflicting_options(self):
        for args, message in [(('--input', 'untouched.vmdk'), 'static views'),
                              (('--input', 'a.jpg', '--rows', '8'), 'console log'),
                              (('--view', 'summary', '--rows', '4'), 'not supported'),
                              (('--view', 'console', '--vm-device', 'disk'), 'not supported'),
                              (('--view', 'settings', '--input', 'a.png'), 'JSON'),
                              (('--tabs', 'a,b', '--active-tab', '2', '--vm-name', 'a'), 'same machine'),
                              (('--ui-os', 'macos'), 'windows only'), (('--rows', '513'), '512'),
                              (('--tabs', 'a,a'), 'unique'), (('--active-tab', '0'), 'outside')]:
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, message):
                scene(*args)

    def test_scene_rejects_inconsistent_display(self):
        for data, message in [(dict(memory_mb=61), 'multiple of 4'), (dict(cores=True), 'requires int'),
                              (dict(network='custom', vmnet=''), 'vmnet'), (dict(processors=0), 'positive'),
                              (dict(library=['a', 'a']), 'unique'), (dict(time='11:45'), 'Ubuntu desktop'),
                              (dict(screen='no.png', text='log'), 'not both'), (dict(state='off'), 'requires running'),
                              (dict(device='gpu'), 'device'), (dict(show_library=0), 'requires bool')]:
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, message):
                self.data(data)
        with self.assertRaisesRegex(ValueError, 'powered-off'):
            self.data(dict(annotate_start=True, state='running'), '--view', 'summary')
