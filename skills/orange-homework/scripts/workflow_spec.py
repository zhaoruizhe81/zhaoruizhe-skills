"""生成器的声明式配置、经典分类预设与图结构校验。"""
import json
import sys

if __package__:
    from .layout import auto_layout
else:
    from layout import auto_layout


TASKS = ('classification', 'regression', 'clustering', 'visualization', 'preprocessing')
DEFAULTS = dict(task='classification', layout='auto', folds=5, max_depth=3, n_estimators=10)


def load_config(path):
    text = path.read_text(encoding='utf-8-sig')

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if not isinstance(key, str) or key in result:
                raise ValueError(f'配置键重复或不是文本 {key!r}')
            result[key] = value
        return result

    if path.suffix.lower() == '.json':
        return json.loads(text, object_pairs_hook=unique)

    import yaml

    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            return unique(self.construct_pairs(node, deep))

    try:
        return yaml.load(text, Loader=Loader)
    except yaml.YAMLError as exc:
        raise ValueError(f'配置解析失败 {exc}') from exc


def classic():
    nodes = [('input', 'CSVFileImport', 100, 300), ('sel', 'SelectColumns', 300, 300),
             ('table', 'DataTable', 530, 40), ('tree', 'Tree', 530, 170),
             ('forest', 'RandomForest', 530, 440), ('viewer', 'TreeViewer', 760, 100),
             ('score', 'TestAndScore', 760, 300), ('matrix', 'ConfusionMatrix', 1010, 300)]
    links = [['input.data', 'sel.data'], ['sel.data', 'table.data'],
             ['sel.data', 'tree.data'], ['sel.data', 'forest.data'],
             ['tree.model', 'viewer.tree'], ['sel.data', 'score.train_data'],
             ['tree.learner', 'score.learner'], ['forest.learner', 'score.learner'],
             ['score.evaluations_results', 'matrix.evaluation_results']]
    return dict(nodes=[dict(id=key, type=kind, position=[x, y]) for key, kind, x, y in nodes],
                links=links)


def check_fields(obj, fields, label):
    if not isinstance(obj, dict):
        raise ValueError(f'{label} 需要对象')
    extra = obj.keys() - fields
    if extra:
        raise ValueError(f'{label} 未知字段 {extra}')


def text(value, label):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f'{label} 需要非空文本，首尾不留空格')
    return value


def finite(value):
    return type(value) in (float, int) and abs(value) <= sys.float_info.max


def normalize(config):
    check_fields(config, DEFAULTS.keys() | {'dataset', 'target', 'nodes', 'links'}, '配置')
    cfg = DEFAULTS | config
    if cfg['task'] not in TASKS:
        raise ValueError(f'task 应为 {TASKS} 之一')
    if cfg['layout'] not in ('auto', 'manual'):
        raise ValueError('layout 应为 auto 或 manual')
    if cfg['task'] in ('classification', 'regression') or cfg.get('target') is not None:
        text(cfg.get('target'), 'target')
    if 'dataset' in cfg:
        text(cfg['dataset'], 'dataset')
    if type(cfg['folds']) is not int or cfg['folds'] not in (2, 3, 5, 10, 20):
        raise ValueError('folds 必须为 2、3、5、10、20 之一')
    for key, limit in [('max_depth', 1000), ('n_estimators', 10000)]:
        if type(cfg[key]) is not int or not 1 <= cfg[key] <= limit:
            raise ValueError(f'{key} 必须为 1 至 {limit} 的整数')
    if 'nodes' not in cfg and 'links' not in cfg and cfg['task'] == 'classification':
        cfg.update(classic())
    for key in ('nodes', 'links'):
        if not isinstance(cfg.get(key), list) or not cfg[key]:
            raise ValueError(f'{key} 需要非空列表')

    nodes = {}
    fixed = {}
    for i, item in enumerate(cfg['nodes']):
        check_fields(item, {'id', 'type', 'params', 'title', 'position'}, f'nodes[{i}]')
        key = text(item.get('id'), f'nodes[{i}].id')
        if '.' in key or key in nodes:
            raise ValueError(f'节点 ID 重复或含点号 {key!r}')
        text(item.get('type'), f'{key}.type')
        if 'title' in item:
            text(item['title'], f'{key}.title')
        if not isinstance(item.get('params', {}), dict):
            raise ValueError(f'{key}.params 需要对象')
        if 'position' in item or cfg['layout'] == 'manual':
            pos = item.get('position')
            if not isinstance(pos, (list, tuple)) or len(pos) != 2 or not all(map(finite, pos)):
                raise ValueError(f'{key}.position 需要两个有限数值 [x, y]')
            fixed[key] = tuple(pos)
        nodes[key] = item

    links = []
    seen = set()
    for i, pair in enumerate(cfg['links']):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(f'links[{i}] 需要两个端点')
        ends = []
        for value in pair:
            key, _, port = text(value, f'links[{i}]').partition('.')
            if key not in nodes or not port.strip():
                raise ValueError(f'links[{i}] 未知节点或端口格式错误 {value!r}，应为 节点.通道')
            ends.extend((key, port))
        link = tuple(ends)
        if link in seen:
            raise ValueError(f'links[{i}] 连线重复 {pair}')
        seen.add(link)
        links.append(link)

    positions = auto_layout(nodes, ((src, dst) for src, _, dst, _ in links))
    occupied = set(fixed.values())
    for key, (x, y) in positions.items():
        if key not in fixed:
            while (x, y) in occupied:
                y += 160
            fixed[key] = (x, y)
            occupied.add((x, y))
    cfg['nodes'] = [item | {'position': fixed[key]} for key, item in nodes.items()]
    cfg['links'] = links
    return cfg
