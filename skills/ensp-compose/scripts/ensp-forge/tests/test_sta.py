import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ensp_forge import cli
from ensp_forge.driver import sta, terminal
from ensp_forge.driver.sta_windows import Stations


MAC = '54-89-98-5B-CA-17'
RADIOS = [['Forge-Lab', 'WPA2', '未连接', '00-E0-FC-FD-08-CD', '1', '802.11bgn'],
          ['Forge-Lab', 'WPA2', '未连接', '00-E0-FC-FD-08-DD', '149', '']]
ONLINE = [RADIOS[0], [*RADIOS[1][:2], '已连接', *RADIOS[1][3:]]]
INFO = dict(name='LabSTA', pid=9, mac=MAC, visible=False, ready=True, mode='dhcp')
CTL = {1084: 17}
STATIONS = '5489-985b-ca17  0 LabAP  1/1  5G  11a  0/0  -  50  10.77.50.51 Forge-Lab    \r\n'
VAPS = ('0 LabAP 0 1 00E0-FCFD-08CD ON WPA2-PSK 0 Forge-Lab\n'
        '0 LabAP 1 1 00E0-FCFD-08DD ON WPA2-PSK 1 Forge-Lab   \r\n')
IP = f'''STA>ipconfig
IPv4 address......................: 10.77.50.51
Subnet mask.......................: 255.255.255.0
Gateway...........................: 10.77.50.254
Physical address..................: {MAC}
STA>'''
TARGET = '10.77.50.254'


def ping(received):
    lines = [f'From {TARGET}: bytes=32 seq={i} ttl=255 time=91 ms'
             if i <= received else 'Request timeout!' for i in range(1, 6)]
    return '\n'.join([f'STA>ping {TARGET}', f'Ping {TARGET}: 32 data bytes, Press Ctrl_C to break',
                      *lines, f'--- {TARGET} ping statistics ---', '5 packet(s) transmitted',
                      f'{received} packet(s) received', f'{100-received*20}.00% packet loss', 'STA>'])


class StationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / 'StaQA.topo'
        path.write_text('<?xml version="1.0" encoding="UNICODE"?><topo><devices>'
                        '<dev name="LabAC" model="AC6005" com_port="2000"/>'
                        f'<dev name="LabSTA" model="STA" settings=" -simsta_mac {MAC} "/>'
                        '</devices></topo>', encoding='utf-8')
        self.args = SimpleNamespace(name='LabSTA', pid=9, ac='LabAC', ap='LabAP', ssid='Forge-Lab',
                                    vlan=50, bssid='00e0-fcfd-08dd', target=TARGET, timeout=2, topo=path)
        self.win = Mock()
        self.win.rows.return_value = ONLINE
        self.win.stations.return_value = [(INFO, CTL)]

    def test_inspect_exact_hidden_station(self):
        self.args.action = 'inspect'
        with patch.object(sta.sys, 'platform', 'win32'), patch('ensp_forge.driver.sta_windows.Stations', return_value=self.win):
            self.assertFalse(sta.station(self.args)['visible'])
            for name, pid in [('Lab', 9), ('labsta', 9), ('LabSTA', 12)]:
                self.args.name, self.args.pid = name, pid
                with self.assertRaises(ValueError):
                    sta.station(self.args)

    def test_scan_and_bssid_selection(self):
        self.win.rows.side_effect = [[], RADIOS, RADIOS]
        with patch.object(sta.time, 'sleep'):
            rows = sta.networks(sta.scan(self.win, CTL, 1))
        self.assertEqual([r['channel'] for r in rows], ['1', '149'])
        self.assertEqual(sta.select(rows, self.args.ssid, self.args.bssid), 1)
        for ssid, bssid in [('Forge-Lab', None), ('forge-lab', self.args.bssid), ('Forge-Lab', 'bad')]:
            with self.assertRaises(ValueError):
                sta.select(rows, ssid, bssid)

    def test_connect_once_no_secret_in_result(self):
        with patch.object(sta, 'scan', return_value=RADIOS), patch.dict(os.environ, ENSP_STA_PSK='lab-test-key'):
            result = sta.connect(self.win, CTL, self.args)
        self.win.join.assert_called_once_with(CTL, 1, RADIOS[1], 'lab-test-key')
        self.assertNotIn('lab-test-key', json.dumps(result))
        self.assertTrue(result['network']['connected'])
        with patch.object(sta, 'scan', return_value=ONLINE):
            self.assertTrue(sta.connect(self.win, CTL, self.args)['already_connected'])
            self.args.bssid = RADIOS[0][3]
            with self.assertRaises(ValueError):
                sta.connect(self.win, CTL, self.args)
        self.win.join.assert_called_once()

    def test_connect_rejects_unsupported_or_ambiguous(self):
        for row, key in [(RADIOS[1], ''), (RADIOS[1], 'bad\npassword'),
                         ([self.args.ssid, 'Open', *RADIOS[1][2:]], 'lab-test-key'),
                         ([*RADIOS[1][:2], '正在获取ip...', *RADIOS[1][3:]], 'lab-test-key')]:
            with patch.object(sta, 'scan', return_value=[row]), patch.dict(os.environ, ENSP_STA_PSK=key), self.assertRaises(ValueError):
                sta.connect(self.win, CTL, self.args)
        self.win.join.assert_not_called()

    def test_selection_change_never_submits(self):
        win = Mock()
        win._account.return_value = []
        win.rows.return_value = RADIOS[::-1]
        with self.assertRaises(ValueError):
            Stations.join(win, {'parent': 1, 3005: 2, 3006: 3}, 1, RADIOS[1], 'lab-test-key')
        win.post.assert_not_called()

    def test_cli_ambiguous_result_redacted(self):
        out = io.StringIO()
        with patch.object(sta.sys, 'platform', 'win32'), patch('ensp_forge.driver.sta_windows.Stations', return_value=self.win), \
                patch.object(sta, 'scan', return_value=RADIOS), redirect_stdout(out), patch.dict(os.environ, ENSP_STA_PSK='lab-test-key'):
            code = cli.main(['sta', 'connect', 'LabSTA', '--ssid', self.args.ssid, '--json'])
        self.assertEqual(code, 11)
        self.assertIn('--bssid', json.loads(out.getvalue())['error'])
        self.assertNotIn('lab-test-key', out.getvalue())
        self.win.join.assert_not_called()

    def test_terminal_boundaries(self):
        self.win.pid.return_value = 9
        for bad in (IP.replace(MAC, '00-11-22-33-44-55'), IP + IP, IP.replace('Gateway', 'PC>Gateway')):
            self.win.text.side_effect = ['previous\nSTA>', 'previous\n' + bad]
            with self.assertRaises(ValueError):
                terminal.exchange(self.win, INFO, 17, 'ipconfig', 1, 'STA>')
        with self.assertRaises(ValueError):
            terminal.parse_ping(ping(5).replace(TARGET, '10.77.50.1'), TARGET, prompt='STA>')
        self.assertEqual(terminal.parse_ping(ping(4), TARGET, prompt='STA>')['outcome'], 'partial')

    def verify(self, stations=STATIONS, vaps=VAPS, received=5, prompt='<LabAC>', ip=IP,
               svi='Vlanif50 10.77.50.254/24 up up'):
        self.win.pid.return_value = 9
        reply = ping(received).replace(TARGET, str(sta.ip_address(self.args.target)))
        self.win.text.side_effect = ['STA>', ip, ip, ip + reply[4:]]
        with patch.object(sta, 'ConsoleSession') as session:
            console = session.return_value.__enter__.return_value
            console.prompt.return_value = prompt
            console.run.side_effect = ['display station all\n'+stations+prompt, 'display vap all\n'+vaps+prompt,
                                       'display ip interface brief\n'+svi+'\n'+prompt]
            return sta.verify(self.win, INFO, CTL, self.args)

    def test_verify_real_format_and_radio(self):
        report = self.verify()
        self.assertTrue(report['ok'], report)
        self.assertEqual(report['station']['radio_wlan'], '1/1')
        self.assertEqual(report['station']['ip'], report['address']['ip'])
        self.assertEqual(report['stats']['received'], 5)

    def test_reject_wrong_identity_or_ambiguous_tables(self):
        for stations in (STATIONS*2, STATIONS + STATIONS.replace('ca17', 'ca18'),
                         STATIONS.replace(' 50 ', ' 51 '), STATIONS.replace('LabAP', 'Other'),
                         STATIONS.replace('1/1', '0/1'), STATIONS.replace('Forge-Lab', 'Forge-Lab2')):
            self.assertFalse(self.verify(stations=stations)['associated'])
        for vaps in (VAPS*2, VAPS.replace(' ON ', ' OFF '), VAPS.replace('08DD', '08CD'),
                     VAPS.replace('08CD', '08DD'), VAPS.replace('0 LabAP', '1 LabAP', 1)):
            self.assertFalse(self.verify(vaps=vaps)['associated'])
        self.assertFalse(self.verify(prompt='<Wrong>')['associated'])
        with self.assertRaises(ValueError):
            sta.verify(self.win, dict(INFO, mac='AA-BB-CC-DD-EE-FF'), CTL, self.args)

    def test_address_and_forwarding_are_independent(self):
        report = self.verify(stations=STATIONS.replace('50.51', '50.52'))
        self.assertTrue(report['associated'])
        self.assertFalse(report['addressed'])
        report = self.verify(received=0)
        self.assertTrue(report['addressed'])
        self.assertFalse(report['reachable'] or report['ok'])
        self.args.target = '10.77.50.51'
        self.assertFalse(self.verify()['ok'])

    def test_roaming_invalidates_result(self):
        self.win.rows.side_effect = [ONLINE, RADIOS]
        report = self.verify()
        self.assertFalse(report['ok'])
        self.assertIn('关联发生变化', report['error'])

    def test_verify_rejects_self_including_mapped_and_link_local(self):
        ip = IP.replace('Physical address', 'Link local IPv6 address...: fe80::51\n'
                        'IPv6 address...: 2001:db8::51 / 64\nPhysical address')
        for target in ('2001:0db8::51', 'fe80::51', '::ffff:10.77.50.51', '::ffff:127.0.0.1', '::1'):
            self.args.target = target
            result = self.verify(ip=ip)
            self.assertTrue(result['addressed'], result)
            self.assertFalse(result['ok'] or result['reachable'])
            self.assertIn('本机以外', result['error'])
        self.args.target = '2001:db8::52'
        self.assertTrue(self.verify(ip=ip)['ok'])

    def test_gateway_prefix_and_external_source(self):
        for raw in (IP.replace('255.255.255.0', '0.0.0.0'), IP.replace('255.255.255.0', '255.255.255.128'),
                    IP.replace(TARGET, '10.77.50.77')):
            self.assertFalse(self.verify(ip=raw)['addressed'])
        for svi in ('', 'Vlanif50 10.77.50.254/24 down down', 'Vlanif50 10.77.50.254/0 up up'):
            self.assertFalse(self.verify(svi=svi)['addressed'])
        self.args.gateway = '10.77.50.254/24'
        self.assertTrue(self.verify(svi='')['ok'])
        self.args.gateway = '10.77.50.77/24'
        self.assertFalse(self.verify(svi='')['addressed'])

    def test_open_network_never_reused_or_verified(self):
        self.assertFalse(self.verify(vaps=VAPS.replace('WPA2-PSK', 'Open'))['associated'])
        rows = [[r[0], 'Open', *r[2:]] for r in ONLINE]
        self.win.rows.return_value = rows
        self.assertFalse(self.verify()['associated'])
        with patch.object(sta, 'scan', return_value=rows), self.assertRaisesRegex(ValueError, 'WPA2'):
            sta.connect(self.win, CTL, self.args)
        self.win.join.assert_not_called()
