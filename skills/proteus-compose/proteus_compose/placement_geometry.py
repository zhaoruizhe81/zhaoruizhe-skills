"""Geometry shared by strict native readback, scene review and insertion previews."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations
import struct

from . import layout_review, svg_geometry as svg
from .injection_route import _part_box
from .inspection import _engine
from .instrument_data import GRID_UNIT, ProteusProjectInspector
from .placement_route import VECTORS, _points
from .svg import render


UNIT = int(GRID_UNIT)
COORDINATES = dict(dsnPerGrid=UNIT, nmPerDsn=10, svgPerGrid=svg.GRID, svgYAxis='down',
                   units='grid', yAxis='up', boxOrder='left bottom right top')


def convert(xy, source='grid', target='dsn'):
    """Convert drawing coordinates, before SVG viewBox translation or scaling."""
    if source not in ('dsn', 'grid', 'svg') or target not in ('dsn', 'grid', 'svg'):
        raise ValueError('坐标系需要 dsn、grid 或 svg')
    if (not isinstance(xy, (tuple, list)) or len(xy) != 2 or
            any(type(v) not in (int, float) or not -2**31 <= v <= 2**31 for v in xy)):
        raise ValueError(f'坐标无效 {xy!r}')
    x, y = xy
    if source == 'dsn':
        if type(x) is not int or type(y) is not int:
            raise ValueError('DSN 需要整数坐标')
    else:
        if source == 'svg':
            x, y = x/svg.GRID, -y/svg.GRID
        x, y = round(x*UNIT), round(y*UNIT)
    if not all(-2**31 <= v < 2**31 for v in (x, y)):
        raise ValueError('坐标超出 DSN 有符号整数范围')
    if target == 'dsn':
        return x, y
    grid = x/UNIT, y/UNIT
    return grid if target == 'grid' else svg.point(grid, 'DSN')


def grid(values):
    return tuple(v/UNIT for v in values)


def box(values, source='grid'):
    if not isinstance(values, (list, tuple)) or len(values) != 4:
        raise ValueError('矩形需要四个坐标')
    a, b = convert(values[:2], source), convert(values[2:], source)
    if a[0] >= b[0] or (a[1] <= b[1] if source == 'svg' else a[1] >= b[1]):
        raise ValueError(f'矩形宽高须为正 {values}')
    return svg.bounds((a, b))


def transform(point, old, new, angle):
    x, y = point[0]-old[0], point[1]-old[1]
    for _ in range((angle % 360)//90):
        x, y = -y, x
    return convert((x+new[0], y+new[1]), 'dsn')


def transform_box(rect, old, new, angle):
    return svg.bounds(transform(p, old, new, angle) for p in (rect[:2], rect[2:]))


def labels(body, kind):
    """Offsets of native label anchors and conservative estimates of visible ink."""
    if kind == 'terminal':
        pos, count = 20 + body[13], 1
    elif kind == 'generator':
        pos, count = body.index(b'\xff', body.index(b'$DCLOCK0')+8), 2
    else:
        pos, count = 1, 4
    for i in range(count):
        text, end = ProteusProjectInspector._consume_label(body, pos, strict=True)
        meta = pos + 2 + body[pos+1]
        x, y, angle = struct.unpack_from('<iiH', body, meta)
        rect = None
        if text and i < 2 and end >= meta+34 and body[meta+33]:
            h, w = struct.unpack_from('<II', body, meta+18)
            width = max(1, len(text))*w
            left = x - width//2 if kind == 'terminal' else x
            rect = transform_box((left, y, left+width, y+h), (x, y), (x, y), angle//10)
        yield meta, (x, y), rect
        pos = end


@dataclass
class Shape:
    ref: str
    kind: str
    area: tuple
    name: str = ''

    @property
    def key(self):
        return f'{self.kind}:' + '.'.join(x for x in (self.ref, self.name) if x)


@dataclass
class Layout:
    parts: dict = field(default_factory=dict)
    shapes: list = field(default_factory=list)
    paths: dict = field(default_factory=dict)
    joints: dict = field(default_factory=dict)
    svg: dict = field(default_factory=dict)

    def add(self, ref, part):
        if ref in self.parts:
            raise ValueError(f'重复位号 {ref}')
        self.parts[ref] = part
        self.shapes.append(Shape(ref, 'body', part['bbox']))
        for name, p in part['pins'].items():
            self.shapes.append(Shape(ref, 'pin', svg.bounds((p['root'], p['tip'])), name))
        region = {'BUTTON': (-1.5, -.5, 1.5, 2.5), 'SW-SPDT': (-1.5, -2, 2, 2)}.get(part['device'])
        if region:
            area = transform_box(box(region), (0, 0), part['at'], part['rotation'])
            self.shapes.append(Shape(ref, 'interaction', area))

    def segments(self):
        for offset, path in self.paths.items():
            for a, b in _points(path):
                yield offset, a, b

    def occupied(self, exclude=()):
        yield from self.shapes
        for i, (key, a, b) in enumerate(self.segments()):
            if key not in exclude:
                yield Shape('', 'wire', svg.bounds((a, b)), f'{key}.{i}')
        for i, p in enumerate(self.joints):
            yield Shape('', 'junction', (*p, *p), str(i))


def _part(row, rect, pins):
    return dict(kind=row['kind'], device=row['device'], bbox=rect, rotation=row['rotation'],
                at=convert(row.get('position', row.get('at'))), pins=pins)


def _pin(pin, offset):
    return dict(root=convert(pin['root']), tip=convert(pin['tip']), direction=pin['direction'], wire=offset)


def native_layout(data, dsn, objects):
    engine = _engine()
    scanner = engine.EmbeddedScanner(dsn)
    items = {o.offset: o for o in objects}
    layout = Layout(paths={o.offset: o.points for o in objects if o.points},
                    joints={struct.unpack_from('<ii', o.body, 1): tuple(p for p in o.pointers if p)
                            for o in objects if o.body[0] == 1})
    if len(layout.joints) != len(data['junctions']):
        raise ValueError('多个结点坐标相同，物理分支不明确')
    components = {}
    for row in data['components'] + data['terminals'] + data['generators']:
        ref = row['ref']
        rect = _part_box(engine, scanner, row)
        pins = {p['name']: _pin(p, p['wireOffset']) for p in row['pins'] if p['role'] == 'visible'}
        layout.add(ref, _part(row, rect, pins))
        for i, (_, _, area) in enumerate(labels(items[row['dsnOffset']].body, row['kind'])):
            if area:
                layout.shapes.append(Shape(ref, 'label', area, str(i)))
        components[ref] = dict(device=row['device'], kind=row['kind'], properties=row['properties'],
                               pins={p['name']: dict(p, hidden=p['role'] != 'visible') for p in row['pins']},
                               bbox=grid(rect))
    for label in data.get('annotations', []):
        x, y = label['position']
        area = box([x-.3, y-1.4, x+.95*len(label['text'])+.3, y+1.4])
        layout.shapes.append(Shape('', 'text', area, str(label['dsnOffset'])))
    # Only symbol coverage is taken from the synthetic SVG. Native geometry uses original labels.
    _, rendered = render(dict(name='ROOT.DSN', components=components, routes=[]))
    layout.svg = dict(unknownSymbols=rendered['unknownSymbols'])
    return layout


def scene_layout(scene):
    layout = Layout()
    anchors = defaultdict(set)
    for route in scene['routes']:
        for raw in route['polylines']:
            key = len(layout.paths)
            path = layout.paths[key] = tuple(convert(p) for p in raw)
            for pt in (path[0], path[-1]):
                anchors[route['net'], pt].add(key)
        for p in route['junctions']:
            pt = convert(p)
            layout.joints[pt] = tuple(sorted(anchors[route['net'], pt]))
    for ref, row in scene['components'].items():
        pins = {}
        for name, p in row['pins'].items():
            if not p['hidden']:
                keys = anchors[p['net'], convert(p['tip'])]
                pins[name] = _pin(p, next(iter(keys)) if len(keys) == 1 else None)
        layout.add(ref, _part(row, box(row['bbox']), pins))
    estimates = []
    _, report = render(scene, layout_labels=estimates)
    for i, item in enumerate(estimates):
        layout.shapes.append(Shape(item['ref'], 'label', box(item['box'], 'svg'), str(i)))
    layout.svg = dict(unknownSymbols=report['unknownSymbols'], warnings=report['warnings'])
    return layout


def heading(a, b):
    return (b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1])


def _crossing(a, b, c, d):
    axis = int(a[0] == b[0])
    if axis != int(c[0] == d[0]):
        p = (a[0], c[1]) if axis else (c[0], a[1])
        if ((p[axis]-a[axis])*(p[axis]-b[axis]) < 0 and
                (p[1-axis]-c[1-axis])*(p[1-axis]-d[1-axis]) < 0):
            return p


def route_cost(paths, selected, joints, pitch):
    """Score only the selected branches, including their crossings with the fixed drawing."""
    spans = [(k, a, b) for k, path in paths.items() for a, b in _points(path)]
    local = [(k, a, b) for k, a, b in spans if k in selected]
    length = sum(abs(a[0]-b[0])+abs(a[1]-b[1]) for _, a, b in local)
    bends = len(local)-len({k for k, _, _ in local})
    crossings = {p for _, a, b in local for _, c, d in spans if (p := _crossing(a, b, c, d)) and p not in joints}
    return dict(lengthGrid=length/UNIT, bends=bends, crossings=len(crossings),
                costDsn=length+pitch*(4*bends+12*len(crossings)))


def metrics(layout):
    """Describe visible paths. Geometry never joins, splits or renames a network."""
    direction, mismatches, exits, through = Counter(), [], [], []
    owners, orientations = {}, {}
    for ref, part in layout.parts.items():
        if part['kind'] != 'terminal':
            orientations[ref] = dict(at=grid(part['at']), rotation=part['rotation'],
                                     pins={k: v['direction'] for k, v in part['pins'].items()})
        for name, pin in part['pins'].items():
            direction[pin['direction']] += 1
            if pin['wire'] is None:
                continue
            path = layout.paths[pin['wire']]
            tip = pin['tip']
            if tip not in (path[0], path[-1]):
                raise ValueError(f'{ref}.{name} 与原始 DSN 导线端点不吻合')
            if path[0] == path[-1]:
                continue
            neighbor = path[1] if tip == path[0] else path[-2]
            if heading(tip, neighbor) != VECTORS[pin['direction']]:
                mismatches.append(f'{ref}.{name}')
            else:
                owners[pin['wire'], ref, tip] = name
    spans = list(layout.segments())
    duplicates, crosses, occlusions, estimates = [], set(), [], []
    total = 0
    bends = len(spans)-len({k for k, _, _ in spans})
    for k, a, b in spans:
        total += abs(a[0]-b[0]) + abs(a[1]-b[1])
        for s in layout.shapes:
            if s.kind == 'pin' or not (span := layout_review._clip(a, b, s.area)):
                continue
            if s.kind == 'body':
                owner = next((owners[k, s.ref, p] for p in (a, b) if (k, s.ref, p) in owners
                              and layout_review._contains(s.area, (*p, *p))), None)
                evidence = dict(ref=s.ref, wire=k, span=list(map(grid, span)))
                if owner is not None:
                    exits.append(dict(evidence, pin=owner))
                else:
                    through.append(evidence)
            else:
                (estimates if s.kind == 'label' else occlusions).append([s.key, f'wire:{k}'])
    for (k, a, b), (l, c, d) in combinations(spans, 2):
        axis = int(a[0] == b[0])
        if axis == int(c[0] == d[0]):
            if a[1-axis] == c[1-axis] and max(min(a[axis], b[axis]), min(c[axis], d[axis])) < min(
                    max(a[axis], b[axis]), max(c[axis], d[axis])):
                duplicates.append([k, l])
        elif (p := _crossing(a, b, c, d)) and p not in layout.joints:
            crosses.add(p)
    for a, b in combinations(layout.shapes, 2):
        if (a.ref and a.ref == b.ref) or not svg.overlaps(a.area, b.area):
            continue
        if 'label' in (a.kind, b.kind):
            estimates.append([a.key, b.key])
        elif 'pin' not in (a.kind, b.kind) or {a.kind, b.kind} & {'interaction', 'text'}:
            occlusions.append([a.key, b.key])
    links = [k for k, p in layout.paths.items() if len(p) == 2 and p[0] == p[1]]
    return dict(status='fail' if through or duplicates or occlusions else 'pass', wireThrough=through,
                ownPinExits=exits, occlusions=occlusions,
                estimatedLabelOverlaps=[list(p) for p in sorted(set(map(tuple, estimates)))],
                collinearOverlaps=duplicates, pointLinks=links, crossings=len(crosses), bends=bends,
                lengthGrid=total/UNIT, pinDirections=dict(direction), nonAxialExits=sorted(mismatches),
                orientations=orientations, svg=layout.svg)
