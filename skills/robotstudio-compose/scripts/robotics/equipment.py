"""Read ABB equipment evidence without opening a controller or following PIM references."""

import math
import re
import stat
import struct
import zlib
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

import rapid
import station
from planning import require
from repair import _scan
from station import val

_MAX_INPUT = 96 * 1024 * 1024


def _check_zip(z):
    stations = _scan(z)
    for member in z.infolist():
        require(member.compress_type in (ZIP_STORED, ZIP_DEFLATED), '不支持的 ZIP 压缩方式')
        limit = _MAX_INPUT
        if member.filename == 'PIM.xml':
            limit = 16 * 1024 * 1024
        elif member.filename.endswith('.GfxDataStream.gfx'):
            limit = 32 * 1024 * 1024
        require(member.file_size <= limit, '成员过大 ' + member.filename)
    bad = z.testzip()
    require(bad is None, f'ZIP 成员校验失败 {bad}')
    return stations


def _number(text):
    value = float(text)
    require(math.isfinite(value), '设备数值非有限')
    return value


def _limits(low, high):
    bounds = [_number(low), _number(high)]
    require(bounds[0] <= bounds[1], '关节限位上下界颠倒')
    return bounds


def _pim(z, kind):
    require('PIM.xml' in z.namelist(), '缺少 PIM.xml')
    data = station.read(z, 'PIM.xml', 16)
    root = station.xml(data)
    require(root.tag == 'PIMDocument' and root.get('DocumentType') == kind, 'PIM 文档类型不符')
    nodes = root.findall('Objects/*')
    objects = {obj.get('ID'): obj for obj in nodes}
    entry = objects.get(val(root, 'RootObject', 'ID'))
    require(
        len(root.findall('Objects')) == len(root.findall('RootObject')) == 1
        and len(objects) == len(nodes)
        and all(objects)
        and entry is not None
        and entry.tag == kind,
        'PIM 对象表或根引用异常',
    )
    if kind == 'ComponentLibrary':
        component = objects.get(val(entry, 'RootComponent', 'ID'))
        require(
            component is not None and component.tag in ('ComponentInstance', 'MechanismInstance'),
            '库件缺少根组件',
        )
    return root, objects, sha256(data).hexdigest()


def _matrix(node, key):
    """PIM dense arrays are serialized by column, including rectangular ones."""
    require(len(node.findall(key)) == 1, '矩阵缺失或重复 ' + key)
    r, c = (int(val(node, key + '/Num' + axis)) for axis in ('Rows', 'Cols'))
    values = [_number(v.get('Value')) for v in node.findall(key + '/MatrixElements/Double')]
    require(0 <= r <= 2048 and 0 <= c <= 128 and len(values) == r * c, '矩阵维度异常 ' + key)
    return [values[i::r] for i in range(r)]


def _joint_limits(kin, joints, missing):
    matrix = _matrix(kin, 'JointLimitsMatrix')
    rhs = _matrix(kin, 'JointLimitsVector')
    require(len(matrix) == len(rhs), '限位矩阵与向量不匹配')
    bounds = [[None, None] for _ in joints]
    coupled = []
    for row, limit in zip(matrix, rhs):
        require(len(row) == len(joints) and len(limit) == 1, '限位维度与主动关节数不符')
        terms = [(i, v) for i, v in enumerate(row) if v]
        require(terms, '空限位约束')
        if len(terms) > 1:
            coupled.append(dict(coefficients=row, upper=limit[0]))
            continue
        i, factor = terms[0]
        end = int(factor > 0)
        value = _number(limit[0] / factor)
        prev = bounds[i][end]
        bounds[i][end] = value if prev is None else (min if end else max)(prev, value)
    for joint, pair in zip(joints, bounds):
        if None in pair:
            missing.append(f'@{kin.get("ID")} axis {joint["index"]} independent limits')
        else:
            joint['limits'] = _limits(*pair)
    if coupled or kin.findall('PolynomialLimits/*'):
        missing.append(f'@{kin.get("ID")} coupled/polynomial limit evaluation')
    return coupled


def _kinematics(kin, mech, missing):
    active, total, links = (int(val(kin, tag)) for tag in ('NumActiveKJoints', 'NumJoints', 'NumLinks'))
    nodes = kin.findall('JointInfos/Element')
    require(
        active == len(mech['joints']) <= total == len(nodes) and links == len(mech['links']),
        'DH 关节或连杆数量不符',
    )
    functions = {}
    for e in kin.findall('JointDependencyFuncs/Element'):
        i = int(val(e, 'Key'))
        require(0 <= i < total and i not in functions, '从动关节索引异常')
        functions[i] = val(e, 'Value')  # Stored as evidence only. Never evaluate library code.
    dependency = _matrix(kin, 'JointDependency') if total else []
    require(
        len(dependency) == total and all(len(row) == active for row in dependency), '关节依赖维度不符'
    )
    joints = []
    for i, node in enumerate(nodes):
        flag = val(node, 'IsRevoluteJoint')
        require(flag in ('true', 'false'), 'DH 关节类型缺失')
        kind, unit = ('revolute', 'rad') if flag == 'true' else ('prismatic', 'm')
        dh = []
        for param in node.findall('DHParameters/Element'):
            nxt, link = int(val(param, 'NextJoint')), int(val(param, 'Link'))
            require(-1 <= nxt < total and nxt != i and -1 <= link < links, 'DH 关节或连杆引用异常')
            dh.append(
                dict(
                    next_joint=nxt,
                    link=link,
                    twist_rad=_number(val(param, 'Twist')),
                    rotation_rad=_number(val(param, 'Rotation')),
                    length_m=_number(val(param, 'Length')),
                    offset_m=_number(val(param, 'Offset')),
                )
            )
        require(dh, '缺少 DH 参数')
        row = dependency[i]
        joints.append(
            dict(index=i, type=kind, unit=unit, dh=dh, dependency=row, formula=functions.get(i))
        )
        if i not in functions and row.count(1) == 1 and row.count(0) == active - 1:
            axis = mech['joints'][row.index(1)]
            require(axis['type'] in (None, kind), '主动关节类型冲突')
            axis.update(type=kind, unit=unit)
    base = [int(v.get('Value')) for v in kin.findall('BaseJoints/Integer')]
    frames = [station.matrix(e, '.') for e in kin.findall('KinematicBaseFrames/Element')]
    require(
        len(set(base)) == len(base) == len(frames) and all(0 <= i < total for i in base),
        '运动学基座引用异常',
    )
    # Each kinematic joint must be reached once from a declared base, including branches.
    pending, visited = base.copy(), set()
    while pending:
        index = pending.pop()
        require(index not in visited, 'DH 关节重复或循环引用')
        visited.add(index)
        pending.extend(d['next_joint'] for d in joints[index]['dh'] if d['next_joint'] >= 0)
    require(len(visited) == total, 'DH 关节未连接到基座')
    return dict(
        type=kin.tag,
        source=f'PIM.xml#{kin.get("ID")}',
        base_joints=base,
        base_frames_m=frames,
        joints=joints,
        coupled_limits=_joint_limits(kin, mech['joints'], missing),
    )


def _offset(e, mech, source):
    # PIM rows are local axes expressed in the parent frame. Pick the largest
    # quaternion component so that rotations of 180 degrees are well conditioned.
    link = int(val(e, 'LinkIndex'))
    m = station.matrix(e, 'OffsetTransform')
    require(
        0 <= link < len(mech['links']) and m and [r[3] for r in m] == [0, 0, 0, 1], '工具或法兰变换异常'
    )
    (a, b, c, _), (d, f, g, _), (h, i, j, _), t = m
    rows = [
        [1 + a + f + j, g - i, h - c, b - d],
        [g - i, 1 + a - f - j, b + d, c + h],
        [h - c, b + d, 1 - a + f - j, g + i],
        [b - d, c + h, g + i, 1 - a - f + j],
    ]
    k = max(range(4), key=lambda n: rows[n][n])
    q = [x / (2 * math.sqrt(rows[k][k])) for x in rows[k]]
    require(
        all(abs(rows[r][s] - 4 * q[r] * q[s]) < 1e-6 for r in range(4) for s in range(4)),
        '工具或法兰旋转非正交',
    )
    return dict(
        name=val(e, 'Name'),
        source=source,
        frame='link',
        mechanism=mech['id'],
        link=link,
        xyz_mm=[_number(v * 1000) for v in t[:3]],
        quat=q,
    )


def _definition(obj, mech, objects, report):
    key = obj.get('ID')
    home = [_number(v.get('Value')) for v in obj.findall('HomePos/Double')]
    require(not home or len(home) == len(mech['joints']), 'HomePos 维度异常')
    mech.update(
        model=val(obj, 'ModelName'),
        home=home,
        base_frame_m=station.matrix(obj, 'ModelBaseFrame'),
        mechanism_type=val(obj, 'MechanismType'),
        flanges=[],
    )
    for tag, output in (('Flanges', mech['flanges']), ('ModelToolData', report['tools'])):
        for i, e in enumerate(obj.findall(tag + '/Element')):
            output.append(_offset(e, mech, f'PIM.xml#{key}/{tag}/{i}'))
    kin = objects.get(val(obj, 'ForwardKinematics', 'ID'))
    require(kin is not None and val(kin, 'Parent', 'ID') == key, '运动学定义引用异常')
    if kin.tag == 'ForwardKinematicsDH' and val(obj, 'UsingCustomFwdKin') == 'false':
        mech['kinematics'] = _kinematics(kin, mech, report['missing'])
    else:
        report['missing'].append(f'@{key} unsupported kinematics')


def _bounds(points):
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for point in points:
        for i, value in enumerate(point):
            require(math.isfinite(value), 'GFX 顶点非有限')
            if value < lo[i]:
                lo[i] = value
            if value > hi[i]:
                hi[i] = value
    return lo + hi


def _gfx(blob):
    """Restricted ABB GFX layouts observed in the 6.08 library and station packages."""
    data, cursor = memoryview(blob), 0

    def take(size):
        nonlocal cursor
        require(0 <= size <= len(data) - cursor, 'GFX 数组越界')
        cursor += size
        return data[cursor - size : cursor]

    def integer():
        return struct.unpack('<i', take(4))[0]

    def block():
        tag, *bounds, count = struct.unpack('<i6fi', take(32))
        require(count > 0, '空 GFX 分组')
        return tag, bounds, count

    def face():
        take(4)
        bounds = list(struct.unpack('<6f', take(24)))
        take(12)
        n = integer()
        vertices = struct.iter_unpack('<3f', take(n * 12))
        require(n > 0 and _bounds(vertices) == bounds, 'GFX 顶点与面包围盒不符')
        for stride in (12, 8):  # normals and texture coordinates
            count = integer()
            require(count in (0, n), 'GFX 顶点属性数量不符')
            take(count * stride)
        triangles = 0
        for _ in range(integer()):
            _, mode, _, length, count = struct.unpack('<5i', take(20))
            require(length == count and mode in (1, 4), 'GFX 索引格式异常')
            indices = struct.iter_unpack('<I', take(count * 4))
            require(all(i < n for (i,) in indices), 'GFX 索引越界')
            if mode == 4:
                require(count % 3 == 0, 'GFX 三角形索引数量异常')
                triangles += count // 3
        for _ in range(3):
            take(integer() * 12)
        take(8)
        require(triangles > 0, 'GFX 缺少三角形')
        return bounds, n, triangles

    version, materials = integer(), integer()
    require(version in (19, 21) and materials > 0, '未识别的 GFX 头')
    take(materials * (140 if version == 19 else 144))
    require(integer() == -1, 'GFX 材质表异常')
    groups = integer()
    require(groups in (1, 2), 'GFX 分组数异常')
    variants = []
    for group in range(groups):
        tag, box, bodies = block()
        require(tag == (1, 3)[group], 'GFX 分组类型异常')
        vertices = triangles = 0
        parts = []
        for _ in range(bodies):
            _, body, count = block()
            faces = []
            for _ in range(count):
                bounds, n, t = face()
                faces.extend((bounds[:3], bounds[3:]))
                vertices += n
                triangles += t
            require(_bounds(faces) == body, 'GFX 分体包围盒不符')
            parts.extend((body[:3], body[3:]))
        require(_bounds(parts) == box, 'GFX 整体包围盒不符')
        variants.append(
            dict(
                group=tag,
                bodies=bodies,
                vertices=vertices,
                triangles=triangles,
                aabb_mm=[box[:3], box[3:]],
                size_mm=[box[i + 3] - box[i] for i in range(3)],
            )
        )
    require(cursor == len(data), 'GFX 尾部未解析')
    return dict(gfx_version=version, **variants[0], additional=variants[1:])


def _geometry(z, objects, report):
    users = {}
    for obj in objects.values():
        if val(obj, 'Definition', 'DocID') == '-1':
            users.setdefault(val(obj, 'Definition', 'ID'), []).append(obj.get('ID'))
    available = set(z.namelist())
    for key, part in objects.items():
        if part.tag != 'PartDef':
            continue
        stream = val(part, 'GfxData', 'StreamID')
        if stream in ('', '-1'):
            report['missing'].append(f'@{key} GfxData')
            continue
        source = f'Streams/{stream}.GfxDataStream.gfx'
        require(source in available, '图形流缺失或重复 ' + source)
        available.remove(source)
        data = station.read(z, source, 32)
        report['geometry'].append(
            dict(
                definition=key,
                name=val(part, 'Name'),
                instances=users.get(key, []),
                source=source,
                sha256=sha256(data).hexdigest(),
                **_gfx(data),
            )
        )


def _cfg_rows(text, section):
    rows = {}
    for line in rapid._section(text, section):
        fields = {}
        for token in re.finditer(r'-(\w+)\s+(?:"([^"]*)"|(\S+))', line):
            key = token[1].lower()
            require(key not in fields, f'{section} 字段重复 {key}')
            fields[key] = token[2] if token[2] is not None else token[3]
        name = fields.get('name')
        require(name and name not in rows, f'{section} 名称缺失或重复 {name}')
        rows[name] = fields
    return rows


def _moc(z, path, mechanisms, missing):
    text = station.read(z, path, 4).decode('latin1')
    robots, arms = _cfg_rows(text, 'ROBOT'), _cfg_rows(text, 'ARM')
    seen = set()
    for mech in mechanisms:
        unit = mech['unit']
        if unit not in robots:
            missing.append(f'{path} ROBOT {unit}')
            continue
        row = robots[unit]
        model = row.get('use_robot_type')
        mech.update(robot_type=model, calibration_ref=row.get('use_robot_calib'), moc=path)
        # MOC ARM gives no axis type in these backups. Only the documented six-axis
        # families have a known interpretation without the external mechanism library.
        family = re.match(r'ROB\d+_(120|1200|2600|6700)_', model or '')
        if family and mech['model'].startswith('%ABBLIBRARY%/Robots/'):
            require(
                Path(mech['model']).stem.startswith('IRB' + family[1] + '_'), 'MOC.cfg 与 PIM 机型冲突'
            )
        angular = len(mech['joints']) == 6 and family
        for axis, index in enumerate(mech['joint_index']):
            name = row.get(f'use_joint_{axis}')
            require(name and name not in seen, f'{path} {unit} 关节引用缺失或重复')
            seen.add(name)
            arm = arms.get(name)
            joint = mech['joints'][index]
            joint.update(name=name, source=f'{path}#ARM/{name}')
            if angular:
                joint.update(type='revolute', unit='rad', type_basis='ROBOT.use_robot_type')
            if arm and {'lower_joint_bound', 'upper_joint_bound'} <= arm.keys():
                joint['limits'] = _limits(arm['lower_joint_bound'], arm['upper_joint_bound'])
            else:
                missing.append(f'{path} ARM {name} limits')


def _backup_tools(z, files, tasks, report):
    info = files.get('backinfo/backinfo.txt')
    if not info:
        report['missing'].append(next(iter(tasks.values()))['controller'] + ' backinfo.txt')
        return
    if 'syspar/sys.cfg' in files:
        text = station.read(z, files['syspar/sys.cfg'], 2).decode('latin1')
        config = _cfg_rows(text, 'CAB_TASKS')
        groups = _cfg_rows(text, 'MECHANICAL_UNIT_GROUP') if len(tasks) > 1 else {}
        for mech in tasks.values():
            row = config.get(mech['task'])
            require(row, 'SYS.cfg 缺少任务 ' + mech['task'])
            if groups:
                unit = groups.get(row.get('usemechanicalunitgroup'), {}).get('robot')
                require(unit == mech['unit'], 'SYS.cfg 与 PIM 的机械单元映射冲突')
    loaded = rapid._modules(station.read(z, info, 2).decode('latin1'), files, tasks)
    for task, paths in loaded.items():
        mech = tasks[task]
        symbols = set()
        for path in paths:
            source = files[path]
            text = station.read(z, source, 4).decode('latin1')
            text = re.sub(r'"[^"\r\n]*"|![^\r\n]*', ' ', text)
            for token in re.finditer(r'\b(?:PERS|VAR|CONST)\s+tooldata\b', text, re.I | re.ASCII):
                decl = rapid._DECL.match(text, token.start())
                require(decl, 'RAPID 工具声明损坏 ' + source)
                name = decl['name']
                require(name.lower() not in symbols, 'RAPID 工具重名 ' + name)
                symbols.add(name.lower())
                tcp = rapid._tool_frame(name, decl['storage'], decl['value'])
                report['tools'].append(
                    dict(
                        tcp,
                        source=source,
                        controller=mech['controller'],
                        task=mech['task'],
                        mechanism=mech['id'],
                        frame='flange',
                    )
                )
        if not symbols:
            report['missing'].append(mech['controller'] + '/' + mech['task'] + ' tooldata')


def _controllers(z, root, objects, mechanisms, report):
    tasks = {}
    for item in root.findall('Objects/IRC5ControllerRoot/MechUnitToTask/Element'):
        unit = val(item, 'Key', 'ID')
        task = objects.get(val(item, 'Value', 'ID'))
        require(unit not in tasks and task is not None and task.tag == 'RAPIDTask', '任务引用异常')
        tasks[unit] = task

    groups = {}
    for unit in root.findall('Objects/MechanicalUnit'):
        ctrl = objects.get(val(unit, 'Parent', 'ID'))
        mech = mechanisms.get(val(unit, 'Mechanism', 'ID'))
        require(
            ctrl is not None and ctrl.tag == 'IRC5Controller' and mech and 'unit' not in mech,
            '机械单元的控制器或机构引用异常',
        )
        label = val(ctrl, 'SystemPath').replace('\\', '/').split('/')[-1] or val(ctrl, 'Name')
        order = [int(v.get('Value')) for v in unit.findall('JointIndex/Integer')]
        require(
            sorted(order) == list(range(len(mech['joints'])))
            and len(order) == int(val(unit, 'NumJoints')),
            '机械单元与机构轴数或轴序不符',
        )
        task_node = tasks.get(unit.get('ID'))
        require(
            task_node is not None
            and val(task_node, 'Parent', 'ID') == val(ctrl, 'RAPIDData', 'ID')
            and unit.get('ID') in {e.get('ID') for e in ctrl.findall('MechanicalUnits/ObjectRef')},
            '控制器、任务或机械单元交叉引用异常',
        )
        task = val(task_node, 'Name')
        group = groups.setdefault(label.lower(), {})
        require(label and task and task.lower() not in group, '运动任务重复或缺失')
        mech.update(
            controller=label,
            task=task,
            unit=val(unit, 'Name'),
            joint_index=order,
            base_frame_m=station.matrix(unit, 'BaseFrame'),
        )
        group[task.lower()] = mech

    backups = {}
    for path in z.namelist():
        parts = path.lower().split('/', 2)
        if len(parts) == 3 and parts[0] == 'backups' and not path.endswith('/'):
            backups.setdefault(parts[1], {})[parts[2]] = path
    for label, group in groups.items():
        files = backups.get(label, {})
        if 'system.xml' in files:
            system = station.xml(station.read(z, files['system.xml'], 2))
            require((system.findtext('SystemName') or '').lower() == label, '备份控制器名称不符')
            versions = [v.get('version') for v in system.iter('Media') if v.get('name') == 'RobotWare']
            for mech in group.values():
                mech['robotware'] = versions
        if 'syspar/moc.cfg' in files:
            _moc(z, files['syspar/moc.cfg'], group.values(), report['missing'])
        else:
            report['missing'].append(label + ' MOC.cfg')
        _backup_tools(z, files, group, report)


def _inventory(z, report, outer=None):
    kind = 'Station' if outer is not None else 'ComponentLibrary'
    root, objects, digest = _pim(z, kind)
    history = root.findall('DocumentHistory/HistoryEntry')
    report.update(
        pim_sha256=digest,
        pim_version=root.get('Version'),
        save_version=root.get('SaveVersion'),
        guid=history[-1].get('GUID') if history else None,
    )
    if outer is None and 'MetaData.xml' in z.namelist():
        meta = station.xml(station.read(z, 'MetaData.xml', 1))
        report['metadata'] = {
            k: meta.findtext(k) for k in ('Title', 'Revision', 'Type') if meta.findtext(k)
        }
    st = station.pim(root)
    report['attachments'] = st['attachments']
    require(
        all(a['source'] in objects and a['target'] in objects for a in st['attachments']),
        '附着对象引用异常',
    )
    report['references'] = [
        dict(id=e.get('ID'), guid=e.get('GUID'), path=st['dependencies'][e.get('ID')])
        for e in root.findall('ReferencedDocuments/DocRef')
    ]
    require(len(report['references']) == len(st['dependencies']), '重复的外部文档 ID')
    for ref in report['references']:
        path = ref['path']
        if path.startswith('%ABBLIBRARY%/') and path.endswith('.rslib'):
            ref['asset'] = path.removeprefix('%ABBLIBRARY%/').removesuffix('.rslib')
    mechanisms = {}
    for item in st['objects']:
        if item['type'] not in (
            'MechanismInstance',
            'MechanismLinkInstance',
            'ComponentInstance',
            'Frame',
        ):
            continue
        node = objects[item['id']]
        doc, key = val(node, 'Definition', 'DocID'), val(node, 'Definition', 'ID')
        if item['type'] != 'Frame':
            require(key in objects if doc == '-1' else doc in st['dependencies'], '组件定义引用缺失')
        if item['type'] == 'MechanismLinkInstance':
            continue
        component = dict(
            id=item['id'],
            name=item['name'],
            model=item['model'],
            parent=item['parent'],
            world_m=item.get('world'),
            xyz_mm=item.get('xyz'),
            definition=key,
            document=doc,
        )
        if not component['world_m']:
            report['missing'].append('@' + item['id'] + ' world')
        else:
            require(
                all(math.isfinite(v) for row in component['world_m'] for v in row)
                and all(math.isfinite(v) for v in component['xyz_mm']),
                '世界坐标溢出',
            )
        if item['type'] == 'MechanismInstance':
            values = [_number(e.get('Value')) for e in node.findall('JointValues/Double')]
            require(len(values) == int(val(node, 'NumJoints')), '机构关节数与保存值不符')
            links = [e.get('ID') for e in node.findall('ChildInstances/ObjectRef')]
            require(
                len(set(links)) == len(links) == int(val(node, 'NumTransforms'))
                and all(
                    k in objects
                    and objects[k].tag == 'MechanismLinkInstance'
                    and val(objects[k], 'Parent', 'ID') == item['id']
                    for k in links
                ),
                '机构连杆引用异常',
            )
            component.update(
                source=report['pim'] + '#' + item['id'],
                calibration_frames=len(node.findall('CalibFrames/*')),
                joints=[
                    dict(index=i, value=v, type=None, unit=None, limits=None)
                    for i, v in enumerate(values)
                ],
                links=[
                    dict(
                        id=k,
                        name=val(objects[k], 'Name'),
                        local_m=station.matrix(objects[k]),
                        definition=val(objects[k], 'Definition', 'ID'),
                    )
                    for k in links
                ],
            )
            if doc == '-1':
                require(objects[key].tag == 'MechanismDef', '机构定义类型不符')
                _definition(objects[key], component, objects, report)
            if component['calibration_frames']:
                report['calibration_evidence'].append(
                    dict(
                        source=component['source'] + '/CalibFrames',
                        count=component['calibration_frames'],
                        verified=False,
                    )
                )
            mechanisms[item['id']] = component
            report['mechanisms'].append(component)
        else:
            report['components'].append(dict(component, type=item['type']))
    if outer is not None:
        _controllers(outer, root, objects, mechanisms, report)
    _geometry(z, objects, report)
    require(mechanisms or report['geometry'], '未找到设备机构或本地几何')
    for mech in mechanisms.values():
        if any(j['unit'] is None for j in mech['joints']):
            report['missing'].append('@' + mech['id'] + ' joint type/units')
        if mech['joints'] and 'kinematics' not in mech:
            report['missing'].append('@' + mech['id'] + ' kinematics')
        if any(j['limits'] is None for j in mech['joints']):
            report['missing'].append('@' + mech['id'] + ' joint limits')
    for path in st['dependencies'].values():
        report['missing'].append('external definition ' + path)
    for key in ('mechanisms', 'tools', 'geometry'):
        if not report[key]:
            report['missing'].append(key)


def extract(path):
    """Return a JSON-ready equipment inventory, raising ValueError on invalid input."""
    path = Path(path)
    ext = path.suffix.lower()
    require(ext in ('.rslib', '.rspag'), '设备文件需为 .rslib 或 .rspag')
    try:
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode), '设备输入需为普通文件，不接受符号链接')
        require(0 < info.st_size <= _MAX_INPUT, '设备文件为空或超过 96 MiB')
        with path.open('rb') as file:
            data = file.read(info.st_size + 1)
        require(len(data) == info.st_size and not path.is_symlink(), '设备文件在读取期间变化')
        report = dict(
            ok=True,
            source=path.name,
            format=ext[1:],
            sha256=sha256(data).hexdigest(),
            units=dict(transform='m', dh_length='m', angle='rad', xyz='mm', aabb='mm', quat='wxyz'),
            calibrated=False,
            calibration_evidence=[],
            missing=['verified calibration'],
            pim='PIM.xml',
            components=[],
            mechanisms=[],
            geometry=[],
            tools=[],
        )
        with ZipFile(BytesIO(data)) as z:
            stations = _check_zip(z)
            if ext == '.rslib':
                require(not stations, '库件含嵌套工作站')
                _inventory(z, report)
            else:
                require(len(stations) == 1 and 'PIM.xml' not in z.namelist(), '需要单站 .rspag')
                report['pim'] = stations[0] + '!PIM.xml'
                with ZipFile(BytesIO(station.read(z, stations[0], 96))) as sub:
                    require(not _check_zip(sub), '工作站嵌套异常')
                    _inventory(sub, report, z)
        return report
    except (
        OSError,
        BadZipFile,
        EOFError,
        zlib.error,
        ParseError,
        struct.error,
        LookupError,
        TypeError,
        RuntimeError,
        OverflowError,
    ) as exc:
        raise ValueError(f'读取设备文件 {path.name} 失败，{exc}') from exc
