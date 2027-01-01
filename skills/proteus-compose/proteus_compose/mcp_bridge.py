"""Map MCP arguments onto the same command service as prq.py."""
from pathlib import Path
from sys import float_info
from time import monotonic

from . import cli, diagnostics
from .evidence_io import EvidenceMissing, ROOT, evidence_file
from .manifest_common import _CONTROL, _filename
from .manifest_v2 import validate_v2
from .pipeline import check
from .validation import fields, read_json, require


def _schema(command, description, required, **properties):
    return dict(name='proteus_' + command, description=description,
                inputSchema=dict(type='object', required=required, additionalProperties=False,
                                 properties=properties))


def tool_schemas():
    # Reuse the v2 schema, expanding its local references for clients without $defs support.
    schema = read_json(ROOT / 'schemas/manifest.v2.schema.json')

    def expand(node):
        if isinstance(node, list):
            return [expand(item) for item in node]
        if not isinstance(node, dict):
            return node
        if '$ref' in node:
            node = {**schema['$defs'][node['$ref'].split('/')[-1]], **node}
        return {k: expand(v) for k, v in node.items() if k != '$ref'}

    text = dict(type='string', minLength=1)
    flag = dict(type='boolean', default=False)
    seconds = dict(type='number', exclusiveMinimum=0, description='暂停取帧前的运行墙钟秒数')
    topology = {key: expand(schema['properties'][key]) for key in _TOPOLOGY}
    topology['components']['minItems'] = 1
    return [
        _schema('validate', '校验清单。syntax_only 仅作静态检查。', ['manifest'],
                manifest=text, syntax_only=flag),
        _schema('compose', '从清单生成工程并严格回读。replace 仅更新本工具已发布且未改动的输出。', ['manifest', 'output'],
                manifest=text, output=text, snapshots=flag, replace=flag),
        _schema('verify', '在独立副本上核对 SDF 与 ERC。sim_seconds 需启用 frames。',
                ['project', 'manifest'], project=text, manifest=text, out=text,
                frames=flag, sim_seconds=seconds),
        _schema('build_circuit', '旧接口。转成 v2 清单生成新工程，再用独立副本核对 SDF、ERC 并取帧。',
                ['tag', 'out_dir', 'components', 'nets'], tag=text, title=text, out_dir=text,
                sim_seconds=dict(seconds, default=2.2), **topology),
    ]


_TOPOLOGY = ('components', 'nets', 'power_pins', 'ground_pins')
_COMMANDS = {
    'proteus_validate': ('validate', ('manifest',), ('syntax_only',)),
    'proteus_compose': ('compose', ('manifest', 'output'), ('snapshots', 'replace')),
    'proteus_verify': ('verify', ('project', 'manifest'), ('out', 'frames', 'sim_seconds')),
}


def path_arg(args, key):
    value = args[key]
    require(isinstance(value, str) and value.strip() and not _CONTROL.search(value),
            f'/{key}: 须为非空路径字符串')
    # A filename such as --help must never invoke argparse's process exit.
    return str(Path(value).absolute()) if value.startswith('-') else value


def _seconds(value):
    require(type(value) in (int, float) and 0 < value <= float_info.max, '/sim_seconds: 须为有限正数')
    return str(value)


def _invoke(command, required, optional, args):
    fields(args, '', required, optional)
    argv = [command, path_arg(args, required[0])]
    for name in required[1:]:
        argv.extend(['--' + name, path_arg(args, name)])
    for name in optional:
        if name not in args:
            continue
        if name == 'out':
            argv.extend(['--out', path_arg(args, name)])
        elif name == 'sim_seconds':
            argv.extend(['--sim-seconds', _seconds(args[name])])
        else:
            require(type(args[name]) is bool, f'/{name}: 须为布尔值')
            if args[name]:
                argv.append('--' + name.replace('_', '-'))
    return cli.run_command(argv)


def _legacy_artifacts(report, verification):
    checks = verification['checks']
    for name in ('readback', 'open', 'sdf', 'erc'):
        if checks.get(name, {}).get('status') != 'pass':
            raise EvidenceMissing(f'缺少成功的 {name} 记录')
    errors = verification.get('erc', {}).get('errors')
    if type(errors) is not int or not verification.get('originalsUnchanged'):
        raise EvidenceMissing('缺少 ERC 计数或原件核对记录')
    require(errors == 0, f'ERC 报告 {errors} 个错误')
    frames = verification.get('frames', [])
    if len(frames) != 4 or not verification.get('sdf'):
        raise EvidenceMissing('缺少验证副本的 SDF 或仿真帧')
    folder = Path(verification['reportPath']).parent
    sdf, frame = verification['sdf'], frames[-1]
    raw = evidence_file(folder, sdf['file'], sdf['sha256'])
    png = evidence_file(folder, frame['file'], frame['sha256'])
    from PIL import Image
    with Image.open(png) as image:
        size = list(image.size)
    report.update(sdf=str(raw), sdf_matched=True, sdf_summary=sdf['summary'],
                  png=str(png), png_size=size, erc_errors=errors)


def _legacy_build(args, report):
    start = monotonic()
    fields(args, '', ('tag', 'out_dir', 'components', 'nets'),
           ('title', 'sim_seconds', 'power_pins', 'ground_pins'))
    tag = args['tag']
    _filename(tag, '/tag')
    title = args.get('title', tag)
    _filename(title, '/title')
    folder = Path(path_arg(args, 'out_dir')).absolute()
    duration = _seconds(args.get('sim_seconds', 2.2))
    manifest = {k: args[k] for k in _TOPOLOGY if k in args}
    manifest.update(schemaVersion=2, name=title)
    source = folder / '.prq' / f"mcp-{report['runId']}.json"
    project = folder / f'{tag}.pdsprj'
    # Reject bad topology before touching the output directory or loading a library.
    report.pop('stage')
    check(report, 'syntax', lambda: validate_v2(manifest, source.parent))
    check(report, 'manifest', lambda: diagnostics.write_new(source, manifest))
    report.update(tag=tag, manifest=str(source), sim_seconds=float(duration))
    compose = cli.run_command(['compose', str(source), '-o', str(project)])
    report.update(compose=compose, published=compose['published'], checks=compose['checks'].copy())
    last = compose
    if compose['exitCode'] == 0:
        report.update(pdsprj=str(project), stage='verify')
        built = compose['artifacts'].get(project.name)
        if not built or compose['checks']['readback']['status'] != 'pass':
            raise EvidenceMissing('缺少严格回读或工程摘要')
        evidence_file(folder, project.name, built)
        evidence_file(source.parent, source.name, compose['inputs']['manifest'])
        last = cli.run_command(['verify', str(project), '--manifest', str(source),
                                '--out', str(folder / 'verification'), '--frames', '--sim-seconds', duration])
        report['verify'] = last
        for key, item in last['checks'].items():
            if item.get('status') != 'untested' or key not in ('generate', 'route', 'publish'):
                report['checks'][key] = item
        erc = last.get('erc', {})
        # A zero glyph in an inconclusive review is not a zero-error verdict.
        report['erc_errors'] = erc.get('errors') if last['checks']['erc']['status'] == 'pass' else (
            erc.get('numericCount') or None)
        if last['exitCode'] == 0:
            require(last['inputs'].get('project') == built and
                    last['inputs'].get('manifest') == compose['inputs']['manifest'], '两阶段输入摘要不符')
            _legacy_artifacts(report, last)
    for key in ('inputs', 'stage', 'exitCode', 'status', 'protocolVersion', 'diagnostics', 'error'):
        if key in last:
            report[key] = last[key]
    report.update(ok=last['exitCode'] == 0, elapsed_sec=round(monotonic() - start, 3))
    return report


def handle_tool_call(name, args):
    command = _COMMANDS.get(name) if isinstance(name, str) else None
    report = diagnostics.new_report(command[0] if command else str(name))
    report.update(stage='arguments', ok=False)
    try:
        if command:
            return _invoke(*command, args)
        if name == 'proteus_build_circuit':
            return _legacy_build(args, report)
        return _library_tool(name, args, report)
    except Exception as exc:
        code = 3 if isinstance(exc, EvidenceMissing) else 1 if isinstance(exc, (ValueError, KeyError)) else 2
        report.update(error=str(exc) or type(exc).__name__)
        key = 'CLI.ARGUMENT' if code == 1 and report.get('stage') == 'arguments' else None
        return diagnostics.finish(report, code, error_code=key)


def _library_tool(name, args, report):
    from .runtime import ensure_bundled_core
    from .validation import integer
    if name == 'proteus_search_devices':
        fields(args, '', ('query',), ('limit',))
        limit = args.get('limit', 25)
        integer(limit, 1, 100, '/limit')
        query = args['query']
        require(isinstance(query, str) and query.strip(), '/query: 须为非空字符串')
        result = cli.run_command(['search', '--limit', str(limit), '--', query])
        if result['exitCode'] == 0:
            matches = [dict(device=item['name'], library=item['library']) for item in result['result']['matches']]
            result.update(matches=matches, count=len(matches))
        return result
    if name == 'proteus_inspect_device':
        fields(args, '', ('device',))
        device = args['device']
        require(isinstance(device, str) and device.strip(), '/device: 须为非空字符串')
    elif name == 'proteus_diagnose_project':
        fields(args, '', ('pdsprj_path',), ('out_annotated_png',))
        path = Path(path_arg(args, 'pdsprj_path'))
        out = Path(path_arg(args, 'out_annotated_png')) if 'out_annotated_png' in args else None
        if out:
            require(out.suffix.lower() == '.png' and not (out.exists() or out.is_symlink()),
                    '/out_annotated_png: 需要新的 PNG 文件路径')
            require(path.with_suffix('.png').is_file(), '缺少工程同名 PNG')
    else:
        raise ValueError(f'未知的 MCP 工具 {name}')
    report['stage'] = 'library'
    ensure_bundled_core()
    from core.lib_scanner import ProteusLibScanner
    scanner = ProteusLibScanner()
    report['stage'] = 'lookup'
    if name == 'proteus_inspect_device':
        report.update(scanner.scan_device(device).to_dict())
    else:
        from core.project_inspector import ProteusProjectInspector
        report.update(ProteusProjectInspector(scanner=scanner).inspect_pdsprj(
            path, source_png_path=None if out else '', out_annotated_png=out).to_dict())
    report.update(ok=True, stage='complete')
    return diagnostics.finish(report, 0)
