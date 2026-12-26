import io
import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from ensp_forge.cli import main
from ensp_forge.driver.console import ConsoleConfig
from ensp_forge.driver.doctor import probe


class ClockSocket:
    def __init__(self, banner, reply):
        self.now = 0
        self.sent = []
        self.responses = iter([banner, reply])
        self.pending = None

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        self.sent.append(data)
        self.pending = next(self.responses)

    def recv(self, size):
        if self.pending:
            reply, self.pending = self.pending, None
            return reply
        self.now += self.timeout
        raise socket.timeout()

    def close(self):
        pass


class DoctorTests(unittest.TestCase):
    def exchange(self, banner, reply=None):
        sock = ClockSocket(banner, reply)
        with patch('socket.create_connection', return_value=sock), patch('time.monotonic', lambda: sock.now):
            result = probe(ConsoleConfig(port=2000, timeout=0.7))
        self.assertEqual(sock.sent, [b'\r\n'] + ([b'display version\r\n'] if reply else []))
        self.assertGreaterEqual(sock.now, 0.5)
        return result

    def test_real_loopback(self):
        banner = b'<R1>'
        reply = b'VRP (R) software, Version 5.130\r\n<R1>'
        with socket.create_server(('127.0.0.1', 0)) as listener:
            listener.settimeout(3)
            cfg = ConsoleConfig(port=listener.getsockname()[1], timeout=0.7)
            with ThreadPoolExecutor(1) as pool:
                result = pool.submit(probe, cfg)
                with listener.accept()[0] as conn:
                    conn.settimeout(3)
                    with conn.makefile('rb') as lines:
                        self.assertEqual(lines.readline(), b'\r\n')
                        conn.sendall(banner)
                        self.assertEqual(lines.readline(), b'display version\r\n')
                        conn.sendall(reply)
                        self.assertEqual(lines.readline(), b'')
                self.assertTrue(result.result()[0])

    def test_progress_is_not_a_ready_console(self):
        ok, message = self.exchange(b'##\x00##\x00')
        self.assertFalse(ok)
        self.assertIn('BOOTING', message)

    def test_silence_and_confirmation_are_not_prompts(self):
        for banner in (b'', b'Continue? [Y/N]'):
            self.assertEqual(self.exchange(banner)[1].split()[0], 'NO_PROMPT')

    def test_requires_both_version_and_final_prompt(self):
        version = b'VRP (R) software, Version 5.130 (AR2200 V200R003C00)\r\n'
        self.assertTrue(self.exchange(b'<R1>', version + b'<R1>\r\n<R1>')[0])
        self.assertFalse(self.exchange(b'<R1>', version)[0])
        self.assertFalse(self.exchange(b'<R1>', b'Error: bad command\r\n<R1>')[0])

    def test_topo_skips_aps_but_fails_on_unreachable_router(self):
        with tempfile.TemporaryDirectory() as tmp, patch('socket.create_connection', side_effect=ConnectionRefusedError):
            topo = Path(tmp) / 'test.topo'
            ap = '<dev name="AP1" model="AP2050" com_port="2000"/>'
            ar = '<dev name="R1" model="AR2240" com_port="2001"/>'
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                topo.write_text(f'<topo>{ap}{ar}</topo>')
                self.assertEqual(main(['doctor', str(topo)]), 7)
                self.assertIn('TCP_ERROR', out.getvalue())
                self.assertNotIn('AP1', out.getvalue())
                topo.write_text(f'<topo>{ap}</topo>')
                self.assertEqual(main(['doctor', str(topo)]), 2)
