"""Orange 工作流静态验收。默认仅用标准库，所有模式均不解码 pickle。"""
import argparse
import ast
import csv
import json
import math
import os
import sys
from collections import Counter
from pathlib import Path, PureWindowsPath
import xml.etree.ElementTree as ET

if __package__:
    from .graph_checks import CSV, FOREST, REQUIRED, SCORE, TREE, check_graph
else:
    from graph_checks import CSV, FOREST, REQUIRED, SCORE, TREE, check_graph


VERSIONS = {CSV: 3, TREE: 1, FOREST: 1, 'OWLogisticRegression': 2, SCORE: 4}
FOLDS = (2, 3, 5, 10, 20)
TASKS = ('classification', 'regression', 'clustering', 'visualization', 'preprocessing')
MISSING = {'', '?', '.', '~', 'nan', 'NAN', 'NaN', 'N/A', 'n/a', 'NA'}


def load_registry():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from AnyQt.QtWidgets import QApplication
    from Orange.canvas import config as orange
    from orangecanvas import config
    from orangecanvas.registry import WidgetRegistry
    from orangecanvas.scheme.link import compatible_channels

    app = QApplication.instance() or QApplication([])
    cfg = orange.Config()
    config.set_default(cfg)
    config.init()
    registry = WidgetRegistry()
    cfg.widget_discovery(registry).run(cfg.widgets_entry_points())
    widgets = {alias: w for w in registry.widgets() for alias in w.replaces or []}
    widgets.update({w.qualified_name: w for w in registry.widgets()})
    return app, widgets, compatible_channels


def specs(items, allowed):
    if not isinstance(items, (list, tuple)):
        raise ValueError('列或行设置应为序列')
    ranges = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('列或行设置应为字典')
        start, stop, value = item['start'], item['stop'], item['value']
        if (type(start) is not int or type(stop) is not int or not 0 <= start < stop
                or value not in allowed):
            raise ValueError(f'非法范围或类型 {item!r}')
        ranges.append((start, stop, value))
    ranges.sort()
    if any(a[1] > b[0] for a, b in zip(ranges, ranges[1:])):
        raise ValueError('列或行设置范围重叠')
    return ranges


def column_types(header, opts, target, task):
    if not header or any(not h or h != h.strip() for h in header) or len(set(header)) != len(header):
        raise ValueError('表头须非空、唯一且首尾无空格')
    columns = specs(opts['columntypes'], {'Skip', 'Auto', 'Numeric', 'Categorical', 'Text', 'Time'})
    types = ['Auto'] * len(header)
    for start, stop, value in columns:
        if stop > len(header):
            raise ValueError('columntypes 超出列数')
        types[start:stop] = [value] * (stop - start)
    if target and target not in header:
        raise ValueError(f'表头缺少目标列 {target!r}')
    index = header.index(target) if target else None
    expected = {'classification': 'Categorical', 'regression': 'Numeric'}.get(task)
    if task is None and target:
        expected = 'Categorical'  # 兼容旧命令单独传 --target 的约定。
    if expected and (expected not in types or (target and types[index] != expected)):
        raise ValueError(f'{target or "至少一列"} 需标记为 {expected}')
    labels = {j: Counter() for j, t in enumerate(types)
              if t == expected == 'Categorical' and (index is None or j == index)}
    return types, index, labels


def validate_rows(reader, opts, target, task, folds, class_min, impute):
    rows = specs(opts['rowspec'], {'Header', 'Skipped'})
    header_at = max((b - 1 for a, b, v in rows if v == 'Header'), default=None)
    if target and header_at is None:
        raise ValueError('指定 --target 需要 Header 行')
    decimal, group = opts.get('decimal_separator', '.'), opts.get('group_separator', '')
    if (not isinstance(decimal, str) or len(decimal) != 1 or not isinstance(group, str)
            or len(group) > 1 or decimal == group):
        raise ValueError('小数点或分组符无效')
    header = None
    count = 0
    for i, row in enumerate(reader):
        if any(a <= i < b and v == 'Skipped' for a, b, v in rows):
            continue
        if header_at is not None and i < header_at:
            continue
        if header is None:
            if row:
                row[0] = row[0].lstrip('\ufeff')
            header = row if header_at is not None else [str(j + 1) for j in range(len(row))]
            types, index, labels = column_types(header, opts, target, task)
            if i == header_at:
                continue
        if len(row) != len(header):
            raise ValueError(f'第 {reader.line_num} 行列数 {len(row)}，期望 {len(header)}')
        count += 1
        for j, (text, kind) in enumerate(zip(row, types)):
            value = text.strip()
            if j == index and (not value or text != value):
                raise ValueError(f'第 {reader.line_num} 行 {header[j]} 目标为空或含首尾空格')
            if kind == 'Numeric':
                if text == '' and impute and j != index:
                    continue
                try:
                    if group:
                        value = value.replace(group, '')
                    if not math.isfinite(float(value.replace(decimal, '.'))):
                        raise ValueError
                except ValueError as exc:
                    raise ValueError(f'第 {reader.line_num} 行 {header[j]} 缺失或非有限数值') from exc
            elif kind == 'Categorical':
                if value in MISSING or (j in labels and text != value):
                    raise ValueError(f'第 {reader.line_num} 行 {header[j]} 分类值无效')
                if j in labels:
                    labels[j][value] += 1
    if not count:
        raise ValueError('CSV 没有数据行')
    if count < folds:
        raise ValueError(f'样本数 {count} 少于 {folds} 折')
    if labels and not any(len(c) >= 2 and min(c.values()) >= class_min for c in labels.values()):
        raise ValueError(f'分类目标至少两类，每类至少 {class_min} 条样本')


def check_csv(base, props, args, folds, class_min, impute):
    items = props.get('_session_items_v2')
    if '_session_items' in props or not isinstance(items, list) or not items:
        raise ValueError('需要非空 _session_items_v2 且无旧键 _session_items')
    for pair in items:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(
                isinstance(x, dict) for x in pair):
            raise ValueError('_session_items_v2 条目应为路径字典和选项字典')
        path, opts = pair
        rel = path.get('relpath')
        if (path.get('type') != 'VarPath' or path.get('name') != 'basedir'
                or not isinstance(rel, str) or not rel.strip() or PureWindowsPath(rel).anchor
                or os.path.normpath(rel).startswith('..')):
            raise ValueError(f'需要 basedir VarPath 相对路径 {path!r}')
        file = base / rel
        if base.resolve() not in file.resolve().parents or not file.is_file():
            raise ValueError(f'找不到 CSV {file}')
        dialect = {k: opts[k] for k in ('delimiter', 'quotechar', 'doublequote',
                                        'skipinitialspace', 'quoting')}
        if (type(dialect['doublequote']) is not bool or type(dialect['skipinitialspace']) is not bool
                or type(dialect['quoting']) is not int or dialect['quoting'] not in range(4)
                or not isinstance(opts['encoding'], str)):
            raise ValueError('CSV 方言或编码无效')
        # 保留未加引号的原始文本，按 Orange 列设置判断数字和分类。
        if dialect['quoting'] == csv.QUOTE_NONNUMERIC:
            dialect['quoting'] = csv.QUOTE_MINIMAL
        with file.open(encoding=opts['encoding'], newline='') as stream:
            reader = csv.reader(stream, strict=True, **dialect)
            validate_rows(reader, opts, args.target, args.task, folds, class_min, impute)


def read_settings(blocks, widgets, args, check):
    settings = {}
    by_id = {p.get('node_id'): p for p in blocks}
    for nid in by_id.keys() - widgets.keys():
        check('G1', False, f'properties 引用了不存在的 node_id={nid}')
    explicit = {CSV: args.target, TREE: args.max_depth, FOREST: args.n_estimators, SCORE: args.folds}
    for widget, value in explicit.items():
        if value is not None and widget not in widgets.values():
            check('G1', False, f'指定参数需要 {widget} 节点')
    for nid, widget in widgets.items():
        tag = f'node {nid} {widget}'
        require_literal = (args.strict_classification and widget in REQUIRED) or explicit.get(widget) is not None
        if nid not in by_id:
            if require_literal or widget == CSV:
                check('G3', False, f'{tag} 缺少 literal properties')
            continue
        block = by_id[nid]
        fmt = block.get('format', 'literal')
        raw = (block.get('data') or block.text or '').strip()
        if require_literal and fmt != 'literal':
            check('G3', False, f'{tag} 必须使用 literal，实际 {fmt}')
            continue
        if fmt == 'pickle' and raw:
            check('G3', None, f'{tag} pickle 未解码，参数未验证')
            continue
        if fmt != 'literal':
            check('G3', False, f'{tag} 格式未知或内容为空 {fmt}')
            continue
        try:
            props = ast.literal_eval(raw)
            if not isinstance(props, dict):
                raise ValueError('需要字典')
        except (SyntaxError, ValueError, TypeError, RecursionError) as exc:
            check('G3', False, f'{tag} literal 解析失败 {exc}')
            continue
        version = props.get('__version__')
        expected = VERSIONS.get(widget)
        check('G3', type(version) is int and version >= 0 and (expected is None or version == expected),
              f'{tag} __version__={version!r} 期望 {expected or "非负整数"}')
        settings[nid] = props
    return settings


def check_parameters(widget, tag, props, args, check):
    code = 'G6' if widget == SCORE else 'G5'

    def validate(flags, ranges):
        for key in flags:
            if key in props:
                check(code, type(props[key]) is bool, f'{tag} {key}={props[key]!r} 期望布尔值')
        for key, (low, high) in ranges.items():
            if key in props:
                value = props[key]
                check(code, type(value) is int and low <= value <= high,
                      f'{tag} {key}={value!r} 期望整数 {low} 至 {high}')

    strict = args.strict_classification
    if widget == TREE:
        validate(('binary_trees', 'limit_depth', 'limit_min_leaf', 'limit_min_internal', 'limit_majority'),
                 dict(max_depth=(1, 1000), min_leaf=(1, 1000), min_internal=(1, 1000),
                      sufficient_majority=(51, 100)))
        if strict or args.max_depth:
            depth = args.max_depth or 3
            check(code, props.get('limit_depth') is True and props.get('max_depth') == depth,
                  f'{tag} 期望 limit_depth=True max_depth={depth}，实际 {props.get("max_depth")!r}')
        if strict:
            check(code, props.get('binary_trees') is True, f'{tag} 期望 binary_trees=True')
    elif widget == FOREST:
        validate(('use_max_features', 'use_random_state', 'use_max_depth', 'use_min_samples_split',
                  'class_weight'), dict(n_estimators=(1, 10000), max_features=(1, 50),
                                        max_depth=(1, 50), min_samples_split=(2, 1000)))
        if strict or args.n_estimators:
            trees = props.get('n_estimators')
            check(code, trees is not None and args.n_estimators in (None, trees),
                  f'{tag} n_estimators={trees!r} 期望 {args.n_estimators or "正整数"}')
    elif widget == SCORE:
        validate(('cv_stratified', 'shuffle_stratified'),
                 dict(resampling=(0, 5), n_folds=(0, len(FOLDS) - 1), n_repeats=(0, 6), sample_size=(0, 14)))
        mode = props.get('resampling', None if strict else 0)
        index = props.get('n_folds', None if strict or args.folds else 2)
        if strict:
            check(code, props.get('cv_stratified') is True, f'{tag} 期望 cv_stratified=True')
        if mode == 0 and type(index) is int and 0 <= index < len(FOLDS):
            folds = FOLDS[index]
            check(code, args.folds in (None, folds), f'{tag} 实际折数={folds} 期望={args.folds or FOLDS}')
            return folds
        if strict or args.folds:
            check(code, False, f'{tag} 需要交叉验证，实际 resampling={mode!r} n_folds={index!r}')


def gate(path, args, registry, check):
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError, ValueError, LookupError) as exc:
        check('G1', False, str(exc))
        return
    nodes = root.findall('nodes/node')
    links = root.findall('links/link')
    blocks = root.findall('node_properties/properties')
    check('G1', root.tag == 'scheme' and bool(nodes and links),
          f'root={root.tag} nodes={len(nodes)} links={len(links)}')
    for label, elements, key in [('node', nodes, 'id'), ('link', links, 'id'),
                                 ('properties', blocks, 'node_id')]:
        ids = [e.get(key, '') for e in elements]
        check('G1', all(i.strip() for i in ids) and len(ids) == len(set(ids)),
              f'{label} {key} 非空且唯一 {ids}')
    names = {n.get('id'): n.get('qualified_name', '').strip() for n in nodes}
    widgets = {}
    for nid, name in names.items():
        check('G1', bool(name) and (registry is None or name in registry[1]),
              f'node {nid} qualified_name={name!r}')
        widget = name.rsplit('.', 1)[-1]
        widgets[nid] = TREE if widget == 'OWTree' else widget
    settings = read_settings(blocks, widgets, args, check)
    flows = check_graph(nodes, links, names, widgets, settings, args, registry, check)
    folds = {}
    for nid, props in settings.items():
        widget = widgets[nid]
        actual = check_parameters(widget, f'node {nid} {widget}', props, args, check)
        if actual:
            folds[nid] = actual
    for nid, flow in flows.items():
        if nid not in settings:
            continue
        scores = flow & folds.keys()
        minimum = max((folds[dst] for dst in scores), default=1)
        class_min = max((folds[dst] for dst in scores if settings[dst].get('cv_stratified', True)), default=1)
        impute = any(widgets[dst] == 'OWImpute' for dst in flow)
        try:
            check_csv(path.parent, settings[nid], args, minimum, class_min, impute)
        except (KeyError, ValueError, TypeError, OSError, LookupError, csv.Error, OverflowError) as exc:
            check('G4', False, f'node {nid} CSV 配置错误 {exc}')
        else:
            check('G4', True, f'node {nid} CSV 路径、列和数据行')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    errors, skipped = [], []

    def report():
        print(json.dumps(dict(ok=not errors, errors=errors, skipped=skipped), ensure_ascii=False))

    class Parser(argparse.ArgumentParser):
        def error(self, message):
            if '--json' in argv:
                errors.append(dict(file=None, code='CLI', message=message))
                report()
                self.exit(2)
            super().error(message)

    parser = Parser(description=__doc__)
    parser.add_argument('files', nargs='+', type=Path)
    parser.add_argument('--task', choices=TASKS, help='任务类型，默认只做通用检查')
    parser.add_argument('--target', help='指定 CSV 目标列，回归要求 Numeric，分类要求 Categorical')
    parser.add_argument('--expect-model', action='append', default=[], help='接入评价器的学习器节点标题，可重复')
    parser.add_argument('--max-depth', type=int, help='要求 Tree 启用指定深度限制，严格分类默认 3')
    parser.add_argument('--folds', type=int, choices=FOLDS, help='要求的实际交叉验证折数')
    parser.add_argument('--strict-classification', action='store_true',
                        help='检查经典 CSV 分类流程、二叉树、随机森林、分层交叉验证和有向数据流')
    parser.add_argument('--n-estimators', type=int, help='要求随机森林显式配置的树数')
    parser.add_argument('--registry', action='store_true', help='在 Orange 环境检查组件和通道兼容性')
    parser.add_argument('--json', action='store_true', help='输出 JSON 错误和跳过项')
    args = parser.parse_args(argv)
    if args.strict_classification:
        if args.task not in (None, 'classification'):
            parser.error('--strict-classification 仅适用于分类任务')
        args.task = 'classification'
    if args.n_estimators is not None and not 1 <= args.n_estimators <= 10000:
        parser.error('--n-estimators 须为 1 至 10000 的整数')
    if args.max_depth is not None and not 1 <= args.max_depth <= 1000:
        parser.error('--max-depth 须为 1 至 1000 的整数')
    if (args.target is not None and not args.target.strip()) or any(not t.strip() for t in args.expect_model):
        parser.error('模型标题和目标列名须非空')

    path = None

    def check(code, ok, detail):
        if ok is not True:
            dest = skipped if ok is None else errors
            dest.append(dict(file=str(path) if path else None, code=code, message=detail))
        if not args.json:
            print(code, 'SKIP' if ok is None else 'PASS' if ok else 'FAIL', detail)

    try:
        registry = load_registry() if args.registry else None
    except Exception as exc:
        check('G2', False, f'Orange registry 初始化失败 {exc}')
    else:
        for path in args.files:
            if not args.json:
                print(f'== gating {path} ==')
            gate(path, args, registry, check)
    if args.json:
        report()
    else:
        print('RESULT:', 'FAIL' if errors else 'PASS', f'({len(errors)} failures)')
    return int(bool(errors))


if __name__ == '__main__':
    raise SystemExit(main())
