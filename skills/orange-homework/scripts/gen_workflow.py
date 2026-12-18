"""根据 YAML 或 JSON 和输出目录中的 data.csv 生成 Orange 工作流。"""
import argparse
import csv
from functools import lru_cache
from importlib import import_module
import json
import os
from pathlib import Path
import sys
import tempfile
import xml.etree.ElementTree as ET

os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from AnyQt.QtWidgets import QApplication
from Orange.canvas import config as ocfg
from Orange.data import ContinuousVariable, DiscreteVariable, Domain, Table
from Orange.widgets.data.owcsvimport import ColumnType, Options, VarPath
from Orange.widgets.data.owimpute import Method
from Orange.widgets.data.owpreprocess import Scale
from Orange.widgets.data.owselectcolumns import OWSelectAttributes
from Orange.widgets.evaluate.owtestandscore import OWTestAndScore
from orangecanvas import config as cconfig
from orangecanvas.registry import WidgetRegistry, cache
from orangecanvas.scheme import Scheme
from orangecanvas.scheme.errors import SchemeTopologyError
from orangecanvas.scheme.readwrite import scheme_to_ows_stream

if __package__:
    from .workflow_spec import finite, load_config, normalize
else:
    from workflow_spec import finite, load_config, normalize


def token(name):
    return name.casefold().translate(str.maketrans('', '', ' _-'))


@lru_cache(maxsize=1)
def catalog():
    # QApplication 必须在整个生成过程中存活。
    app = QApplication.instance() or QApplication([])
    cfg = ocfg.Config()
    cconfig.set_default(cfg)
    cconfig.init()
    registry = WidgetRegistry()
    discovery = cfg.widget_discovery(registry, cached_descriptions=cache.registry_cache())
    discovery.run(cfg.widgets_entry_points())
    widgets = {}
    for desc in registry.widgets():
        if '.obsolete.' in desc.qualified_name:
            continue
        cls = desc.qualified_name.rsplit('.', 1)[1]
        for name in (desc.name, cls, desc.qualified_name):
            widgets.setdefault(token(name), {})[desc.qualified_name] = desc
    for alias, cls in [('Test&Score', 'OWTestAndScore'), ('Normalize', 'OWPreprocess')]:
        if token(cls) in widgets:
            widgets[token(alias)] = widgets[token(cls)]
    return app, widgets


def resolve(widget):
    matches = catalog()[1].get(token(widget), {})
    if len(matches) != 1:
        raise ValueError(f'组件 {widget!r} 未注册或存在歧义，匹配项 {list(matches)}')
    desc = next(iter(matches.values()))
    module, name = desc.qualified_name.rsplit('.', 1)
    return desc, getattr(import_module(module), name)


def channel(endpoint, port, channels):
    for field in ('id', 'name'):
        hits = [c for c in channels if token(getattr(c, field) or '') == token(port)]
        if len(hits) == 1:
            return hits[0]
    choices = [c.id or c.name for c in channels]
    raise ValueError(f'{endpoint}.{port} 通道无效，可选 {choices}')


def column_settings(names, target, categorical=True):
    # 用空表保存真实的列角色上下文，不把样本写入工作流。
    variables = [DiscreteVariable(n) if categorical and n == target else ContinuousVariable(n)
                 for n in names]
    widget = OWSelectAttributes()
    try:
        widget.set_data(Table.from_domain(Domain(variables), 0))
        widget.used_attrs[:] = [v for v in variables if v.name != target]
        widget.class_attrs[:] = [v for v in variables if v.name == target]
        widget.meta_attrs[:] = []
        widget.available_attrs[:] = []
        widget.update_domain_role_hints()
        packed = widget.settingsHandler.pack_data(widget)
        return {key: packed[key] for key in ('__version__', 'context_settings')} | {
            'auto_commit': True, 'ignore_new_features': False, 'use_input_features': False}
    finally:
        widget.onDeleteWidget()
        widget.deleteLater()


# 注册表描述端口；下列范围来自 Orange 3.41 各组件的控件约束。
RANGES = {
    'OWTreeLearner': dict(max_depth=(1, 1000), min_leaf=(1, 1000), min_internal=(1, 1000),
                          sufficient_majority=(51, 100)),
    'OWRandomForest': dict(n_estimators=(1, 10000), max_depth=(1, 50), max_features=(1, 50),
                           min_samples_split=(2, 1000)),
    'OWSVM': dict(C=(0.1, 512.), epsilon=(0.1, 512.), nu_C=(0.1, 512.), nu=(0.05, 1.),
                  svm_type=(0, 1), kernel_type=(0, 3), degree=(0, 10), gamma=(0., 10.),
                  coef0=(0., 10.), tol=(1e-4, 1.), max_iter=(5, 1000000)),
    'OWKNNLearner': dict(n_neighbors=(1, 100), metric_index=(0, 4), weight_index=(0, 1)),
    'OWLinearRegression': dict(reg_type=(0, 3), l2_ratio=(0., 1.)),
    'OWLogisticRegression': dict(penalty_type=(0, 2)),
    'OWKMeans': dict(k=(2, 30), n_init=(1, 2**31-1), max_iterations=(1, 2**31-1), smart_init=(0, 1)),
    'OWPCA': dict(ncomponents=(1, 100), variance_covered=(1, 100)),
    'OWRank': dict(nSelected=(1, 999)),
    'OWPreprocess': dict(method=(0, 4)),
    'OWTestAndScore': dict(folds=(2, 20)),
}


def validate_params(cls, params):
    ranges = RANGES.get(cls.__name__, {})
    for key, value in params.items():
        setting = cls.settingsHandler.known_settings.get(key)
        if key in ranges:
            lo, hi = ranges[key]
            if not (finite(value) and lo <= value <= hi and
                    (type(lo) is float or type(value) is int)):
                kind = '整数' if type(lo) is int else '数值'
                raise ValueError(f'{key} 需为 {lo} 至 {hi} 的{kind}')
        elif setting and not key.startswith('_') and type(setting.default) is bool:
            if type(value) is not bool:
                raise ValueError(f'{key} 需为布尔值')
        else:
            raise ValueError(f'{cls.__name__} 未知或不支持的参数 {key!r}')


def properties(cls, params, cfg, names):
    validate_params(cls, params)
    target = cfg.get('target')
    categorical = cfg['task'] != 'regression' and target is not None
    props = {'__version__': cls.settings_version}
    kind = cls.__name__
    if kind == 'OWCSVFileImport':
        types = [(range(i, i + 1), ColumnType.Categorical if categorical and name == target
                  else ColumnType.Numeric) for i, name in enumerate(names)]
        options = Options(columntypes=types).as_dict()
        props.update(compatibility_mode=False,
                     _session_items_v2=[(VarPath('basedir', 'data.csv').as_dict(), options)])
    elif kind == 'OWSelectAttributes':
        props.update(column_settings(names, target, categorical))
    elif kind == 'OWTreeLearner':
        props.update(binary_trees=True, limit_depth=True, max_depth=cfg['max_depth'],
                     limit_min_leaf=True, min_leaf=2, limit_min_internal=True, min_internal=5,
                     limit_majority=True, sufficient_majority=95)
    elif kind == 'OWRandomForest':
        props.update(n_estimators=cfg['n_estimators'], use_random_state=True,
                     use_min_samples_split=True, min_samples_split=5, class_weight=False,
                     use_max_depth='max_depth' in params, use_max_features='max_features' in params)
    elif kind == 'OWTestAndScore':
        folds = params.get('folds', cfg['folds'])
        if folds not in OWTestAndScore.NFolds:
            raise ValueError(f'folds 必须为 {OWTestAndScore.NFolds} 之一')
        props.update(resampling=OWTestAndScore.KFold, cv_stratified=categorical,
                     n_folds=OWTestAndScore.NFolds.index(folds))
        params = {k: v for k, v in params.items() if k != 'folds'}
    elif kind == 'OWKMeans':
        props.update(optimize_k=False, k=3)
    elif kind == 'OWImpute':
        props.update(_default_method_index=int(Method.Average), autocommit=True)
    elif kind == 'OWPreprocess':
        method = params.get('method', Scale.NormalizeBySD)
        props.update(storedsettings={'preprocessors': [('orange.preprocess.scale', {'method': method})]},
                     autocommit=True)
        params = {k: v for k, v in params.items() if k != 'method'}
    props.update(params)
    unknown = props.keys() - cls.settingsHandler.known_settings.keys() - {'__version__', 'context_settings'}
    if unknown:
        raise ValueError(f'当前 Orange 组件 {kind} 缺少设置 {unknown}')
    return props


def build_scheme(cfg, names):
    catalog()
    scheme = Scheme()
    nodes = {}
    for item in cfg['nodes']:
        key = item['id']
        try:
            desc, cls = resolve(item['type'])
            props = properties(cls, item.get('params', {}), cfg, names)
        except ValueError as exc:
            raise ValueError(f'节点 {key} {exc}') from exc
        nodes[key] = scheme.new_node(desc, item.get('title', desc.name), item['position'], props)
    for src, out, dst, inp in cfg['links']:
        source = channel(src, out, nodes[src].description.outputs)
        sink = channel(dst, inp, nodes[dst].description.inputs)
        try:
            scheme.new_link(nodes[src], source, nodes[dst], sink)
        except (SchemeTopologyError, TypeError) as exc:
            raise ValueError(f'连线 {src}.{out} -> {dst}.{inp} 无效 {exc}') from exc
    return scheme


def publish(scheme, out):
    with tempfile.TemporaryDirectory(dir=out.parent, prefix='.ows-') as tmp:
        staged = Path(tmp) / 'workflow.ows'
        with staged.open('wb') as stream:
            scheme_to_ows_stream(scheme, stream, pretty=True, pickle_fallback=True)
        # Orange 遇到属性序列化失败有时仅记录日志，仍然写出缺块的 XML。
        tree = ET.parse(staged)
        if len(tree.findall('node_properties/properties')) != len(scheme.nodes):
            raise ValueError('工作流保存时丢失节点属性')
        # 同一文件系统上的硬链接原子生效，竞争者已经创建目标时会失败。
        os.link(staged, out)


def generate(config, out):
    out = Path(out)
    if out.exists() or out.is_symlink():
        raise FileExistsError(f'输出文件已存在 {out}')
    cfg = normalize(config)
    with out.with_name('data.csv').open(encoding='utf-8-sig', newline='') as stream:
        names = next(csv.reader(stream, strict=True), [])
    if (len(names) < (2 if cfg.get('target') else 1) or len(set(names)) != len(names)
            or any(not name or name.strip() != name for name in names)):
        raise ValueError('data.csv 需要唯一非空表头和至少一列特征')
    if cfg.get('target') is not None and cfg['target'] not in names:
        raise ValueError(f"data.csv 缺少目标列 {cfg['target']!r}")
    publish(build_scheme(cfg, names), out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        generate(load_config(args.config), args.out)
    except (OSError, ValueError, KeyError, csv.Error, ET.ParseError) as exc:
        if args.json:
            print(json.dumps(dict(ok=False, error=str(exc)), ensure_ascii=False))
        else:
            print(f'FAIL {exc}', file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(dict(ok=True, out=str(args.out)), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
