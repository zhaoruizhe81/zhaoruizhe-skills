"""Proteus Compose MCP stdio entry point, including the original vendor path."""
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
    from proteus_compose import __version__
    from proteus_compose.mcp_bridge import handle_tool_call, tool_schemas, _schema
    from proteus_compose.validation import unpack
finally:
    sys.path.pop(0)

_TEXT = dict(type='string', minLength=1)
TOOLS_SCHEMA = [
    _schema('search_devices', '按关键词检索本机器件库，保留同名候选。', ['query'],
            query=_TEXT, limit=dict(type='integer', minimum=1, maximum=100, default=25)),
    _schema('inspect_device', '读取器件几何和引脚。', ['device'], device=_TEXT),
    *tool_schemas(),
    _schema('diagnose_project', '旧版启发式检查。标注需同名原图和新的输出路径。', ['pdsprj_path'],
            pdsprj_path=_TEXT, out_annotated_png=_TEXT),
]


def _error(code, message, request_id=None):
    return dict(jsonrpc='2.0', id=request_id, error=dict(code=code, message=message))


def respond(line):
    try:
        request = unpack(json.loads(line, object_pairs_hook=tuple))
    except (ValueError, RecursionError) as exc:
        return _error(-32700, str(exc))
    if (not isinstance(request, dict) or request.get('jsonrpc') != '2.0'
            or not isinstance(request.get('method'), str)
            or ('id' in request and type(request['id']) not in (str, int))):
        return _error(-32600, 'Invalid Request')
    if 'id' not in request:
        return None
    method, identifier, params = request['method'], request['id'], request.get('params', {})
    if not isinstance(params, dict):
        return _error(-32602, 'Invalid params', identifier)
    if method == 'initialize':
        result = dict(protocolVersion='2024-11-05', capabilities={'tools': {}},
                      serverInfo=dict(name='proteus-auto-mcp', version=__version__))
    elif method == 'ping':
        result = {}
    elif method == 'tools/list':
        result = {'tools': TOOLS_SCHEMA}
    elif method == 'tools/call':
        if not isinstance(params.get('name'), str):
            return _error(-32602, 'Missing tool name', identifier)
        with redirect_stdout(sys.stderr):
            report = handle_tool_call(params['name'], params.get('arguments', {}))
        text = json.dumps(report, ensure_ascii=False, allow_nan=False)
        result = dict(content=[dict(type='text', text=text)], isError=report['exitCode'] != 0)
    else:
        return _error(-32601, f'Method not found: {method}', identifier)
    return dict(jsonrpc='2.0', id=identifier, result=result)


def main():
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            response = respond(line)
        except Exception as exc:
            response = _error(-32603, str(exc))
        if response is not None:
            print(json.dumps(response, ensure_ascii=True), flush=True)


if __name__ == '__main__':
    main()
