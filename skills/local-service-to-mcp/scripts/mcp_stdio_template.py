#!/usr/bin/env python3
"""Zero-dependency MCP stdio server template.

Copy this file, then fill in the two TODO blocks:
  1. BACKEND_* constants + request() for your local service
  2. TOOLS / HANDLERS for the tools you want to expose

Run it directly to test the protocol layer:
    printf '%s\\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' \
      | python3 mcp_stdio_template.py

Rules that are not optional:
  - stdout carries JSON frames only; every log line goes to stderr
  - read stdin with readline(), never read() (client waits for you, you wait for EOF)
  - a message without an "id" is a notification: do not reply
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

# ---------------------------------------------------------------- backend

BACKEND_URL = os.environ.get("SERVICE_URL", "http://127.0.0.1:8080").rstrip("/")
BACKEND_TIMEOUT = float(os.environ.get("SERVICE_TIMEOUT", "45"))
USER_AGENT = "mcp-local-service/1.0"


def log(*args):
    print(*args, file=sys.stderr, flush=True)


def request_json(path, params=None):
    """GET {BACKEND_URL}{path}?{params} and return parsed JSON.  # TODO: adapt"""
    url = BACKEND_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=BACKEND_TIMEOUT) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return json.loads(resp.read().decode(charset, "replace"))
    except urllib.error.URLError as exc:
        # Actionable message beats a traceback: tell the model what to check.
        raise RuntimeError(
            f"backend unreachable at {BACKEND_URL} ({exc.reason}). "
            f"Check the service: docker ps --filter name=SERVICE_NAME"
        ) from None


# ------------------------------------------------------------------ tools

def tool_search(query, limit=10, **_ignored):
    """TODO: the main query. Trim output hard — the model does not need raw JSON."""
    data = request_json("/search", {"q": query, "format": "json", "limit": limit})
    rows = data.get("results") or []
    if not rows:
        return f"No results for: {query}"
    out = [f"{len(rows)} results for: {query}"]
    for i, row in enumerate(rows, 1):
        out.append(f"\n[{i}] {row.get('title', '(untitled)')}")
        if row.get("url"):
            out.append(f"    {row['url']}")
        if row.get("snippet"):
            out.append(f"    {row['snippet'][:400]}")
    return "\n".join(out)


def tool_info(**_ignored):
    """TODO: self-describing capability list. Doubles as a health check."""
    data = request_json("/config")
    names = [e.get("name") for e in data.get("engines", []) if not e.get("disabled")]
    return "backend alive; capabilities: " + ", ".join(filter(None, names))


def tool_fetch(url, max_chars=12000, **_ignored):
    """TODO: fetch full text when the snippet is not enough."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=BACKEND_TIMEOUT) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        body = resp.read().decode(charset, "replace")
    return body[: int(max_chars)]


TOOLS = [
    {
        "name": "search",
        "description": "Query the local service. Returns ranked results with title, URL and snippet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 10},
            },
            "required": ["query"],
        },
    },
    {
        "name": "info",
        "description": "List the service's capabilities. Also confirms the backend is reachable.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "fetch",
        "description": "Fetch a URL and return its text, truncated to max_chars.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "max_chars": {"type": "integer", "minimum": 800, "maximum": 40000, "default": 12000},
            },
            "required": ["url"],
        },
    },
]

HANDLERS = {
    "search": tool_search,
    "info": tool_info,
    "fetch": tool_fetch,
}

# ------------------------------------------------------------- protocol

SUPPORTED_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18")
FALLBACK_VERSION = "2024-11-05"


def send(msg):
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def result(msg_id, payload):
    send({"jsonrpc": "2.0", "id": msg_id, "result": payload})


def error(msg_id, code, message):
    send({"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}})


def handle(msg):
    msg_id = msg.get("id")
    if msg_id is None:                      # notification: never reply
        return
    method = msg.get("method")
    params = msg.get("params") or {}

    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in SUPPORTED_VERSIONS else FALLBACK_VERSION
        result(msg_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "local-service", "version": "1.0.0"},
        })
    elif method == "tools/list":
        result(msg_id, {"tools": TOOLS})
    elif method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        handler = HANDLERS.get(name)
        if handler is None:
            error(msg_id, -32602, f"Unknown tool: {name}")
            return
        try:
            text = handler(**args)
            result(msg_id, {"content": [{"type": "text", "text": str(text)}], "isError": False})
        except Exception as exc:            # surface it as tool error, keep the loop alive
            log(f"tool {name} failed: {exc!r}")
            result(msg_id, {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
                            "isError": True})
    elif method == "ping":
        result(msg_id, {})
    else:
        error(msg_id, -32601, f"Method not found: {method}")


def main():
    log(f"local-service MCP ready, backend={BACKEND_URL}")
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            handle(json.loads(line))
        except json.JSONDecodeError as exc:
            log(f"bad frame: {exc}")


if __name__ == "__main__":
    main()
