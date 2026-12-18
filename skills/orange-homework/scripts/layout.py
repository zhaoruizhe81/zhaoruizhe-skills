"""与 Qt 无关的有向无环图分层布局。"""


def auto_layout(ids, edges):
    """按最长上游路径分列，保留声明顺序作为同层排序的平局规则。"""
    ids = list(ids)
    parents = {key: set() for key in ids}
    if len(ids) != len(parents):
        raise ValueError('节点 ID 重复')
    children = {key: set() for key in ids}
    for src, dst in edges:
        if src not in children or dst not in parents:
            raise ValueError(f'连线引用未知节点 {src} -> {dst}')
        # 同一对节点之间可以传递多种信号。
        parents[dst].add(src)
        children[src].add(dst)

    remaining = {key: len(group) for key, group in parents.items()}
    ready = [key for key in ids if not remaining[key]]
    layers = []
    while ready:
        layers.append(ready)
        ready = []
        for key in layers[-1]:
            for dst in children[key]:
                remaining[dst] -= 1
                if not remaining[dst]:
                    ready.append(dst)
    if any(remaining.values()):
        raise ValueError(f'工作流存在循环，涉及节点 {[k for k in ids if remaining[k]]}')

    # 只有输出的学习器可以靠近评分组件，避免信号横穿整张画布。
    level = {key: i for i, column in enumerate(layers) for key in column}
    for key in layers[0] if layers else ():
        if children[key]:
            level[key] = min(level[child] for child in children[key]) - 1
    layers = [[] for _ in layers]
    for key in ids:
        layers[level[key]].append(key)

    # 前后各扫一次，按相邻节点的平均纵坐标排序，减少分支交叉。
    height = max(map(len, layers), default=0)
    y = {}
    for columns, neighbors in ((layers, parents), (reversed(layers), children)):
        for column in columns:
            def center(key):
                group = neighbors[key]
                return sum(y[n] for n in group) / len(group) if group else y.get(key, 0)

            column.sort(key=center)
            for i, key in enumerate(column):
                y[key] = 100 + (height - len(column) + 2 * i) * 80
    return {key: (100 + 250 * i, y[key])
            for i, column in enumerate(layers) for key in column}
