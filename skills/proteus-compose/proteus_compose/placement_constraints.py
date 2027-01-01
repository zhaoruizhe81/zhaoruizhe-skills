"""Validate proposed placements against native geometry before changing any records."""

from copy import deepcopy
from itertools import combinations

from .layout_review import _contains, _grow, _object, _rows, _select
from .placement_geometry import Shape, UNIT, box, convert, grid, transform, transform_box
from .placement_route import VECTORS
from core.layout import _bboxes_overlap


def _angle(angle):
    if type(angle) is not int or angle not in (0, 90, 180, 270):
        raise ValueError(f'需要正交角度 {angle}')
    return angle


def _position(value):
    p = convert(value)
    if any(round(v, 3) != v for v in value):
        raise ValueError(f'快照回读精度为 0.001 格 {value}')
    return p


def _measure(value):
    n = convert((value, 0))[0]
    if value < 0 or (value and not n):
        raise ValueError('间距须非负且可用 DSN 坐标表示')
    return n


def _poses(layout, plan, field):
    raw = _object(plan.get(field, {}), layout.parts.keys(), field)
    for ref, spec in raw.items():
        _object(spec, {'at', 'rotation'}, f'{field}/{ref}')
        if not spec:
            raise ValueError(f'{field}/{ref} 至少指定位置或旋转角')
        result = {}
        if 'at' in spec:
            result['at'] = _position(spec['at'])
        if 'rotation' in spec:
            result['rotation'] = _angle(spec['rotation'])
        yield ref, result


def _move(layout, ref, pose):
    part = layout.parts[ref]
    if part['kind'] not in ('component', 'instrument'):
        raise ValueError(f'{ref} 是端子或发生器，必须保持原位')
    old, new = part['at'], pose.get('at', part['at'])
    turn = (pose.get('rotation', part['rotation'])-part['rotation']) % 360
    for item in layout.shapes:
        if item.ref == ref:
            # Native labels keep their screen orientation and their offset from the anchor.
            item.area = transform_box(item.area, old, new, 0 if item.kind == 'label' else turn)
    for pin in part['pins'].values():
        for key in ('root', 'tip'):
            pin[key] = transform(pin[key], old, new, turn)
        order = 'RULD'
        pin['direction'] = order[(order.index(pin['direction'])+turn//90) % 4]
    part.update(pose, bbox=transform_box(part['bbox'], old, new, turn))


def _insert(layout, row, where):
    ref = row['id']
    at, rot = _position(row.get('at')), _angle(row.get('rotation', 0))
    if any(ref.casefold() == k.casefold() for k in layout.parts):
        raise ValueError(f'{where} 位号重复 {ref}')

    def area(raw):
        return transform_box(box(raw), (0, 0), at, rot)

    pins = {}
    for name, pin, path in _rows(row, 'pins', {'root', 'tip'}):
        root, tip = (transform(convert(pin.get(k)), (0, 0), at, rot) for k in ('root', 'tip'))
        if (root[0] == tip[0]) == (root[1] == tip[1]):
            raise ValueError(f'{path} 需要有长度的正交引脚')
        vector = tuple((b > a) - (b < a) for a, b in zip(root, tip))
        direction = next(k for k, v in VECTORS.items() if v == vector)
        pins[name] = dict(root=root, tip=tip, direction=direction, wire=None)
    if not {'pins', 'texts', 'interactions'} <= row.keys():
        raise ValueError(f'{where} 需显式列出 pins、texts 与 interactions，空项用 []')
    layout.add(ref, dict(kind='candidate', device='', bbox=area(row.get('bbox')), at=at, rotation=rot, pins=pins))
    for field, kind in [('texts', 'label'), ('interactions', 'interaction')]:
        if not isinstance(row[field], list):
            raise ValueError(f'{where}/{field} 需要数组')
        for i, raw in enumerate(row[field]):
            layout.shapes.append(Shape(ref, kind, area(raw), str(i)))


def _conflict(a, b, spacing):
    # Pins, wire centrelines and dots occupy their coordinates, including an exact touch.
    gap = max(spacing, 1)
    if not _bboxes_overlap(a.area, b.area, margin=gap):
        return None
    options = [(b.area[i+2]-a.area[i]+gap, 'right' if not i else 'up') for i in (0, 1)]
    options += [(a.area[i+2]-b.area[i]+gap, 'left' if not i else 'down') for i in (0, 1)]
    d, way = min(options)
    return dict(rule='clearance', object=a.key, obstacle=b.key, box=grid(a.area), obstacleBox=grid(b.area),
                clearance=spacing/UNIT, minimumShift=d/UNIT, direction=way)


def prepare(source, plan, *, exclude=()):
    """Return the tentative layout, constraints report, and routing geometry. Never mutate source."""
    _object(plan, {'schemaVersion', 'sourceSha256', 'locks', 'moves', 'groups', 'keepouts', 'interactions',
                   'clearance', 'insert', 'scope', 'bounds', 'pitch'}, '/')
    if type(plan.get('schemaVersion')) is not int or plan['schemaVersion'] != 1:
        raise ValueError('布局约束需要 schemaVersion 1')
    if plan.get('insert') and (plan.get('scope') or plan.get('moves')):
        raise ValueError('插入预检须保留原图全部折线，请分开检查插入和移动')
    layout = deepcopy(source)
    spacing = _measure(plan.get('clearance', 0))
    search = box(plan['bounds']) if 'bounds' in plan else None
    pitch = _measure(plan.get('pitch', .5))
    if pitch == 0:
        raise ValueError('pitch 须大于零')
    for name, row, where in _rows(plan, 'interactions', {'ref', 'box'}):
        ref = row.get('ref')
        if not isinstance(ref, str) or ref not in layout.parts:
            raise ValueError(f'{where} 未知交互区位号')
        layout.shapes.append(Shape(ref, 'interaction', box(row.get('box')), name))
    moves = dict(_poses(layout, plan, 'moves'))
    for ref, pose in moves.items():
        _move(layout, ref, pose)
    inserted = set()
    for ref, row, where in _rows(plan, 'insert', {'at', 'rotation', 'bbox', 'pins', 'texts', 'interactions'}):
        _insert(layout, row, where)
        inserted.add(ref)
    locks = dict(_poses(layout, plan, 'locks'))
    issues = []
    for ref, pose in locks.items():
        for key, expected in pose.items():
            actual = layout.parts[ref][key]
            if actual != expected:
                issues.append(dict(rule='locked-'+key, object=ref, expected=grid(expected) if key == 'at' else expected,
                                   actual=grid(actual) if key == 'at' else actual))
    groups = {}
    for name, row, where in _rows(plan, 'groups', {'refs', 'box'}):
        members = _select(row, 'refs', layout.parts.keys(), where)
        if not members or members & groups.keys():
            raise ValueError(f'{where} 分组为空或成员重复归组')
        groups.update(dict.fromkeys(members, name))
        area = box(row.get('box'))
        for item in layout.shapes:
            if item.ref in members and not _contains(area, _grow(item.area, spacing)):
                issues.append(dict(rule='group-outside', object=item.key, group=name, box=grid(item.area),
                                   groupBox=grid(area), clearance=spacing/UNIT))
    protected = [Shape('', 'keepout', box(row.get('box')), name)
                 for name, row, _ in _rows(plan, 'keepouts', {'box'})]
    occupied = list(layout.occupied(exclude))
    changed = moves.keys() | inserted
    for item in occupied:
        for zone in protected:
            if hit := _conflict(item, zone, spacing):
                issues.append(hit)
    def active(item):
        return item.ref in changed or (item.kind == 'interaction' and item.name)

    for a, b in combinations(occupied, 2):
        if a.ref == b.ref or not (active(a) or active(b)):
            continue
        if not active(a):
            a, b = b, a
        if hit := _conflict(a, b, spacing):
            issues.append(hit)
    # A clearance-only audit covers the whole sheet. Local previews leave legacy gaps alone.
    if spacing and not changed and not exclude:
        for a, b in combinations(layout.shapes, 2):
            if not a.ref or not b.ref or a.ref == b.ref or active(a) or active(b):
                continue
            if hit := _conflict(a, b, spacing):
                issues.append(hit)
    immobile = {r for r, lock in locks.items() if 'at' in lock}
    movable = sorted(r for r, p in layout.parts.items() if p['kind'] in ('component', 'instrument')
                     and r not in immobile)
    checks = dict(status='fail' if issues else 'pass', conflicts=issues, moves=sorted(moves),
                  candidates=sorted(inserted), groups=groups, movableRefs=movable)
    return layout, checks, dict(keepouts=protected, clearance=spacing, bounds=search, pitch=pitch)
