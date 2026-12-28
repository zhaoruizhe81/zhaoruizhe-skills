"""Shared, world-coordinate workcell graph. IDs, references and edits are model-local."""

import math

from planning import require

UNITS = {
    'm': ('m', 1),
    'rad': ('rad', 1),
    's': ('s', 1),
    'm/s': ('m/s', 1),
    'mm': ('m', 0.001),
    'deg': ('rad', math.pi / 180),
    'ms': ('s', 0.001),
    'mm/s': ('m/s', 0.001),
}


def lookup(raw, path):
    for key in path:
        raw = raw[key]
    return raw


def insert(table, key, **row):
    require(key not in table, f'重复对象 {key}')
    table[key] = dict(id=key, **row)
    return key


class Graph:
    def __init__(self, raw):
        self.raw = raw
        self.nodes = {}
        self.tasks = {}
        self.checks = {}
        self.edits = {}
        self.actions = {}
        self.clock()
        self.node('frame', 'world', pose=[0] * 6, datum='frame')

    def clock(self, step=None, timeout=None, **details):
        self.time = dict(step=step, timeout=timeout, **details)

    def node(self, kind, name, *, pose=None, parent=None, datum=None, source=None, **properties):
        if pose is not None:
            require(
                len(pose) == 6 and all(math.isfinite(x) for x in pose), f'{kind}/{name} 世界位姿无效'
            )
        return insert(
            self.nodes,
            f'{kind}/{name}',
            kind=kind,
            name=name,
            parent=parent,
            pose=pose,
            datum=datum,
            source=source,
            properties=properties,
        )

    def task(self, name, device=None, *, start=0, source=None, **properties):
        return insert(
            self.tasks,
            'task/' + name,
            name=name,
            device=device,
            start=start,
            actions=[],
            source=source,
            properties=properties,
        )

    def action(self, task_id, op, *, args=None, refs=None, source=None, **metadata):
        task = self.tasks[task_id]
        key = f'action/{task["name"]}/{len(task["actions"]) + 1}'
        insert(
            self.actions, key, op=op, args=args or {}, refs=refs or {}, source=source, metadata=metadata
        )
        task['actions'].append(self.actions[key])
        return key

    def check(self, name, kind, *, args=None, refs=None, source=None, **metadata):
        return insert(
            self.checks,
            'check/' + name,
            kind=kind,
            args=args or {},
            refs=refs or {},
            source=source,
            metadata=metadata,
        )

    def edit(self, node_id, field, pointer, unit):
        value = lookup(self.raw, pointer)
        require(type(value) in (int, float) and math.isfinite(value), f'不可调参数 {node_id}.{field}')
        group = self.edits.setdefault(node_id, {})
        require(field not in group, f'参数重复 {node_id}.{field}')
        si, scale = UNITS[unit]
        group[field] = dict(value=value * scale, unit=si, source_unit=unit, path=pointer)

    def pose_fields(self, node, path, axes):
        for i, axis in enumerate(axes):
            self.edit(node, 'local_' + axis, [*path, i], 'm' if axis in ('x', 'y', 'z') else 'rad')

    def finish(self):
        ids = self.nodes.keys() | self.tasks.keys() | self.checks.keys() | self.actions.keys()

        def ref(key):
            require(key in ids, f'统一对象引用不存在 {key}')

        ports = {k: dict(readers=[], writers=[]) for k, n in self.nodes.items() if n['kind'] == 'signal'}
        for table in (self.actions, self.checks):
            for row in table.values():
                for role, value in row['refs'].items():
                    for key in value if isinstance(value, list) else [value]:
                        ref(key)
                        if key in ports:
                            side = (
                                'writers'
                                if row.get('op') in ('set', 'grip', 'release', 'sample')
                                or role == 'outputs'
                                else 'readers'
                            )
                            ports[key][side].append(row['id'])
        for n in self.nodes.values():
            if n['parent'] is not None:
                require(n['parent'] in self.nodes, f'{n["id"]} 父对象未定义')
        for task in self.tasks.values():
            if task['device']:
                require(task['device'] in self.nodes, f'{task["id"]} 设备未定义')
        for key in self.edits:
            ref(key)
        return dict(
            clock=self.time,
            nodes=self.nodes,
            tasks=self.tasks,
            checks=self.checks,
            signals=ports,
            edits=self.edits,
        )


def position(p):
    """Planar xyz + yaw to xyz + roll, pitch, yaw."""
    return [*p[:3], 0, 0, p[3]]


def arguments(data, references):
    args, refs = {}, {}
    for key, val in data.items():
        if key in ('kind', 'id') or (key == 'op' and 'kind' not in data):
            continue
        if key in references:
            prefix = references[key] + '/'
            refs[key] = [prefix + v for v in val] if isinstance(val, list) else prefix + val
        else:
            args[key] = val
    return args, refs


def platform(g, p):
    g.clock(p['dt'], p['timeout'])
    world = 'frame/world'
    g.nodes[world]['properties']['size'] = [*p['scene']['size'], p['scene']['height']]
    for key, xyz in p['frames'].items():
        if key == 'world':
            continue
        row = g.raw['frames'][key]
        node = g.node(
            'frame',
            key,
            pose=position(xyz),
            parent='frame/' + row.get('parent', 'world'),
            datum='frame',
            source='/frames/' + key,
        )
        g.pose_fields(node, ['frames', key, 'pose'], ('x', 'y', 'z', 'yaw'))
    for key, obj in p['scene']['objects'].items():
        raw = g.raw['scene']['objects'][key]
        kind = 'part' if obj['kind'] == 'item' else 'fixture' if obj['kind'] == 'fixture' else 'obstacle'
        node = g.node(
            kind,
            key,
            parent='frame/' + raw.get('frame', 'world'),
            datum='center',
            pose=position(obj['pose']),
            source='/scene/objects/' + key,
            shape=obj['kind'],
            size=obj['size'],
            solid=obj['solid'],
            motion=obj['motion'],
            color=obj['color'],
        )
        g.pose_fields(node, ['scene', 'objects', key, 'pose'], ('x', 'y', 'z', 'yaw'))
    for key, obj in p['robots'].items():
        raw = g.raw['robots'][key]
        node = g.node(
            'device',
            key,
            pose=position([*obj['pose'][:2], 0, obj['pose'][2]]),
            datum='base',
            parent='frame/' + raw.get('frame', 'world'),
            source='/robots/' + key,
            model=obj['kind'],
            **{k: v for k, v in obj.items() if k not in ('pose', 'kind', 'tcp')},
        )
        g.pose_fields(node, ['robots', key, 'pose'], ('x', 'y', 'yaw'))
        if 'speed' in raw:
            g.edit(node, 'speed', ['robots', key, 'speed'], 'm/s')
        g.node(
            'tool',
            key,
            parent=node,
            pose=[*obj['tcp'], 0, 0, 0],
            datum='tcp',
            orientation_defined=False,
            source='/robots/' + key,
        )
    for key, surface in p['surfaces'].items():
        g.node('surface', key, parent=world, source='/surfaces/' + key, datum='uv_origin', **surface)
    for key, initial in p['signals'].items():
        g.node('signal', key, initial=initial, source='/signals/' + key)
    for i, key in enumerate(p['resources']):
        g.node('resource', key, source=f'/resources/{i}')
    references = dict(
        robot='device',
        item='part',
        surface='surface',
        resource='resource',
        signal='signal',
        permit='signal',
        tasks='task',
        before='action',
        after='action',
    )

    def sources(steps, path):
        for i, step in enumerate(steps):
            if step['op'] == 'repeat':
                for _ in range(int(step['count'])):
                    yield from sources(step['steps'], [*path, i, 'steps'])
            else:
                yield [*path, i]

    for key, task in p['tasks'].items():
        robot = task.get('robot')
        node = g.task(
            key, 'device/' + robot if robot else None, start=task['start'], source='/tasks/' + key
        )
        raw = g.raw['tasks'][key]
        if 'start' in raw:
            g.edit(node, 'start', ['tasks', key, 'start'], 's')
        paths = sources(raw['steps'], ['tasks', key, 'steps'])
        for step, path in zip(task['steps'], paths, strict=True):
            args, refs = arguments(step, references)
            op = step['op']
            if op in ('move', 'path', 'arc', 'scan', 'grip', 'release'):
                refs['tool'] = 'tool/' + robot
            if (
                op == 'scan'
                and 'SupplyEnabled' in p['signals']
                and step.get('permit') != 'SupplyEnabled'
            ):
                refs['supply'] = 'signal/SupplyEnabled'
            if op == 'move':
                args.update(target=args.pop('to'), mode='linear')
            k = g.action(node, op, args=args, refs=refs, source='/' + '/'.join(map(str, path)))
            for param, unit in [('speed', 'm/s'), ('seconds', 's')]:
                if param in lookup(g.raw, path):
                    g.edit(k, param, [*path, param], unit)
    for i, row in enumerate(p['checks']):
        args, refs = arguments(row, references)
        g.check(row['id'], row['kind'], args=args, refs=refs, source=f'/checks/{i}')


def attach_binding(g, plan, mapping):
    """Link native poses and expanded segments to their originating workcell objects."""
    x, y, z, yaw = mapping['base_mm_deg']
    robot = next(iter(g.raw['robots']))
    controller = plan['controllers']['main']['name']
    g.node(
        'controller',
        controller,
        parent='device/' + robot,
        source='binding.json',
        pose=[x / 1000, y / 1000, z / 1000, 0, 0, math.radians(yaw)],
        datum='native_base',
        station=plan['name'],
        top_offset=mapping['top_offset_mm'] / 1000,
    )
    for node in g.nodes.values():
        if node['kind'] in ('part', 'fixture', 'device') and node['name'] in mapping['objects']:
            node['properties']['native_name'] = mapping['objects'][node['name']]
    for step in mapping['steps']:
        info = dict(id=step['native']['id'], op=step['native']['op'])
        if 'tcp_mm' in step:
            info['target'] = [x / 1000 for x in step['tcp_mm']]
        if step['source'] == 'initial_tcp':
            g.nodes['tool/' + robot]['properties']['native_home'] = info
        else:
            g.actions['action/' + step['source']]['metadata'].setdefault('native_steps', []).append(info)


def mechanism(g, a, p):
    from .assembly import pose

    g.clock(p['dt'], p['timeout'])
    root = g.node(
        'device',
        p['name'],
        parent='frame/world',
        datum='base',
        pose=a.spec['base'],
        model='mechanism',
        source='/assembly',
    )
    if 'base' in g.raw['assembly']:
        g.pose_fields(root, ['assembly', 'base'], ('x', 'y', 'z', 'roll', 'pitch', 'yaw'))
    links, tools = a.fk(a.home)
    index = {r['id']: i for i, r in enumerate(g.raw['assembly']['links'])}

    def parent(key):
        return root if key == 'base' else 'link/' + key

    for row in a.spec['links']:
        key = row['id']
        i = index[key]
        source = f'/assembly/links/{i}'
        carrier = parent(row['parent'])
        if row['joint'] != 'fixed':
            carrier = g.node(
                'joint',
                key,
                parent=carrier,
                datum='axis',
                source=source,
                **{k: v for k, v in row.items() if k not in ('id', 'parent', 'shapes')},
            )
        g.node(
            'link',
            key,
            parent=carrier,
            pose=pose(links[key]),
            datum='frame',
            source=source,
            shapes=row['shapes'],
            local_origin=row['origin'],
        )
    for key, t in a.spec['tools'].items():
        g.node(
            'tool',
            key,
            parent=parent(t['link']),
            pose=pose(tools[key]),
            datum='tcp',
            local_pose=t['pose'],
            source='/assembly/tools/' + key,
        )
    for i, obj in enumerate(p['obstacles']):
        g.node(
            'obstacle',
            str(i + 1),
            pose=obj['pose'],
            datum='center',
            parent='frame/world',
            source=f'/obstacles/{i}',
            shape=obj['kind'],
            size=obj['size'],
        )
    for key in p['signals']:
        if key in p.get('inputs', {}):
            spec = p['inputs'][key]
            initial = spec.get('initial')
            if spec['source'] == 'analog':
                initial = initial >= spec['threshold']
            g.node('signal', key, initial=initial, sensor=spec, source='/inputs/' + key)
        else:
            g.node('signal', key, initial=False, source='/program')
    for k, digest in p['modules'].items():
        g.node('module', k, sha256=digest, source='/modules')
    references = dict(signal='signal', tool='tool', joint='joint')

    def add_steps(task_id, rows, source, branch=None):
        for step in rows:
            args, refs = arguments(step, references)
            op = step['op']
            if op == 'joint':
                refs['joints'] = ['joint/' + j for j in step['to']]
            if op in ('move', 'line'):
                args['mode'] = 'linear' if op == 'line' else 'joint'
                op = 'move'
            if op == 'if':
                args.pop('then')
                args.pop('else')
            if op == 'leave':
                args.pop('checks')
            k = g.action(task_id, op, args=args, refs=refs, source=source, branch=branch)
            if op == 'if':
                for arm in ('then', 'else'):
                    add_steps(task_id, step[arm], source, dict(condition=k, arm=arm))
            if op == 'leave':
                for i, c in enumerate(step['checks']):
                    params, linked = arguments(c, references)
                    g.check(
                        f'{k}/{i + 1}',
                        c['kind'],
                        args=params,
                        refs=linked,
                        source=source,
                        module=step['name'],
                        call_end=k,
                    )

    for key, rows in p['program'].items():
        task_id = g.task(key, root, source='/program/' + key)
        add_steps(task_id, rows, '/program/' + key)
        # Only literal arguments, never expanded aliases or files bound by a module hash.
        for i, step in enumerate(g.raw['program'][key]):
            for field, unit in [('seconds', 's'), ('speed', 'm/s')]:
                if field in step:
                    g.edit(task_id, f'{i + 1}.{field}', ['program', key, i, field], unit)
    for i, c in enumerate(p['checks']):
        args, refs = arguments(c, references)
        g.check(str(i + 1), c['kind'], args=args, refs=refs, source=f'/checks/{i}')
