"""Static Orange 2.x scheme reader and editor. Never instantiate a workflow."""
import argparse
import ast
from graphlib import CycleError, TopologicalSorter
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import sys
import tempfile
from xml.parsers import expat
import xml.etree.ElementTree as ET

if __package__:
    from .gate_ows import VERSIONS, load_registry
    from .graph_checks import TREE, port, resolve_ports
    from .layout import auto_layout
else:
    from gate_ows import VERSIONS, load_registry
    from graph_checks import TREE, port, resolve_ports
    from layout import auto_layout


FILE_SOURCES = {'OWFile', 'OWDataSets', 'OWLoadModel', 'OWSql'}


class EditorError(ValueError):
    def __init__(self, code, message, **context):
        super().__init__(message)
        self.detail = dict(code=code, message=message, **context)


def require(condition, code, message, **context):
    if not condition:
        raise EditorError(code, message, **context)


def read_xml(path):
    # Keep lexical namespace prefixes and comments/PIs outside the scheme, too.
    builder = ET.TreeBuilder(insert_comments=True, insert_pis=True)
    builder.start('document', {})
    parser = expat.ParserCreate()
    parser.StartElementHandler = builder.start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.data
    parser.CommentHandler = builder.comment
    parser.ProcessingInstructionHandler = builder.pi

    def reject_dtd(*args):
        raise EditorError('xml', '不支持 DTD')

    parser.StartDoctypeDeclHandler = reject_dtd
    with path.open('rb') as stream:
        parser.ParseFile(stream)
    builder.end('document')
    return builder.close()


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def indexed(elements, key='id'):
    result = {}
    for item in elements:
        uid = item.get(key)
        require(nonempty(uid) and uid not in result, 'id',
                f'{item.tag} {key} 需要非空且唯一', id=uid)
        result[uid] = item
    return result


def position(value):
    require(isinstance(value, (list, tuple)) and len(value) == 2 and
            all(type(n) in (int, float) and math.isfinite(n) for n in value),
            'position', '坐标应为两个有限数值')
    return tuple(value)


def as_json(value):
    """Keep distinct Python literal types distinguishable in a JSON diff."""
    if isinstance(value, dict) and all(isinstance(k, str) for k in value) and '$literal' not in value:
        return {k: as_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [as_json(v) for v in value]
    if isinstance(value, tuple):
        return {'$literal': 'tuple', 'items': [as_json(v) for v in value]}
    if isinstance(value, dict):
        return {'$literal': 'dict', 'items': [[as_json(k), as_json(v)]
                                              for k, v in sorted(value.items(), key=lambda kv: repr(kv[0]))]}
    if isinstance(value, set):
        return {'$literal': 'set', 'items': [as_json(v) for v in sorted(value, key=repr)]}
    if value is None or isinstance(value, (str, int)) or isinstance(value, float) and math.isfinite(value):
        return value
    return {'$literal': type(value).__name__, 'repr': repr(value)}


def sources(uid, kind, params):
    if kind == 'OWCSVFileImport':
        items = params.get('_session_items_v2', params.get('_session_items', []))
        if isinstance(items, (list, tuple)):
            for index, pair in enumerate(items):
                if isinstance(pair, (list, tuple)) and pair:
                    yield dict(node_id=uid, index=index, path=as_json(pair[0]))
    if kind in FILE_SOURCES:
        for key in ('recent_paths', 'recent_urls', 'url', 'file', 'filename', 'selected_id'):
            if key in params:
                yield dict(node_id=uid, key=key, path=as_json(params[key]))


def endpoints(link):
    return link.get('source_node_id'), link.get('sink_node_id')


class Workflow:
    def __init__(self, path):
        self.document = read_xml(path)
        self.root = root = self.document.find('scheme')
        require(root is not None and root.get('version') in ('2.0', '2.1'),
                'scheme', '需要 Orange scheme 2.0 或 2.1')
        for name in ('nodes', 'links', 'node_properties'):
            require(len(root.findall(name)) <= 1, 'scheme', f'存在多个 {name} 区段')
        require(root.find('nodes') is not None, 'scheme', '缺少 nodes 区段')
        self.nodes = indexed(root.findall('nodes/node'))
        self.links = indexed(root.findall('links/link'))
        self.blocks = indexed(root.findall('node_properties/properties'), 'node_id')
        self.params = {}
        for uid, node in self.nodes.items():
            require(nonempty(node.get('qualified_name')), 'widget', '缺少 qualified_name', id=uid)
            if 'position' in node.attrib:
                position(ast.literal_eval(node.get('position')))
        for uid, block in self.blocks.items():
            self.node(uid)
            if block.get('format', 'literal') == 'literal':
                try:
                    params = ast.literal_eval(self.raw(block).strip())
                except (SyntaxError, ValueError, TypeError, RecursionError) as exc:
                    raise EditorError('literal', 'literal 解析失败', id=uid) from exc
                require(isinstance(params, dict), 'literal', 'literal 应为字典', id=uid)
                self.params[uid] = params
        for state in root.findall('session_state/window_groups/group/window_state'):
            self.node(state.get('node_id'))

    def raw(self, block):
        if self.root.get('version') == '2.0' and 'data' in block.attrib:
            return block.get('data')
        return (block.text or '') + ''.join(child.tail or '' for child in block)

    def node(self, uid):
        require(uid in self.nodes, 'reference', '节点不存在', id=uid)
        return self.nodes[uid]

    def kind(self, uid):
        widget = self.node(uid).get('qualified_name').rsplit('.', 1)[-1]
        return TREE if widget == 'OWTree' else widget

    def validate(self, registry=None):
        kinds = {uid: self.kind(uid) for uid in self.nodes}
        widgets = {}
        if registry:
            for uid, node in self.nodes.items():
                name = node.get('qualified_name')
                require(name in registry[1], 'widget', f'未注册组件 {name}', id=uid)
                widgets[uid] = registry[1][name]
        graph = TopologicalSorter()
        seen, occupied = set(), set()
        for lid, link in self.links.items():
            src, dst = endpoints(link)
            require(src in self.nodes and dst in self.nodes and src != dst, 'reference',
                    f'连线端点无效 {src} -> {dst}', id=lid)
            graph.add(dst, src)
            require(link.get('enabled', 'false') in ('true', 'false'), 'link', 'enabled 无效', id=lid)
            channels = []
            for side, uid in [('source', src), ('sink', dst)]:
                cid, name = link.get(side + '_channel_id'), link.get(side + '_channel')
                require(nonempty(cid) or nonempty(name), 'channel', f'缺少 {side} 通道', id=lid)
                if registry:
                    ports = widgets[uid].outputs if side == 'source' else widgets[uid].inputs
                    port = next((p for p in ports if (not cid or cid == p.id) and
                                 (not name or name == p.name or name in (p.replaces or []))), None)
                    require(port is not None, 'channel', f'{side} 通道未注册或名称与 ID 冲突', id=lid)
                    channels.append(port)
            if registry:
                output, inp = channels
                require(registry[2](output, inp), 'channel', '通道类型不兼容', id=lid)
                output, inp, single = output.name, inp.name, inp.single
            else:
                output, inp, single = resolve_ports(link, src, dst, None, kinds, None, None)
            key = src, dst, output, inp
            require(key not in seen, 'link', '重复连线', id=lid)
            require(not single or (dst, inp) not in occupied, 'channel', '单输入重复连接', id=lid)
            occupied.add((dst, inp))
            seen.add(key)
        try:
            graph.prepare()
        except CycleError as exc:
            raise EditorError('cycle', '工作流存在环', nodes=exc.args[1]) from exc

    def inspect(self):
        nodes, data_sources = [], []
        for uid, node in self.nodes.items():
            item = dict(node.attrib)
            if 'position' in item:
                item['position'] = list(position(ast.literal_eval(item['position'])))
            block = self.blocks.get(uid)
            if block is not None:
                item['format'] = block.get('format', 'literal')
                if uid in self.params:
                    item['params'] = as_json(self.params[uid])
                else:
                    item['sha256'] = hashlib.sha256(self.raw(block).encode()).hexdigest()
            nodes.append(item)
            kind = self.kind(uid)
            paths = list(sources(uid, kind, self.params.get(uid, {})))
            if kind == 'OWCSVFileImport' or kind in FILE_SOURCES:
                data_sources.extend(paths or [dict(node_id=uid, path=None, format=item.get('format'))])
        links = [dict(link.attrib, enabled=link.get('enabled') == 'true') for link in self.links.values()]
        return dict(scheme=dict(self.root.attrib), nodes=nodes, data_sources=data_sources, links=links)

    def append(self, section, tag, **attrs):
        parent = self.root.find(section)
        if parent is None:
            parent = ET.SubElement(self.root, section)
        return ET.SubElement(parent, tag, attrs)

    def remove_link(self, lid):
        require(lid in self.links, 'reference', '连线不存在', id=lid)
        self.root.find('links').remove(self.links.pop(lid))

    def remove_node(self, uid):
        self.root.find('nodes').remove(self.node(uid))
        del self.nodes[uid]
        for lid, link in list(self.links.items()):
            if uid in endpoints(link):
                self.remove_link(lid)
        if uid in self.blocks:
            self.root.find('node_properties').remove(self.blocks.pop(uid))
            self.params.pop(uid, None)
        for group in self.root.findall('session_state/window_groups/group'):
            for state in group.findall('window_state'):
                if state.get('node_id') == uid:
                    group.remove(state)

    def set_params(self, uid, updates):
        self.node(uid)
        require(isinstance(updates, dict) and updates, 'params', 'params 应是非空对象', id=uid)
        if uid not in self.blocks:
            self.blocks[uid] = self.append('node_properties', 'properties', node_id=uid, format='literal')
            self.params[uid] = {}
        require(uid in self.params, 'opaque', '仅支持修改 literal 参数', id=uid)
        params = self.params[uid]
        version = updates.get('__version__', params.get('__version__'))
        expected = VERSIONS.get(self.kind(uid))
        original = params.get('__version__', version)
        require(type(version) is int and version >= 0 and (expected is None or version == expected)
                and type(original) is int and version == original,
                'version', '需提供正确的非负整数版本，已有版本须保留', id=uid,
                expected=expected if expected is not None else as_json(original))
        params.update(updates)
        block = self.blocks[uid]
        if self.root.get('version') == '2.0' and 'data' in block.attrib:
            block.set('data', repr(params))
        else:
            require(all(c.tag in (ET.Comment, ET.ProcessingInstruction) for c in block),
                    'literal', '参数包含未知子元素', id=uid)
            block.text = repr(params)
            for child in block:
                child.tail = None

    def replace_csv(self, uid, index, path):
        require(self.kind(uid) == 'OWCSVFileImport' and uid in self.params, 'csv',
                '需要 literal CSV File Import 节点', id=uid)
        items = self.params[uid].get('_session_items_v2')
        require(isinstance(items, (list, tuple)) and type(index) is int and 0 <= index < len(items),
                'csv', 'CSV 会话索引无效', id=uid)
        pair = items[index]
        require(isinstance(pair, (list, tuple)) and len(pair) == 2 and
                all(isinstance(v, dict) for v in pair), 'csv', 'CSV 会话条目无效', id=uid)
        location = pair[0]
        require(location.get('type') in ('VarPath', 'AbsPath'), 'csv', '未知路径类型', id=uid)
        if location['type'] == 'AbsPath':
            location.pop('path', None)
        location.update(type='VarPath', name='basedir', relpath=path)
        self.set_params(uid, {'_session_items_v2': items})

    def validate_paths(self, base):
        for uid, params in self.params.items():
            if self.kind(uid) != 'OWCSVFileImport' or '_session_items_v2' not in params:
                continue
            items = params['_session_items_v2']
            require(isinstance(items, (list, tuple)) and items, 'csv', 'CSV 会话列表无效', id=uid)
            for pair in items:
                require(isinstance(pair, (list, tuple)) and len(pair) == 2 and
                        all(isinstance(v, dict) for v in pair), 'csv', 'CSV 会话条目无效', id=uid)
                loc = pair[0]
                rel = loc.get('relpath')
                require(loc.get('type') == 'VarPath' and loc.get('name') == 'basedir' and
                        nonempty(rel) and not PureWindowsPath(rel).anchor and '\\' not in rel
                        and '..' not in Path(rel).parts and base.resolve() in (base / rel).resolve().parents
                        and (base / rel).is_file(), 'csv', f'输出目录内缺少有效相对路径 {rel!r}', id=uid)

    def write(self, stream):
        stream.write(b'<?xml version="1.0" encoding="utf-8"?>\n')
        for child in self.document:
            stream.write(ET.tostring(child, encoding='utf-8'))


FIELDS = {
    'add_node': ('id qualified_name', 'name title project_name position params'),
    'remove_node': ('id', ''), 'remove_link': ('id', ''),
    'add_link': ('id source_node_id sink_node_id',
                 'source_channel source_channel_id sink_channel sink_channel_id enabled'),
    'set_params': ('id params', ''), 'replace_csv': ('id path', 'index'),
    'move_node': ('id position', ''), 'auto_layout': ('', ''),
}


def apply_operation(workflow, op):
    require(isinstance(op, dict), 'operation', '操作应是对象')
    action = op.get('op')
    require(nonempty(action) and action in FIELDS, 'operation', f'未知操作 {action!r}')
    required, optional = (set(fields.split()) for fields in FIELDS[action])
    missing = required - op.keys()
    extra = op.keys() - required - optional - {'op'}
    require(not missing and not extra, 'operation', '操作字段错误', missing=sorted(missing), extra=sorted(extra))
    attrs = {}
    for key, value in op.items():
        if key in {'op', 'position', 'params', 'enabled', 'index'}:
            continue
        if (key == 'id' or key.endswith('_node_id')) and type(value) is int:
            value = str(value)
        require(nonempty(value), 'operation', f'{key} 应为非空字符串')
        attrs[key] = value
    uid = attrs.get('id')
    if action == 'add_node':
        require(uid not in workflow.nodes, 'id', '节点 ID 重复', id=uid)
        attrs.setdefault('name', attrs['qualified_name'].rsplit('.', 1)[-1])
        attrs.setdefault('title', attrs['name'])
        attrs.setdefault('project_name', 'Orange3')
        attrs['position'] = repr(position(op.get('position', [100, 100])))
        workflow.nodes[uid] = workflow.append('nodes', 'node', **attrs)
        if 'params' in op:
            workflow.set_params(uid, op['params'])
    elif action == 'remove_node':
        workflow.remove_node(uid)
    elif action == 'add_link':
        require(uid not in workflow.links, 'id', '连线 ID 重复', id=uid)
        for side in ('source', 'sink'):
            workflow.node(attrs[side + '_node_id'])
            require(side + '_channel' in attrs or side + '_channel_id' in attrs,
                    'channel', f'缺少 {side} 通道', id=uid)
        require(type(op.get('enabled', True)) is bool, 'link', 'enabled 应为布尔值', id=uid)
        attrs['enabled'] = 'true' if op.get('enabled', True) else 'false'
        workflow.links[uid] = workflow.append('links', 'link', **attrs)
    elif action == 'remove_link':
        workflow.remove_link(uid)
    elif action == 'set_params':
        workflow.set_params(uid, op['params'])
    elif action == 'replace_csv':
        workflow.replace_csv(uid, op.get('index', 0), attrs['path'])
    elif action == 'move_node':
        workflow.node(uid).set('position', repr(position(op['position'])))
    elif action == 'auto_layout':
        edges = [endpoints(link) for link in workflow.links.values()]
        for key, coords in auto_layout(workflow.nodes, edges).items():
            workflow.nodes[key].set('position', repr(position(coords)))


def publish(path, write, verify):
    # Same-directory hard linking fails atomically if a competing writer wins.
    with tempfile.TemporaryDirectory(dir=path.parent, prefix='.ows-') as tmp:
        candidate = Path(tmp) / path.name
        with candidate.open('xb') as stream:
            write(stream)
        verify(candidate)
        os.link(candidate, path)


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'json', f'重复的 JSON 字段 {key!r}')
        result[key] = value
    return result


def patch(workflow, ops, out, registry):
    actions = json.loads(ops.read_text(encoding='utf-8-sig'), object_pairs_hook=unique_fields)
    require(isinstance(actions, list) and actions, 'operation', '操作文件应为非空数组')
    for i, op in enumerate(actions):
        try:
            apply_operation(workflow, op)
        except EditorError as exc:
            exc.detail['operation_index'] = i
            raise

    def verify(path):
        saved = Workflow(path)
        saved.validate(registry)
        saved.validate_paths(out.parent)
        require(canonical(saved.inspect()) == canonical(workflow.inspect()), 'roundtrip', '写入后语义变化')

    publish(out, workflow.write, verify)
    return dict(out=str(out), operations=len(actions), nodes=len(workflow.nodes), links=len(workflow.links))


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False)


def input_orders(links):
    groups = {}
    for link in links:
        if link['enabled']:
            channel = port(link.get('sink_channel_id') or link['sink_channel'])
            groups.setdefault((link['sink_node_id'], channel), []).append(link['id'])
    return groups


def diff(before, after):
    changes = []

    def compare(path, left, right):
        if isinstance(left, dict) and isinstance(right, dict):
            for key in sorted(left.keys() | right.keys()):
                if key not in left:
                    changes.append(dict(path=path + [key], after=right[key]))
                elif key not in right:
                    changes.append(dict(path=path + [key], before=left[key]))
                else:
                    compare(path + [key], left[key], right[key])
        elif isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
            for i, (old, new) in enumerate(zip(left, right)):
                compare(path + [i], old, new)
        elif canonical(left) != canonical(right):
            changes.append(dict(path=path, before=left, after=right))

    compare(['scheme'], before['scheme'], after['scheme'])
    for section in ('nodes', 'links'):
        compare([section], *({item['id']: item for item in report[section]} for report in (before, after)))
    # Orange delivers MultiInput values in link order within each sink port.
    old, new = input_orders(before['links']), input_orders(after['links'])
    for key in sorted(old.keys() & new.keys()):
        common = set(old[key]).intersection(new[key])
        if len(common) < 2:
            continue
        left = [lid for lid in old[key] if lid in common]
        right = [lid for lid in new[key] if lid in common]
        if left != right:
            changes.append(dict(path=['input_order', *key], before=left, after=right))
    return dict(changed=bool(changes), changes=changes)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise EditorError('usage', message)


def run(mode, description):
    parser = Parser(description=description)
    parser.add_argument('file', type=Path)
    if mode == 'diff':
        parser.add_argument('other', type=Path)
    if mode == 'patch':
        parser.add_argument('--ops', type=Path, required=True, help='JSON 操作数组')
    parser.add_argument('--out', type=Path, required=mode == 'patch', help='仅可指定新文件')
    parser.add_argument('--registry', action='store_true', help='使用 Orange 检查组件和通道')
    args = parser.parse_args()
    if args.out and os.path.lexists(args.out):
        raise EditorError('exists', f'输出已存在 {args.out}')
    registry = None
    if args.registry:
        try:
            registry = load_registry()
        except Exception as exc:
            raise EditorError('registry', f'Orange registry 初始化失败 {exc}') from exc
    workflow = Workflow(args.file)
    if mode == 'patch':
        result = patch(workflow, args.ops, args.out, registry)
    else:
        workflow.validate(registry)
        result = workflow.inspect()
        if mode == 'diff':
            other = Workflow(args.other)
            other.validate(registry)
            result = diff(result, other.inspect())
    text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if mode != 'patch' and args.out:
        publish(args.out, lambda stream: stream.write(text.encode()),
                lambda path: json.loads(path.read_text(encoding='utf-8')))
    else:
        sys.stdout.write(text)


def main(mode, description):
    try:
        run(mode, description)
        return 0
    except EditorError as exc:
        detail = exc.detail
    except (OSError, ValueError, SyntaxError, TypeError, LookupError, RecursionError,
            OverflowError, expat.ExpatError, ET.ParseError) as exc:
        detail = dict(code=type(exc).__name__, message=str(exc))
    print(json.dumps({'error': detail}, ensure_ascii=False), file=sys.stderr)
    return 2 if detail['code'] == 'usage' else 1
