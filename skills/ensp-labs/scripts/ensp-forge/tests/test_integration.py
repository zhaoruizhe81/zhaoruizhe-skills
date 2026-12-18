import importlib.util
import io
import json
import socket
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import quote

from ensp_forge.cli import main
from ensp_forge.compiler.config import compile_device
from ensp_forge.compiler.project import build
from ensp_forge.driver import console, provision
from ensp_forge.driver.acceptance import derive_checks
from ensp_forge.spec.loader import load
from ensp_forge.spec.model import AclSpec
from ensp_forge.spec.validate import errors, validate
from examples.gen_a1 import build as a1_plan

ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / 'examples/smoke.json'


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self, *args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(list(map(str, args)))

    def test_example_matches_generator_and_coverage(self):
        path = ROOT / 'examples/a1_chain_restaurant.json'
        self.assertEqual(json.loads(path.read_text(encoding='utf8')), a1_plan())
        cases = derive_checks(load(path))
        self.assertEqual((len(cases), sum(c.manual for c in cases)), (298, 3))

    def test_workbook_matches_gateway_and_pool(self):
        from openpyxl import load_workbook
        plan = load(ROOT / 'examples/a1_chain_restaurant.json')
        result = build(plan, self.root)
        self.assertNotIn('10.1.0.254', result.readme.read_text(encoding='utf8'))
        book = load_workbook(result.xlsx)
        self.addCleanup(book.close)
        rows = list(book['IP-VLAN 规划'].values)
        self.assertEqual([r[6] for r in rows if r[4] == '10.1.0.0'], ['—'])
        vlan10 = next(r for r in rows if r[4] == '192.168.10.0')
        self.assertEqual(vlan10[6], '192.168.10.254')
        self.assertIn('192.168.10.254', vlan10[7])
        self.assertNotIn('192.168.10.200', vlan10[7])
        methods = {r[5] for r in book['设备清单'].values}
        self.assertTrue({'AC 下发', '终端参数', 'VRP 脚本'} <= methods)
        plan.sites[0].vlans['bad'] = '10.7.0.0/24'
        self.assertTrue(errors(validate(plan)))

    def test_invalid_fields_rejected_before_build(self):
        path = self.root / 'bad.json'
        for bad in ({'model': 'AR9999'}, {'telnet': 'false'}, {'ipv6': 0},
                    {'acls': [{'number': 3000, 'rules': [{'action': 'deny'}]}]}):
            data = json.loads(SMOKE.read_text(encoding='utf8'))
            data['devices'][0].update(bad)
            path.write_text(json.dumps(data), encoding='utf8')
            self.assertEqual(self.cli('validate', path), 2)

    def test_explicit_nat_acl_is_never_expanded(self):
        for number in (3999, 2000):
            plan = load(ROOT / 'examples/a1_chain_restaurant.json')
            d = next(dev for dev in plan.devices if dev.nat)
            rule = 'rule 10 permit source 10.1.0.0 0.0.0.3'
            if number == 3999:
                rule = 'rule 10 permit ip source 10.1.0.0 0.0.0.3'
                d.acls.append(AclSpec(number, [rule]))
            else:
                d.nat[0].acl = number
            self.assertTrue(errors(validate(plan)))
            d.acls = [AclSpec(number, [rule])]
            d.nat[0].acl = number
            self.assertFalse(errors(validate(plan)))
            text = compile_device(plan, d).text
            self.assertEqual(text.count('acl number '), 1)
            self.assertIn(f'nat outbound {number}', text)
            self.assertNotIn('rule 5 deny ip destination', text)
            checks = [c.expect for c in derive_checks(plan) if c.device == d.name and c.kind == 'acl_rule']
            self.assertEqual(checks, [rule])

    def test_build_preserves_manual_files_and_saved_project(self):
        plan = load(SMOKE)
        result = build(plan, self.root)
        manual = self.root / 'configs/extra.cfg'
        manual.write_bytes(b'manual')
        self.assertEqual(self.cli('build', SMOKE, '-o', self.root), 0)
        self.assertEqual(manual.read_bytes(), b'manual')
        saved = self.root / 'uuid'
        saved.mkdir()
        result.topo.write_bytes(b'existing project')
        for name in ('flash.efz', 'PC.xml', 'vrpcfg.zip'):
            marker = saved / name
            marker.touch()
            for cmd in ('build', 'topo'):
                self.assertEqual(self.cli(cmd, SMOKE, '-o', self.root), 4)
                self.assertEqual(result.topo.read_bytes(), b'existing project')
            marker.unlink()
        plan.devices.append(plan.devices[0])
        with self.assertRaises(ValueError):
            build(plan, self.root)

    def test_preflight_and_empty_accept(self):
        self.assertEqual(self.cli('topo', SMOKE, '-o', self.root), 0)
        self.assertEqual(self.cli('config', SMOKE, '-o', self.root), 0)
        topo, = self.root.glob('*.topo')
        args = ('provision', self.root, '--dry-run')
        with patch.object(console.socket, 'create_connection') as connect:
            self.assertEqual(self.cli(*args), 0)
            self.assertEqual(self.cli(*args, '--jobs', '0'), 2)
            (self.root / 'configs/LabR1.cfg').unlink()
            self.assertEqual(self.cli(*args), 5)
            (self.root / 'other.topo').touch()
            self.assertEqual(self.cli(*args), 2)
            for invalid in ('<bad', '<t><dev name="a" model="AR2220"/></t>',
                            '<t><dev name="a" com_port="2000"/><dev name="b" com_port="2000"/></t>'):
                topo.write_text(invalid, encoding='utf8')
                self.assertEqual(self.cli('provision', topo, '--dry-run'), 2)
            topo.write_bytes(b'<topo/>')
            self.assertEqual(self.cli('provision', topo, '--dry-run'), 5)
            report = self.root / 'report.json'
            self.assertEqual(self.cli('accept', SMOKE, '--topo', topo, '--json', report), 6)
            data = json.loads(report.read_text(encoding='utf8'))
            self.assertEqual((data['passed'], data['auto_total'], data['manual']), (0, 4, 1))
            self.assertFalse(data['all_ok'])
            connect.assert_not_called()


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.s = console.ConsoleSession(console.ConsoleConfig(inter_command_delay=0))
        self.s.sock = Mock()

    def test_fragmented_iac_and_unicode(self):
        data = '设备'.encode() + b'\xff\xfb\x01\xff\xfa\x01ab\xff\xf0<R>'
        self.s.sock.recv.side_effect = [bytes([b]) for b in data] + [socket.timeout()]
        self.assertEqual(self.s.read_until(console.PROMPT_ANY), '设备<R>')
        self.s.sock.sendall.assert_called_once_with(b'\xff\xfe\x01')
        self.assertIsNone(console.PROMPT_ANY.search('[Y/N]'))
        self.assertIsNotNone(console.PROMPT_ANY.search('[Y]'))

    def test_timeout_partial_output_is_not_success(self):
        self.s.sock.recv.side_effect = [b'partial', socket.timeout()]
        with self.assertRaisesRegex(console.ConsoleError, 'partial'):
            self.s.read_until(console.PROMPT_ANY, timeout=0.5)
        self.assertLessEqual(self.s.sock.settimeout.call_args_list[0].args[0], 0.5)
        self.assertEqual(self.s.view, 'unknown')
        self.assertTrue(console._looks_like_error('Error: VLAN does not exist', 'port default vlan 30'))
        self.assertFalse(console._looks_like_error('Error: VLAN does not exist', 'undo vlan 30'))

    def test_paging_confirmation_and_save(self):
        self.s._last_prompt = '[R]'
        self.s.sock.recv.side_effect = [b'---- More ----', b'Continue? [Y/N]:', socket.timeout(),
                                        b'[R]', socket.timeout(), b'<R>', socket.timeout(),
                                        b'(y/n)[n]:', socket.timeout(), b'File name:', socket.timeout(),
                                        b'successfully\r\n<R>', socket.timeout()]
        self.s.run('stp enable')
        self.assertIn('successfully', self.s.save())
        self.assertEqual([c.args[0] for c in self.s.sock.sendall.call_args_list],
                         [b'stp enable\r', b' ', b'y\r', b'\r\n', b'save\r', b'y\r', b'\r'])

    def test_switch_acl_guard_and_exact_replay(self):
        binding = 'traffic-filter inbound acl 3000'
        steps = provision.parse_script('interface Vlanif10\n' + binding)
        self.assertIn('物理接口', provision._script_error(steps, 'LabSW', 'S5700'))
        session = Mock()
        for section, cmd, error in [('acl number 3000', 'rule 5 deny ip', 'forbidden to be modified'),
                                    ('interface gigabitethernet0/0/1', binding, 'same acl or rule repeatedly')]:
            session.run.return_value = f'display this\n#\n{section.upper()}\n {cmd}\n#\n[LabSW]'
            self.assertTrue(provision._acl_already_applied(session, section, cmd, error))
            self.assertFalse(provision._acl_already_applied(session, section + '1', cmd, error))
            self.assertFalse(provision._acl_already_applied(session, section, cmd + '0', error))
            self.assertFalse(provision._acl_already_applied(session, section, cmd, 'other error'))


class BridgeTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('bridge', ROOT.parent / 'bridge.py')
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = bridge.INBOX = bridge.OUTBOX = Path(tmp.name)
        bridge.H.log_message = lambda *args: None
        server = bridge.ThreadingHTTPServer(('127.0.0.1', 0), bridge.H)
        self.address = server.server_address
        worker = threading.Thread(target=server.serve_forever, args=(0.01,))
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)

    def request(self, path, body=None, short=False):
        conn = HTTPConnection(*self.address, timeout=3)
        try:
            conn.request('GET' if body is None else 'POST', path, body,
                         {'Content-Length': '20'} if short else {})
            if short:
                conn.sock.shutdown(socket.SHUT_WR)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_filename_roundtrip_and_truncated_upload(self):
        for name in ('lab.topo', 'site.zip', 'files +测试#.png'):
            url = '/upload?name=' + quote(name)
            self.assertEqual(self.request(url, b'\x00ok')[0], 200)
            self.assertEqual(self.request(url, b'bad', short=True)[0], 400)
            self.assertEqual(self.request('/files/' + quote(name)), (200, b'\x00ok'))
        self.assertEqual(len(list(self.root.iterdir())), 3)

    def test_invalid_names_and_routes(self):
        for name in ('', '..', '..%2Ffile', '%5Cfile', '%00', '%ff'):
            self.assertEqual(self.request('/files/' + name)[0], 400)
            self.assertEqual(self.request('/upload?name=' + name, b'x')[0], 400)
        self.assertEqual(self.request('/upload?name=a&name=b', b'x')[0], 400)
        self.assertEqual(self.request('/else?name=a', b'x')[0], 404)
        self.assertEqual(self.request('/lab.topo')[0], 404)
        try:
            (self.root / 'link').symlink_to(SMOKE)
        except OSError:
            self.skipTest('当前系统未开放符号链接')
        self.assertEqual(self.request('/files/link')[0], 404)
