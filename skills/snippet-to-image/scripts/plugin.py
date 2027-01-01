#!/usr/bin/env python3
"""Manage local snippet-to-image plugins without importing the rendering stack at startup."""
import argparse
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.plugins import manager


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def parser(prog=None):
    common = Parser(add_help=False, allow_abbrev=False)
    common.add_argument('--json', action='store_true', default=argparse.SUPPRESS, help='输出 JSON')
    trust = '仅对可信本地插件执行检查、试绘、打包和安装。检查会执行 Python 入口，子进程不限制代码权限。'
    cli = Parser(prog=prog, parents=[common], allow_abbrev=False, description='离线开发和管理 snippet-to-image 插件。',
                 epilog=trust)
    commands = cli.add_subparsers(dest='command', required=True)
    defaults = {'create': 'ID', 'build': 'ID-preview.png', 'pack': 'ID.zip'}
    for name, help_text in (
            ('list', '列出全部插件和启用状态'), ('info', '查看插件声明和安装位置'),
            ('check', '检查指定插件或全部已启用插件的声明和注册'),
            ('install', '从受信任的本地目录或 ZIP 安装或升级，将在子进程加载插件入口'),
            ('enable', '检查并启用插件'), ('disable', '禁用插件，保留文件'),
            ('test', '实际渲染已启用插件的测试图片'), ('uninstall', '卸载外接插件并备份原目录'),
            ('create', '创建可试绘的插件目录，目标已存在时退出'),
            ('validate', '检查本地目录或 ZIP 的清单、依赖和入口，无需安装'),
            ('build', '在临时目录试绘本地目录或 ZIP 的样例，导出第一页 PNG'),
            ('pack', '检查本地目录或 ZIP，导出可安装的 ZIP')):
        sub = commands.add_parser(name, parents=[common], help=help_text, description=help_text,
                                  epilog=trust if name in ('install', 'validate', 'build', 'pack') else None,
                                  allow_abbrev=False)
        if name in ('install', 'validate', 'build', 'pack'):
            sub.add_argument('source', type=Path, metavar='PATH')
        elif name != 'list':
            sub.add_argument('id', nargs='?' if name == 'check' else None, metavar='ID')
        if name in defaults:
            sub.add_argument('-o', '--output', type=Path, metavar='PATH', help=f'输出路径，默认当前目录下的 {defaults[name]}')
    return cli


def run(args):
    if args.command in ('create', 'validate', 'build', 'pack'):
        from scripts.plugins import scaffold
        if args.command == 'create':
            return scaffold.create(args.id, args.output)
        return scaffold.prepare(args.command, args.source, getattr(args, 'output', None))
    if args.command == 'list':
        return {'plugins': manager.list_plugins()}
    if args.command == 'info':
        return manager.info(args.id)
    if args.command in ('check', 'test'):
        return manager.check(args.id, render=args.command == 'test')
    if args.command == 'install':
        return manager.install(args.source)
    if args.command == 'uninstall':
        return manager.uninstall(args.id)
    return manager.set_enabled(args.id, args.command == 'enable')


def display(command, result):
    if command in ('list', 'info'):
        for item in result['plugins'] if command == 'list' else [result]:
            source = '内置' if item['builtin'] else '外接'
            state = '启用' if item['enabled'] else '禁用'
            print(f"{item['id']}  {item['version']}  {source}  {state}  {item['name']}")
        if command == 'info':
            views = dict.fromkeys(str(v.get('view')) for v in result['views'] if isinstance(v, dict))
            print(f"目录  {result['path']}")
            print(f"入口  {result['entry']}  API {result['api_version']}")
            print('视图  ' + ', '.join(views))
            if deps := result.get('requires'):
                print('依赖  ' + ', '.join(f'{key} >= {version}' for key, version in deps.items()))
    elif command in ('check', 'test', 'validate'):
        for item in result.get('checks', [result]):
            if command == 'test':
                print(f"{item['id']}  渲染通过  {item['width']} × {item['height']} px")
            else:
                print(f"{item['id']}  检查通过  {item['views']} 项视图注册")
        if result.get('disabled'):
            print('跳过已禁用插件  ' + ', '.join(result['disabled']))
    elif command == 'create':
        print(f"已创建 {result['id']}  {result['path']}")
    elif command == 'build':
        print(f"已试绘 {result['id']}  {result['width']} × {result['height']} px  {result['output']}")
    elif command == 'pack':
        print(f"已打包 {result['id']} {result['version']}  {result['output']}")
    else:
        action = {'install': '已安装', 'uninstall': '已卸载', 'disable': '已禁用', 'enable': '已启用'}
        state = '（保留禁用状态）' if command == 'install' and not result['enabled'] else ''
        print(f"{action[command]} {result['id']} {result['version']}{state}")
        if result.get('backup'):
            print(f"原目录备份  {result['backup']}")


def main(argv=None, *, prog=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = parser(prog).parse_args(argv)
        # Keep plugin diagnostics and render progress out of the JSON stream.
        with redirect_stdout(sys.stderr):
            result = run(args)
    except Exception as exc:
        message = str(exc) or type(exc).__name__
        if '--json' in argv:
            print(json.dumps(dict(ok=False, error=message), ensure_ascii=False))
        else:
            print(f'错误  {message}', file=sys.stderr)
        return 2
    if getattr(args, 'json', False):
        print(json.dumps({**result, 'ok': True, 'command': args.command}, ensure_ascii=False, indent=2))
    else:
        display(args.command, result)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
