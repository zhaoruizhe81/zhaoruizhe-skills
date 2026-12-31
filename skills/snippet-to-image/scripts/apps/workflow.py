"""Validate Coze and Bailian diagrams and arrange parallel paths in topological columns."""
from graphlib import CycleError, TopologicalSorter

from scripts.content.scene import fields, strings


NODE_TYPES = {'start': '开始', 'end': '结束', 'llm': '大模型', 'code': '代码', 'plugin': '插件',
              'condition': '选择器', 'intent': '意图识别', 'knowledge': '知识库检索', 'loop': '循环',
              'workflow': '工作流', 'merge': '变量聚合', 'output': '输出', 'input': '输入', 'sql': 'SQL 自定义'}


BAILIAN_TYPES = NODE_TYPES | {'llm': '大模型', 'condition': '条件判断', 'code': '脚本', 'intent': '意图分类',
    'knowledge': '知识库', 'merge': '变量处理', 'output': '流程输出', 'workflow': '应用组件',
    'api': 'API', 'mcp': 'MCP', 'parameter': '参数提取', 'assign': '变量赋值', 'document': '文档解析',
    'batch': '批处理', 'multimodal': '多模态生成', 'agent': '智能体创建'}


def _text_map(values, label):
    if any(not name.strip() or not isinstance(value, str) for name, value in values.items()):
        raise ValueError(f'{label} requires named string values')


def workflow(raw, app='coze'):
    types = BAILIAN_TYPES if app == 'bailian' else NODE_TYPES
    data = fields(raw, app + '.workflow', title='未命名工作流', subtitle='', selected='',
                  nodes=[{'id':'start', 'type':'start', 'outputs':['input']},
                         {'id':'end', 'type':'end', 'inputs':['output']}], edges=[], trial={})
    if not data['nodes']:
        raise ValueError('workflow.nodes must contain at least one node')
    nodes = {}
    for i, entry in enumerate(data['nodes'], 1):
        label = f'nodes[{i}]'
        extra = {'config': {}} if app == 'bailian' else {}
        node = fields(entry, label, id='', type='llm', title='', inputs=[], outputs=[], detail='', status='', **extra)
        if 'config' in node:
            _text_map(node['config'], label + '.config')
        key = node['id']
        if not key.strip() or key in nodes:
            raise ValueError(f'{label}.id must be nonempty and unique')
        if node['type'] not in types:
            raise ValueError(f'{label}.type must be one of {", ".join(types)}')
        if node['status'] not in ('', 'success', 'error', 'running'):
            raise ValueError(f'{label}.status must be success, error or running')
        for field in ('inputs', 'outputs'):
            strings(node[field], f'{label}.{field}')
        node['title'] = node['title'] or types[node['type']]
        nodes[key] = node
    if data['selected'] and data['selected'] not in nodes:
        raise ValueError('workflow.selected requires a known node id')

    # Omitted edges form a chain. An explicit empty array means disconnected nodes.
    if 'edges' not in raw:
        data['edges'] = [[a, b] for a, b in zip(nodes, list(nodes)[1:])]
    parents = {key: set() for key in nodes}
    for i, edge in enumerate(data['edges'], 1):
        if not isinstance(edge, list) or len(edge) not in (2, 3):
            raise ValueError(f'edges[{i}] requires [from, to] or [from, to, label]')
        strings(edge, f'edges[{i}]')
        start, end = edge[:2]
        if start not in nodes or end not in nodes:
            raise ValueError(f'edges[{i}] references an unknown node')
        parents[end].add(start)
    try:
        for key in TopologicalSorter(parents).static_order():
            nodes[key]['column'] = max((nodes[p]['column'] + 1 for p in parents[key]), default=0)
    except CycleError:
        raise ValueError('workflow.edges contains a cycle. Represent a loop with one loop node') from None
    data['nodes'] = list(nodes.values())
    if 'trial' in raw:
        trial = fields(data['trial'], 'trial', inputs={}, output='', error='')
        _text_map(trial['inputs'], 'trial.inputs')
        if trial['error'] and trial['output']:
            raise ValueError('trial accepts either error or output')
        data['trial'] = trial
    else:
        data['trial'] = None
    return data
