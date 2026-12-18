"""mac <-> Windows 文件桥：Windows 用 Invoke-WebRequest 上传/下载，避免 30 秒超时与大文本走 MCP。

  POST /upload?name=a1pack.topo   body=文件字节   -> inbox/a1pack.topo
  GET  /files/a1patched.topo                       <- outbox/a1patched.topo
"""
import os
import shutil
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote, parse_qs

ROOT = Path(__file__).resolve().parent
INBOX, OUTBOX = ROOT / "inbox", ROOT / "outbox"


def valid_name(name):
    return (name not in ('', '.', '..') and '/' not in name and '\\' not in name
            and name.isprintable() and len(name.encode('utf-8')) <= 255)


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))

    def do_POST(self):
        u = urlsplit(self.path)
        if u.path != '/upload':
            return self.send_error(404)
        try:
            names = parse_qs(u.query, keep_blank_values=True, errors='strict').get('name', [])
            if len(names) != 1 or not valid_name(names[0]):
                return self.send_error(400, 'Invalid filename')
            if 'Transfer-Encoding' in self.headers or len(self.headers.get_all('Content-Length', [])) != 1:
                return self.send_error(411)
            n = int(self.headers['Content-Length'])
            if n < 0:
                return self.send_error(400)
        except ValueError:
            return self.send_error(400)
        self.connection.settimeout(30)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=INBOX, delete=False) as tmp:
                remaining = n
                while remaining:
                    chunk = self.rfile.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        return self.send_error(400, 'Incomplete upload')
                    tmp.write(chunk)
                    remaining -= len(chunk)
                    if n >= 200_000_000:
                        time.sleep(len(chunk) / 20_000_000)
            os.replace(tmp.name, INBOX / names[0])
        except TimeoutError:
            return self.send_error(408)
        except OSError:
            return self.send_error(500)
        finally:
            if tmp is not None:
                Path(tmp.name).unlink(missing_ok=True)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK %d\n" % n)

    def do_GET(self):
        path = urlsplit(self.path).path
        if not path.startswith('/files/'):
            return self.send_error(404)
        try:
            name = unquote(path.removeprefix('/files/'), errors='strict')
        except UnicodeError:
            return self.send_error(400)
        if not valid_name(name):
            return self.send_error(400)
        f = OUTBOX / name
        if f.is_symlink() or not f.is_file():
            return self.send_error(404)
        with f.open('rb') as src:
            self.send_response(200)
            self.send_header('Content-Length', str(os.fstat(src.fileno()).st_size))
            self.end_headers()
            shutil.copyfileobj(src, self.wfile)


if __name__ == "__main__":
    INBOX.mkdir(exist_ok=True)
    OUTBOX.mkdir(exist_ok=True)
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18890
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
