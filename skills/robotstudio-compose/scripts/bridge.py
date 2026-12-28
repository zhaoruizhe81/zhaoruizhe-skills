"""Lower a single v2 handling job into explicit RobotStudio 6.08 actions."""

import math
from pathlib import Path

import pipeline
from actions import defaults
from compile_plan import digest
from planning import load, require, validate
from robotics import project
from robotics.model import normalize


def mm(x):
    return round(x * 1000, 8)


def units(x, label):
    value = x * 1000
    require(abs(value - round(value)) < 1e-7, f'{label} 不能精确换算为整数毫秒或毫米每秒')
    return round(value)


def _binding(data):
    fields = {'station', 'controller', 'arm', 'tool_mm', 'clear_mm', 'base_z_mm'}
    require(isinstance(data, dict) and set(data) == fields, f'设备绑定字段应为 {sorted(fields)}')
    require(isinstance(data['tool_mm'], list) and len(data['tool_mm']) == 3, 'tool_mm 需给出吸具长宽高')
    for n in [*data['tool_mm'], data['clear_mm'], data['base_z_mm']]:
        require(type(n) in (int, float) and math.isfinite(n) and n >= 0, '设备尺寸和高度需非负有限数')


def _checks(p, item, rid):
    targets = []
    limit = p['timeout']
    for test in p['checks']:
        kind = test['kind']
        if kind == 'placed' and test['item'] == item:
            targets.append(test)
        elif kind == 'duration':
            limit = min(limit, test['maximum'])
        elif kind == 'count' and test['op'] in ('grip', 'release') and test.get('robot', rid) == rid:
            continue
        else:
            raise ValueError(f'{test["id"]} 判据 {kind} 未适配原生端')
    require(len(targets) == 1, '需要唯一的 placed 落位判据')
    return targets[0], units(limit, '时限')


def translate(raw, binding):
    """Return the native plan and a step-by-step audit map. No station is started."""
    _binding(binding)
    p = normalize(raw)
    require(len(p['robots']) == len(p['tasks']) == len(p['items']) == 1, '仅适配单机、单任务、单工件')
    require(
        not any(p[k] for k in ('signals', 'resources', 'surfaces', 'strategies')),
        '暂不映射外部信号、资源、加工面或重试策略',
    )
    rid, robot = next(iter(p['robots'].items()))
    job, task = next(iter(p['tasks'].items()))
    require(
        robot['kind'] in ('arm', 'gantry') and task.get('robot') == rid and task['start'] == 0,
        '需要从零时刻开始的固定臂或直角坐标搬运任务',
    )
    item, initial = next(iter(p['items'].items()))
    target, timeout = _checks(p, item, rid)
    objects = p['scene']['objects']
    dims = [mm(x) for x in objects[item]['size']]
    half = dims[2] / 2

    def top(xyz):
        return [mm(xyz[0]), mm(xyz[1]), round(mm(xyz[2]) + half, 8)]

    def yaw(angle):
        return round(math.degrees(angle), 9)

    require(yaw(objects[item]['pose'][3]) % 360 == 0, '工件初始姿态须与原生世界轴一致')
    pick, finish = top(initial), top(target['at'])
    require(pick != finish, '起点和终点须不同')
    base = [mm(robot['pose'][0]), mm(robot['pose'][1]), binding['base_z_mm'], yaw(robot['pose'][2])]
    assets = dict(arm=binding['arm'], tool=binding['tool_mm'], block=dims)
    layout = dict(
        picker=dict(asset='arm', frame='world', pose=base),
        grip=dict(asset='tool', tcp=assets['tool'][2]),
        piece=dict(asset='block'),
    )
    names = {rid: 'picker', item: 'piece'}
    sites = {tuple(pick): 'pick'}
    for i, (name, obj) in enumerate(sorted(objects.items())):
        if name == item:
            continue
        require(
            obj['kind'] in ('fixture', 'box', 'obstacle', 'wall') and obj['solid'] and not obj['motion'],
            f'{name} 仅支持固定实体箱体',
        )
        asset = f'block{i}'
        assets[asset] = [mm(x) for x in obj['size']]
        pose = obj['pose']
        table = [mm(pose[0]), mm(pose[1]), round(mm(pose[2]) + assets[asset][2] / 2, 8), yaw(pose[3])]
        location = tuple([*table[:2], round(table[2] + dims[2], 8)])
        dest = 'tray' if list(location) == finish and obj['kind'] == 'fixture' else f'fixture{i}'
        require(dest not in layout, f'{name} 放置台不唯一')
        names[name] = dest
        layout[dest] = dict(asset=asset, frame='world', pose=table)
        if dest == 'tray':
            layout[dest].update(grid=[1, 1, 1], pitch=dims[:2])
        if obj['kind'] == 'fixture' and list(location) != pick:
            require(location not in sites, f'{name} 支承面重名')
            sites[location] = 'slot' if dest == 'tray' else dest
    require('tray' in layout, 'placed 须对应某个 fixture 顶面中心上方的工件中心')
    controls = defaults('pick')
    actions = [controls[0]]
    points = {}
    steps = []
    release = []
    held = False
    location = None

    def movement(xyz, speed, ref, op='linear'):
        nonlocal location
        coords = top(xyz)
        key = sites.get(tuple(coords))
        if key is None:
            key = f'way{len(points)}'
            points[key] = dict(frame='world', xyz=coords)
            sites[tuple(coords)] = key
        location = key
        record(ref, op, point=key, speed=units(speed, ref))
        steps[-1].update(center_m=xyz, tcp_mm=coords)

    def record(ref, op, **fields):
        action = dict(id=f'a{len(actions)}', op=op, **fields)
        actions.append(action)
        steps.append(dict(source=ref, native=action))

    movement(robot['tcp'], 0.5, 'initial_tcp', 'joint')
    for i, step in enumerate(task['steps'], 1):
        ref = f'{job}/{i}'
        op = step['op']
        if op in ('move', 'path'):
            for xyz in step.get('points', [step.get('to')]):
                movement(xyz, step['speed'], ref)
        elif op in ('grip', 'release'):
            require(step['item'] == item and held == (op == 'release'), f'{ref} 取放顺序或工件不符')
            if op == 'grip':
                require(location == (release[-1] if release else 'pick'), f'{ref} 未到实际取件位置')
            else:
                require(
                    location == 'slot' or location in names.values() and location.startswith('fixture'),
                    f'{ref} 释放点须对应支承面中心',
                )
                release.append(location)
            held = not held
            record(ref, op)
        elif op == 'delay':
            record(ref, op, ms=units(step['seconds'], ref))
        else:
            raise ValueError(f'{ref} 动作 {op} 未适配原生端')
    require(
        not held and release and release[-1] == 'slot' and 'slot' not in release[:-1],
        '必须最终松开至目标台',
    )
    require(len(set(release)) == len(release), '不支持重复释放到相同中转位置')
    actions.extend(controls[2:])
    case = dict(
        id=target['id'],
        object='piece',
        expect='release',
        evidence='trace',
        mm=mm(target['tolerance']),
        deg=2,
        timeout_ms=timeout,
        via=release[:-1],
    )
    native = dict(
        name=binding['station'],
        target=dict(robotstudio='6.08', robotware='6.08'),
        assets=assets,
        frames={},
        layout=layout,
        points=points,
        controllers={'main': dict(name=binding['controller'])},
        tasks=dict(
            pick=dict(
                controller='main',
                robot='picker',
                tool='grip',
                task='T_ROB1',
                entry='PickMain',
                actions=actions,
            )
        ),
        io=[['PickReady', 'pick.diPart'], ['pick.doVac', 'Vacuum'], ['pick.doDone', 'PickDone']],
        process=dict(
            steps=['pick', 'place'],
            pick=pick,
            clear=binding['clear_mm'],
            batches=[dict(count=1, tray='tray', color='#D3D3D3')],
        ),
        cases=[case],
        assumptions=[
            *p['assumptions'],
            '通用坐标为工件中心，原生吸具垂直对准顶面。初始关节定位后逐点直线运动，放置角误差上限 2 度。',
        ],
    )
    validate(native, Path.cwd(), check_schedule=False)
    mapping = dict(
        objects=names,
        base_mm_deg=base,
        top_offset_mm=half,
        steps=steps,
        checks=p['checks'],
        timeout_ms=timeout,
        release_sites=[*release[:-1], 'tray'],
    )
    return native, mapping


def compare(mapping, result):
    """Evaluate the *source* checks from the measured releases in both native runs."""
    rows = []
    for mode in ('first', 'reopened'):
        run = result['stages'][mode]['result']
        measure = run['checks'][0]['measured']
        drops = measure['transfers']
        point = list(drops[-1]['actual_world_mm'])
        point[2] -= mapping['top_offset_mm']
        center = [x / 1000 for x in point]
        valid = run['completed'] == 1 and [x['to'] for x in drops] == mapping['release_sites']
        rows.append(
            dict(mode=mode, kind='route', ok=valid, center_m=center, elapsed_ms=run['elapsed_ms'])
        )
        rows.append(
            dict(
                mode=mode,
                kind='timeout',
                ok=run['elapsed_ms'] <= mapping['timeout_ms'],
                maximum_ms=mapping['timeout_ms'],
            )
        )
        for test in mapping['checks']:
            if test['kind'] == 'placed':
                measured = math.dist(center, test['at'])
                passed = measured <= test['tolerance']
            elif test['kind'] == 'count':
                measured = len(drops)
                passed = measured == test['exact']
            else:
                measured = run['elapsed_ms'] / 1000
                passed = measured <= test['maximum']
            rows.append(dict(mode=mode, check=test['id'], kind=test['kind'], actual=measured, ok=passed))
    return rows


def bridge(plan, binding, out, backend='kinematic', *, install=None, evidence=None, review=False):
    plan, binding, out = map(Path, (plan, binding, out))
    require(install is None or evidence is None, '请只选择安装目录或已有证据')
    require(backend in ('kinematic', 'mujoco'), '不支持的通用后端')
    source, config = plan.read_bytes(), binding.read_bytes()
    raw = load(plan)
    native, mapping = translate(raw, load(binding))
    require(source == plan.read_bytes() and config == binding.read_bytes(), '生成期间输入已变化')
    out.mkdir(parents=True, exist_ok=False)
    path = out / 'native.json'
    project.put(path, native)
    project.put(out / 'binding.json', config)
    project.put(out / 'mapping.json', mapping)
    report = dict(
        ok=False,
        status='failed',
        delivered=False,
        plan=project.sha(source),
        binding=project.sha(config),
        native_plan=digest(path),
        mapping=digest(out / 'mapping.json'),
        backend=backend,
    )

    def finish():
        project.put(out / 'bridge.json', report)
        return report

    sim = project.run(raw, source, out / 'platform', backend)
    report['platform'] = dict(
        status=sim['status'], sha256=sim.get('sha256'), issues=sim['verdict']['issues']
    )
    if not sim['ok']:
        return finish()
    require(digest(path) == report['native_plan'], '原生规划变化')
    options = {'review': True} if review and evidence is not None else {}
    result = pipeline.run(path, out / 'native', install, evidence, **options)
    report['native'] = dict(
        status=result['status'], failed=result.get('failed'), first_unmet=result.get('first_unmet')
    )
    if review:
        report['pending'] = list(dict.fromkeys(
            item for mode in ('first', 'reopened')
            for item in result['stages'][mode].get('result', {}).get('pending', [])
        ))
        if result['status'] == 'pending':
            report['status'] = 'pending'
            report['pending'].extend(file for row in result['stages'].values() for file in row.get('missing', []))
    if result['delivered'] or result['status'] == 'staged':
        require(
            digest(plan) == report['plan']
            and digest(binding) == report['binding']
            and digest(out / 'platform/plan.json') == report['plan']
            and digest(path) == report['native_plan']
            and digest(out / 'mapping.json') == report['mapping']
            and digest(out / 'binding.json') == report['binding']
            and digest(out / 'platform/project.zip') == sim['sha256']
            and result['plan'] == report['native_plan'],
            '核验过程中规划、设备绑定或通用归档发生变化',
        )
    if result['delivered']:
        checks = compare(mapping, result)
        report['checks'] = checks
        native_hash = result['stages']['package']['result']['sha256']
        require(digest(out / 'native/delivery.zip') == native_hash, '核验过程中原生归档发生变化')
        if all(x['ok'] for x in checks):
            report.update(ok=True, status='delivered', delivered=True, native_sha256=native_hash)
    elif result['status'] == 'staged':
        report.update(ok=True, status='staged')
    return finish()
