"""Orange 工作流的静态端口、拓扑和数据流检查。"""
from collections import defaultdict
from graphlib import CycleError, TopologicalSorter


CSV = 'OWCSVFileImport'
SCORE = 'OWTestAndScore'
TREE = 'OWTreeLearner'
FOREST = 'OWRandomForest'
REQUIRED = (CSV, TREE, FOREST, SCORE)

# 只列出运行这些组件实际必需的输入。学习器单独输出 Learner 时无需 Data。
INPUTS = {w: ('data',) for w in (
    'OWSelectAttributes', 'OWTable', 'OWImpute', 'OWEditDomain', 'OWContinuize',
    'OWDataSampler', 'OWSelectRows', 'OWPCA', 'OWKMeans', 'OWDistances',
    'OWScatterPlot', 'OWBoxPlot', 'OWDistributions', 'OWRank', 'OWCorrelations',
    'OWDataInfo', 'OWFeatureStatistics', 'OWHeatMap', 'OWSilhouettePlot')}
INPUTS.update({
    SCORE: ('train_data', 'learner'), 'OWTreeGraph': ('tree',),
    'OWConfusionMatrix': ('evaluation_results',), 'OWROCAnalysis': ('evaluation_results',),
    'OWHierarchicalClustering': ('distances',), 'OWPredictions': ('data', 'predictors'),
})
LEARNERS = {TREE, FOREST, 'OWLogisticRegression', 'OWLinearRegression', 'OWKNNLearner',
            'OWNaiveBayes', 'OWSVM', 'OWAdaBoost', 'OWGradientBoosting', 'OWConstant'}
DATA_PORTS = {'data', 'selected_data', 'annotated_data', 'preprocessed_data', 'transformed_data',
              'data_sample', 'remaining_data', 'matching_data', 'unmatched_data', 'predictions',
              'reduced_data', 'centroids'}
MULTIPLE = {(SCORE, 'learner'), ('OWPredictions', 'predictors'), ('OWRank', 'scorer')}


def channel(link, side, channels):
    name = link.get(side + '_channel')
    cid = link.get(side + '_channel_id')
    for c in channels:
        if cid and cid == c.id:
            return c
    for c in channels:
        if name and (name == c.name or name in (c.replaces or [])):
            return c
    raise ValueError(f'{side}_channel={name!r} id={cid!r} 未注册')


def port(value):
    return value.strip().lower().replace(' ', '_').replace('-', '_')


def resolve_ports(link, src, dst, names, widgets, registry, check):
    label = f'link {link.get("id")}'
    if registry:
        _, descriptions, compatible = registry
        output = channel(link, 'source', descriptions[names[src]].outputs)
        inp = channel(link, 'sink', descriptions[names[dst]].inputs)
        check('G2', compatible(output, inp), f'{label} {output.name} -> {inp.name} 类型兼容')
        out, dest = port(output.id or output.name), port(inp.id or inp.name)
        single = inp.single
    else:
        out, dest = (port(link.get(side + '_channel_id') or link.get(side + '_channel', ''))
                     for side in ('source', 'sink'))
        # 无注册表时只对已知组件判断单输入，保留扩展组件的 MultiInput。
        known = widgets[dst] in INPUTS or widgets[dst] in LEARNERS or widgets[dst] == 'OWPreprocess'
        single = known and (widgets[dst], dest) not in MULTIPLE
    if widgets[dst] == SCORE and dest == 'data':
        dest = 'train_data'
    if out == 'evaluations_results':
        out = 'evaluation_results'
    if not registry:
        if dest in {'learner', 'evaluation_results', 'preprocessor'} and out != dest:
            raise ValueError(f'{out} 与 {dest} 输入不匹配')
        if dest in {'data', 'train_data', 'test_data'} and out in {
                'model', 'learner', 'preprocessor', 'features', 'evaluation_results', 'distances'}:
            raise ValueError(f'{out} 与数据输入不匹配')
        if widgets[src] in {TREE, FOREST} and out in DATA_PORTS:
            raise ValueError(f'{widgets[src]} 没有 {out} 数据输出')
        if widgets[dst] == 'OWTreeGraph' and dest == 'tree' and out not in {'model', 'tree'}:
            raise ValueError(f'{out} 与树模型输入不匹配')
    return out, dest, single


def reachable(start, successors):
    seen = {start}
    pending = [start]
    while pending:
        for node in successors[pending.pop()] - seen:
            seen.add(node)
            pending.append(node)
    return seen


def check_graph(nodes, links, names, widgets, settings, args, registry, check):
    titles = {n.get('id'): n.get('title', '') for n in nodes}
    sources = defaultdict(set)
    outputs = defaultdict(set)
    successors = defaultdict(set)
    data = defaultdict(set)
    edges = set()
    order = TopologicalSorter()
    for link in links:
        label = f'link {link.get("id")}'
        src, dst = link.get('source_node_id'), link.get('sink_node_id')
        valid = src in names and dst in names and src != dst
        check('G1', valid, f'{label} {src} -> {dst}')
        enabled = link.get('enabled') == 'true'
        check('G2', enabled, f'{label} enabled={link.get("enabled")}')
        if not valid or not enabled:
            continue
        try:
            out, dest, single = resolve_ports(link, src, dst, names, widgets, registry, check)
        except (KeyError, ValueError) as exc:
            check('G2', False, f'{label} {exc}')
            continue
        if not out or not dest:
            check('G2', False, f'{label} 缺少通道名称或 ID')
            continue
        edge = (src, out, dst, dest)
        if edge in edges:
            check('G2', False, f'{label} 重复连线 {edge}')
            continue
        edges.add(edge)
        if single and sources[dst, dest]:
            check('G2', False, f'{label} 节点 {dst} 单输入端口 {dest} 冲突')
        if out in DATA_PORTS and dest in {'data', 'train_data'}:
            data[src].add(dst)
        sources[dst, dest].add(src)
        outputs[src].add(out)
        successors[src].add(dst)
        order.add(dst, src)
    try:
        order.prepare()
    except CycleError as exc:
        check('G1', False, f'有向环 {exc.args[1]}')

    by_widget = defaultdict(set)
    participating = set()
    for nid, widget in widgets.items():
        by_widget[widget].add(nid)
        needed = set(INPUTS.get(widget, ()))
        if widget == SCORE:
            if settings.get(nid, {}).get('resampling') == 5:
                needed.add('test_data')
            participating.update(sources[nid, 'learner'])
        if ((widget in LEARNERS and 'model' in outputs[nid]) or
                (widget == 'OWPreprocess' and 'preprocessed_data' in outputs[nid])):
            needed.add('data')
        for name in sorted(needed):
            check('G1', bool(sources[nid, name]), f'node {nid} {widget} 必需输入 {name}')
    for title in args.expect_model:
        matches = [nid for nid in participating if titles[nid] == title]
        check('G1', len(matches) == 1, f'接入 Test and Score 的 Learner 标题 {title!r} 匹配 {matches}')

    flows = {src: reachable(src, data) for src in by_widget[CSV]}
    if args.strict_classification:
        for widget in REQUIRED:
            count = len(by_widget[widget])
            check('G1', count == 1, f'{widget} 期望 1 个，实际 {count} 个')
        for src, flow in flows.items():
            missing = widgets.keys() - reachable(src, successors)
            check('G1', not missing, f'CSV Import 无有向路径到达的节点 {sorted(map(str, missing))}')
            for widget in (TREE, FOREST, SCORE):
                for nid in by_widget[widget]:
                    check('G1', nid in flow, f'CSV Import 数据流到达 {widget} 节点 {nid}')
                    if widget != SCORE:
                        check('G1', nid in participating, f'{widget} 节点 {nid} Learner 接入 Test and Score')
    return flows
