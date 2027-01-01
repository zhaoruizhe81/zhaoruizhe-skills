"""Validate proposed placements against native geometry before changing any records."""

from copy import deepcopy
from heapq import heappop, heappush
from itertools import combinations

from .layout_review import _contains, _envelope, _grow, _object, _rows, _select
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
        vector = tuple((b > a) - (b < a) for a, b in zip(root, tip, strict=True))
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


def _limits(item, options):
    spacing = options['clearance']
    area = _grow(item.area, spacing)
    sheet = options['sheet']
    if sheet and not _contains(sheet, area):
        yield dict(rule='sheet-outside', object=item.key, box=grid(item.area), sheet=grid(sheet),
                   clearance=spacing/UNIT)
    if not item.ref:
        return
    region = options['regions'].get(item.ref)
    if region and not _contains(region.area, area):
        yield dict(rule='group-outside', object=item.key, group=region.name, box=grid(item.area),
                   groupBox=grid(region.area), clearance=spacing/UNIT)
    for zone in options['exclusive']:
        if region != zone and (hit := _conflict(item, zone, spacing)):
            yield dict(hit, rule='group-intrusion', group=zone.name)


def prepare(source, plan, *, exclude=(), pending=()):
    """Return the tentative layout, constraints report, and routing geometry. Never mutate source."""
    _object(plan, {'schemaVersion', 'sourceSha256', 'locks', 'moves', 'groups', 'keepouts', 'interactions',
                   'clearance', 'insert', 'scope', 'bounds', 'pitch', 'sheet'}, '/')
    if type(plan.get('schemaVersion')) is not int or plan['schemaVersion'] != 1:
        raise ValueError('布局约束需要 schemaVersion 1')
    if plan.get('insert') and (plan.get('scope') or plan.get('moves')):
        raise ValueError('插入预检须保留原图全部折线，请分开检查插入和移动')
    layout = deepcopy(source)
    spacing = _measure(plan.get('clearance', 0))
    sheet = box(plan['sheet']) if 'sheet' in plan else None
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
        if ref in pending:
            continue
        for key, expected in pose.items():
            actual = layout.parts[ref][key]
            if actual != expected:
                issues.append(dict(rule='locked-'+key, object=ref, expected=grid(expected) if key == 'at' else expected,
                                   actual=grid(actual) if key == 'at' else actual))
    groups, regions, exclusive = {}, {}, []
    for name, row, where in _rows(plan, 'groups', {'refs', 'box', 'exclusive'}):
        members = _select(row, 'refs', layout.parts.keys(), where)
        if not members or members & groups.keys():
            raise ValueError(f'{where} 分组为空或成员重复归组')
        if type(row.get('exclusive', False)) is not bool:
            raise ValueError(f'{where}/exclusive 需要布尔值')
        region = Shape('', 'group', box(row.get('box')), name)
        groups.update(dict.fromkeys(sorted(members), name))
        regions.update(dict.fromkeys(members, region))
        if row.get('exclusive'):
            exclusive.append(region)
    protected = [Shape('', 'keepout', box(row.get('box')), name)
                 for name, row, _ in _rows(plan, 'keepouts', {'box'})]
    options = dict(keepouts=protected, clearance=spacing, bounds=search, pitch=pitch, sheet=sheet,
                   regions=regions, exclusive=exclusive, locks=locks)
    occupied = [item for item in layout.occupied(exclude) if item.ref not in pending]
    changed = moves.keys() | inserted
    for item in occupied:
        issues.extend(_limits(item, options))
        for zone in protected:
            if hit := _conflict(item, zone, spacing):
                issues.append(hit)
    def active(item):
        return item.ref in changed or (item.kind == 'interaction' and item.name)

    for i, a in enumerate(occupied):
        if active(a):
            for j, b in enumerate(occupied):
                if a.ref != b.ref and (j > i or not active(b)) and (hit := _conflict(a, b, spacing)):
                    issues.append(hit)
    # A clearance-only audit covers the whole sheet. Local previews leave legacy gaps alone.
    if spacing and not changed and not exclude and not pending:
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
    return layout, checks, options


def auto_refs(layout, plan):
    auto = _object(plan['auto'], {'refs', 'step', 'radius', 'rotations', 'trials'}, 'auto')
    refs = _select(auto, 'refs', layout.parts.keys(), 'auto')
    if refs.intersection(plan.get('moves', {})):
        raise ValueError('auto.refs 与手工 moves 的位号须分开')
    if any(layout.parts[r]['kind'] not in ('component', 'instrument') for r in refs):
        raise ValueError('auto.refs 仅可选择器件或仪表')
    return sorted(refs)


def _angles(auto, ref, original, lock):
    angles = auto.get('rotations', {}).get(ref, [lock.get('rotation', original)])
    if not isinstance(angles, list) or not angles or len(set(map(_angle, angles))) != len(angles):
        raise ValueError(f'auto.rotations/{ref} 需要非空且无重复的正交角度数组')
    if 'rotation' in lock:
        if lock['rotation'] not in angles:
            raise ValueError(f'auto.rotations/{ref} 与锁定角度冲突')
        return [lock['rotation']]
    return sorted(angles)


def _placed(relative, x, y):
    for s in relative:
        a, b, c, d = s.area
        yield Shape(s.ref, s.kind, (a+x, b+y, c+x, d+y), s.name)


def _pose_choices(layout, ref, auto, step, fixed, options, stats):
    part = layout.parts[ref]
    origin, original = part['at'], part['rotation']
    region = options['regions'].get(ref)
    lock = options['locks'].get(ref, {})
    angles = _angles(auto, ref, original, lock)
    if 'at' in lock:
        if 'radius' in auto and any(abs(lock['at'][i]-origin[i]) > _measure(auto['radius']) for i in (0, 1)):
            raise ValueError(f'{ref} 的锁定位置超出 auto.radius')
        axes = [[x] for x in lock['at']]
    elif region and 'radius' not in auto:
        # Keep the original grid phase even if the assigned region is across the sheet.
        axes = [range(x-((x-region.area[i])//step)*step, region.area[i+2]+1, step)
                for i, x in enumerate(origin)]
    else:
        distance = _measure(auto.get('radius', 4)) // step * step
        axes = [range(x-distance, x+distance+1, step) for x in origin]
    count = len(axes[0]) * len(axes[1]) * len(angles)
    if count > 8192:
        raise ValueError(f'{ref} 有 {count} 个候选位姿，超过 8192，请缩小 radius 或增大 step')
    stats.update(candidates=count, accepted=0, rejected={}, examples={})
    if not count:
        stats['examples']['empty-grid'] = dict(rule='empty-grid', object=ref, group=region.name,
                                               groupBox=grid(region.area), step=step/UNIT)
        return []
    shapes = [s for s in layout.shapes if s.ref == ref]
    spacing = options['clearance']
    choices = []
    for angle in angles:
        rotated = [Shape(ref, s.kind, transform_box(s.area, origin, (0, 0),
                         0 if s.kind == 'label' else angle-original), s.name) for s in shapes]
        left, bottom, right, top = _envelope(s.area for s in rotated)
        sweep = (axes[0][0]+left, axes[1][0]+bottom, axes[0][-1]+right, axes[1][-1]+top)
        nearby = [s for s in fixed if _bboxes_overlap(s.area, sweep, max(1, spacing))]
        for x in axes[0]:
            for y in axes[1]:
                items = list(_placed(rotated, x, y))
                hit = next((h for item in items for h in _limits(item, options)), None)
                if not hit and (min(x+left, y+bottom) < -2**31 or max(x+right, y+top) >= 2**31):
                    hit = dict(rule='dsn-outside', object=ref)
                if not hit:
                    hit = next((h for a in items for b in nearby if (h := _conflict(a, b, spacing))), None)
                if hit:
                    rule = hit['rule']
                    stats['rejected'][rule] = stats['rejected'].get(rule, 0)+1
                    if rule not in stats['examples']:
                        stats['examples'][rule] = dict(hit, pose=dict(at=grid((x, y)), rotation=angle))
                    continue
                distance = abs(x-origin[0])+abs(y-origin[1])
                penalty = 2*distance + 4*options['pitch']*(angle != original)
                # Share the rotated footprint across all translations, including large MCUs.
                choices.append((penalty, distance, angle, x, y, rotated))
    stats['accepted'] = len(choices)
    return sorted(choices, key=lambda row: row[:5])


def candidates(layout, auto, refs, selected, options, report):
    """Enumerate joint poses by displacement, without expanding the full Cartesian product."""
    trials = auto.get('trials', 8)
    if type(trials) is not int or not 1 <= trials <= 64:
        raise ValueError('auto.trials 需要 1 至 64 的整数')
    step = _position((auto.get('step', 1), 0))[0]
    if step <= 0:
        raise ValueError('auto.step 必须为正')
    if 'radius' in auto:
        _measure(auto['radius'])
    _object(auto.get('rotations', {}), set(refs), 'auto.rotations')
    report.update(trials=trials, step=step/UNIT, poses={}, combinations=0, collisions=0, limited=False)
    fixed = [s for s in layout.occupied(selected) if s.ref not in refs] + options['keepouts']
    sets = [_pose_choices(layout, ref, auto, step, fixed, options, report['poses'].setdefault(ref, {}))
            for ref in refs]
    if not all(sets):
        return
    queue = [(sum(rows[0][0] for rows in sets), (0,)*len(refs))]
    attempted = 0
    while queue and attempted < trials and report['combinations'] < 4096:
        cost, indices = heappop(queue)
        report['combinations'] += 1
        # Only increment axes up to the first nonzero one. Every tuple has exactly one parent.
        for i, index in enumerate(indices):
            rows = sets[i]
            if index+1 < len(rows):
                child = indices[:i] + (index+1,) + indices[i+1:]
                heappush(queue, (cost-rows[index][0]+rows[index+1][0], child))
            if index:
                break
        poses, footprints = {}, []
        for ref, rows, i in zip(refs, sets, indices, strict=True):
            _, _, angle, x, y, rotated = rows[i]
            poses[ref] = dict(at=grid((x, y)), rotation=angle)
            footprints.append(list(_placed(rotated, x, y)))
        hit = next((h for first, second in combinations(footprints, 2) for a in first for b in second
                    if (h := _conflict(a, b, options['clearance']))), None)
        if hit:
            report['collisions'] += 1
            report.setdefault('firstCollision', hit)
            continue
        attempted += 1
        yield poses, cost
    report['limited'] = bool(queue)
