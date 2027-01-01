#!/usr/bin/env python3
"""Single command for rendering, discovery, plugins and diagnostics."""
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import __version__
from scripts.arguments import SnipParser, app_frame


HELP = '''snip  离线生成代码、终端和软件界面 PNG

用法  snip <命令> [选项]

出图
  render [FILE] [-o PNG]  渲染一份输入，默认在文件旁生成同名 PNG
  batch MANIFEST          按 JSON 清单批量出图，路径相对清单目录

查软件
  list                    列出可用软件和预设
  info APP                软件概览
  views APP               查看视图和窗口布局
  regions APP             查看可截图和标注的区域
  options APP             查看支持的渲染参数

管理和检查
  plugin <操作>           管理插件，或用 create、validate、build、pack 开发插件
  doctor [--gui]          检查依赖和字体，--gui 会实际试绘
  verify [--suite NAME]   重绘样例并与基准比较
  benchmark [--case CASE] 测量离线出图耗时
  version                 显示版本

示例
  snip render main.py -o code.png
  snip render main.py --app vscode --view editor
  snip options keil --view debug --json
  snip plugin --help

用 snip <命令> --help 查看详细说明。'''


def _application(values, choices):
    from scripts.apps.catalog import REGISTRY, app_name, metadata
    app = values.pop('_app')
    preset = app
    if app not in choices:
        names = metadata(app).get('document', {}).get('presets', [])
        if not names:
            raise ValueError(f'未启用或未知的软件 {app}，用 snip list 查看可用软件')
        preset = names[0]
    values['preset'] = preset
    key = app_name(preset)
    view = values.get('view') or REGISTRY.defaults.get(preset)
    if not view and not any(k in values for k in ('grid', 'structure', 'messages', 'layout', 'sql_file')):
        views = [name for owner, name in REGISTRY.framed if owner == key]
        if 'terminal' in views and any(k in values for k in ('ansi', 'command', 'mysql_table')):
            view = 'terminal'
        elif views:
            view = views[0]
        if view:
            values['view'] = view
    if (key, view) in REGISTRY.framed:
        frames = REGISTRY.framed[key, view].frames
        values.setdefault('frame', app_frame(frames))


def _request(values, parser):
    from scripts.core.manifest import cli_values
    from scripts.core.request import Request
    if '_file' in values:
        if any(k in values for k in ('input', 'text', 'sql_file')):
            raise ValueError('FILE 与 --input、--text、--sql-file 只能选一个')
        values['input'] = values.pop('_file')
    if '_app' in values:
        _application(values, parser.option_specs['preset'].choices)
    if 'output' not in values and 'output_dir' not in values:
        source = values.get('input') or values.get('sql_file')
        if source is None:
            raise ValueError('没有输入文件名，请用 -o 指定输出 PNG')
        target = source.with_suffix('.png')
        if source.suffix.lower() == '.png':
            target = source.with_name(source.stem + '-snippet.png')
        values['output'] = target
    return Request.from_values(cli_values(values, parser.option_specs))


def _render(command, argv):
    from scripts.render_snippet import RenderSession, make_parser, manifest_requests
    if command == 'batch':
        parser = SnipParser(prog='snip batch', description='按 JSON 清单生成 PNG，路径相对清单所在目录。')
        parser.add_argument('manifest', type=Path, metavar='MANIFEST')
        parser.add_argument('--json', action='store_true', help='列出生成的 PNG 绝对路径')
        args = parser.parse_args(argv)
        as_json = args.json
    else:
        parser = make_parser(unified=True)
        values = vars(parser.parse_args(argv))
        as_json = values.pop('_json', False)
    with RenderSession() as session:
        if command == 'batch':
            requests = manifest_requests(args.manifest, make_parser(), protect=session.output.protect_paths)
        else:
            requests = (_request(values, parser),)
        for request in requests:
            session.render(request)
    if as_json:
        outputs = sorted(map(str, session.output.written))
        return dict(ok=True, command=command, count=len(outputs), outputs=outputs)


def _dispatch(command, argv, as_json):
    if command in ('render', 'batch'):
        if as_json:
            with redirect_stdout(sys.stderr):
                data = _render(command, argv)
            print(json.dumps(data, ensure_ascii=False))
        else:
            _render(command, argv)
        return 0
    if command in ('list', 'info', 'views', 'regions', 'options'):
        from scripts import inspect_cli
        return inspect_cli.main([command, *argv])
    if command == 'plugin':
        from scripts import plugin
        return plugin.main(argv, prog='snip plugin')
    if command == 'doctor':
        from scripts import doctor
        return doctor.main(argv, prog='snip doctor', parser_class=SnipParser)
    if command in ('verify', 'benchmark'):
        if command == 'verify':
            from tools import verify as tool
        else:
            from tools import benchmark as tool
        return tool.main(argv, prog='snip ' + command, parser_class=SnipParser)
    if command in ('version', '--version', '-V'):
        parser = SnipParser(prog='snip version', description='显示本机 snip 版本')
        parser.add_argument('--json', action='store_true')
        if parser.parse_args(argv).json:
            print(json.dumps(dict(ok=True, command='version', version=__version__)))
        else:
            print(f'snip {__version__}')
        return 0
    raise ValueError(f'未知命令 {command}，用 snip --help 查看命令列表')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ('-h', '--help'):
        print(HELP)
        return 0
    as_json = '--json' in (argv[:argv.index('--')] if '--' in argv else argv)
    try:
        return _dispatch(argv[0], argv[1:], as_json)
    except (OSError, RuntimeError, ValueError, ImportError) as exc:
        if as_json:
            print(json.dumps(dict(ok=False, command=argv[0], error=str(exc)), ensure_ascii=False))
        else:
            print(f'snip {argv[0]}  {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
