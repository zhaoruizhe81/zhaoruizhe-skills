"""Local orthogonal routing. WIRE offsets are keys in one specific source DSN."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from heapq import heappop, heappush
from itertools import pairwise

from .svg_geometry import _segments, bounds as envelope


VECTORS = {'L': (-1, 0), 'R': (1, 0), 'U': (0, 1), 'D': (0, -1)}


def change_scope(extracted, *, refs=(), endpoints=(), wire_offsets=()):
    """Resolve only the WIRE touching each selected pin, never its entire rail/tree."""
    if not extracted.get('complete') or 'wires' not in extracted:
        raise ValueError('需要完整 extract 结果')
    for values, kind in ((refs, str), (endpoints, str), (wire_offsets, int)):
        if (not isinstance(values, (list, tuple, set)) or any(type(x) is not kind for x in values)
                or len(values) != len(set(values))):
            raise ValueError('范围需要无重复的位号、端点或整数导线偏移数组')
    rows = extracted['components'] + extracted['generators'] + extracted['terminals']
    parts = {r['ref']: r for r in rows}
    if len(parts) != len(rows) or set(refs) - parts.keys():
        raise ValueError(f'重复位号或未知选择 {sorted(set(refs) - parts.keys())}')
    pins = {f"{r['ref']}.{p['name']}": p for r in rows for p in r['pins']}
    selected = set(endpoints) | {f"{ref}.{p['name']}" for ref in refs for p in parts[ref]['pins']
                                 if p['role'] == 'visible'}
    if any(p not in pins or pins[p]['role'] != 'visible' for p in selected):
        raise ValueError(f'范围含未知或不可见端点 {sorted(selected)}')
    offsets = set(wire_offsets) | {pins[p]['wireOffset'] for p in selected if pins[p]['wireOffset'] is not None}
    known = {w['dsnOffset'] for w in extracted['wires']}
    if offsets - known:
        raise ValueError(f'源工程没有导线 {sorted(offsets - known)}')
    nets = {n['id'] for n in extracted['nets'] if not offsets.isdisjoint(n['wireOffsets'])}
    nets.update(pins[p]['net'] for p in selected)
    return dict(refs=sorted(refs), endpoints=sorted(selected), wireOffsets=sorted(offsets), nets=sorted(nets))


class RouteBlocked(ValueError):
    def __init__(self, reason, bounds, blockers):
        self.evidence = dict(reason=reason, boundsDsn=bounds,
                             blockers=[dict(object=k, boxDsn=v) for k, v in sorted(blockers.items())])
        super().__init__(reason)


def _within(point, box):
    return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def _points(path):
    if len(path) == 2 and path[0] == path[1]:
        return ()
    if len(path) < 2 or any((a[0] == b[0]) == (a[1] == b[1]) for a, b in pairwise(path)):
        raise ValueError('仅支持正交折线和既有共点短线')
    return _segments(path)


def route_path(start, end, *, bounds, obstacles, wires, pitch=127000,
               start_direction=None, end_direction=None, junctions=(), ports=None):
    """Return a polyline in integer DSN units. Obstacles and reserved wires are mappings.

    Only explicitly shared junction endpoints permit touching an existing wire end.
    New corners use the snap grid or a pin lane. Obstacle edges are sampled even
    between grid lines, but cannot introduce spurious off-grid turns.
    """
    start, end, bounds = tuple(start), tuple(end), tuple(bounds)
    if (len(start) != 2 or len(end) != 2 or len(bounds) != 4 or type(pitch) is not int or pitch <= 0
            or any(type(x) is not int or not -2**31 <= x < 2**31 for x in (*start, *end, *bounds))
            or any(d is not None and d not in VECTORS for d in (start_direction, end_direction))):
        raise ValueError('路线需要整数 DSN 坐标、正步距和有效方向')
    if start == end or not all(_within(p, bounds) for p in (start, end)):
        raise RouteBlocked('端点重合或超出搜索范围', bounds, {})
    joints = set(map(tuple, junctions))
    solids, spans, locked = {}, [], {}
    lanes = [{start[i], end[i]} for i in (0, 1)]
    axes = [set(v) for v in lanes]

    def include(box):
        if any(box[i] > bounds[i+2] or box[i+2] < bounds[i] for i in (0, 1)):
            return False
        for i in (0, 1):
            for v in (box[i], box[i+2]):
                axes[i].add(v)
                # Keep the first available track on either side, even at negative coordinates.
                lanes[i].update((((v-1)//pitch)*pitch, (v//pitch+1)*pitch))
        return True

    for key, box in obstacles.items():
        if len(box) != 4 or any(type(x) is not int for x in box) or box[0] > box[2] or box[1] > box[3]:
            raise ValueError(f'障碍框无效 {key}')
        if include(box):
            solids[str(key)] = box
    for key, raw in wires.items():
        path = tuple(map(tuple, raw))
        name = f'wire:{key}'
        for a, b in _points(path):
            box = envelope((a, b))
            if include(box):
                spans.append((name, box, 1 if a[1] == b[1] else 2))
        for p in (path[0], path[-1]):
            if include((*p, *p)) and not (p in joints and p in (start, end)):
                locked[p] = name
    for p in joints - {start, end}:
        if include((*p, *p)):
            locked[p] = f'junction:{p}'
    for i in (0, 1):
        lanes[i].update((bounds[i], bounds[i+2]))
        for v in (start[i], end[i]):
            lanes[i].update((v-pitch, v+pitch))
        axes[i] = sorted(x for x in axes[i] | lanes[i] if bounds[i] <= x <= bounds[i+2])
    xs, ys = axes
    if len(xs)*len(ys) > 500000:
        raise RouteBlocked('局部搜索网格过大，请缩小 bounds 或加大步距', bounds, {})

    def cells(box):
        for i in range(bisect_left(xs, box[0]), bisect_right(xs, box[2])):
            for j in range(bisect_left(ys, box[1]), bisect_right(ys, box[3])):
                yield i, j

    def cell(p):
        return bisect_left(xs, p[0]), bisect_left(ys, p[1])

    def point(c):
        return xs[c[0]], ys[c[1]]

    # A pin may fall inside its own outline. Exempt only the outward ray to the edge.
    blocked, axial = {}, set()
    for name, box in solids.items():
        openings = (ports or {}).get(name, ())
        exits = [(p, VECTORS[d]) for p, d in ((start, start_direction), (end, end_direction))
                 if d and p in openings and _within(p, box)]
        for c in cells(box):
            x, y = point(c)
            if any((x-a)*dy == (y-b)*dx and (x-a)*dx+(y-b)*dy >= 0 for (a, b), (dx, dy) in exits):
                axial.add(c)
            else:
                blocked[c] = name, box
    blocked.update({cell(p): (name, (*p, *p)) for p, name in locked.items()})
    occupied, owners = defaultdict(int), {}
    for name, box, mode in spans:
        for c in cells(box):
            occupied[c] |= mode
            owners[c] = (name, box)
    src, dst = cell(start), cell(end)
    hits = {}
    for c, p in ((src, start), (dst, end)):
        if c in blocked or (c in occupied and p not in joints):
            k, box = blocked[c] if c in blocked else owners[c]
            hits[k] = box
    if hits:
        raise RouteBlocked('端点被占用', bounds, hits)

    def distance(a, b):
        return abs(a[0]-b[0]) + abs(a[1]-b[1])

    first = (src, (0, 0))
    queue, costs, parents = [(0, 0, first)], {first: 0}, {}
    while queue:
        _, cost, state = heappop(queue)
        if cost != costs[state]:
            continue
        c, heading = state
        if c == dst:
            turns = [end]
            while state != first:
                prev = parents[state]
                if prev[1] != state[1]:
                    turns.append(point(prev[0]))
                state = prev
            return tuple(reversed(turns))
        x, y = point(c)
        straight = c != src and (c in axial or c in occupied or x not in lanes[0] or y not in lanes[1])
        for dx, dy in VECTORS.values():
            if c == src and start_direction and (dx, dy) != VECTORS[start_direction]:
                continue
            if (-dx, -dy) == heading or (straight and (dx, dy) != heading):
                continue
            nxt = c[0]+dx, c[1]+dy
            if nxt == src or not (0 <= nxt[0] < len(xs) and 0 <= nxt[1] < len(ys)):
                continue
            if nxt == dst and end_direction and (-dx, -dy) != VECTORS[end_direction]:
                continue
            if nxt in blocked:
                k, box = blocked[nxt]
                hits[k] = box
                continue
            mode = 1 if dx else 2
            if (occupied.get(nxt, 0) & mode and nxt != dst) or (
                    nxt == dst and occupied.get(c, 0) & mode and c != src):
                k, box = owners[nxt if nxt != dst else c]
                hits[k] = box
                continue
            # Two adjacent junctions can span an existing straight wire with no interior cell.
            if (c == src or nxt == dst) and any(m == mode and _within(point(c), box)
                                                 and _within(point(nxt), box) for _, box, m in spans):
                continue
            step = distance(point(c), point(nxt))
            value = cost + step + pitch * (4 * (c != src and heading != (dx, dy)) + 12 * (nxt in occupied))
            new = nxt, (dx, dy)
            if new not in costs or value < costs[new]:
                costs[new], parents[new] = value, state
                heappush(queue, (value + distance(point(nxt), end), value, new))
    raise RouteBlocked('搜索范围内没有可用的正交路径', bounds, hits)
