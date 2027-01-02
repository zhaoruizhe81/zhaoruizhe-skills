"""Read the active render declarations without loading providers or a browser."""
import argparse
import sys
from dataclasses import fields

from .streams import write_json


COMMANDS = {
    'list': '列出已启用的软件和可用预设',
    'info': '查看软件概览、默认视图和界面版本',
    'views': '列出文档和窗口视图及其 --frame 模式',
    'regions': '查看 --region 和标注可用的候选区域',
    'options': '查看通用参数和视图专属参数',
}
FILTERS = ('regions', 'options')
RENDER_HINT = 'snip render 可用 --app 指定软件或预设，用 -o 指定输出 PNG。'


def _help(command):
    if command not in COMMANDS:
        return '\n'.join(f'snip {key}  {value}' for key, value in COMMANDS.items())
    usage = f'snip {command}' + ('' if command == 'list' else ' <软件 ID 或预设>')
    if command in FILTERS:
        usage += ' [--view 视图] [--frame 模式]'
    lines = [COMMANDS[command], f'用法  {usage} [--json]', '--json  输出 JSON']
    if command != 'list':
        lines.append('用 snip list 查看软件 ID、预设和别名。')
    if command in FILTERS:
        lines.append('用 snip views <软件> 查看视图和模式。省略筛选条件时合并所有匹配项。')
    if command == 'options':
        lines.append(RENDER_HINT)
    return '\n'.join(lines)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(f'参数格式有误，请查看 {self.prog} --help')


def _parse(command, argv):
    if command not in COMMANDS:
        raise ValueError(f'未知查询命令 {command}，可选 {"、".join(COMMANDS)}')
    parser = _Parser(prog=f'snip {command}', add_help=False, allow_abbrev=False)
    parser.set_defaults(app=None, view=None, frame=None)
    if command != 'list':
        parser.add_argument('app', nargs='?')
    if command in FILTERS:
        parser.add_argument('--view')
        parser.add_argument('--frame')
    args, extra = parser.parse_known_args(argv)
    if extra:
        raise ValueError(f'{parser.prog} 不支持参数 {" ".join(extra)}，请查看 {parser.prog} --help')
    if command != 'list' and not args.app:
        raise ValueError(f'请指定软件 ID 或预设，用法为 snip {command} <软件>')
    return args


def _unique(values):
    return list(dict.fromkeys(values))


def _select(rows, view, frame):
    if view is not None:
        choices = _unique(row['view'] for row in rows)
        if view not in choices:
            raise ValueError(f'未知视图 --view {view}，可选 {"、".join(choices)}')
        rows = [row for row in rows if row['view'] == view]
    if frame is not None:
        choices = _unique(f for row in rows for f in row['frames'])
        if frame not in choices:
            raise ValueError(f'当前选择不支持 --frame {frame}，可选 {"、".join(choices)}')
        rows = [dict(row, frames=[frame]) for row in rows if frame in row['frames']]
    return rows


def _regions(row, data):
    if 'template' in row:
        return data['templates'][row['template']]['targets']
    # SQL documents can add a query above the panel. Line numbers then refer to the query.
    names = {'workspace', 'line-N'}
    if row.get('panel_flag'):
        names.update(('query', 'grid' if row['grid'] else 'messages'))
    else:
        names.add('text')
    return [name for name in data['document_targets'] if name in names]


def _region_groups(rows, data):
    groups = {}
    for row in rows:
        targets = _regions(row, data)
        template = row.get('template')
        group = groups.setdefault((template, tuple(targets)), dict(template=template, regions=targets, views={}))
        group['views'].setdefault(row['view'], []).extend(row['frames'])
    return list(groups.values())


# The renderer currently declares English help. Keep names, types and limits in its parser.
_HELP = {
    'input': '本地输入文件', 'text': '直接输入的内容', 'output': 'PNG 输出路径',
    'sql_file': '按 SQL 语句分图，SSMS 按 GO 分批', 'output_dir': 'SQL 分图输出目录',
    'lexer': '代码高亮语言', 'ansi': '重放终端样式', 'plain_text': '按纯文本显示',
    'grid': '结果表格', 'structure': '表结构', 'messages': '执行消息', 'mysql_table': '生成 MySQL 文本表格',
    'decode_escapes': '解码一次转义字符', 'preset': '软件预设', 'view': '视图名称',
    'font': '已安装的字体名称', 'font_size': '字号（像素）', 'line_gap': '额外行距（像素）',
    'max_columns': '折行列宽，表格按单元格计算', 'split_lines': '每页行数或记录数',
    'line_numbers': '显示行号', 'tab_size': '制表位列数', 'scale': '输出像素倍率，须为正数',
    'dpi': 'PNG 分辨率元数据', 'ui_os': '客户端系统外观', 'frame': '窗口模式',
    'width': '窗口宽度（CSS 像素），缩放后也须满足模板最小宽度',
    'tabs': '标签名称，逗号分隔', 'active_tab': '选中标签的序号', 'ui_version': '界面版本',
    'locale': '界面语言', 'ui_scale': '固定窗口宽度下的界面缩放比例',
    'region': '截取可见区域，候选名称见 snip regions', 'annotations': '方框或箭头标注数组',
    'os': '会话系统', 'command': '仅显示命令，不执行', 'shell': '命令行环境',
    'username': '提示符用户名', 'hostname': '提示符主机名', 'cwd': '提示符工作目录',
    'rows': '末尾可见行数', 'box': '标记行号范围或文本', 'right_input': '右侧日志文件',
    'right_text': '右侧文本', 'clock': '按本地渲染时间显示日期', 'right_tabs': '右侧标签名称',
    'right_active_tab': '选中的右侧标签序号', 'focus': '获得焦点的窗格', 'split': '左侧宽度百分比',
    'right_box': '右侧标记范围或文本', 'layout': '查询和结果的组合布局', 'result': '导出的查询结果文件',
    'select_cell': '选中单元格，行列从 1 开始', 'active_result': '选中的结果序号',
    'connection': '连接名称', 'database': '数据库名称', 'tables': '表名，逗号分隔',
    'highlight_lines': '选中的 SQL 行号范围', 'catalog_file': '本地目录快照或 Access 数据库',
    'record': '当前窗体记录序号', 'editor_input': '与日志配对的源码文件', 'editor_text': '与日志配对的源码文本',
    'run_name': '运行或调试配置名称', 'project': '项目名称或根路径', 'project_tree': '项目树条目',
    'current_line': '当前源码行号', 'breakpoints': '断点行号，逗号分隔', 'variable': '调试或监视变量',
    'cells': '按原始顺序选择单元格', 'active_cell': '高亮原始单元格序号', 'split_cells': '每页单元格数',
    'notebook_name': '笔记本名称', 'execution_count': '单段源码的执行序号', 'cell_output': '已保存的标准输出',
    'packet_number': '原始包号', 'packet_field': '选中的字段及字节范围', 'vm_name': '虚拟机名称',
    'vm_device': '设置中的硬件面板', 'node': '选中的节点或对象', 'panel': '当前子页',
    'icon_color': '拓扑图标配色', 'show_ports': '显示链路端口名', 'job_id': '作业 ID',
    'stage_id': '阶段 ID', 'query_id': '查询执行 ID 或执行计划语句序号', 'interpreter': '解释器名称或路径',
    'register': '寄存器快照', 'memory': '十六进制地址和字节',
}


def _view_fields(row):
    """Select candidates from the declaration. Never call a provider's validation hooks."""
    names = set(row['options']) | set(row['modes'])
    query = row.get('query', {})
    if row.get('document'):
        names.update(('max_columns', 'split_lines', 'line_numbers', 'os'))
    else:
        names.update(('ui_version', 'locale', 'ui_scale'))
        if row['line_numbers']:
            names.add('line_numbers')
    if row['prompt']:
        names.update(('command', 'shell', 'username', 'hostname', 'cwd', 'os'))
    if row.get('panel_flag'):
        names.update((row['panel_flag'], 'layout', 'result', 'lexer'))
    elif row['modes'] and not query.get('literal'):
        names.add('decode_escapes')
    if query:
        names.add('result')
    if row['grid']:
        names.add('select_cell')
    if row.get('panel_flag') or query.get('sql_file') or (row.get('document') and row['view'] == 'editor'):
        names.update(('sql_file', 'output_dir'))
    if 'with_editor' in row:
        names.add('lexer')
    return names


def _options(rows, presets, surfaces):
    from scripts.cli import SECTIONS, make_parser, public_name
    from scripts.core import limits
    from scripts.core.presentation import parse_annotations
    from scripts.plugins.namespaces import owners, qualified_flag

    common = {'input', 'text', 'output', 'preset', 'view', 'frame', 'font', 'font_size', 'line_gap', 'tab_size',
              'scale', 'dpi', 'ui_os', 'region', 'annotations'}
    selected = common.union(*map(_view_fields, rows))
    choices = dict(preset=presets, view=_unique(r['view'] for r in rows),
                   frame=_unique(f for r in rows for f in r['frames']),
                   ui_os=_unique(p for r in rows for p in r['platforms']),
                   ui_version=_unique(v for s in surfaces for v in s.get('ui_versions', [s['ui_version']])),
                   locale=_unique(v for s in surfaces for v in s['locales']))
    bounds = dict(dpi=(1, limits.MAX_DPI), tab_size=(1, limits.MAX_TAB_SIZE))
    if all('template' in r for r in rows):
        bounds.update(font_size=(6, 96), line_gap=(0, 96))
    app = presets[0]
    actions = make_parser().option_specs.for_app(app)
    result = {}
    for group in SECTIONS:
        for field in fields(group):
            key = field.name
            apps = owners(group, key)
            if key not in selected or (apps and app not in apps):
                continue
            action = actions[key]
            kind = 'bool' if action.nargs == 0 else (action.type or str).__name__.lower()
            item = dict(flag=action.option_strings[-1], type='json' if action.type is parse_annotations else kind,
                        scope='common' if key in common else 'view', group=getattr(group, 'cli_group', group.__name__),
                        help=_HELP.get(key, (action.help or '').replace('%%', '%')),
                        repeated=field.metadata['arg'].get('action') == 'append')
            if action.metavar:
                item['metavar'] = action.metavar
            aliases = action.option_strings[:-1]
            if apps:
                item.update(qualified_flag=qualified_flag(app, key), qualified_name=f'{app}.{key}')
                short = '--' + public_name(key).replace('_', '-')
                if short != item['flag']:
                    aliases.append(short)
                aliases.extend('--' + alias for alias in field.metadata.get('aliases', ()))
            if aliases:
                item['aliases'] = aliases
            if values := choices.get(key, action.choices):
                item['choices'] = list(values)
            if span := bounds.get(key, field.metadata.get('bounds')):
                item['minimum'], high = span
                if key == 'width':
                    minimum = min(r['min_width'] for r in rows if 'width' in r['options'])
                    item['minimum'] = max(minimum, item['minimum'])
                if high is not None:
                    item['maximum'] = high
            if key == 'preset':
                item['type'] = 'str'
            result[public_name(key)] = item
    return result


def _query(command, args):
    from scripts.apps.catalog import app_name
    from scripts.diagnostics import capabilities, plugin_health
    from scripts.plugins.discovery import unavailable

    data = capabilities()
    apps = {key: dict(id=key, name=p['name'], version=p['version'], builtin=p['builtin'], presets=[])
            for key, p in sorted(data['plugins'].items())}
    for name, preset in data['presets'].items():
        apps[preset['app']]['presets'].append(name)
    if command == 'list':
        result = dict(apps=list(apps.values()))
        if issues := plugin_health()['issues']:
            result['issues'] = issues
        return result
    app = app_name(args.app)
    if app not in apps:
        if reason := unavailable(args.app):
            raise ValueError(reason)
        raise ValueError(f'未知软件或预设 {args.app}，请用 snip list 查看已启用的软件')
    result = apps[app]
    preset = data['presets'].get(args.app, {})
    rows = _select([r for r in data['views'] if r['app'] == app], args.view, args.frame)
    surfaces = [data['templates'][key] for key in _unique(r['template'] for r in rows if 'template' in r)]
    if 'ui_version' in preset:
        result['ui_version'] = preset['ui_version']
        surfaces = [dict(s, ui_versions=[preset['ui_version']]) for s in surfaces]
    if command == 'info':
        result.update(default_view=preset.get('default_view', 'auto'), views=_unique(r['view'] for r in rows),
                      ui_versions=_unique(v for s in surfaces for v in s.get('ui_versions', [s['ui_version']])),
                      locales=_unique(v for s in surfaces for v in s['locales']))
    elif command == 'views':
        result['views'] = rows
    elif command == 'regions':
        groups = _region_groups(rows, data)
        result.update(groups=groups, regions=_unique(v for group in groups for v in group['regions']),
                      note='窗口区域按模板声明列出，多个视图可能共用同一份候选列表。仅可截取当前视图、模式和内容中实际可见的区域。')
        if 'line-N' in result['regions']:
            result['note'] += '文档的 line-N 从本页第 1 个显示行算起，组合图中指查询行。'
    else:
        result.update(options=_options(rows, _unique([app, *result['presets']]), surfaces),
                      note='列出匹配视图声明的候选参数并集。实际组合还受输入内容、窗口模式和插件校验限制。' + RENDER_HINT)
    return result


def _describe(item):
    types = dict(bool='开关', str='文本', path='路径', int='整数', float='数值', json='JSON')
    details = [types.get(item['type'], item['type'])]
    if item.get('metavar') and item['metavar'] not in details:
        details.append(item['metavar'])
    if 'choices' in item:
        details.append('、'.join(item['choices']))
    if 'minimum' in item:
        low = item['minimum']
        details.append(f"{low}～{item['maximum']}" if 'maximum' in item else f'≥ {low}')
    if item['repeated']:
        details.append('可重复')
    spellings = [item['flag'], *item.get('aliases', [])]
    if item.get('qualified_flag') and item['qualified_flag'] not in spellings:
        spellings.append(item['qualified_flag'])
    flags = '、'.join(spellings)
    return f"  {flags}  {'  '.join(details)}  {item['help']}".rstrip()


def _display(command, data):
    if command == 'list':
        print(f"已启用 {len(data['apps'])} 款软件    软件 ID  名称  可用样式（--app）")
        for app in data['apps']:
            print(f"{app['id']:<17} {app['name']}  {'、'.join(app['presets'])}")
        if issues := data.get('issues'):
            active = {app['id'] for app in data['apps']}
            names = [f"外接 {i['id']}" if i['id'] in active else i['id'] for i in issues[:3]]
            label = '、'.join(names) + ('等' if len(issues) > 3 else '')
            config = any(i['stage'] in ('state', 'discovery') for i in issues)
            title = '插件检查发现异常' if config else f'已隔离 {len(issues)} 个故障插件'
            print(f'{title}（{label}），用 snip doctor 查看原因和修复建议。')
        return
    print(f"{data['name']}  ({data['id']})")
    if command == 'info':
        print(f"插件版本  {data['version']}  {'内置' if data['builtin'] else '外接'}")
        print('可用预设  ' + '、'.join(data['presets']))
        print('预设默认视图  ' + ('按内容自动选择' if data['default_view'] == 'auto' else data['default_view']))
        print('视图  ' + '、'.join(data['views']))
        if data['ui_versions']:
            print('界面版本  ' + '、'.join(data['ui_versions']) + '    语言  ' + '、'.join(data['locales']))
    elif command == 'views':
        print('视图（--view）  类型  窗口模式（--frame）')
        for row in data['views']:
            kind = '文档' if row.get('document') else f"窗口 {row['template']}"
            default = f"默认 {row['default_frame']}"
            if row['framed']:
                default = f"使用 --app 时优先，{default}"
            elif row.get('with_editor', row['default_frame']) != row['default_frame']:
                default += f"，配源码时为 {row['with_editor']}"
            print(f"{row['view']:<15} {kind}  {'、'.join(row['frames'])}  （{default}）")
    elif command == 'regions':
        for group in data['groups']:
            print(('窗口 ' + group['template'] if group['template'] else '文档') + '  ' +
                  '、'.join(f"{name} ({'/'.join(frames)})" for name, frames in group['views'].items()))
            print('  ' + '、'.join(group['regions']))
    else:
        for scope, title in (('common', '通用参数'), ('view', '视图专属参数')):
            print(title)
            for item in data['options'].values():
                if item['scope'] == scope:
                    print(_describe(item))
    if 'note' in data:
        print(data['note'])


def main(argv) -> int:
    stop = argv.index('--') if '--' in argv else len(argv)
    flags = argv[:stop]
    as_json = '--json' in flags
    args = [arg for arg in flags if arg != '--json']
    args.extend(argv[stop:])
    command = args[0] if args else ''
    if not args or '-h' in flags or '--help' in flags:
        print(_help(command))
        return 0
    try:
        data = _query(command, _parse(command, args[1:]))
    except (ValueError, OSError, ImportError) as exc:
        if as_json:
            write_json(dict(ok=False, command=command, error=str(exc)))
        else:
            print(f'错误  {exc}', file=sys.stderr)
        return 2
    if as_json:
        write_json(dict(ok=True, command=command, **data), indent=2)
    else:
        _display(command, data)
    return 0
