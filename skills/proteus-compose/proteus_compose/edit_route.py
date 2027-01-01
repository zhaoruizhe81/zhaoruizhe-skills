"""单根图的局部改线。物理 WIRE 与预期端点分组分别计算，写后再核对。"""

from collections import Counter
from dataclasses import replace
import re

from .evidence_io import EvidenceMissing
from .validation import keys, require
from . import injection_route as route
from . import instrument_data as native
from .edit_binary import _body, changes
from .edit_compare import component, diff, network_counts, rows
from .inspection import _engine
from .net_targets import Targets
from .placement_route import change_scope, route_path, RouteBlocked


def _ordinary(data, ref):
    row = component(data, ref)
    require(row['kind'] == 'component' and ':' not in row['ref'] and 'PROGRAM' not in row['properties']
            and all(p['role'] == 'visible' for p in row['pins']), f'{ref} 增删仅支持普通单元、全可见脚器件')
    return row


def _geometry(root, data):
    boxes, pins = {}, {}
    engine = _engine()
    for r in rows(data):
        ref = r['ref']
        boxes[ref] = route._part_box(engine, root.scanner, r)
        if r['kind'] == 'terminal':
            # 端子外框包含针尖。独立保留针脚障碍，给端点本身让出一个 DSN 单位。
            x0, y0, x1, y1 = boxes[ref]
            boxes[ref] = (x0, y0 + 1, x1, y1 - 1)
        for p in r['pins']:
            if p['role'] == 'visible':
                ep = ref + '.' + p['name']
                tip = native._point(*p['tip'])
                pins[ep] = route._Pin(r['dsnOffset'], p['slot'], tip, p['direction'])
                boxes[ep] = route._box(native._point(*p['root']), tip)
    return boxes, pins


def _position(row, at, boxes, pins, objects, new_ref, key, exclude, step):
    x, y = native._point(*route._position(at))
    ox, oy = native._point(*row['position'])
    dx, dy = x - ox, y - oy
    ref = row['ref']
    body = [ref, *(ref + '.' + p['name'] for p in row['pins'] if p['role'] == 'visible')]
    moved = {new_ref + k[len(ref):]: (a + dx, b + dy, c + dx, d + dy)
             for k in body for a, b, c, d in [boxes[k]]}
    ports = {new_ref + k[len(ref):]: replace(pins[k], owner=key, tip=(pins[k].tip[0] + dx, pins[k].tip[1] + dy))
             for k in body[1:]}
    if ref == new_ref:
        require(dx or dy, f'{ref} 位置未改变')
        for k in body:
            del boxes[k]
    obstacles = list(boxes.items()) + [(f'WIRE@{obj.offset}', route._box(a, b)) for obj in objects
                                      if obj.offset not in exclude for a, b in route._segments(obj)]
    for k, b in moved.items():
        require(all(abs(v) < 2**31 - 2 * native.GRID_UNIT for v in b), f'{k} 位置越界 {at}')
        for other, obstacle in obstacles:
            if route._overlaps(b, [obstacle]):
                step['blocked'] = dict(object=k, at=at, obstacle=other, boxDsn=obstacle)
                raise ValueError(f'{k} 位置 {at} 与 {other} 重叠')
    boxes.update(moved)
    pins.update(ports)
    return dx, dy


def _bindings(objects, ptr):
    return [(obj, slot) for obj in objects for slot, key in enumerate(obj.pointers) if key == ptr]


def _move(root, row, at, boxes, pins, step):
    obj = root.object(row)
    affected = set(obj.pointers) - {0}
    delta = _position(row, at, boxes, pins, root.objects, row['ref'], obj.offset, affected, step)
    obj.body = _body(obj.body, {}, delta=delta)
    ports = {(p.owner, p.slot): ep for ep, p in pins.items()}
    reserved = {o.offset: o.points for o in root.objects if o.points and o.offset not in affected}
    joints = [route._junction(o) for o in root.objects if o.body[0] == 1]
    for wire in root.objects:
        if wire.offset not in affected:
            continue
        ends, directions, ignored, exits = [], [], set(), {}
        for item, slot in _bindings(root.objects, wire.offset):
            if item.body[0] == 1:
                ends.append(route._junction(item))
                directions.append(None)
            else:
                ep = ports[item.offset, slot]
                ends.append(pins[ep].tip)
                directions.append(pins[ep].direction)
                ignored.add(ep)
                exits.setdefault(item.pins[slot][0], []).append(pins[ep].tip)
        require(len(ends) == 2, f'WIRE@{wire.offset} 端点数异常')
        margin = 16 * int(native.GRID_UNIT)
        l, b, r, t = route._box(*ends)
        bounds = l - margin, b - margin, r + margin, t + margin
        try:
            path = route_path(*ends, bounds=bounds, wires=reserved, junctions=joints,
                              obstacles={k: v for k, v in boxes.items() if k not in ignored},
                              start_direction=directions[0], end_direction=directions[1], ports=exits)
        except RouteBlocked as exc:
            step['blocked'] = dict(wireOffset=wire.offset, ends=ends, **exc.evidence)
            raise ValueError(f"{row['ref']} WIRE@{wire.offset} {ends} {exc}") from exc
        reserved[wire.offset] = wire.points = path
        wire.body = wire.body[:32] + native._wire(wire.offset, path).body[32:]


def _join(trial, node):
    """移除三路结点的一条支路后，拼回原折线。共点 WIRE 仅在引脚与结点之间合法。"""
    pos = route._junction(node)
    first, second = [trial.items.pop(k) for k in node.pointers if k]
    del trial.items[node.offset]
    a = first.points if first.points[-1] == pos else first.points[::-1]
    b = second.points if second.points[0] == pos else second.points[::-1]
    path = []
    for p in (*a, *b):
        if path and p == path[-1]:
            continue
        if len(path) >= 2 and any(path[-2][ax] == path[-1][ax] == p[ax] for ax in (0, 1)):
            path.pop()
        path.append(p)
    require(len(path) > 1 and path[0] != path[-1], f'结点 {pos} 合并后无有效路径')
    wire = native._wire(trial._id(), tuple(path))
    wire.body = first.body[:32] + wire.body[32:]
    trial.items[wire.offset] = wire
    for ptr in (first.offset, second.offset):
        for obj, slot in _bindings(trial.items.values(), ptr):
            route._set(obj, slot, wire.offset)


def _cut(trial, pin, step):
    item = trial.items[pin.owner]
    ptr = item.pointers[pin.slot]
    require(ptr, f'{item.pins[pin.slot]} 已断开')
    route._set(item, pin.slot, 0)
    while ptr:
        del trial.items[ptr]
        targets = _bindings(trial.items.values(), ptr)
        require(len(targets) == 1, f'WIRE@{ptr} 另一端不唯一')
        other, slot = targets[0]
        route._set(other, slot, 0)
        if other.body[0] == 0x10:
            step.setdefault('removedTerminals', []).append(other.pins[0][0])
            del trial.items[other.offset]
            return
        if other.body[0] == 0xbb:
            raise EvidenceMissing('断开将导致激励源悬空')
        if other.body[0] != 1:
            return
        remaining = [p for p in other.pointers if p]
        if len(remaining) == 2:
            _join(trial, other)
            return
        if len(remaining) != 1:
            return
        del trial.items[other.offset]
        ptr, = remaining


def _bridge(trial, source, dest, boxes):
    # 两侧均已接线。仅在无交叉的直线内部增加结点，保留所有原折线。
    ptr = trial.items[source.owner].pointers[source.slot]
    target = trial.items[dest.owner].pointers[dest.slot]
    wires = {k: o.points for k, o in trial.items.items() if o.points}
    joints = [route._junction(o) for o in trial.items.values() if o.body[0] == 1]

    def taps(key):
        wire = trial.items[key]
        for a, b in route._segments(wire):
            mid = tuple((v + w) // 2 for v, w in zip(a, b))
            if mid in (a, b) or any(route._overlaps((*mid, *mid), [route._box(p, q)])
                                    for o in trial.items.values() if o.offset != key for p, q in route._segments(o)):
                continue
            yield mid

    for a in taps(ptr):
        for b in taps(target):
            x0, y0, x1, y1 = route._box(a, b)
            pad = 16 * int(native.GRID_UNIT)
            try:
                path = route_path(a, b, bounds=(x0-pad, y0-pad, x1+pad, y1+pad),
                                  obstacles=boxes, wires=wires, junctions=[*joints, a, b])
            except RouteBlocked:
                continue
            branch = trial._id()
            trial._split(trial.items[ptr], a, branch)
            trial._split(trial.items[target], b, branch)
            trial.items[branch] = native._wire(branch, path)
            return
    raise route._NoRoute(f'网络 {ptr} 与 {target} 之间无可用分支点')


def _split(trial, data, side, step):
    """按端点分区寻找唯一的结点间桥线，不接受来自旧工程的偏移。"""
    require(isinstance(side, list) and side and all(isinstance(p, str) for p in side)
            and len(side) == len(set(side)), 'split.side 需要无重复的端点数组')
    requested = set(side)
    matches = [n for n in data['nets'] if requested < set(n['pins'])]
    require(len(matches) == 1, 'split.side 必须是单个网络的真子集')
    net, = matches
    require(not net['rail'] and not net['terminals'], '按分区拆分只接受非电源网络')
    items = trial.items
    candidates = []
    for key in net['wireOffsets']:
        ends = _bindings(items.values(), key)
        if len(ends) != 2 or any(obj.body[0] != 1 or sum(bool(p) for p in obj.pointers) < 3 for obj, _ in ends):
            continue
        reached, pending = {key}, [ends[0][0]]
        found = set()
        while pending:
            for ptr in pending.pop().pointers:
                if not ptr or ptr in reached:
                    continue
                reached.add(ptr)
                for obj, i in _bindings(items.values(), ptr):
                    if obj.body[0] == 1:
                        pending.append(obj)
                    else:
                        found.add('.'.join(obj.pins[i]))
        if requested in (found, set(net['pins']) - found):
            candidates.append((key, ends))
    require(len(candidates) == 1, f'split.side 对应 {len(candidates)} 条桥线，要求唯一')
    (key, ends), = candidates
    step['scope'] = change_scope(data, wire_offsets=[key])
    del items[key]
    for node, slot in ends:
        route._set(node, slot, 0)
        if sum(bool(p) for p in node.pointers) == 2:
            _join(trial, node)
    counts = network_counts(data)
    del counts['', tuple(sorted(net['pins']))]
    for pins in (requested, set(net['pins']) - requested):
        counts['', tuple(sorted(pins))] += 1
    return counts


def _hidden(root, data, rail, source, boxes, pins, step):
    require(rail in route._RAILS, f'缺少 {rail} 的端子定义')
    model, label, prefix = route._RAILS[rail]
    require(data['power']['bindings'].get(label or 'GND') == rail, f'隐藏电源 {rail} 的绑定不符')
    number = 1 + sum(r['device'] == model for r in data['terminals'])
    key = min(0, *(obj.offset for obj in root.objects)) - 1
    obstacles = list(boxes.values()) + [route._box(a, b) for obj in root.objects for a, b in route._segments(obj)]
    try:
        terminal, pin, shape = route._terminal(root.scanner, rail, number, key, source, obstacles)
    except route._NoRoute as exc:
        step['blocked'] = dict(rail=rail, startDsn=source.tip, reason=str(exc))
        raise
    ref = prefix + str(number)
    endpoint = '.'.join(terminal.pins[0])
    root.objects.append(terminal)
    pins[endpoint], boxes[ref] = pin, shape
    step.setdefault('addedTerminals', []).append(dict(ref=ref, rail=rail, label=label, tipDsn=pin.tip))
    return endpoint


def _expected(data, removed, added, links):
    groups = {n['id']: [n['rail'] or '', list(n['pins'])] for n in data['nets']}
    for ep in removed:
        group = next(v for v in groups.values() if ep in v[1])
        group[1].remove(ep)
    for ep in added:
        groups[ep] = ['', [ep]]
    for ep, target in links:
        src = next(k for k, v in groups.items() if ep in v[1])
        require(src != target, f'{ep} 已连接指定网络')
        rail, members = groups.pop(src)
        other, peers = groups[target]
        require(not rail or not other or rail == other, f'跨电源短接 {rail} / {other}')
        groups[target] = [rail or other, peers + members]
    return Counter((rail, tuple(sorted(pins))) for rail, pins in groups.values() if pins)


def apply(root, data, op, step):
    action = op['op']
    boxes, pins = _geometry(root, data)
    targets = Targets(data)
    cuts, removed, added, jobs = [], [], [], []
    if action == 'split' and 'side' in op:
        keys(op, {'op', 'side'}, set(), action)
        trial = route._Trial(root.objects, pins.values(), list(boxes.values()))
        trial.key = min(0, trial.key)
        expected = _split(trial, data, op['side'], step)
        root.objects = trial.ordered()
        return expected
    if action in ('remove', 'move'):
        keys(op, {'op', 'ref', *(['at'] if action == 'move' else [])}, set(), action)
        row = component(data, op['ref'])
        require(row['kind'] == 'component', f'{action} 只处理普通器件')
        step['scope'] = change_scope(data, refs=[row['ref']])
        if action == 'move':
            _move(root, row, op['at'], boxes, pins, step)
            return network_counts(data)
        _ordinary(data, row['ref'])
        removed = step['scope']['endpoints']
        cuts = [ep for ep in removed if root.object(row).pointers[pins[ep].slot]]
        step['connectedDeletion'] = list(cuts)
    elif action == 'add':
        keys(op, {'op', 'ref', 'like', 'at'}, {'value', 'pins'}, 'add')
        row = _ordinary(data, op['like'])
        ref = op['ref']
        require(isinstance(ref, str) and re.fullmatch('[A-Z][A-Z0-9_]{0,30}', ref)
                and all(r['ref'].upper().split(':')[0] != ref for r in rows(data)), f'新增位号无效或重复 {ref}')
        patch = {}
        if 'value' in op and op['value'] != row['properties'].get('VALUE'):
            patch = changes(row, 'VALUE', row['properties'].get('VALUE'), op['value'])
        coords = route._position(op['at'])
        delta = tuple(b - a for a, b in zip(native._point(*row['position']), native._point(*coords)))
        key, step['uid'] = root.clone(row, ref, delta, patch)
        _position(row, coords, boxes, pins, root.objects, ref, key, (), step)
        mapping = op.get('pins', {})
        keys(mapping, set(), {p['name'] for p in row['pins']}, 'pins')
        added = [ref + '.' + p['name'] for p in row['pins']]
        jobs = [(ref + '.' + pin, dest) for pin, dest in mapping.items()]
        step['scope'] = change_scope(data, endpoints=list({dest for _, dest in jobs if isinstance(dest, str) and dest in pins}))
        step['newProperties'] = row['properties'] | patch
    elif action in ('connect', 'branch', 'merge', 'disconnect', 'split', 'rewire'):
        detach = action in ('disconnect', 'split', 'rewire')
        attach = action not in ('disconnect', 'split')
        keys(op, {'op', 'pin', *(['to'] if attach else [])}, set(), action)
        ep = op['pin']
        require(isinstance(ep, str) and ep in pins and component(data, ep.split('.')[0])['kind'] == 'component',
                f'需要普通器件可见脚 {ep}')
        step['scope'] = change_scope(data, endpoints=[ep])
        if detach:
            cuts, removed, added = [ep], [ep], [ep]
        if attach:
            require(detach or action == 'merge' or not step['scope']['wireOffsets'], f'{ep} 已接线，请显式选择 rewire 或 merge')
            jobs = [(ep, op['to'])]
    else:
        raise ValueError(f'未知编辑操作 {action!r}')

    destinations, links, hidden = [], [], {}
    for ep, text in jobs:
        target = targets.net(text)
        owner, name = targets.endpoint(text)
        if owner == '@RAIL':
            if name not in hidden:
                hidden[name] = _hidden(root, data, name, pins[ep], boxes, pins, step)
            dest = hidden[name]
        else:
            dest = owner + '.' + name
        require(dest != ep and (ep in added and action == 'add' or targets.net(ep)['id'] != target['id']),
                f'{ep} 已在目标网 {text}')
        links.append((ep, target['id']))
        destinations.append((ep, dest))
    step.update(disconnected=cuts, connections=destinations)
    if action != 'add' and destinations:
        old = set(step['scope']['endpoints'])
        step['scope'] = change_scope(data, endpoints=old | {d for _, d in destinations if d not in hidden.values()})
    expected = _expected(data, removed, added, links)
    trial = route._Trial(root.objects, pins.values(), list(boxes.values()))
    trial.key = min(0, trial.key)
    for ep in cuts:
        _cut(trial, pins[ep], step)
    if cuts:
        trial.grid = route._Grid(list(boxes.values()), trial.items.values(), pins.values())
    for ep, dst in destinations:
        start, end = pins[ep], pins[dst]
        try:
            if trial.items[start.owner].pointers[start.slot]:
                if trial.items[end.owner].pointers[end.slot]:
                    _bridge(trial, start, end, boxes)
                else:
                    trial.connect(end, start)
            else:
                trial.connect(start, end)
        except route._NoRoute as exc:
            step['blocked'] = dict(pin=ep, to=dst, startDsn=start.tip, endDsn=end.tip, reason=str(exc))
            raise ValueError(f'{ep} {start.tip} → {dst} {end.tip} 局部布线失败 {exc}') from exc
    root.objects = trial.ordered()
    if action == 'remove':
        root.remove(row)
    return expected


def validate(data, actual, op, step, expected):
    observed = network_counts(actual)
    require(expected == observed, f'端点不符，首个缺失 {next(iter(expected - observed), None)}，'
            f'首个多出 {next(iter(observed - expected), None)}')
    delta = diff(data, actual)
    step['netChanges'] = delta['nets']
    deleted = set(step.get('removedTerminals', ()))
    added = step.get('addedTerminals', ())
    expected_terminals = Counter((r['device'], r['properties']['LABEL'], tuple(r['position']))
                                 for r in data['terminals'] if r['ref'] not in deleted)
    # 同一步可能移除旧端子再生成新端子。回读按图元顺序编号，用针尖和标签匹配新增对象。
    existing = list(actual['terminals'])
    for extra in added:
        hits = [r for r in existing if r['properties']['LABEL'] == extra['label'] and
                native._point(*r['pins'][0]['tip']) == extra['tipDsn']]
        require(len(hits) == 1 and Targets(actual).net(hits[0]['ref'])['rail'] == extra['rail'],
                f"{extra['rail']} 新端子位置或供电不符")
        existing.remove(hits[0])
        old = extra['ref'] + '.' + hits[0]['pins'][0]['name']
        extra['ref'] = hits[0]['ref']
        step['connections'] = [(pin, extra['ref'] + '.' + dst.split('.', 1)[1] if dst == old else dst)
                               for pin, dst in step['connections']]
    require(expected_terminals == Counter((r['device'], r['properties']['LABEL'], tuple(r['position']))
                                          for r in existing), '非目标电源端子发生变化')
    require(not (delta['properties'] or delta['firmware'] or delta['power']), '非目标属性、供电或固件发生变化')
    action = op['op']
    changed = [c['key'] for c in delta['components']]
    target = component(data, op['ref'])['ref'] if action in ('remove', 'move') else op.get('ref', '')
    require(changed == ([target] if action in ('add', 'remove') else []), f'器件增删异常 {changed}')
    if action in ('add', 'move'):
        row = component(actual, target)
        require(row['position'] == op['at'], f'{target} 位置不符')
        if action == 'add':
            require(row['properties'] == step['newProperties'] and row['uid'] == step['uid'] and
                    row['device'] == component(data, op['like'])['device'], f'{target} 新增属性或 UID 不符')
    for r in data['components'] + data['generators']:
        if r['ref'] == target and action == 'remove':
            continue
        current = component(actual, r['ref'])
        require(current['uid'] == r['uid'] and current['rotation'] == r['rotation'] and
                (current['position'] == r['position'] or (action == 'move' and r['ref'] == target)),
                f"{r['ref']} 非目标位置或标识改变")
