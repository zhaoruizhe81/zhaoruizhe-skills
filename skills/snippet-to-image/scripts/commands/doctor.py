"""Report installation diagnostics for snip doctor."""
import json
import sys

from scripts import __version__, diagnostics
from scripts.arguments import SnipParser


def main(argv) -> int:
    parser = SnipParser(prog='snip doctor', description='检查本机 Python 环境、依赖和字体。')
    parser.add_argument('--gui', action='store_true', help='启动 Chromium，离线试绘并检查模板')
    parser.add_argument('--json', action='store_true', help='输出 JSON')
    args = parser.parse_args(argv)
    result = dict(version=__version__, **diagnostics.inspect(args.gui))
    result['ok'] = not result['errors']
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"snippet-to-image {__version__}  Python {result['python']}  {result['platform']}")
        for name in ('packages', 'fonts', 'gui'):
            if name in result:
                print('  '.join(f'{key}={value}' for key, value in result[name].items()))
        for error in result['errors']:
            print(error, file=sys.stderr)
        for key in ('install', 'browser_install'):
            if key in result:
                print(result[key], file=sys.stderr)
    return int(not result['ok'])
