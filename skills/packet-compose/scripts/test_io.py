"""Exercise transfer boundaries and sample discovery on local temporary files."""

from http.client import HTTPConnection
from pathlib import Path
import socket
import subprocess
import sys
from threading import Thread

from recv_server import Receiver
from test_guard import sample_files


def test_sample_directory_must_have_files(tmp):
    root = Path(tmp)
    (root / 'directory.pkt').mkdir()
    for folder in (root, root / 'missing'):
        result = subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('test_guard.py')),
                                 '--samples', str(folder)], capture_output=True, text=True)
        assert result.returncode == 2 and str(folder) in result.stderr, result
    (root / 'one.PKT').touch()
    assert sample_files(root) == [root / 'one.PKT']


def test_authenticated_receiver(tmp):
    root = Path(tmp)
    token = 'test-token-for-regression'
    try:
        Receiver(('127.0.0.1', 0), root, '')
    except ValueError:
        pass
    else:
        raise AssertionError('empty bearer token accepted')

    with Receiver(('127.0.0.1', 0), root, token, max_bytes=131072) as server:
        worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        worker.start()

        def put(target, data=b'hello', auth=token, length=None):
            conn = HTTPConnection(*server.server_address, timeout=3)
            try:
                headers = {'Authorization': f'Bearer {auth}'} if auth else {}
                if length is not None:
                    headers['Content-Length'] = str(length)
                conn.request('PUT', target, body=data, headers=headers)
                if length is not None and length > len(data):
                    conn.sock.shutdown(socket.SHUT_WR)
                response = conn.getresponse()
                response.read()
                return response.status
            finally:
                conn.close()

        try:
            url = '/up?name=shot.png'
            assert put(url, auth=None) == put(url, auth='wrong') == 401
            for bad in ('/other?name=x', '/up', '/up?name=a&name=b', '/up?name=..%2Fx',
                        '/up?name=a%5Cb', '/up?name=%00'):
                assert put(bad) == 400, bad
            assert put(url, data=b'') == 400
            assert put(url, length=-1) == 400
            assert put(url, length=131073) == 413
            assert put(url, length=12) == 400
            assert list(root.iterdir()) == []
            content = bytes(range(256)) * 512
            assert put(url, content) == 201
            assert put(url, b'other data') == 409
            assert (root / 'shot.png').read_bytes() == content
            assert list(root.iterdir()) == [root / 'shot.png']
        finally:
            server.shutdown()
            worker.join(timeout=2)
