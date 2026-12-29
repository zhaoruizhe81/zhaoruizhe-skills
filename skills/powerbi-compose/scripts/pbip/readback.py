"""从磁盘上的 PBIP 引用开始检查。只读取工程和规格，不生成文件或执行查询。"""
from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath

from .bindings import read_bindings
from .advanced import advanced
from .layout import check_layout
from .model import build_index
from .spec import _load_spec, page_name
from .tmdl_reader import expected_model, expected_table, read_model, read_table
from .validation import IDENT_RE
from .visuals import (AGG, AGG_LABEL, AGG_ROLES, BAR_CHARTS, NUMERIC_TYPES, ROLE_KEY,
                      VTYPE, _axis_properties, background_props, field_options, filters_payload, parse_ref,
                      resolve_aliases, vco_title_props)


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('JSON 对象有重复键')
    return result


def _json(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique_keys)
    except (ValueError, OSError) as exc:
        raise ValueError(f'{path}: 读取失败 {exc}') from exc
    if not isinstance(data, dict):
        raise ValueError(f'{path}: 应为 JSON 对象')
    return data


def _get(node, *keys):
    for key in keys:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _short(value):
    text = repr(value)
    return text if len(text) <= 120 else text[:117] + '...'


def _compare(errors, where, expected, actual):
    """保留数组顺序和字段路径，避免 Python 把 true 当作数值 1。"""
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(expected.keys() | actual.keys()):
            if key not in actual:
                errors.append(f'{where}: 缺失 {key}')
            elif key not in expected:
                errors.append(f'{where}: 多余 {key}')
            else:
                _compare(errors, f'{where}.{key}', expected[key], actual[key])
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            errors.append(f'{where}: 期望 {len(expected)} 个，实有 {len(actual)} 个')
        for i, (left, right) in enumerate(zip(expected, actual)):
            _compare(errors, f'{where}[{i}]', left, right)
    elif expected != actual or isinstance(expected, bool) != isinstance(actual, bool):
        if isinstance(expected, str) and isinstance(actual, str) and max(len(expected), len(actual)) > 100:
            pos = next((i for i, pair in enumerate(zip(expected, actual)) if pair[0] != pair[1]),
                       min(len(expected), len(actual)))
            line = expected.count('\n', 0, pos) + 1
            where += f' 第 {line} 行'
            start = max(expected.rfind('\n', 0, pos) + 1, pos - 35)
            expected, actual = expected[start:start+95], actual[start:start+95]
        errors.append(f'{where}: 期望 {_short(expected)}，实际 {_short(actual)}')


def _inventory(errors, where, expected, actual):
    expected, actual = set(expected), set(actual)
    if expected != actual:
        errors.append(f'{where}: 期望 {len(expected)} 个，实有 {len(actual)} 个')
        errors.extend(f'{where}: 缺失 {key}' for key in sorted(expected - actual))
        errors.extend(f'{where}: 多余 {key}' for key in sorted(actual - expected))


def _reference(path, key, ref, parent, suffix):
    if not isinstance(ref, str) or not ref:
        raise ValueError(f'{path}: 缺少 {key}')
    prefix = '../' if suffix == '.SemanticModel' else ''
    normalized = PurePosixPath(ref.replace('\\', '/')).as_posix()
    name = normalized.removeprefix(prefix)
    if (not normalized.startswith(prefix) or not name.endswith(suffix) or name == suffix
            or any(c in name for c in '/:') or path.resolve() != path):
        raise ValueError(f'{path}: {key} 需要同目录 {suffix} 引用，实际 {ref!r}')
    actual = parent / name
    if actual.resolve() != actual or not actual.is_dir():
        raise ValueError(f'{path}: {key} 实际 {ref!r} 重定向或目标缺失')
    return actual


def report_entry(base):
    entry = base.parent / (base.name + '.pbip')
    if entry.resolve() != entry:
        raise ValueError(f'{entry}: 工程入口重定向到 {entry.resolve()}')
    data = _json(entry)
    artifacts = data.get('artifacts')
    if not isinstance(artifacts, list) or len(artifacts) != 1:
        raise ValueError(f'{entry}: artifacts 应有一个 report.path 引用，实际 {_short(artifacts)}')
    report = _reference(entry, 'artifacts[0].report.path', _get(artifacts[0], 'report', 'path'),
                        base.parent, '.Report')
    return entry, data, report


def model_entry(base, report):
    pbir = report / 'definition.pbir'
    if pbir.resolve() != pbir:
        raise ValueError(f'{pbir}: 报表入口重定向')
    definition = _json(pbir)
    model = _reference(pbir, 'datasetReference.byPath.path',
                       _get(definition, 'datasetReference', 'byPath', 'path'),
                       base.parent, '.SemanticModel')
    return pbir, definition, model


def _entry(base, errors, spec):
    entry, data, report = report_entry(base)
    pbir, definition, model = model_entry(base, report)
    pbism = model / 'definition.pbism'
    version = report / 'definition/version.json'
    for file, node in ((entry, data), (pbir, definition), (pbism, _json(pbism)), (version, _json(version))):
        if not isinstance(node.get('version'), str) or not node['version'].strip():
            errors.append(f'{file}: 缺少 version')
    config = report / 'definition/report.json'
    theme = _get(_json(config), 'themeCollection', 'baseTheme', 'name')
    if not isinstance(theme, str) or not theme:
        errors.append(f'{config}: 缺少 themeCollection.baseTheme.name')
    if spec is not None:
        _compare(errors, f'{config} theme', spec.get('theme') or 'CY24SU06', theme)
    return report / 'definition/pages', model / 'definition'


def _expected_roles(visual, kind, index):
    # 以规格里的表、成员与角色为准。queryRef 仅为别名，不能代替底层 field。
    roles = {}
    explicit = {}
    for key, role in ROLE_KEY.items():
        if key not in visual:
            continue
        refs = visual[key] if isinstance(visual[key], list) else [visual[key]]
        aliases = visual.get(key + '_qrefs')
        if role in roles or not refs:
            raise ValueError(f'spec 的角色 {role} 重复或为空')
        if key + '_qrefs' in visual and (not isinstance(aliases, list) or len(aliases) != len(refs)
                                         or any(not isinstance(a, str) or not a.strip() for a in aliases)):
            raise ValueError(f'spec 的 {key}_qrefs 应与字段一一对应且均为非空字符串')
        items = []
        for i, option in enumerate(refs):
            ref, mode, alias = field_options(option)
            if alias is not None:
                explicit[f'{role}.projections[{i}]'] = alias
            table, name = parse_ref(ref)
            member, dtype = index[table, name]
            field = {member.capitalize(): {'Expression': {'SourceRef': {'Entity': table}},
                                           'Hierarchy' if member == 'hierarchy' else 'Property': name}}
            label, native = f'{table}.{name}', name
            fn = None
            if member == 'column' and role in AGG_ROLES and kind != 'slicer':
                mode = mode or visual.get('agg') or getattr(index, 'summarize', {}).get((table, name))
                if mode is None:
                    fn = AGG['sum'] if dtype in NUMERIC_TYPES else None
                elif mode.strip().lower() != 'none':
                    fn = AGG[mode.strip().lower()]
            if fn is not None:
                prefix, caption = AGG_LABEL[fn]
                label, native = f'{prefix}({label})', f'{caption} {name}'
                field = {'Aggregation': {'Expression': field, 'Function': fn}}
            if aliases is not None:
                label, native = aliases[i], aliases[i].split('.')[-1]
            item = {'field': field, 'queryRef': label, 'nativeQueryRef': native}
            if kind == 'tableEx' or 'Column' in field:
                item['active'] = True
            items.append(item)
        roles[role] = {'projections': items}
    resolve_aliases(roles, explicit)
    return roles


def expected_binding(expected, index):
    raw = expected['type']
    kind = VTYPE.get(raw.lower().replace(' ', '_'), raw)
    return {'visualType': kind, 'queryState': _expected_roles(expected, kind, index)}


def actual_binding(visual):
    return {'visualType': visual.get('visualType'),
            'queryState': _get(visual, 'query', 'queryState') if 'query' in visual else {}}


def check_bindings(errors, where, page, name, visual, expected, index, *, native=False):
    rows, issues = read_bindings(page, name, visual, native=native)
    problems = [f'{where}.{issue}' if issue.startswith('queryState.') else f'{where}: {issue}'
                for issue in issues]
    if expected is not None:
        # 逐路径核对原始表达式，包括未知的额外属性，不能只比较展示文字。
        wanted = expected_binding(expected, index)
        _compare(problems, where, wanted, actual_binding(visual))
        extra, formats, expansion = advanced(expected, wanted['visualType'], wanted['queryState'], index)
        if 'sortDefinition' in extra:
            _compare(problems, where + '.sortDefinition', extra['sortDefinition']['sort'],
                     _get(visual, 'query', 'sortDefinition', 'sort'))
        elif wanted['visualType'] == 'funnel' and 'Y' in wanted['queryState']:
            field = wanted['queryState']['Y']['projections'][0]['field']
            _compare(problems, where + '.sortDefinition', [{'field': field, 'direction': 'Descending'}],
                     _get(visual, 'query', 'sortDefinition', 'sort'))
        # Desktop 会把展开状态归一为 Rows 的活动投影，实际展开层级另需页面验收。
        if expansion and (not native or 'expansionStates' in visual):
            _compare(problems, where+'.expansionStates', expansion, visual.get('expansionStates'))
        for k, items in formats.items():
            actual = _get(visual, 'objects', k) or []
            if k == 'values':
                actual = [x for x in actual if 'selector' in x]
            if k == 'valueAxis' and actual:
                props = actual[0].get('properties', {})
                actual = [{'properties':{a:b for a,b in props.items() if a.startswith('sec')}}]
            _compare(problems, where+'.objects.'+k, items, actual)
    errors.extend(dict.fromkeys(problems))
    return rows


def _expected_axes(visual, kind):
    axes = {}
    for key in ('xAxis', 'yAxis'):
        if key not in visual:
            continue
        mode, props = _axis_properties(key, visual[key])
        category = (key == 'yAxis') == (kind in BAR_CHARTS)
        if category and mode and kind != 'waterfallChart':
            value = "'Scalar'" if mode == 'continuous' else "'Categorical'"
            props['axisType'] = {'expr': {'Literal': {'Value': value}}}
        if props:
            axes['categoryAxis' if category else 'valueAxis'] = [{'properties': props}]
    return axes


def _filters(errors, where, spec, node):
    expected = filters_payload(spec.get('filters', []), node.get('name'))
    actual = node.get('filterConfig', {})
    _compare(errors, where + '.filterConfig', {'filters': expected} if expected else {}, actual)


def _visual(errors, path, node, expected, index, bindings):
    name = path.parent.name
    where = f'{path} ({path.parents[2].name}/{name})'
    _compare(errors, where + '.name', name, node.get('name'))
    if len(name) > 50:
        errors.append(f'{where}: 视觉名过长')
    visual = node.get('visual')
    kind = _get(visual, 'visualType')
    if not isinstance(kind, str) or not kind:
        errors.append(f'{where}: 缺 visualType')
        return
    rows = check_bindings(errors, where, path.parents[2].name, name, visual,
                          expected[1] if expected is not None else None, index)
    if bindings is not None:
        bindings.extend(rows)
    if _get(visual, 'objects', 'title'):
        errors.append(f'{where}: title 应写在 visualContainerObjects')
    title = _get(visual, 'visualContainerObjects', 'title')
    if title is not None:
        props = _get(title[0], 'properties') if isinstance(title, list) and title else None
        if not isinstance(props, dict) or not {'show', 'text'} <= props.keys():
            errors.append(f'{where}: title 缺 show 或 text')
    if expected is None:
        return
    z, v = expected
    raw = v['type']
    vt = VTYPE.get(raw.lower().replace(' ', '_'), raw)
    for k, value in dict(x=v.get('x', 0), y=v.get('y', 0), z=z, tabOrder=z,
                         width=v.get('w', 400), height=v.get('h', 200)).items():
        _compare(errors, where + '.position.' + k, value, _get(node, 'position', k))
    wanted = vco_title_props(v)
    _compare(errors, where + '.title', [{'properties': wanted}] if wanted else None, title)
    if 'backgroundColor' in v:
        _compare(errors, where + '.background', [{'properties': background_props(v['backgroundColor'])}],
                 _get(visual, 'visualContainerObjects', 'background'))
    _filters(errors, where, v, node)
    objects = visual.get('objects', {})
    axes = {k: objects[k] for k in ('categoryAxis', 'valueAxis') if k in objects}
    if 'secondaryAxis' in v and axes.get('valueAxis'):
        props = {k:x for k,x in axes['valueAxis'][0]['properties'].items() if not k.startswith('sec')}
        if props:
            axes['valueAxis'] = [{'properties':props}]
        else:
            axes.pop('valueAxis')
    _compare(errors, where + '.axes', _expected_axes(v, vt), axes)
    if vt == 'textbox':
        paragraphs = objects['general'][0]['properties']['paragraphs']
        runs = [run.get('value') for p in paragraphs for run in p['textRuns']]
        _compare(errors, where + '.text', [v.get('text', '')], runs)
    elif vt == 'shape':
        shape = objects['shape'][0]['properties']['tileShape']
        _compare(errors, where + '.shapeType', "'" + v.get('shapeType', 'line') + "'",
                 _get(shape, 'expr', 'Literal', 'Value'))


def _pages(errors, folder, spec, bindings, warnings):
    path = folder / 'pages.json'
    data = _json(path)
    order = data.get('pageOrder')
    if not isinstance(order, list) or not order or any(
            not isinstance(n, str) or len(n) > 50 or not IDENT_RE.fullmatch(n) for n in order):
        raise ValueError(f'{path}: pageOrder 为空或含无效页面内部名 {_short(order)}')
    if len(set(order)) != len(order):
        errors.append(f'{path}: pageOrder 有重复页 {order}')
    if data.get('activePageName') not in order:
        errors.append(f'{path}: activePageName {data.get("activePageName")!r} 不在 pageOrder 中')
    folders = {p.name: p for p in folder.iterdir() if p.is_dir() and (
        p.name in order or (p / 'page.json').exists() or (p / 'visuals').is_dir())}
    _inventory(errors, f'{path} 页面目录', order, folders)
    expected, index = {}, {}
    if spec is not None:
        index = build_index(spec)
        for i, page in enumerate(spec['pages']):
            name = page_name(i, page)
            if name in expected:
                raise ValueError(f'spec 页面重复 {name}')
            expected[name] = i, page
        if set(expected) != set(order):
            _inventory(errors, f'{path} 页面', expected, order)
        _compare(errors, f'{path} pageOrder', list(expected), order)
        _compare(errors, f'{path} activePageName', next(iter(expected), None), data.get('activePageName'))
    count = 0
    for name, directory in sorted(folders.items()):
        file = directory / 'page.json'
        try:
            page = _json(file)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        _compare(errors, f'{file} name', name, page.get('name'))
        if not isinstance(page.get('displayName'), str):
            errors.append(f'{file}: displayName 无效')
        visual_dir = directory / 'visuals'
        files = {}
        if visual_dir.exists():
            files = {vf.parent.name: vf for vf in visual_dir.glob('*/visual.json')}
        wanted = {}
        if name in expected:
            i, p = expected[name]
            _compare(errors, f'{file} displayName', p.get('display', f'第 {i+1} 页'), page.get('displayName'))
            for key, default in [('width', 1280), ('height', 720)]:
                _compare(errors, f'{file} {key}', p.get(key, default), page.get(key))
            _filters(errors, str(file), p, page)
            for z, v in enumerate(p.get('visuals', [])):
                if v['name'] in wanted:
                    raise ValueError(f'spec 视觉重复 {name}/{v["name"]}')
                wanted[v['name']] = z, v
            _inventory(errors, f'{file} 视觉', [f'{name}/{v}' for v in wanted],
                       [f'{name}/{v}' for v, vf in files.items() if vf.is_file()])
        nodes = {}
        for key, vf in sorted(files.items()):
            try:
                nodes[key] = _json(vf)
                _visual(errors, vf, nodes[key], wanted.get(key), index, bindings)
            except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
                errors.append(f'{vf}: 视觉或规格解析失败 {exc}')
            count += int(vf.is_file())
        check_layout(name, page.get('width'), page.get('height'), nodes,
                     {k: v for k, (_, v) in wanted.items()}, errors, warnings)
    if not count:
        errors.append(f'{folder}: 没有生成任何视觉对象')
    return count


def _expected_source(spec, actual):
    expected = expected_table(spec)
    if not spec.get('csv') or spec.get('m'):
        return expected
    name = spec['name']
    source = actual['partitions'].get(name, {}).get('source', '')
    # 只承认能定位到同一个文件的绝对路径别名，其他 M 文本仍逐字比较。
    match = re.search(r'File\.Contents\("([^"#]+)"\)', source)
    if match and Path(match[1]).is_absolute():
        try:
            if Path(match[1]).samefile(spec['csv']):
                return expected_table({**spec, 'csv': match[1]})
        except OSError:
            pass
    return expected


def _model(errors, folder, spec):
    file = folder / 'model.tmdl'
    tables = {p.stem: p for p in (folder / 'tables').glob('*.tmdl')}
    if not tables:
        errors.append(f'{folder}: 没有任何表 tmdl')
    wanted = {}
    if spec is not None:
        wanted = {t['name']: t for t in spec['tables']}
        if not wanted or len(wanted) != len(spec['tables']):
            raise ValueError('spec 表为空或重复')
        _inventory(errors, f'{folder} 表', wanted, tables)
        for extra in sorted(set(folder.rglob('*.tmdl')) - {file, *tables.values()}):
            errors.append(f'{extra}: 生成器未覆盖的 TMDL 文件，内容待验')
    try:
        model = read_model(file)
        if spec is not None:
            _compare(errors, str(file), expected_model(spec), model)
    except ValueError as exc:
        errors.append(f'{file}: 模型待验 {exc}')
    for name, path in sorted(tables.items()):
        try:
            table = read_table(path)
            if name in wanted:
                _compare(errors, str(path), _expected_source(wanted[name], table), table)
        except ValueError as exc:
            errors.append(f'{path}: 表待验 {exc}')


def check(project: str | Path, spec: str | Path | None = None, *,
          bindings: list[dict] | None = None, warnings: list[str] | None = None) -> tuple[list[str], int]:
    errors, count = [], 0
    try:
        path = Path(project)
        if path.suffix == '.pbip' and (path.is_file() or not path.with_name(path.name + '.pbip').is_file()):
            path = path.with_suffix('')
        base = path.parent.resolve() / path.name
        expected = _load_spec(spec)[1] if spec is not None else None
        if expected is not None:
            _compare(errors, f'{spec} 项目名', expected.get('name'), base.name)
        pages, model = _entry(base, errors, expected)
        count = _pages(errors, pages, expected, bindings, warnings if warnings is not None else [])
        _model(errors, model, expected)
    except (ValueError, OSError, TypeError, AttributeError, KeyError, IndexError, OverflowError, RuntimeError) as exc:
        errors.append(f'{project}: 回读失败 {exc}')
    return errors, count
