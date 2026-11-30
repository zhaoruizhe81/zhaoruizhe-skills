#!/usr/bin/env bash
# Protocol-level smoke test: proves the server speaks MCP before you touch the client config.
#
#   bash smoke_test.sh /abs/path/python3 /abs/path/server.py [tool_name '{"query":"x"}']
#
# Checks: initialize echoes a supported version, tools/list returns at least one tool,
# notifications (no id) get no reply, and an optional tool call returns content.

set -euo pipefail

PY="${1:?usage: smoke_test.sh <python> <server.py> [tool] [json-args]}"
SERVER="${2:?usage: smoke_test.sh <python> <server.py> [tool] [json-args]}"
TOOL="${3:-}"
if [[ $# -ge 4 ]]; then ARGS="$4"; else ARGS='{}'; fi

FRAMES=$(cat <<'JSON'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke","version":"0"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}
JSON
)

if [[ -n "$TOOL" ]]; then
  FRAMES+=$'\n'"{\"jsonrpc\":\"2.0\",\"id\":3,\"method\":\"tools/call\",\"params\":{\"name\":\"$TOOL\",\"arguments\":$ARGS}}"
fi

OUT=$(printf '%s\n' "$FRAMES" | "$PY" "$SERVER" 2>/dev/null) || {
  echo "FAIL: server exited with an error (run it directly to see stderr)" >&2
  exit 1
}

OUT="$OUT" TOOL="$TOOL" "$PY" - <<'PY'
import json, os, sys

raw = [l for l in os.environ["OUT"].splitlines() if l.strip()]
bad = [l for l in raw if not l.startswith("{")]
if bad:
    sys.exit(f"FAIL: non-JSON on stdout (logs must go to stderr): {bad[:1]}")

msgs = [json.loads(l) for l in raw]
by_id = {m.get("id"): m for m in msgs}

if len(msgs) != (3 if os.environ["TOOL"] else 2):
    sys.exit(f"FAIL: expected one reply per request, got {len(msgs)} frames (notification replied?)")

init = by_id.get(1, {}).get("result", {})
if init.get("protocolVersion") not in ("2024-11-05", "2025-03-26", "2025-06-18"):
    sys.exit(f"FAIL: bad protocolVersion in initialize: {init.get('protocolVersion')!r}")
if "tools" not in init.get("capabilities", {}):
    sys.exit("FAIL: initialize did not declare tools capability")

tools = by_id.get(2, {}).get("result", {}).get("tools", [])
if not tools:
    sys.exit("FAIL: tools/list returned no tools")
names = [t.get("name") for t in tools]
if any(not t.get("inputSchema") for t in tools):
    sys.exit("FAIL: a tool is missing inputSchema")

print(f"OK initialize  protocol={init['protocolVersion']}  server={init.get('serverInfo', {}).get('name')}")
print(f"OK tools/list  {', '.join(names)}")

if os.environ["TOOL"]:
    call = by_id.get(3, {})
    if "error" in call:
        sys.exit(f"FAIL: tools/call error: {call['error']}")
    res = call.get("result", {})
    text = "".join(c.get("text", "") for c in res.get("content", []))
    status = "isError" if res.get("isError") else "ok"
    print(f"OK tools/call  {os.environ['TOOL']}  status={status}  {len(text)} chars")
    print(text[:300].replace("\n", " | "))
PY
