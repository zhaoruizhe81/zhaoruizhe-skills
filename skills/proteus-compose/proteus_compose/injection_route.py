"""在已回读的根图上放置仪表。几何运算保留 DSN 整数坐标，只有布局接口用格。"""

from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass, replace
from heapq import heappop, heappush
from pathlib import Path
import struct

from .evidence_io import digest
from .validation import require
from . import inspection, instrument_data as native
from .instruments import DEVICES


_DIR = {'L': (-1, 0), 'R': (1, 0), 'D': (0, -1), 'U': (0, 1)}
_H, _V, _LOCK = 1, 2, 3
_RAILS = {'VCC/VDD': ('POWER', 'VDD', 'PWR'), 'GND': ('GROUND', '', 'GND')}


class _NoRoute(ValueError):
    """本次试布失败，可以换位置或接线次序。"""


@dataclass(frozen=True)
class _Pin:
    owner: int
    slot: int
    tip: tuple
    direction: str


def _box(a, b):
    return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])


def _overlaps(box, obstacles):
    x0, y0, x1, y1 = box
    return any(x0 <= r and y0 <= t and x1 >= l and y1 >= b for l, b, r, t in obstacles)


def _position(value):
    require(isinstance(value, (list, tuple)) and len(value) == 2 and
            all(type(v) in (int, float) and abs(v) < 2**31 / native.GRID_UNIT and round(v, 3) == v
                for v in value), f'仪表位置须为有效的 [x, y] 网格坐标，精度 0.001 格，收到 {value!r}')
    return tuple(value)


def _part_box(engine, scanner, row):
    model = row['device']
    package = row['properties'].get('PACKAGE') if model in engine.DEFAULT_PACKAGES else None
    fp = scanner.scan_device(model, package)
    # BLUEPILL 的装饰框与本体同宽却错开了一列。用两侧成排的针脚根部对齐本体。
    x0, y0, x1, y1 = fp.bbox
    left = {p.root_xy[0] for p in fp.visible_pins() if p.direction == 'L'}
    right = {p.root_xy[0] for p in fp.visible_pins() if p.direction == 'R'}
    if model == 'BLUEPILL' and len(left) == len(right) == 1 and max(right) - min(left) == x1 - x0:
        fp = replace(fp, bbox=(min(left), y0, max(right), y1))
    part = engine.ComponentInstance(row['ref'], model, fp, pos=row['position'], rotation=row['rotation'])
    x0, y0, x1, y1 = part.world_bbox()
    return *native._point(x0, y0), *native._point(x1, y1)


def _junction(obj):
    return struct.unpack_from('<ii', obj.body, 1)


def _point_link(wire):
    # 8.17 另存的引脚与结点可共用一个坐标。仅保留原图记录，新导线必须有长度。
    return wire.offset > 0 and len(wire.points) == 2 and wire.points[0] == wire.points[1]


def _segments(wire):
    if _point_link(wire):
        # 仍由 path 锁定端点，沿结点找同网分支，但此处没有可切分的线段。
        return ()
    return zip(wire.points, wire.points[1:])


def _network(objects, pointer):
    """只沿现有结点找同一物理分支。两个相交的 WIRE 不一定连通。"""
    group = {pointer}
    junctions = [obj for obj in objects if obj.body[0] == 1]
    while True:
        before = len(group)
        for obj in junctions:
            if not group.isdisjoint(obj.pointers):
                group.update(p for p in obj.pointers if p)
        if len(group) == before:
            return group


class _Grid:
    """半格正交搜索，额外保留所有实际端点的行列，避免把细网格坐标吸附到别的线上。"""

    def __init__(self, solids, objects, pins):
        step = int(native.GRID_UNIT / 2)
        points = {p.tip for p in pins}
        for obj in objects:
            points.update(obj.points)
            for a, b in _segments(obj):
                require((a[0] == b[0]) != (a[1] == b[1]), f'非正交或零长度导线 @ {obj.offset}')
                # 只有半格长的直线也应有独立的分叉位置。
                if len(obj.points) == 2 and abs(a[0] - b[0]) + abs(a[1] - b[1]) == step:
                    points.add(((a[0] + b[0]) // 2, (a[1] + b[1]) // 2))

        def axis(index):
            values = {p[index] for p in points}
            # 在实体和出线口附近保留半格通道，跨越大片空白只需一步。
            anchors = {v // step for v in values}
            for box in solids:
                lo, hi = box[index], box[index + 2]
                anchors.update((lo // step, hi // step))
                if (lo + step - 1) // step > hi // step:
                    values.add(lo)
            values.update(k * step for a in anchors for k in range(a - 16, a + 17) if abs(k * step) < 2**31)
            return sorted(values)

        self.x, self.y = axis(0), axis(1)
        self.blocked = {cell for box in solids for cell in self.cells(box)}

    def cell(self, pos):
        return bisect_left(self.x, pos[0]), bisect_left(self.y, pos[1])

    def point(self, cell):
        return self.x[cell[0]], self.y[cell[1]]

    def cells(self, box):
        x0, y0, x1, y1 = box
        ys = range(bisect_left(self.y, y0), bisect_right(self.y, y1))
        for x in range(bisect_left(self.x, x0), bisect_right(self.x, x1)):
            for y in ys:
                yield x, y

    def path(self, objects, source, dest, pointer):
        group = _network(objects, pointer) if pointer else set()
        occupied, owners, goals = {}, {}, {}
        for obj in objects:
            for a, b in _segments(obj):
                mask = _H if a[1] == b[1] else _V
                for cell in self.cells(_box(a, b)):
                    occupied[cell] = occupied.get(cell, 0) | mask
                    if owners.setdefault(cell, obj.offset) != obj.offset:
                        owners[cell] = None
            if obj.points:
                for end in (obj.points[0], obj.points[-1]):
                    occupied[self.cell(end)] = _LOCK
                    owners[self.cell(end)] = None

        start = self.cell(source.tip)
        if pointer:
            goals = {cell: owner for cell, owner in owners.items() if owner in group and cell not in self.blocked}
            for obj in objects:
                if obj.body[0] == 1 and 0 in obj.pointers and not group.isdisjoint(obj.pointers):
                    cell = self.cell(_junction(obj))
                    if cell not in self.blocked:
                        goals[cell] = obj.offset
        elif self.cell(dest.tip) not in occupied:
            goals[self.cell(dest.tip)] = None
        if not goals or start in occupied:
            raise _NoRoute('没有可用的连接点')

        xs, ys = zip(*goals)
        left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
        first = (start, _DIR[source.direction])
        pending, cost, previous = [(0, 0, first)], {first: 0}, {}
        while pending:
            _, distance, state = heappop(pending)
            if distance != cost[state]:
                continue
            cell, heading = state
            if cell in goals:
                turns = [self.point(cell)]
                while state != first:
                    parent = previous[state]
                    if parent[1] != state[1]:
                        turns.append(self.point(parent[0]))
                    state = parent
                turns.append(source.tip)
                return tuple(reversed(turns)), goals[cell]

            # 穿越其他导线只允许直进直出。端点、折角、交叉处不能停留或转向。
            straight = cell == start or cell in occupied
            for dx, dy in _DIR.values():
                if (straight and (dx, dy) != heading) or (-dx, -dy) == heading:
                    continue
                x, y = cell[0] + dx, cell[1] + dy
                if not (0 <= x < len(self.x) and 0 <= y < len(self.y)):
                    continue
                nxt = (x, y)
                crossed = occupied.get(nxt, 0)
                if nxt in goals:
                    if not pointer and (-dx, -dy) != _DIR[dest.direction]:
                        continue
                    crossed = 0
                elif nxt in self.blocked or crossed & (_H if dx else _V):
                    continue
                new = (nxt, (dx, dy))
                value = distance + 1 + (4 if heading != (dx, dy) else 0) + (12 if crossed else 0)
                if new not in cost or value < cost[new]:
                    cost[new], previous[new] = value, state
                    remaining = max(left - x, x - right, 0) + max(bottom - y, y - top, 0)
                    heappush(pending, (value + remaining, value, new))
        raise _NoRoute('没有避开器件和其他端点的正交路径')


def _cut(wire, point):
    """沿原折线切分，两段均从旧端点走向新结点。"""
    path = tuple(wire.points)
    require(point not in (path[0], path[-1]), '分叉点与导线端点重合')
    for index, (a, b) in enumerate(_segments(wire), 1):
        x0, y0, x1, y1 = _box(a, b)
        if x0 <= point[0] <= x1 and y0 <= point[1] <= y1:
            return path[:index] + (point,), tuple(reversed(path[index + (point == b):])) + (point,)
    raise ValueError(f'分叉点未落在导线上 @ {wire.offset}')


def _set(obj, slot, pointer):
    obj.pointers = obj.pointers[:slot] + (pointer,) + obj.pointers[slot + 1:]


class _Trial:
    """试布过程中只改副本。所有针脚成功且端点顺序复核通过后再提交。"""

    def __init__(self, objects, pins, solids):
        self.items = {obj.offset: replace(obj) for obj in objects}
        require(len(self.items) == len(objects), '图元引用重复')
        self.key = min(self.items)
        self.tips = {(p.owner, p.slot): p.tip for p in pins}
        self.grid = _Grid(solids, self.items.values(), pins)

    def _id(self):
        self.key -= 1
        return self.key

    def _end(self, obj, slot):
        if obj.body[0] == 1:
            return _junction(obj)
        require((obj.offset, slot) in self.tips, f'导线连到未知或不可见针脚 @ {obj.offset}.{slot}')
        return self.tips[obj.offset, slot]

    def _split(self, wire, point, branch):
        halves = _cut(wire, point)
        del self.items[wire.offset]
        keys = {}
        for path in halves:
            piece = native._wire(self._id(), path)
            # 桌面另存的线色和生成器模板可能不同，保留被切开导线的样式。
            piece.body = wire.body[:32] + piece.body[32:]
            self.items[piece.offset] = piece
            keys[path[0]] = piece.offset
        for obj in self.items.values():
            for slot, ptr in enumerate(obj.pointers):
                if ptr == wire.offset:
                    end = self._end(obj, slot)
                    require(end in keys, f'旧导线与针脚坐标不符 @ {ptr}')
                    _set(obj, slot, keys[end])
        node = native._Object(self._id(), struct.pack('<Bii', 1, *point), (*keys.values(), branch, 0))
        self.items[node.offset] = node

    def connect(self, source, dest):
        target = self.items[dest.owner]
        pointer = target.pointers[dest.slot]
        path, tap = self.grid.path(self.items.values(), source, dest, pointer)
        key = self._id()
        if tap is None:
            _set(target, dest.slot, key)
        elif self.items[tap].points:
            self._split(self.items[tap], path[-1], key)
        else:
            node = self.items[tap]
            _set(node, node.pointers.index(0), key)
        _set(self.items[source.owner], source.slot, key)
        self.items[key] = native._wire(key, path)

    def ordered(self):
        """按第二次引用紧跟输出 WIRE。点序也须与两次引用顺序一致。"""
        ordered, first, emitted = [], {}, set()
        for obj in self.items.values():
            if obj.points:
                continue
            ordered.append(obj)
            for slot, ptr in enumerate(obj.pointers):
                if not ptr:
                    continue
                end = self._end(obj, slot)
                junction = obj.body[0] == 1
                if ptr not in first:
                    first[ptr] = end, junction
                    continue
                start, from_junction = first[ptr]
                wire = self.items.get(ptr)
                require(wire and wire.points and ptr not in emitted and
                        (start != end or (_point_link(wire) and from_junction != junction)) and
                        {wire.points[0], wire.points[-1]} == {start, end}, f'导线端点或引用异常 @ {ptr}')
                if wire.points[0] != start:
                    require(ptr < 0, f'原导线引用次序异常 @ {ptr}')
                    wire = native._wire(ptr, tuple(reversed(wire.points)))
                ordered.append(wire)
                emitted.add(ptr)
        require(first.keys() == emitted and len(ordered) == len(self.items), '存在未完整绑定的导线')
        return ordered


def _bounds(footprint):
    x0, y0, x1, y1 = footprint.bbox
    x0 = min(x0, *(p.tip_xy[0] for p in footprint.pins))
    x1 = max(x1, *(p.tip_xy[0] for p in footprint.pins))
    y0 = min(y0, *(p.tip_xy[1] for p in footprint.pins))
    y1 = max(y1, *(p.tip_xy[1] for p in footprint.pins))
    return x0, y0, x1, y1


def _reservations(scanner, positions):
    # 回调按清单顺序逐台执行。尚未收到型号时，按可选仪表的最大外框预留指定位置。
    if not positions:
        return {}
    bounds = [_bounds(scanner.scan_device(model)) for model, _, _ in DEVICES.values() if model in scanner._offsets]
    if not bounds:
        return {}
    left, bottom, right, top = zip(*bounds)
    return {ref: (*native._point(x + min(left) - 1, y + min(bottom)),
                  *native._point(x + max(right), y + max(top))) for ref, (x, y) in positions.items()}


def _centers(location, footprint, aims, obstacles):
    x0, y0, x1, y1 = _bounds(footprint)

    def free(x, y, margin):
        box = (*native._point(x + x0 - margin * 2, y + y0 - margin),
               *native._point(x + x1 + margin, y + y1 + margin))
        return all(abs(n) < 2**31 - 2 * native.GRID_UNIT for n in box) and not _overlaps(box, obstacles)

    if location is not None:
        require(free(*location, 0), f'仪表位置 {location} 越界或与器件、导线重叠')
        yield location
        return

    # 以各通道理想出线位置的均值为中心，保留间隔足够大的备选留白。
    mid_x, mid_y = (round(sum(axis) / len(axis)) for axis in zip(*(aims or [(0, 0)])))
    chosen = []
    extent = max((abs(v) for box in obstacles for v in box), default=0) / native.GRID_UNIT
    for radius in range(int(extent) + 33):
        for dy in range(-radius, radius + 1):
            dx = radius - abs(dy)
            for x in (mid_x + dx, mid_x - dx) if dx else (mid_x,):
                y = mid_y + dy
                if any(abs(x - a) + abs(y - b) < 4 for a, b in chosen):
                    continue
                if free(x, y, 1):
                    yield x, y
                    chosen.append((x, y))
                    if len(chosen) == 8:
                        return


def _terminal(scanner, rail, number, key, source, obstacles):
    """只新增原生 TERMINAL，隐藏供电槽本身仍保持无导线。"""
    model, label, prefix = _RAILS[rail]
    fp = scanner.scan_device(model)
    pin, = fp.visible_pins()
    power = model == 'POWER'
    x, y = source.tip
    aim = (x / native.GRID_UNIT - 4, y / native.GRID_UNIT + (3 if power else -3))
    x0, y0, x1, y1 = fp.bbox
    if power:
        # 为可见的 VDD 标签一并留白。
        x0, y1, x1 = min(x0, -1.5), max(y1, 2.5), max(x1, 1.5)
    center = next(_centers(None, replace(fp, bbox=(x0, y0, x1, y1)), [aim], obstacles), None)
    if center is None:
        raise _NoRoute(f'{rail} 电源端子没有可用留白')
    x, y = center
    ox, oy = native._point(x, y)
    symbol = ('$TER' + model).encode('ascii')
    body = struct.pack('<BiiHHB', 0x10, ox, oy, 0, 0, len(symbol)) + symbol + b'\x0d\0\0\0\0\0'
    body += native._pack_label(label, ox, oy + native._nm(1.2 if power else -1.5), 'TERMINAL LABEL',
                               color=0x00C0C000, flags_extra=9 if power else 8)
    obj = native._Object(key, body, (0,), ((f'{prefix}{number}', pin.name),))
    tip = native._point(x + pin.tip_xy[0], y + pin.tip_xy[1])
    shape = (*native._point(x + x0, y + y0), *native._point(x + x1, y + y1))
    return obj, _Pin(key, 0, tip, pin.direction), shape


def make_router(extracted: dict, positions: dict) -> Callable:
    """为一次注入创建有状态的路由器。跨仪表的 @LOCAL 引用数由完整清单校验。"""
    require(extracted.get('complete') and 'wires' in extracted, '仪表布线需要完整的 extract 结果')
    source = extracted['source']
    path = Path(source['path'])
    files, _ = inspection._archive(path)
    require(digest(path) == source['sha256'], '回读后原工程已变化')
    engine = inspection._engine()
    scanner = engine.EmbeddedScanner(files['ROOT.DSN'])
    fixed = {ref: _position(value) for ref, value in (positions or {}).items()}
    require(len(fixed) == len(set(fixed.values())), '多台仪表的指定位置重叠')
    reserved = _reservations(scanner, fixed)
    rails = {net['rail'] for net in extracted['nets'] if net['rail']}
    ports, local, refs, solids = {}, {}, set(), []
    for row in extracted['components'] + extracted['terminals'] + extracted['generators']:
        ref = row['ref']
        refs.add(ref)
        solids.append(_part_box(engine, scanner, row))
        for pin in row['pins']:
            if pin['role'] == 'visible':
                tip = native._point(*pin['tip'])
                solids.append(_box(native._point(*pin['root']), tip))
                ports[ref, pin['name']] = _Pin(row['dsnOffset'], pin['slot'], tip, pin['direction'])

    def router(objects, inst, device, uid):
        require(inst.ref not in refs, f'仪表位号重复 {inst.ref}')
        model = DEVICES[inst.kind][0]
        fp = scanner.scan_device(model)
        names = [p.name for p in fp.pins]
        require(set(names) == inst.pins.keys() and len(names) == len(inst.pins) and
                all(not p.hidden for p in fp.pins), f'{inst.ref} 仪表针脚不匹配')
        aims = []
        for pin in fp.pins:
            target = inst.pins[pin.name]
            if target is None:
                continue
            if target[0] == '@LOCAL' and target not in local:
                continue
            if target[0] == '@RAIL':
                rail = target[1]
                require(rail in _RAILS and rail in rails, f'{inst.ref}.{pin.name} 未识别的电源轨 {rail}')
                label = _RAILS[rail][1] or 'GND'
                require(extracted['power']['bindings'].get(label) == rail, f'{label} 未绑定到 {rail}')
                if target not in ports:
                    continue
            dest = local.get(target) or ports.get(target)
            require(dest, f'{inst.ref}.{pin.name} 的目标不是可见针脚 {".".join(target)}')
            x, y = dest.tip
            left = -fp.bbox[2] - 3 if dest.direction == 'L' else 3 - pin.tip_xy[0]
            aims.append((x / native.GRID_UNIT + left, y / native.GRID_UNIT - pin.tip_xy[1]))

        pending = [box for ref, box in reserved.items() if ref != inst.ref and ref not in refs]
        obstacles = solids + [_box(a, b) for obj in objects for a, b in _segments(obj)]
        if inst.ref not in fixed:
            obstacles.extend(pending)
        key = min(0, min((obj.offset for obj in objects), default=0)) - 1
        reason = '未找到可用留白'
        for center in _centers(fixed.get(inst.ref), fp, aims, obstacles):
            component = native._instrument(inst, device, uid, center, dict.fromkeys(names, 0))
            component.offset = key
            part = engine.ComponentInstance(inst.ref, model, fp, pos=center)
            x0, y0, x1, y1 = part.world_bbox()
            shapes = [(*native._point(x0, y0), *native._point(x1, y1))]
            added, labels, jobs = {}, local.copy(), []
            extra = [component]
            for slot, name in enumerate(names):
                _, root, tip, direction = part.pin_world_info(name)
                pin = _Pin(key, slot, native._point(*tip), direction)
                added[inst.ref, name] = pin
                shapes.append(_box(native._point(*root), pin.tip))
            for name in names:
                pin = added[inst.ref, name]
                target = inst.pins[name]
                if target is None:
                    continue
                if target[0] == '@LOCAL':
                    dest = labels.setdefault(target, pin)
                elif target[0] == '@RAIL' and target not in ports:
                    if target not in added:
                        kind = _RAILS[target[1]][0]
                        number = 1 + sum(t['device'] == kind for t in extracted['terminals'])
                        obj, added[target], shape = _terminal(scanner, target[1], number, key - len(extra),
                                                              pin, obstacles + shapes)
                        extra.append(obj)
                        shapes.append(shape)
                    dest = added[target]
                else:
                    dest = ports[target]
                if dest != pin:
                    jobs.append((pin, dest))
            for order in [jobs, jobs[::-1]] if len(jobs) > 1 else [jobs]:
                trial = _Trial(objects + extra, (ports | added).values(), solids + shapes + pending)
                try:
                    for pin, dest in order:
                        trial.connect(pin, dest)
                except _NoRoute as exc:
                    reason = f'{names[pin.slot]} {exc}'
                    continue
                objects[:] = trial.ordered()
                ports.update(added)
                local.update(labels)
                refs.add(inst.ref)
                solids.extend(shapes)
                return
        raise ValueError(f'{inst.ref} 布线失败，{reason}')

    return router
