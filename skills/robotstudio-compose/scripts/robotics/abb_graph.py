"""Project a validated RobotStudio process and its expanded instructions into SI."""

import math

from actions import points
from compile_plan import jobs, poses, transform
from physical import GREY, STEP_MS
from planning import physical_port

from .abb import arm, tcp_frame


def _metres(values):
    return [v / 1000 for v in values]


def _pose(xyzyaw):
    return [*_metres(xyzyaw[:3]), 0, 0, math.radians(xyzyaw[3])]


def _local_edits(g, node, path, yaw=True):
    for i, axis in enumerate(('x', 'y', 'z')):
        g.edit(node, 'local_' + axis, [*path, i], 'mm')
    if yaw:
        g.edit(node, 'local_yaw', [*path, 3], 'deg')


def _asset(p, name):
    key = p['layout'][name]['asset']
    asset = p['assets'][key]
    fields = dict(asset=key, asset_source='/assets/' + key)
    if isinstance(asset, str):
        return dict(fields, shape='library', library=asset)
    if isinstance(asset, dict):
        return dict(
            fields, shape='step', step=asset['step'], sha256=asset['sha256'], size=_metres(asset['size'])
        )
    return dict(fields, shape='box', size=_metres(asset))


def _home_tcp(model):
    if model is None:
        return None
    r = model.rotation(model.home)
    # Rz @ Ry @ Rx, including the tool rotation already applied by the ABB model.
    cy = math.hypot(r[0][0], r[1][0])
    if cy < 1e-12:
        rx, rz = 0, math.atan2(-r[0][1], r[1][1])
    else:
        rx, rz = math.atan2(r[2][1], r[2][2]), math.atan2(r[1][0], r[0][0])
    return [*_metres(model.forward(model.home)), rx, math.atan2(-r[2][0], cy), rz]


def _devices(g, p, world):
    controllers, objects = {}, {}
    for role, c in p['controllers'].items():
        instance = c.get('controller', role)
        if instance not in controllers:
            controllers[instance] = g.node(
                'controller',
                c['name'],
                instance=instance,
                source='/controllers/' + instance,
                robotware=p['target']['robotware'],
            )
        robot, tool = c['robot'], c['tool']
        base = p['layout'][robot]
        model = arm(p, role)
        props = _asset(p, robot)
        if model is not None:
            props.update(
                home=list(map(math.radians, model.home)),
                limits=[list(map(math.radians, pair)) for pair in model.limits],
            )
        if role == 'pick':
            props['clear'] = p['process']['clear'] / 1000
        device = objects[robot] = g.node(
            'device',
            robot,
            pose=_pose(world[robot]),
            parent='frame/' + base['frame'],
            datum='base',
            source='/layout/' + robot,
            local_pose=_pose(base['pose']),
            model='arm',
            role=role,
            controller=controllers[instance],
            modeled=model is not None,
            **props,
        )
        _local_edits(g, device, ['layout', robot, 'pose'])
        if role == 'pick':
            g.edit(device, 'clear', ['process', 'clear'], 'mm')
        if world[robot][2] > 0:
            # Runtime.Make places the support independently of the robot's yaw.
            top = _metres(world[robot][:3])
            g.node(
                'fixture',
                robot + '_stand',
                pose=[*top, 0, 0, 0],
                parent='frame/world',
                datum='top',
                source='/layout/' + robot,
                role='stand',
                shape='box',
                size=[0.55, 0.55, top[2]],
                supports=device,
            )

        # The suction solid is flipped on the flange. Its RAPID TCP is not.
        tcp = tcp_frame(p, role)
        local = None if tcp is None else [tcp[0] / 1000, 0, tcp[1] / 1000, 0, math.radians(tcp[2]), 0]
        spacer = p['layout'][tool].get('spacer_mm', 0) / 1000
        mount = [0, 0, local[2], 0, math.pi, 0] if role == 'pick' else [0, 0, spacer, 0, 0, 0]
        objects[tool] = g.node(
            'tool',
            tool,
            pose=_home_tcp(model),
            parent=device,
            datum='tcp',
            source='/layout/' + tool,
            local_pose=local,
            mount=mount,
            relative_to='flange',
            tcp_source='library' if role == 'spray' else 'layout',
            **_asset(p, tool),
        )
        if spacer:
            mount_id = g.node(
                'fixture', tool + '_spacer', parent=device, datum='center',
                source='/layout/' + tool + '/spacer_mm', role='spacer', shape='box',
                size=[0.026, 0.026, spacer], local_pose=[0, 0, spacer / 2, 0, 0, 0],
                relative_to='flange', supports=objects[tool],
            )
            g.nodes[objects[tool]]['properties']['spacer'] = mount_id
    return objects


def _layout(g, p, world):
    # Resolve frame origins with the same ABB transform chain as placed devices.
    origins = {name: dict(frame=name, pose=[0] * 4) for name in p['frames']}
    resolved = poses(dict(frames=p['frames'], layout=origins))
    for name, f in p['frames'].items():
        node = g.node(
            'frame',
            name,
            parent='frame/' + f['parent'],
            datum='frame',
            source='/frames/' + name,
            pose=_pose(resolved[name]),
            local_pose=_pose(f['pose']),
        )
        _local_edits(g, node, ['frames', name, 'pose'])

    objects = _devices(g, p, world)
    for name, location in world.items():
        if name in objects:
            continue
        item = p['layout'][name]
        props = _asset(p, name)
        if 'grid' in item:
            props.update(grid=list(item['grid']), pitch=_metres(item['pitch']), role='tray')
        if 'surface' in item:
            props.update(surface=item['surface'] / 1000, role='conveyor')
        objects[name] = g.node(
            'fixture',
            name,
            pose=_pose(location),
            datum='top',
            parent='frame/' + item['frame'],
            source='/layout/' + name,
            local_pose=_pose(item['pose']),
            **props,
        )

    # Named points use the frame of a placed layout object, not the named frame table.
    for name, point in p.get('points', {}).items():
        anchor = point['frame']
        local = [*point['xyz'], 0]
        position = transform(world.get(anchor, [0] * 4), local)
        node = g.node(
            'frame',
            'point.' + name,
            parent=objects.get(anchor, 'frame/world'),
            datum='frame',
            pose=_pose(position),
            local_pose=_pose(local),
            source='/points/' + name,
            role='point',
        )
        _local_edits(g, node, ['points', name, 'xyz'], yaw=False)
    return objects


def _parts(g, p, ir, world):
    pro = p['process']
    start = pro.get('feed', pro['pick'])
    batches = (i for i, batch in enumerate(pro['batches']) for _ in range(batch['count']))
    parts = []
    for i, (batch, (tray, slot, color), spray) in enumerate(
        zip(batches, jobs(p), ir['painted'], strict=True), 1
    ):
        target = points(p, world, tray, slot)['slot']
        parts.append(
            g.node(
                'part',
                f'Panel_{i}',
                parent='frame/world',
                datum='top',
                pose=[*_metres(start), 0, 0, 0],
                source=f'/process/batches/{batch}',
                tray='fixture/' + tray,
                slot=slot + 1,
                target=_metres(target),
                color=GREY,
                target_color=color,
                spray=spray,
                initially_visible=i == 1,
                **_asset(p, 'piece'),
            )
        )
    return parts


def _signals(g, p):
    signals = {}
    for i, (src, dst) in enumerate(p['io']):
        station, remote = (dst, src) if '.' in src else (src, dst)
        role = remote.split('.')[0]
        signals[station] = signals[remote] = g.node(
            'signal',
            station,
            initial=False,
            source=f'/io/{i}',
            parent='controller/' + p['controllers'][role]['name'],
            logical_port=remote,
            physical_port=physical_port(p, remote),
            station_port=physical_port(p, station),
            direction='DI' if src == station else 'DO',
        )
    return signals


def _sources(row, path, prefix=()):
    for i, action in enumerate(row.get('actions', [])):
        key = (*prefix, action['id'])
        location = [*path, 'actions', i]
        if 'actions' in action:
            yield from _sources(action, location, key)
        else:
            yield key, (location, action)


def _task(g, p, ir, role, parts, signals):
    if role == 'cell':
        path, row = ['process'], g.raw['process']
        task = g.task(role, source='/process')
        tool = None
    else:
        c = p['controllers'][role]
        section = 'tasks' if 'tasks' in g.raw else 'controllers'
        path, row = [section, role], g.raw[section][role]
        tool = 'tool/' + c['tool']
        task = g.task(
            role,
            'device/' + c['robot'],
            source='/' + '/'.join(path),
            controller='controller/' + c['name'],
            rapid_task=c['task'],
            entry=c['entry'],
            tool=tool,
            target_rotation=[0, math.pi, 0],
        )
    sources = dict(_sources(row, path))
    for line, (piece, label) in zip(ir['tasks'][role], ir['steps'][role], strict=True):
        # Numeric label components are repeat indices or macro instruction numbers.
        key = tuple(token for token in label.split('.') if not token.isdecimal())
        if label.startswith('prep.') and 'dispatch' in p['process'] and key not in sources:
            location, declaration = ['process','dispatch','orders',piece-1], {}
        else:
            location, declaration = sources[key] if 'actions' in row else (path, {})
        source = '/' + '/'.join(map(str, location))
        op = line[0]
        meta = dict(label=label, piece=piece, source_op=op)
        if declaration:
            meta['declared_op'] = declaration['op']
        args, refs = {}, {}
        part = parts[piece - 1]
        if op in ('joint', 'linear'):
            args = dict(mode=op, target=_metres(ir['points'][role][line[1]]), speed=line[2] / 1000)
            refs = dict(tool=tool, part=part)
            if declaration.get('point') in p.get('points', {}):
                refs['point'] = 'frame/point.' + declaration['point']
            meta['target_id'] = line[1]
            op = 'move'
        elif op in ('set', 'wait'):
            refs['signal'] = signals[line[1] if role == 'cell' else role + '.' + line[1]]
            args['value'] = bool(line[2])
            if len(line) == 4:
                args['timeout'] = line[3] / 1000
            if line[1] in ('doVac', 'doSpray'):
                refs.update(tool=tool, part=part)
            if line[1] == 'doVac':
                op = 'grip' if args['value'] else 'release'
        elif op in ('sense_stack', 'sense_coat'):
            args['sensor'] = op.removeprefix('sense_')
            op = 'sample'
            refs.update(signal=signals[line[1]], part=part)
        elif op in ('grip_branch', 'coat_branch'):
            refs.update(
                signal=signals[role + '.' + line[1]],
                outputs=[signals[role + '.' + k] for k in (line[2], line[4])],
                part=part,
            )
            if op == 'grip_branch':
                args.update(stack_seconds=line[3] / 1000, deck_seconds=line[5] / 1000)
            else:
                args.update(coated_seconds=line[3] / 1000, bare_seconds=line[5] / 1000)
        elif op == 'delay':
            args['seconds'] = line[1] / 1000
        elif op == 'convey':
            args = dict(start=_metres(line[1]), target=_metres(line[2]), seconds=line[3] / 1000)
            refs['part'] = part
        elif op == 'dispatch':
            args = dict(priority=('pick','spray')[line[1]], pick=line[2], spray=line[3], quantum=line[4]/1000,
                        timeout=line[5]/1000, due=line[6]/1000, join=line[7]/1000)
            refs.update(part=part, inputs=[signals[r+s] for r in ('Pick','Spray') for s in ('Request','Flow')],
                        outputs=[signals[r+s] for r in ('Pick','Spray') for s in ('Prep','Grant')])
            shuttle=p['process']['dispatch'].get('shuttle')
            if shuttle:
                refs['shuttle']='fixture/'+shuttle['object']
                args['travel']=shuttle['travel_mm']/1000
        elif op == 'complete':
            refs['part'] = part
        else:
            raise ValueError(f'Unknown ABB instruction {role}/{label}: {op}')
        action = g.action(task, op, source=source, args=args, refs=refs, **meta)
        if 'speed' in declaration:
            g.edit(action, 'speed', [*location, 'speed'], 'mm/s')
        if 'ms' in declaration:
            g.edit(action, 'seconds', [*location, 'ms'], 'ms')


def _checks(g, p, objects, parts):
    release = next(c for c in p['cases'] if c['expect'] == 'release')
    for i, case in enumerate(p['cases']):
        kind = case['expect']
        c = p['controllers']['pick' if kind == 'release' else 'spray']
        refs = dict(parts=list(parts), tool=objects[c['tool']], device=objects[c['robot']])
        args = dict(timeout=case['timeout_ms'] / 1000, tolerance=release['mm'] / 1000)
        if kind == 'release':
            args['angle_tolerance'] = math.radians(case['deg'])
            refs['via'] = [objects[k] for k in case.get('via', [])]
        else:
            pro = p['process']
            args.update(paint=_metres(pro['paint']), gap=pro['gap'] / 1000, stroke=pro['stroke'] / 1000)
        g.check(case['id'], kind, args=args, refs=refs, source=f'/cases/{i}', evidence=case['evidence'])
    if 'watch' in p:
        watch = p['watch']
        name = 'watch'
        while any(case['id'] == name for case in p['cases']):
            name = '_' + name
        refs = {f'pair_{i}': [objects[a], objects[b]] for i, (a, b) in enumerate(watch['pairs'], 1)}
        refs['devices'] = [objects[c['robot']] for c in p['controllers'].values()]
        args = dict(max_step=math.radians(watch['max_step_deg']), max_gap=watch['max_gap_ms'] / 1000)
        if watch.get('full_cell'):
            args['full_cell'] = True
            refs['parts'] = list(parts)
            refs['tools'] = [objects[c['tool']] for c in p['controllers'].values()]
        if watch.get('continuous'):
            args['continuous'] = True
        g.check(name, 'watch', args=args, refs=refs, source='/watch',
                scope='interpolated' if watch.get('continuous') else 'sampled')


def project(g, p, ir):
    """Add ABB objects without changing the source plan, normalized plan or IR."""
    # The component requests 25 ms. The whole station has no fixed tick or global simulation limit.
    g.clock(step=None, timeout=None, cell_step=STEP_MS / 1000)
    world = poses(p)
    objects = _layout(g, p, world)
    parts = _parts(g, p, ir, world)
    signals = _signals(g, p)
    for role in ir['tasks']:
        _task(g, p, ir, role, parts, signals)
    _checks(g, p, objects, parts)
