#!/usr/bin/env python3
"""Single command for rendering, discovery, plugins and diagnostics."""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import __version__
from scripts.arguments import SnipParser
from scripts.commands.streams import write_json


HELP = '''snip  离线生成代码、终端和软件界面 PNG

用法  snip <命令> [选项]

出图
  render [FILE] [-o PNG]  渲染一份输入，默认在文件旁生成同名 PNG
  batch MANIFEST          按 JSON 清单批量出图，路径相对清单目录

查软件
  list                    列出可用软件和样式
  info APP                软件概览
  views APP               查看视图和窗口布局
  regions APP             查看可截图和标注的区域
  options APP             查看支持的渲染参数

管理和检查
  plugin <操作>           管理插件，或用 create、manifest、validate、build、pack 开发插件
  doctor [--gui]          检查插件、依赖和字体，--gui 会实际试绘
  verify [--suite NAME]   重绘样例并与基准比较
  benchmark [--case CASE] 测量离线出图耗时
  version                 显示版本

示例
  snip render main.py -o code.png
  snip render main.py --app vscode --view editor
  snip options keil --view debug --json
  snip plugin --help

用 snip <命令> --help 查看详细说明。'''


def _dispatch(command, argv):
    if command == '_plugin_worker':
        from scripts.plugins import worker
        return worker.main(argv)
    if command in ('render', 'batch'):
        from scripts.commands import render
        return render.main(argv, batch=command == 'batch')
    if command in ('list', 'info', 'views', 'regions', 'options'):
        from scripts.commands import inspect
        return inspect.main([command, *argv])
    if command == 'plugin':
        from scripts.commands import plugin
        return plugin.main(argv)
    if command == 'doctor':
        from scripts.commands import doctor
        return doctor.main(argv)
    if command in ('verify', 'benchmark'):
        if command == 'verify':
            from tools import verify as tool
        else:
            from tools import benchmark as tool
        return tool.main(argv, prog='snip ' + command, parser_class=SnipParser, emit=write_json)
    if command in ('version', '--version', '-V'):
        parser = SnipParser(prog='snip version', description='显示本机 snip 版本')
        parser.add_argument('--json', action='store_true')
        if parser.parse_args(argv).json:
            write_json(dict(ok=True, command='version', version=__version__))
        else:
            print(f'snip {__version__}')
        return 0
    raise ValueError(f'未知命令 {command}，用 snip --help 查看命令列表')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ('-h', '--help'):
        print(HELP)
        return 0
    try:
        from scripts.plugins.lifecycle import generation
        with generation().bind():
            return _dispatch(argv[0], argv[1:])
    except (OSError, RuntimeError, ValueError, ImportError) as exc:
        if '--json' in (argv[:argv.index('--')] if '--' in argv else argv):
            write_json(dict(ok=False, command=argv[0], error=str(exc)))
        else:
            print(f'snip {argv[0]}  {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
