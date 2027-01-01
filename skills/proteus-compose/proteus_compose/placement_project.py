"""Rebuild selected geometry on a staged root sheet and check its electrical invariants."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

from . import injection, injection_binary as binary, inspection
from .edit_compare import diff
from .instruments import require
from .layout_review import _grow, _object
from .pipeline import EvidenceMissing, digest
from .placement_constraints import _conflict, _limits, auto_refs, candidates, prepare
from .placement_geometry import UNIT, Layout, Shape, convert, grid, labels, metrics, native_layout, route_cost, transform
from .placement_route import RouteBlocked, change_scope, route_path
from .svg_geometry import bounds


@dataclass
class Project:
    path: Path
    data: dict
    files: dict
    objects: list
    root: int
    offsets: list
    layout: Layout


def _project(path, data, files):
    dsn = files['ROOT.DSN']
    scanner, sheet, _, _ = binary._read(dsn, files['ROOT.CDB'])
    objects = binary._objects(dsn, scanner, sheet)
    return Project(path, data, files, objects, scanner.root_offset, sheet.object_offsets,
                   native_layout(data, dsn, objects))


def read_project(path):
    path = Path(path).absolute()
    require(path.suffix.lower() == '.pdsprj', '需要 .pdsprj 工程')
    data, files = injection._read(path, digest(path))
    return _project(path, data, files)


def _routes(project):
    shapes = {}
    for net in project.data['nets']:
        if net['rail'] or not net['wireOffsets']:
            continue
        lines = [project.layout.paths[k] for k in net['wireOffsets']]
        x, y = min(p for line in lines for p in line)
        shifted = [tuple((u-x, v-y) for u, v in line) for line in lines]
        shapes[tuple(sorted(net['pins']))] = sorted(min(line, line[::-1]) for line in shifted)
    return shapes


def compare(left, right):
    electrical = diff(left.data, right.data)
    require(electrical['complete'], '只比较完整根图')
    electrical.pop('geometry')
    a, b = left.layout.parts, right.layout.parts
    common = sorted(r for r in a.keys() & b.keys() if a[r]['kind'] != 'terminal')
    first, second = _routes(left), _routes(right)
    changed = [list(p) for p in sorted(first.keys() & second.keys()) if first[p] != second[p]]
    missing = sorted({r['ref'] for p in (left, right) for r in p.data['firmware'] if r['status'] != 'present'})
    equal = electrical['electricalEqual']
    return dict(equivalent=False if not equal else None if missing else True,
                parts=len(left.data['components']), terminals=len(left.data['terminals']),
                nets=len(left.data['nets']), electrical=electrical, unverifiedFirmware=missing,
                sameFirmware=None if missing else not electrical['firmware'],
                moved=[r for r in common if a[r]['at'] != b[r]['at']],
                rotated=[r for r in common if a[r]['rotation'] != b[r]['rotation']], rerouted=changed)


def scope_for(project, plan):
    raw = _object(plan.get('scope', {}), {'refs', 'endpoints', 'wireOffsets', 'all'}, 'scope')
    if type(raw.get('all', False)) is not bool or (raw.get('all') and len(raw) != 1):
        raise ValueError('scope.all 必须为布尔值，全图选择与局部选择互斥')
    if raw.get('wireOffsets') and not plan.get('sourceSha256'):
        raise ValueError('按偏移选择需要 sourceSha256')
    moves = _object(plan.get('moves', {}), project.layout.parts.keys(), 'moves')
    refs = raw.get('refs', [])
    require(isinstance(refs, list) and all(isinstance(r, str) for r in refs) and len(set(refs)) == len(refs),
            'scope.refs 需要不重复位号数组')
    automatic = auto_refs(project.layout, plan) if 'auto' in plan else []
    selected = change_scope(project.data, refs=sorted(moves.keys() | set(refs) | set(automatic)),
                            endpoints=raw.get('endpoints', []), wire_offsets=(list(project.layout.paths)
                            if raw.get('all') else raw.get('wireOffsets', [])))
    return dict(selected, all=raw.get('all', False))


def _bindings(source, layout):
    ends = defaultdict(list)
    for ref, part in layout.parts.items():
        for name, pin in part['pins'].items():
            if pin['wire'] is not None:
                old = source.parts[ref]['pins'][name]['tip']
                ends[pin['wire']].append((old, pin['tip'], pin['direction'], ref))
    for pos, offsets in layout.joints.items():
        for key in offsets:
            ends[key].append((pos, pos, None, None))
    return ends


def reroute(source, target, offsets, options, *, trial=None):
    """Legacy plans stop on success. Automatic trials compare several local wire orders."""
    ends = _bindings(source, target)
    fixed = {k: p for k, p in source.paths.items() if k not in offsets}
    spacing = max(0, options['clearance']-1)
    solids = {s.key: _grow(s.area, spacing) for s in target.shapes + options['keepouts']}
    for key in offsets:
        old, pair = source.paths[key], ends[key]
        require(len(pair) == 2 and sorted([old[0], old[-1]]) == sorted(e[0] for e in pair),
                f'原始 DSN 引用或引脚精度不匹配 @ {key}')
    orders = [tuple(offsets), tuple(reversed(offsets))]
    best = None
    if trial is not None:
        def span(key):
            a, b = ends[key][0][1], ends[key][-1][1]
            return abs(a[0]-b[0])+abs(a[1]-b[1])

        shortest = tuple(sorted(offsets, key=span))
        orders.extend([shortest, shortest[::-1]])
        trial['orders'] = []
    for order in dict.fromkeys(orders):
        paths = fixed.copy()
        for key in order:
            old = source.paths[key]
            pair = ends[key]
            if old[0] == old[-1]:
                if any(e[0] != e[1] for e in pair):
                    failure = RouteBlocked(f'移动会破坏共点短线 @ {key}', bounds(old), {})
                    failure.evidence.update(wireOffset=key, start=grid(pair[0][1]), end=grid(pair[1][1]))
                    break
                paths[key] = old
                continue
            if pair[0][0] != old[0]:
                pair = pair[::-1]
            (_, start, sd, _), (_, end, ed, _) = pair
            search = options['bounds'] or _grow(bounds((*old, start, end)), 8*UNIT)
            if options.get('sheet'):
                sheet = _grow(options['sheet'], -options['clearance'])
                search = tuple((max if i < 2 else min)(v, sheet[i]) for i, v in enumerate(search))
            openings = defaultdict(set)
            for _, tip, _, ref in pair:
                if ref is not None:
                    for shape in target.shapes:
                        if shape.ref == ref and shape.kind in ('body', 'pin', 'label'):
                            openings[shape.key].add(tip)
            try:
                paths[key] = route_path(start, end, bounds=search, obstacles=solids, wires=paths,
                                        pitch=options['pitch'], start_direction=sd, end_direction=ed,
                                        junctions=target.joints, ports=openings)
            except RouteBlocked as exc:
                exc.evidence.update(wireOffset=key, start=grid(start), end=grid(end))
                failure = exc
                break
        else:
            if trial is None:
                target.paths = {k: paths[k] for k in source.paths}
                return
            quality = route_cost(paths, offsets, target.joints, options['pitch'])
            trial['orders'].append(dict(order=order, **quality))
            if best is None or quality['costDsn'] < best[0]:
                best = quality['costDsn'], paths
                trial.update(order=order, **quality)
            continue
        if trial is not None:
            trial['orders'].append(dict(order=order, reason=str(failure), wireOffset=key))
    if best is None:
        raise failure
    target.paths = {k: best[1][k] for k in source.paths}


def _encode(before, target, selected, moves):
    objects = [replace(o) for o in before.objects]
    rows = {r['dsnOffset']: r for r in before.data['components'] if r['ref'] in moves}
    for obj in objects:
        if obj.offset in rows:
            row = rows[obj.offset]
            part = target.parts[row['ref']]
            old = convert(row['position'])
            body = bytearray(obj.body)
            require(struct.unpack_from('<iiH', body, -25) == (*old, 10*row['rotation']),
                    f"{row['ref']} 的锚点精度或角度不匹配")
            for offset, point, _ in labels(body, row['kind']):
                struct.pack_into('<ii', body, offset, *transform(point, old, part['at'], 0))
            struct.pack_into('<iiH', body, -25, *part['at'], part['rotation']*10)
            obj.body = bytes(body)
        elif obj.offset in selected:
            points = target.paths[obj.offset]
            require(len(points) <= 65535, '导线超出可编码点数')
            obj.body = obj.body[:32] + struct.pack('<H', len(points)) + b''.join(
                struct.pack('<ii', *p) for p in points)
    dsn = binary._write_dsn(before.files['ROOT.DSN'], before.root, before.offsets, objects)
    return {**before.files, 'ROOT.DSN': dsn}


def audit_scope(before, after, target, selected, moves):
    """Check physical identity separately from logical partition equality and DSN offsets."""
    old, new = before.objects, after.objects
    require(len(old) == len(new), '图元数量改变')
    remap = {a.offset: b.offset for a, b in zip(old, new, strict=True)} | {0: 0}
    allowed = {r['dsnOffset']: r for r in before.data['components'] if r['ref'] in moves}
    changed = []
    for a, b in zip(old, new, strict=True):
        require((a.suffix, a.pins, tuple(remap[k] for k in a.pointers)) == (b.suffix, b.pins, b.pointers),
                f'端点、分支或结点槽变化 @ {a.offset}')
        if a.offset in selected:
            require(a.body[:32] == b.body[:32] and b.points == target.paths[a.offset],
                    f'走线或样式与计划不符 @ {a.offset}')
            if a.points != b.points:
                changed.append(a.offset)
        elif a.offset in allowed:
            row = allowed[a.offset]
            ref = row['ref']
            origin, dest = before.layout.parts[ref]['at'], target.parts[ref]['at']
            restored = bytearray(b.body)
            restored[-25:-15] = a.body[-25:-15]
            for index, point, _ in labels(a.body, row['kind']):
                actual = struct.unpack_from('<ii', b.body, index)
                require(actual == transform(point, origin, dest, 0), f'{ref} 标签锚点偏移变化')
                restored[index:index+8] = a.body[index:index+8]
            require(restored == a.body, f'{ref} 除位姿和标签锚点外的正文变化')
        else:
            require(a.body == b.body, f'范围外正文变化 @ {a.offset}')
    require(after.layout.parts.keys() == target.parts.keys(), '出现计划外的位号变更')
    for ref, part in target.parts.items():
        actual = after.layout.parts[ref]
        require(all(actual[k] == part[k] for k in ('at', 'rotation', 'bbox')), f'{ref} 位姿或包围盒不符')
        for name, pin in part['pins'].items():
            require(actual['pins'][name] == dict(pin, wire=remap.get(pin['wire'])), f'{ref}.{name} 方向或接线不符')
    require(before.files.keys() == after.files.keys() and all(before.files[k] == after.files[k]
            for k in before.files if k != 'ROOT.DSN'), '非目标成员改变')
    return dict(changedWireOffsets=changed, unchangedWires=len(before.layout.paths)-len(changed),
                preservedJunctions=len(before.layout.joints), preservedTerminals=len(before.data['terminals']),
                changedMembers=[k for k, v in before.files.items() if after.files[k] != v],
                preservedPointLinks=sum(len(p) == 2 and p[0] == p[1] for p in before.layout.paths.values()))


def _check_source(before):
    require(digest(before.path) == before.data['source']['sha256'], '源工程摘要已变化')
    for entry in before.data['firmware']:
        if entry['status'] == 'present':
            path = before.path.parent / entry['program']
            require(not path.is_symlink() and digest(path) == entry['sha256'], f'源固件已变化 {path.name}')


def _conflicts(project, geometry):
    # DSN byte addresses can change even on untouched objects. Compare by original object order.
    indices = {o.offset: i for i, o in enumerate(project.objects)}

    def name(value):
        kind, _, raw = value.partition(':')
        return f'{kind}:{indices[int(raw)]}' if kind in ('wire', 'text') else value

    return Counter([('wireThrough', indices[row['wire']], row['ref']) for row in geometry['wireThrough']]
                   + [('occlusion', *sorted(map(name, pair))) for pair in geometry['occlusions']]
                   + [('collinear', *sorted(indices[k] for k in pair)) for pair in geometry['collinearOverlaps']])


def _publish(before, files, out):
    require(not out.exists() and not out.is_symlink(), f'副本目录已存在 {out}')
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / 'project'
        stage.mkdir()
        path = stage / before.path.name
        with ZipFile(before.path) as src, ZipFile(path, 'x') as dst:
            dst.comment = src.comment
            for info in src.infolist():
                dst.writestr(info, files[info.filename])
        injection._copy_firmware(before.path, stage, before.data['firmware'])
        saved = read_project(path)
        require(saved.files == files and compare(before, saved)['equivalent'] is True, '副本落盘回读不符')
        _check_source(before)
        require(not out.exists() and not out.is_symlink(), f'副本目录已占用 {out}')
        stage.rename(out)
        return dict(path=str(out / path.name), sha256=saved.data['source']['sha256'], readback='pass')


def _solve(source, plan, selected, result):
    automatic = 'auto' in plan
    base = {k: v for k, v in plan.items() if k != 'auto'}
    refs = auto_refs(source, plan) if automatic else []
    target, checks, options = prepare(source, base, exclude=selected, pending=refs)
    result['constraints'] = checks
    require(not checks['conflicts'], '局部变更与既有布局或约束冲突')
    if not automatic:
        reroute(source, target, selected, options)
        return target, options

    search = result['optimization'] = dict(status='fail', refs=refs, attempts=[],
                                         original=route_cost(source.paths, selected, source.joints, options['pitch']))
    best = failure = None
    for poses, penalty in candidates(target, plan['auto'], refs, selected, options, search):
        moves = {**base.get('moves', {}), **poses}
        trial = dict(moves=poses, penaltyDsn=penalty)
        search['attempts'].append(trial)
        candidate, constraints, _ = prepare(source, dict(base, moves=moves), exclude=selected)
        require(not constraints['conflicts'], '候选位姿与独立约束检查不符')
        try:
            reroute(source, candidate, selected, options, trial=trial)
        except RouteBlocked as exc:
            trial.update(reason=str(exc), wireOffset=exc.evidence['wireOffset'])
            failure = exc
            continue
        trial['scoreDsn'] = trial['costDsn'] + penalty
        if best is None or trial['scoreDsn'] < best[0]:
            best = trial['scoreDsn'], candidate, constraints
            search.update(winner=len(search['attempts'])-1, moves=poses, scoreDsn=best[0])
    if best is None:
        if failure:
            search['reason'] = '预算内的候选位姿均未布通' if search['limited'] else '候选位姿均未布通'
            raise failure
        conflicts = [hit for stats in search['poses'].values() if not stats['accepted']
                     for hit in stats['examples'].values()]
        if 'firstCollision' in search:
            conflicts.append(search['firstCollision'])
        checks.update(status='fail', conflicts=conflicts)
        search['reason'] = '已达到组合搜索预算' if search['limited'] else '所选网格及角度下没有满足约束的位姿'
        raise ValueError(search['reason'])
    search['status'] = 'pass'
    result['constraints'] = best[2]
    return best[1], options


def _check_routed(target, options, selected):
    """Verify every selected segment against the sheet and the transformed operating areas."""
    protected = options['keepouts'] + [s for s in target.shapes if s.kind == 'interaction']
    for key, a, b in target.segments():
        if key in selected:
            item = Shape('', 'wire', bounds((a, b)), str(key))
            problems = list(_limits(item, options))
            problems.extend(hit for zone in protected if (hit := _conflict(item, zone, options['clearance'])))
            require(not problems, f'重布线越界或侵入操作区 {problems}')


def route(project, plan, result, copy_dir=None):
    expected = plan.get('sourceSha256')
    require(expected is None or expected == project.data['source']['sha256'], '源工程与 sourceSha256 不符')
    require(not copy_dir or expected, '写副本需要 sourceSha256')
    require(not plan.get('insert'), 'insert 只用于插入前检查')
    if any(k.upper().endswith(('.LYT', '.PCB')) for k in project.files) or ElementTree.fromstring(
            project.files['PROJECT.XML']).findall('VARIANTS/*'):
        raise EvidenceMissing('未支持 PCB 联动或装配变体')
    result['scope'] = scope = scope_for(project, plan)
    selected = scope['wireOffsets']
    require(selected or plan.get('moves') or plan.get('auto', {}).get('refs'), '需要明确选择已连接的导线或移动对象')
    try:
        target, options = _solve(project.layout, plan, selected, result)
    except RouteBlocked as exc:
        result['blocked'] = exc.evidence
        refs = {s.key: s.ref for s in project.layout.shapes}
        movable = set(result['constraints']['movableRefs'])
        if 'auto' in plan:
            movable.intersection_update(result['optimization']['refs'])
        exc.evidence['movableRefs'] = sorted({refs.get(b['object']) for b in exc.evidence['blockers']}
                                             & movable)
        raise
    checks = result['constraints']
    files = _encode(project, target, selected, checks['moves'])
    observed = inspection._inspect(project.path, files, list(files), detailed=True)
    require(observed['complete'], observed.get('reason', '副本根图不完整'))
    after = _project(project.path, observed, files)
    result['audit'] = audit_scope(project, after, target, selected, checks['moves'])
    _check_routed(target, options, selected)
    if 'auto' in plan or 'sheet' in plan:
        checks.update(sheet=grid(options['sheet']) if options['sheet'] else None,
                      interactions=[dict(object=s.key, box=grid(s.area)) for s in target.shapes
                                    if s.kind == 'interaction'])
    if 'auto' in plan:
        optimization = result['optimization']
        remap = {a.offset: b.offset for a, b in zip(project.objects, after.objects, strict=True)}
        actual = route_cost(after.layout.paths, {remap[k] for k in selected}, after.layout.joints, options['pitch'])
        winner = optimization['attempts'][optimization['winner']]
        require(all(winner[k] == v for k, v in actual.items()), '副本的重布线代价与选定结果不符')
        optimization['readback'] = actual
    result['polylines'] = [dict(wireOffset=k, points=list(map(grid, target.paths[k]))) for k in selected]
    result['after'] = metrics(after.layout)
    result['comparison'] = comparison = compare(project, after)
    if comparison['equivalent'] is None:
        raise EvidenceMissing('相邻固件不齐，无法核对摘要')
    require(comparison['equivalent'], '局部布线产生了电气差异')
    # The independent reader sees the final drawing, including any attached text.
    # A defect outside this operation's scope remains visible in the report.
    before_metrics = result.get('before') or metrics(project.layout)
    added = _conflicts(after, result['after']) - _conflicts(project, before_metrics)
    require(not added, f'副本新增几何冲突 {list(added)}')
    _check_source(project)
    if copy_dir:
        result['copy'] = _publish(project, files, Path(copy_dir).absolute())
    result['originalUnchanged'] = True
