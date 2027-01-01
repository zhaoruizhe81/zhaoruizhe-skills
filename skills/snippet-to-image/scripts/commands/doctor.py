"""Report installation diagnostics for snip doctor."""
import json
import sys
from contextlib import redirect_stdout

from scripts import __version__, diagnostics
from scripts.arguments import SnipParser


def main(argv) -> int:
    parser = SnipParser(prog='snip doctor', description='检查本机 Python 环境、依赖、字体和插件清单。默认不加载插件入口。')
    parser.add_argument('--gui', action='store_true', help='启动 Chromium，离线试绘文档和可用的内置插件')
    parser.add_argument('--json', action='store_true', help='输出 JSON')
    args = parser.parse_args(argv)
    with redirect_stdout(sys.stderr):
        result = dict(version=__version__, **diagnostics.inspect(args.gui))
    result['ok'] = not result['errors']
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"snippet-to-image {__version__}  Python {result['python']}  {result['platform']}")
        for name in ('packages', 'fonts', 'gui'):
            if name in result:
                print('  '.join(f'{key}={value}' for key, value in result[name].items()))
        plugins = result['plugins']
        print(f"插件  健康 {len(plugins['healthy'])}  隔离 {len(plugins['quarantined'])}  禁用 {len(plugins['disabled'])}")
        if plugins['disabled']:
            print('跳过已禁用插件  ' + '、'.join(plugins['disabled']))
        for error in result['errors']:
            print(error, file=sys.stderr)
        for key in ('install', 'browser_install'):
            if key in result:
                print(result[key], file=sys.stderr)
    return int(not result['ok'])
