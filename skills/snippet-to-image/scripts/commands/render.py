"""Render a single request or a batch with one session and a shared output policy."""
import sys
from pathlib import Path

from scripts.apps.catalog import application_defaults
from scripts.arguments import SnipParser
from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.streams import write_json
from scripts.core.manifest import cli_values, read_manifest
from scripts.core.request import request_type
from scripts.core.session import RenderSession
from scripts.diagnostics import plugin_health


def _manifest_inputs(manifest, data, parser):
    # Preflight the effective jobs, never the unmerged defaults. Keep errors in render order.
    yield from batch_items(manifest, parser, data=data, indexing=True)


def _request(values, parser):
    if '_file' in values:
        if any(k in values for k in ('input', 'text', 'sql_file')):
            raise ValueError('FILE 与 --input、--text、--sql-file 只能选一个')
        values['input'] = values.pop('_file')
    if 'input' in values:
        # All consumers (including scene-relative images) need the same base directory.
        values['input'] = values['input'].expanduser()
    application_defaults(values)
    if 'output' not in values and 'output_dir' not in values:
        source = values.get('input') or values.get('sql_file')
        if source is None:
            raise ValueError('没有输入文件名，请用 -o 指定输出 PNG')
        suffix = '-snippet.png' if source.suffix.lower() == '.png' else '.png'
        values['output'] = source.with_name(source.stem + suffix)
    return request_type().from_values(cli_values(values, parser.option_specs))


def _parse_render(argv, parser):
    values = vars(parser.parse_args(argv))
    as_json = values.pop('_json', False)
    return _request(values, parser), as_json


def read_requests(argv, parser):
    request, _ = _parse_render(argv, parser)
    yield request


def manifest_requests(path, parser, *, protect=None):
    manifest = path.expanduser()
    data = read_manifest(manifest)
    if protect is not None:
        protect(_manifest_inputs(manifest, data, parser), manifest=manifest)
    for index, fields, origins in batch_items(manifest, parser, data=data):
        yield request_type().from_values(fields, origins=origins, index=index, base=manifest.parent)


def main(argv, *, batch=False):
    parser = make_parser()
    if batch:
        command = SnipParser(prog='snip batch', description='按 JSON 清单生成 PNG，路径相对清单所在目录。')
        command.add_argument('manifest', type=Path, metavar='MANIFEST')
        command.add_argument('--json', action='store_true', help='列出生成的 PNG 绝对路径')
        args = command.parse_args(argv)
        as_json = args.json
    else:
        request, as_json = _parse_render(argv, parser)
    with RenderSession() as session:
        session.output.progress_to_stderr = as_json
        requests = (manifest_requests(args.manifest, parser, protect=session.output.protect_paths)
                    if batch else (request,))
        for request in requests:
            session.render(request)
    issues = plugin_health()['issues']
    if as_json:
        outputs = sorted(map(str, session.output.written))
        result = dict(ok=True, command='batch' if batch else 'render', count=len(outputs), outputs=outputs)
        if issues:
            result['issues'] = issues
        write_json(result)
    elif issues:
        print(f'已跳过 {len(issues)} 项插件故障，用 snip doctor 查看原因和修复建议。', file=sys.stderr)
    return 0
