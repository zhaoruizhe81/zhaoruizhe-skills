"""mac <-> Windows 文件桥：Windows 用 Invoke-WebRequest 上传/下载，避免 30 秒超时与大文本走 MCP。

  POST /upload?name=a1pack.topo   body=文件字节   -> inbox/a1pack.topo
  GET  /files/a1patched.topo                       <- outbox/a1patched.topo
"""
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent
INBOX, OUTBOX = ROOT / "inbox", ROOT / "outbox"
INBOX.mkdir(exist_ok=True)
OUTBOX.mkdir(exist_ok=True)


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))

    def do_POST(self):
        u = urlparse(self.path)
        name = Path(parse_qs(u.query).get("name", ["blob"])[0]).name
        n = int(self.headers.get("Content-Length", "0"))
        data = self.rfile.read(n)
        (INBOX / name).write_bytes(data)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK %d\n" % len(data))

    def do_GET(self):
        name = Path(urlparse(self.path).path.lstrip("/files/")).name
        f = OUTBOX / name
        if not f.is_file():
            self.send_response(404)
            self.end_headers()
            return
        data = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18890
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
