"""Manage local snippet-to-image plugins without importing the rendering stack at startup."""
import argparse
import zipfile
from contextlib import suppress
from pathlib import Path

from scripts.arguments import SnipParser
from scripts.commands.streams import COMMAND_ERRORS, command_error, write_json
from scripts.plugins import manager


_PLUGIN_ERRORS = COMMAND_ERRORS + (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError)
# ZIP readers can propagate codec errors directly. Both codecs are optional in Python.
with suppress(ImportError):
    import zlib
    _PLUGIN_ERRORS += (zlib.error,)
with suppress(ImportError):
    import lzma
    _PLUGIN_ERRORS += (lzma.LZMAError,)


def parser():
    common = SnipParser(add_help=False)
    common.add_argument('--json', action='store_true', default=argparse.SUPPRESS, help='输出 JSON')
    trust = '仅对可信本地插件执行检查、试绘、打包和安装。检查会执行 Python 入口，子进程不限制代码权限。'
    cli = SnipParser(prog='snip plugin', parents=[common], description='离线开发和管理 snippet-to-image 插件。',
                     epilog=trust)
    commands = cli.add_subparsers(dest='command', required=True)
    defaults = {'create': 'ID', 'build': 'ID-preview.png', 'pack': 'ID.zip'}
    for name, help_text in (
            ('list', '列出全部插件和启用状态'), ('info', '查看插件声明和安装位置'),
            ('check', '检查指定插件，或逐项汇总已启用插件的声明和注册结果'),
            ('install', '从受信任的本地目录或 ZIP 安装或升级，将在子进程加载插件入口'),
            ('enable', '检查并启用插件'), ('disable', '禁用插件，保留文件'),
            ('test', '实际渲染已启用插件的测试图片'), ('uninstall', '卸载外接插件并备份原目录'),
            ('create', '创建可试绘的插件目录，目标已存在时退出'),
            ('manifest', '从本地 registry 插件的注册代码、页面和资源生成清单'),
            ('validate', '检查本地目录或 ZIP 的清单、依赖和入口，无需安装'),
            ('build', '在临时目录试绘本地目录或 ZIP 的样例，导出第一页 PNG'),
            ('pack', '检查本地目录或 ZIP，导出可安装的 ZIP')):
        sub = commands.add_parser(name, parents=[common], help=help_text, description=help_text,
                                  epilog=trust if name in ('install', 'manifest', 'validate', 'build', 'pack') else None)
        if name in ('install', 'manifest', 'validate', 'build', 'pack'):
            sub.add_argument('source', type=Path, metavar='PATH')
        elif name != 'list':
            sub.add_argument('id', nargs='?' if name == 'check' else None, metavar='ID')
        if name in defaults:
            sub.add_argument('-o', '--output', type=Path, metavar='PATH', help=f'输出路径，默认当前目录下的 {defaults[name]}')
        elif name == 'test':
            sub.add_argument('-o', '--output', type=Path, metavar='PNG', help='将试绘结果的第一页保存为 PNG')
        if name == 'create':
            sub.add_argument('--provider', choices=('registry', 'configure'), default='registry',
                             help='默认使用内置插件同款 registry 接口，简单页面可选 configure')
        elif name == 'manifest':
            sub.add_argument('--check', action='store_true', help='只核对现有清单，不写入')
    return cli


def run(args):
    if args.command in ('create', 'manifest', 'validate', 'build', 'pack'):
        from scripts.plugins import scaffold
        if args.command == 'create':
            return scaffold.create(args.id, args.output, provider=args.provider)
        if args.command == 'manifest':
            return scaffold.manifest(args.source, check=args.check)
        return scaffold.prepare(args.command, args.source, getattr(args, 'output', None))
    if args.command == 'list':
        return manager.inventory()
    if args.command == 'info':
        return manager.info(args.id)
    if args.command == 'test' and args.output:
        from scripts.plugins import scaffold
        return scaffold.preview(args.id, args.output)
    if args.command in ('check', 'test'):
        return manager.check(args.id, render=args.command == 'test')
    if args.command == 'install':
        return manager.install(args.source)
    if args.command == 'uninstall':
        return manager.uninstall(args.id)
    return manager.set_enabled(args.id, args.command == 'enable')


def display(command, result):
    if command in ('list', 'info'):
        if command == 'list':
            for issue in result.get('issues', ()):
                print(f"全局故障  {issue['id']}  {issue['error']}")
                print(f"  建议  {issue['hint']}")
        for item in result['plugins'] if command == 'list' else [result]:
            source = '内置' if item['builtin'] else '外接'
            state = '启用' if item['enabled'] else '禁用'
            if item['enabled'] and item.get('status') == 'quarantined':
                state = '已隔离'
            print(f"{item['id']}  {item['version'] or '未知版本'}  {source}  {state}  {item['name']}")
            if item.get('error') and 'stage' in item and 'hint' in item:
                print(f"  故障  {item['stage']}  {item['error']}")
                print(f"  建议  {item['hint']}")
        if command == 'info':
            print(f"目录  {result['path']}")
            if 'entry' not in result:
                return
            views = dict.fromkeys(str(v.get('view')) for v in result['views'] if isinstance(v, dict))
            print(f"入口  {result['entry']}  API {result['api_version']}")
            print('视图  ' + ', '.join(views))
            if deps := result.get('requires'):
                print('依赖  ' + ', '.join(f'{key} >= {version}' for key, version in deps.items()))
    elif command in ('check', 'test', 'validate'):
        for item in result.get('checks', [result]):
            if item.get('ok') is False:
                print(f"{item['id']}  检查失败  {item['stage']}  {item['error']}")
                print(f"  位置  {item['path']}")
                print(f"  建议  {item['hint']}")
            elif command == 'test':
                print(f"{item['id']}  渲染通过  {item['width']} × {item['height']} px")
            else:
                print(f"{item['id']}  检查通过  {item['views']} 项视图注册")
        if result.get('disabled'):
            print('跳过已禁用插件  ' + ', '.join(result['disabled']))
        if result.get('output'):
            print(f"已保存  {result['output']}")
    elif command == 'create':
        print(f"已创建 {result['id']}  {result['path']}")
    elif command == 'manifest':
        status = '已更新' if result['changed'] else '一致'
        print(f"清单{status}  {result['views']} 项视图注册  {result['path']}")
    elif command == 'build':
        print(f"已试绘 {result['id']}  {result['width']} × {result['height']} px  {result['output']}")
    elif command == 'pack':
        print(f"已打包 {result['id']} {result['version']}  {result['output']}")
    else:
        action = {'install': '已安装', 'uninstall': '已卸载', 'disable': '已禁用', 'enable': '已启用'}
        state = '（保留禁用状态）' if command == 'install' and not result['enabled'] else ''
        print(f"{action[command]} {result['id']} {result['version'] or '未知版本'}{state}")
        if result.get('backup'):
            print(f"原目录备份  {result['backup']}")


def main(argv) -> int:
    # argparse records the selected operation before validating its arguments.
    args = argparse.Namespace(command=None)
    try:
        parser().parse_args(argv, namespace=args)
        result = run(args)
    except _PLUGIN_ERRORS as exc:
        return command_error(args.command or 'plugin', argv, exc, prefix='错误')
    ok = args.command != 'check' or result.get('ok') is not False
    if getattr(args, 'json', False):
        write_json({**result, 'ok': ok, 'command': args.command}, indent=2)
    else:
        display(args.command, result)
    return 0 if ok else 2
