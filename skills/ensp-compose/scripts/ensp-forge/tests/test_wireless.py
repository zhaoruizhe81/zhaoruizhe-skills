import tempfile
import unittest
from zipfile import ZipFile
from pathlib import Path
from types import SimpleNamespace
from tools.capture_vrpcfg import clean, pack
from ensp_forge.driver.wireless import station_ip, verify_archive


class Wireless(unittest.TestCase):
    def test_station(self):
        c = SimpleNamespace(expect='5489-9887-6956 50 192.168.50.254/24 KFC-WiFi', ap_names=('HQ-AP1',))
        row = '5489-9887-6956   0 HQ-AP1 0/1 2.4G - -/- - 50 192.168.50.235 KFC-WiFi'
        self.assertEqual(station_ip(c, row), '192.168.50.235')
        self.assertEqual(station_ip(c, row + '               \r\n'), '192.168.50.235')
        for bad in (row+'\n'+row, row+'2', row.replace('AP1','AP2'), row.replace(' 50 ', ' 99 '),
                    row.replace('.235','.254'), row.replace('.50.', '.51.'), row.replace('6956','6999')):
            with self.assertRaises(ValueError):
                station_ip(c, bad)

    def test_archive(self):
        e = SimpleNamespace(dev_id='E3D1F4D1-83A9-57B0-AAF0-2286BA144D58', model='AC6005')
        c = SimpleNamespace(expect='sysname HQ-AC', required=('ssid Test',), ap_names=('AP1',))
        startup = '\n'.join(f'{p} saved-configuration file: sdcard:/vrpcfg.zip' for p in ('Startup','Next startup'))
        cfg = clean('#\nsysname HQ-AC\n ssid Test\n ap-name AP1\n#\nreturn\n<HQ-AC>')
        self.assertEqual(clean(cfg.replace(' ssid', '  \x1b[42D' + ' ' * 42 + '\x1b[42D ssid')), cfg)
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/e.dev_id/'vrpcfg.zip'
            pack(cfg, path)
            with ZipFile(path) as z:
                self.assertEqual(z.read('vrpcfg.cfg'), cfg.lstrip('\n').replace('\n', '\r\n').encode())
            self.assertIn('SHA256=', verify_archive(root, e, c, startup, c.expect))
            echo = '<HQ-AC>display current-configuration | include sysname'
            for sep in (' ', '\r\n '):
                current = echo + sep + c.expect + '\r\n<HQ-AC>'
                self.assertIn('SHA256=', verify_archive(root, e, c, startup, current))
                with self.assertRaisesRegex(ValueError, '运行设备名'):
                    verify_archive(root, e, c, startup, current.replace('<HQ-AC>', 'sysname Other\n<HQ-AC>', 1))
            with self.assertRaisesRegex(ValueError, '启动路径'):
                verify_archive(root, e, c, startup+'\nNext startup saved-configuration file: NULL', c.expect)
            with self.assertRaisesRegex(ValueError, '运行描述'):
                verify_archive(root, e, c, startup, c.expect, ' description QA-AC-PERSIST-18')
            for text, name in [(startup.splitlines()[0], c.expect), (startup, c.expect+'2')]:
                with self.assertRaises(ValueError):
                    verify_archive(root, e, c, text, name)
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                pack(cfg.split('return')[0], path)
            self.assertEqual(path.read_bytes(), before)
            pack(cfg.replace('AP1','AP2'), path)
            self.assertEqual(next(path.parent.glob('*.bak')).read_bytes(), before)
            with self.assertRaises(ValueError):
                verify_archive(root, e, c, startup, c.expect)
