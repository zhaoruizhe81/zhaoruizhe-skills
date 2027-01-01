#!/usr/bin/env python3
"""Publish deterministic capability indexes from the runtime registrations."""
import argparse
import json
import sys
from dataclasses import fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from scripts import __version__, diagnostics
from scripts.cli import make_parser, public_name
from scripts.core.presentation import parse_annotations
from scripts.plugins.namespaces import fields_for, owners, qualified_flag, sections


def inventory():
    parser = make_parser()
    options = {}
    for group in sections():
        for field in fields(group):
            apps = owners(group, field.name)
            app = apps[0] if apps else None
            action = parser.option_specs.for_app(app)[field.name]
            kind = 'bool' if action.nargs == 0 else (action.type or str).__name__.lower()
            if action.type is parse_annotations:
                kind = 'json'
            if field.name == 'preset':
                kind = 'str'
            info = dict(flag=action.option_strings[-1], group=group.__name__, type=kind,
                        repeated=field.metadata['arg'].get('action') == 'append')
            if action.choices is not None:
                info['choices'] = list(action.choices)
            if apps:
                info['qualified'] = {name: qualified_flag(name, field.name) for name in apps}
            aliases = action.option_strings[:-1] + ['--' + s for s in field.metadata.get('aliases', ())
                                                    if '--' + s not in parser.ambiguous]
            if aliases:
                info['aliases'] = aliases
            if field.metadata['exclusive']:
                info['exclusive'] = field.metadata['exclusive']
            if 'bounds' in field.metadata:
                info['minimum'], high = field.metadata['bounds']
                if high is not None:
                    info['maximum'] = high
            if 'tab_names' in field.metadata:
                info['tab_names'] = field.metadata['tab_names']
            if 'clear_explicitly' in field.metadata:
                info['clear_explicitly'] = True
            key = public_name(field.name) if field.name in fields_for() else f'{app}.{field.name}'
            options[key] = info
    data = diagnostics.capabilities()
    # The parser accepts software IDs as well as the styles it normalizes them to.
    options['app']['choices'] = list(dict.fromkeys([*options['app']['choices'], *data['plugins']]))
    return dict(version=__version__, options=options, **data)


def _codes(values):
    return '、'.join(f'`{value}`' for value in values) or '—'


def markdown(data):
    views = data['views']
    total = len({(v['app'], v['view']) for v in views})
    lines = ['# 软件、视图和截图区域', '',
             f"版本 {data['version']}。共 {len(data['plugins'])} 个插件，{total} 种软件与视图组合，另有 {len(views)-total} 种带框变体，"
             f"{len(data['templates'])} 套 GUI 模板，{len(data['options'])} 个公开参数。", '',
             '本页由注册表生成。完整字段见 [JSON 清单](capabilities.json)，组合限制与示例见[使用说明](renderer-selection.md)。', '',
             '## 预设与别名', '', '`--app` 可填应用 ID 或样式名。`auto` 按内容判定视图。固定版本的别名优先使用表中的版本。', '',
             '| `--app` | 应用 | 默认视图 | 固定版本 |', '|---|---|---|---|']
    for name in sorted(data['options']['app']['choices']):
        info = data['presets'].get(name, {'app': name, 'default_view': 'auto'})
        lines.append(f"| `{name}` | `{info['app']}` | `{info['default_view']}` | {info.get('ui_version', '—')} |")
    lines += ['', '## 视图', '', '通用行适用于未选预设的内容。窗口模式按 `--frame` 列出。'
              '默认模式有两项时，第二项用于同时提供源代码和日志的窗口。专属字段使用清单中的拼写。', '',
              '| 应用 | `--view` | 模板或文档 | 窗口模式 | 默认模式 | 专属字段 |', '|---|---|---|---|---|---|']
    for row in sorted(views, key=lambda v: (v['app'] or '', v['view'])):
        defaults = [row['default_frame']]
        if 'with_editor' in row and row['with_editor'] not in defaults:
            defaults.append(row['with_editor'])
        lines.append(f"| {row['app'] or '通用'} | `{row['view']}` | {row.get('template', '文档')} | "
                     f"{_codes(row['frames'])} | {_codes(defaults)} | {_codes(row['options'])} |")
    lines += ['', '## 模板与截图区域', '', '各行列出该模板全部视图的区域。`--region` 只接受当前画面中可见的区域。', '',
              f"文档按内容支持 {_codes(data['document_targets'])}。`line-N` 从本页第 1 个显示行算起，组合图中指查询行。", '',
              '| 模板 | 界面版本 | 语言 | 区域名 |', '|---|---|---|---|']
    for name, item in sorted(data['templates'].items()):
        versions = item.get('ui_versions', [item['ui_version']])
        lines.append(f"| `{name}` | {_codes(versions)} | {_codes(item['locales'])} | {_codes(item['targets'])} |")
    lines += ['', '## 渲染参数', '', '以下字段用于 `snip render`。批量出图使用 `snip batch 清单.json`。', '',
              '插件专属参数也可写成 `--插件ID.参数名`。批量清单使用 `插件ID.字段名`，字段名保留下划线。'
              'JSON 的 `qualified` 列出完整拼写，`plugins` 列出各插件的本地资源和共享组件版本。', '']
    groups = {}
    for option in data['options'].values():
        groups.setdefault(option['group'], []).append(option['flag'])
    for name, flags in groups.items():
        lines.append(f'- `{name}`　{_codes(flags)}')
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Report stale or missing files without modifying them')
    args = parser.parse_args(argv)
    data = inventory()
    outputs = {'json': json.dumps(data, ensure_ascii=False, indent=2) + '\n', 'md': markdown(data)}
    stale = []
    for extension, content in outputs.items():
        path = ROOT / 'references' / ('capabilities.' + extension)
        if args.check:
            if not path.is_file() or path.read_text(encoding='utf-8') != content:
                stale.append(path.name)
        else:
            path.write_text(content, encoding='utf-8', newline='\n')
    if stale:
        print(f'能力清单需要更新 {", ".join(stale)}，请运行 python3 -B tools/capabilities.py', file=sys.stderr)
        return 1
    print(f"{data['version']} 视图条目 {len(data['views'])}，模板 {len(data['templates'])}，参数 {len(data['options'])}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
