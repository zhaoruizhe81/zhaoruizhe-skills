#!/usr/bin/env python3
"""Receive a small file via PUT /up?name=shot.png with a bearer token.

Set PT_RECV_TOKEN to a fresh random token (at least 16 ASCII characters).
Defaults to 127.0.0.1:8778 and out/recv. Prefer xfer.sh for transfers
between machines. HTTP itself does not encrypt files or credentials.
"""
from __future__ import annotations

import argparse
import http.server
import os
from pathlib import Path
import re
import secrets
import tempfile
import time
from urllib.parse import parse_qs, urlsplit


MAX_BYTES = 32 * 1024 * 1024


def filename(target: str) -> str:
    url = urlsplit(target)
    if url.scheme or url.netloc or url.fragment or url.path != '/up':
        raise ValueError('expected /up?name=FILE')
    query = parse_qs(url.query, keep_blank_values=True, strict_parsing=True,
                     errors='strict', max_num_fields=1)
    name = query.get('name', [''])[0]
    if (not name or name.startswith('.') or name.strip() != name or len(name.encode()) > 240
            or re.search(r'[\x00-\x1f\x7f/\\:]', name)):
        raise ValueError('expected a single, non-hidden filename')
    return name


class Receiver(http.server.HTTPServer):
    def __init__(self, address, dest: Path, token: str, max_bytes: int = MAX_BYTES):
        if not re.fullmatch(r'[!-~]{16,}', token):
            raise ValueError('set PT_RECV_TOKEN to at least 16 printable ASCII characters without spaces')
        if max_bytes < 1:
            raise ValueError('max-bytes must be positive')
        self.auth = f'Bearer {token}'.encode('ascii')
        self.max_bytes = max_bytes
        self.dest = dest.resolve()
        self.dest.mkdir(parents=True, exist_ok=True)
        super().__init__(address, Handler)


class Handler(http.server.BaseHTTPRequestHandler):
    server: Receiver
    timeout = 10

    def do_PUT(self) -> None:
        headers = self.headers.get_all('Authorization', [])
        if len(headers) != 1 or not secrets.compare_digest(headers[0].encode(), self.server.auth):
            self.send_error(401, 'Bearer token required')
            return
        try:
            name = filename(self.path)
        except ValueError:
            self.send_error(400, 'Invalid upload path or filename')
            return
        lengths = self.headers.get_all('Content-Length', [])
        if 'Transfer-Encoding' in self.headers or len(lengths) != 1:
            self.send_error(411, 'One Content-Length required')
            return
        if not re.fullmatch(r'[0-9]{1,19}', lengths[0]) or int(lengths[0]) < 1:
            self.send_error(400, 'Invalid Content-Length')
            return
        size = int(lengths[0])
        if size > self.server.max_bytes:
            self.send_error(413)
            return

        path = self.server.dest / name
        try:
            with tempfile.TemporaryDirectory(dir=self.server.dest, prefix='.receiving-') as tmp:
                staging = Path(tmp) / 'upload'
                remaining = size
                deadline = time.monotonic() + 60
                with staging.open('xb') as out:
                    while remaining:
                        if time.monotonic() > deadline:
                            raise TimeoutError
                        chunk = self.rfile.read1(min(65536, remaining))
                        if not chunk:
                            raise EOFError
                        out.write(chunk)
                        remaining -= len(chunk)
                # Atomic create-if-absent. Never replace an existing file or symlink.
                os.link(staging, path)
        except EOFError:
            self.send_error(400, 'Incomplete upload')
            return
        except FileExistsError:
            self.send_error(409, 'Name already exists')
            return
        except TimeoutError:
            self.send_error(408)
            return
        except OSError:
            self.send_error(500, 'Failed to store upload')
            return
        self.send_response(201)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'OK')

    def log_message(self, *args) -> None:
        # Do not log request URLs or authentication details.
        pass


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=os.environ.get('PORT', '8778'))
    parser.add_argument('--dest', type=Path, default=os.environ.get('DEST', 'out/recv'))
    parser.add_argument('--max-bytes', type=int, default=MAX_BYTES)
    args = parser.parse_args(argv)
    try:
        server = Receiver((args.host, args.port), args.dest,
                          os.environ.get('PT_RECV_TOKEN', ''), args.max_bytes)
    except (OSError, OverflowError, ValueError) as exc:
        parser.error(str(exc))
    with server:
        print(f'listening {server.server_address} -> {server.dest}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
