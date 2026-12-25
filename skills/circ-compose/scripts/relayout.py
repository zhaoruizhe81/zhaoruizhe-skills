"""Place and route existing components without rebuilding their logic."""

from collections import defaultdict, deque

from logisim import edit, geometry, io, layout, lint

from editing import _load, _nets
from guards import check_findings


def _physical(project, circuit):
    # Remove only the implicit tunnel links, so each drop stays on its own wire tree.
    local = circuit.copy()
    for tunnel in local.find('Tunnel'):
        if project.lib_desc(tunnel) == '#Wiring':
            tunnel.label = ''
    return _nets(project, local)


def _partition(nets):
    return {frozenset((p.comp, p.port.name, p.port.dir, p.port.width) for p in n.ports)
            for n in nets.nets if n.ports}


def _trees(circuit, nets):
    def priority(ref):
        if ref.port.dir == 'out':
            return 0
        if ref.port.dir == 'in':
            return 3
        comp = circuit.components[ref.comp]
        # Splitters are bidirectional. Prefer the right-facing end for placement only.
        if comp.name == 'Splitter' and (ref.port.name == 'comb') == (comp.facing == 'west'):
            return 1
        return 2

    return [sorted(net.ports, key=priority) for net in nets.nets if len(net.ports) > 1]


def _layers(components, trees, reverse):
    """Longest path from inputs (flow) or to outputs (rows)."""
    neighbors = [[] for _ in components]
    forward = [[] for _ in components]
    for source, *sinks in trees:
        for sink in sinks:
            a, b = (sink, source) if reverse else (source, sink)
            if a.comp == b.comp:
                continue
            dy = a.port.y - components[a.comp].loc[1] - (b.port.y - components[b.comp].loc[1])
            neighbors[b.comp].append((a.comp, dy))
            forward[a.comp].append(b.comp)

    pending = [len(edges) for edges in neighbors]
    queue = deque(i for i, count in enumerate(pending) if not count)
    depth = [0] * len(components)
    # Independent paths through the same child can look cyclic at component
    # granularity. Break ties for placement only, keeping all physical edges.
    remaining = set(range(len(components)))
    while remaining:
        if not queue:
            queue.append(min(remaining, key=lambda i: (pending[i], i)))
        i = queue.popleft()
        remaining.remove(i)
        for j in forward[i]:
            if j not in remaining:
                continue
            depth[j] = max(depth[j], depth[i] + 1)
            pending[j] -= 1
            if not pending[j]:
                queue.append(j)
    return depth, neighbors


def _box(project, comp):
    x, y, w, h = geometry.shape(project, comp).bounds
    label = geometry.label_box(comp, (x, y, w, h))
    a, b, c, d = label or (x, y, w, h)
    return min(x, a), min(y, b), max(x + w, a + c), max(y + h, b + d)


def _pin_key(circuit, pin):
    if circuit.attrs.get('appearance', 'classic') == 'classic':
        side = pin.get('facing', 'east')
        return side, pin.loc if side in ('north', 'south') else pin.loc[::-1]
    return pin.get('output', 'false'), pin.loc[::-1]


def _pin_order(project, circuit):
    pins = [(i, c) for i, c in enumerate(circuit.components)
            if c.name == 'Pin' and project.lib_desc(c) == '#Wiring']
    return [i for i, c in sorted(pins, key=lambda item: _pin_key(circuit, item[1]))]


def _place(project, circuit, trees, rows):
    parts = circuit.components
    if not parts:
        return
    depth, neighbors = _layers(parts, trees, rows)
    boxes = [_box(project, c) for c in parts]
    pitch = layout.snap(max(b[3] for b in boxes) - min(b[1] for b in boxes) + 60)
    pins = set(_pin_order(project, circuit))
    columns = defaultdict(list)
    last = max(1, max(depth))
    for i, d in enumerate(depth):
        if i in pins:
            d = last if (parts[i].get('output') == 'true') != rows else 0
        columns[d].append(i)

    def original_order(i):
        p = parts[i]
        return _pin_key(circuit, p)[1] if i in pins else p.loc[::-1]

    heights = {}
    for d in sorted(columns):
        col = columns[d]
        col.sort(key=original_order)
        targets = {}
        for n, i in enumerate(col):
            ys = [heights[j] + dy for j, dy in neighbors[i] if j in heights]
            targets[i] = sum(ys) / len(ys) if ys else (n - (len(col) - 1) / 2) * pitch
        # Keep the relative order of boundary pins, including unnamed child pins.
        if pins.isdisjoint(col):
            col.sort(key=lambda i: (parts[i].name if rows else '', targets[i]))
        if rows:
            for n, i in enumerate(col):
                heights[i] = n * pitch
        else:
            gaps = [boxes[i][3] - boxes[j][1] + 40 for i, j in zip(col, col[1:])]
            heights.update(zip(col, layout._isotonic([targets[i] for i in col], gaps)))

    offset = 100 - min(heights[i] + box[1] for i, box in enumerate(boxes))
    x = 100
    for d in sorted(columns, reverse=rows):
        col = columns[d]
        x = layout.snap(x - min(boxes[i][0] for i in col))
        for i in col:
            parts[i].loc = x, layout.snap(heights[i] + offset)
        x += max(boxes[i][2] for i in col) + (110 if rows else 70)


def _route(project, circuit, trees):
    circuit.wires.clear()
    grid, _, first = edit._build_grid(project, circuit)
    routes = []
    for tree in trees:
        ends = []
        reserved = []
        for ref in tree:
            comp = circuit.components[ref.comp]
            port = geometry.port(project, comp, ref.port.name)
            shape = geometry.shape(project, comp)
            ends.append((port.pos, shape, port.name))
            # Leave each port an exit before another wire can box it in.
            dx, dy = layout.port_side(shape, port.name)
            exit_point = port.x + dx, port.y + dy
            if exit_point not in grid.blocked and exit_point not in grid.hard:
                grid.blocked.add(exit_point)
                reserved.append(exit_point)
        x, y = ends[0][0]
        span = max(abs(pos[0] - x) for pos, _, _ in ends)
        rise = max(abs(pos[1] - y) for pos, _, _ in ends)
        routes.append(((rise > 0, span, -rise), ends, reserved))
    for nid, (_, ends, reserved) in enumerate(sorted(routes, key=lambda r: r[0]), first):
        grid.blocked.difference_update(reserved)
        edit._route_fanout(project, circuit, grid, nid, ends[0][0], ends[1:])


def redraw(path, name):
    original = _load(path)
    # A dangling segment has no second port. Do not silently drop it during routing.
    check_findings(lint.lint(original))
    project = original.copy()
    plans = {}
    # Native saves omit default label positions. The toolkit assumes west for
    # every missing value, which would block the wire exit of a west-facing pin.
    opposite = {'west': 'east', 'east': 'west', 'north': 'south', 'south': 'north'}
    for old in original.circuits:
        if any(e.tag == 'appear' for e in old.extras):
            raise ValueError(f'{old.name}: custom appearance references pin locations')
        new = project.circuit(old.name)
        for pin in new.find('Pin'):
            if project.lib_desc(pin) == '#Wiring':
                pin.attrs.setdefault('labelloc', opposite.get(pin.facing, 'west'))
        plans[old.name] = _trees(old, _physical(original, old))
        _place(project, new, plans[old.name], name == 'rows')
        if _pin_order(original, old) != _pin_order(project, new):
            raise ValueError(f'{old.name}: layout would reorder symbol pins')

    # Finish placing every child before resolving any instance port in a caller.
    for new in project.circuits:
        _route(project, new, plans[new.name])
        for src, dst in zip(original.circuit(new.name).components, new.components):
            if 'labelloc' not in src.attrs:
                dst.attrs.pop('labelloc', None)
    saved = io.loads(io.dumps(project))
    for old in original.circuits:
        new = saved.circuit(old.name)
        for extract in (_nets, _physical):
            if _partition(extract(original, old)) != _partition(extract(saved, new)):
                raise ValueError(f'{name} changed port connectivity in {old.name}')
    io.save(project, path, overwrite=True, backup=False)
