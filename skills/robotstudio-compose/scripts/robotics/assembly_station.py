"""Read back the solids and kinematic tree written by the 6.08 assembly builder."""

import json
import math
import struct
import zlib
from io import BytesIO
from itertools import product
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

import numpy as np
import station
from planning import require
from station import val

from . import equipment
from .assembly import Assembly, matrix, pose, validate_shape


def _match(actual, expected, label, tol=1e-8):
    a, b = np.asarray(actual, dtype=float), np.asarray(expected, dtype=float)
    if a.shape != b.shape or not np.all(abs(a - b) <= tol):
        if a.shape == b.shape == (4, 4):
            a, b = np.round(pose(a), 10), np.round(pose(b), 10)
        raise ValueError(f'{label.strip()}不符，实读 {a.tolist()}，预期 {b.tolist()}')


def _rigid(m):
    pose(m)  # Also rejects non-finite, scaled, sheared or reflected coordinate frames.
    return m


def _one(node, tag):
    found = node.findall(tag)
    require(len(found) == 1, f'{node.tag} 的 {tag} 缺失或重复')
    return found[0]


def _transform(node, tag='Transform'):
    element = _one(node, tag)
    rows = [_one(element, 'Row' + key) for key in 'XYZT']
    require(len(element) == 4 and all(len(row) == 4 for row in rows), f'{tag} 矩阵维度异常')
    # PIM stores the three local axes and translation as rows, unlike assembly.matrix.
    return _rigid(np.array(station.matrix(element, '.')).T)


def _sab(data, count):
    """Decode the ACIS 28 binary record subset produced by CreateSolidBox/Cylinder."""
    stream = BytesIO(data)

    def take(n):
        raw = stream.read(n)
        require(len(raw) == n, 'SAB 记录截断')
        return raw

    def string():
        return take(take(1)[0])

    def real():
        (v,) = struct.unpack('<d', take(8))
        require(math.isfinite(v), 'SAB 非有限数')
        return v

    require(take(15) == b'ACIS BinaryFile', 'SAB 文件头不符')
    version, _, bodies, _ = struct.unpack('<4i', take(16))
    require(version == 2800 and bodies == count, 'SAB 版本或实体数量不符')
    for _ in range(3):
        require(take(1) == b'\x07', 'SAB 头字符串异常')
        string()
    units = []
    for _ in range(3):
        require(take(1) == b'\x06', 'SAB 头数值异常')
        units.append(real())
    require(units[0] == 1000 and take(2) == b'\x0a\x07', 'SAB 长度单位或头标识不符')
    string()

    # In this format entity names and attribute keys share a symbol table. Their
    # suffixes are respectively a binary int32 and a decimal string after '%'.
    symbols, rows, refs = {}, [], []
    names, fields = [], []
    end = b'\x0d\x10End-of-ACIS-data'
    while stream.tell() < len(data) - len(end):
        require(len(rows) < 128 * count and len(names) <= 4 and len(fields) <= 24, 'SAB 记录过多')
        tag = take(1)[0]
        if tag in (13, 14, 7):
            raw = string()
            if tag != 7:
                require(len(raw) >= 5 and raw[-5] == 37, 'SAB 实体类型异常')
                text, key = raw[:-5], int.from_bytes(raw[-4:], 'little')
            elif b'%' in raw:
                text, _, number = raw.rpartition(b'%')
                key = int(number)
            else:
                fields.append(raw.decode('ascii'))
                continue
            if text:
                require(key not in symbols, 'SAB 符号重定义')
                symbols[key] = text.decode('ascii')
            (fields if tag == 7 else names).append(symbols[key])
        elif tag in (4, 12, 21):
            (value,) = struct.unpack('<i', take(4))
            if tag == 12:
                refs.append(value)
            fields.append(value)
        elif tag in (10, 11):
            fields.append(tag == 10)
        elif tag == 6:
            fields.append(real())
        elif tag in (19, 20):
            fields.append(np.array([real(), real(), real()]))
        elif tag == 17:
            require(names and fields, 'SAB 空记录')
            rows.append(('-'.join(names), fields))
            names, fields = [], []
        else:
            raise ValueError(f'未识别的 SAB 记录标记 {tag}')
    require(not names and not fields and stream.read() == end, 'SAB 记录尾异常')
    require(all(-1 <= i < len(rows) for i in refs), 'SAB 引用越界')
    require(
        [i for i, (tag, _) in enumerate(rows) if tag == 'body'] == list(range(count)),
        'SAB 实体表异常',
    )
    return rows


def _boundary(record, index, radius):
    """Follow a planar face's boundary to the points actually used by its edges."""
    face = record(index, 'face')
    loop = record(face[5], 'loop')
    require(loop[4] == -1 and loop[6] == index, 'SAB 平面边界归属错误')
    points = {}
    cur = loop[5]
    count = 4 if radius is None else 1
    for _ in range(count):
        co = record(cur, 'coedge')
        mate = record(co[6], 'coedge')
        nxt = record(co[4], 'coedge')
        edge = record(co[7], 'edge')
        require(
            co[9] == face[5]
            and nxt[5] == mate[6] == cur
            and mate[7] == co[7]
            and mate[8] != co[8]
            and edge[8] in (cur, co[6])
            and not edge[10],
            'SAB 平面边引用异常',
        )
        start, end = (edge[6], edge[4]) if co[8] else (edge[4], edge[6])
        require(end == record(nxt[7], 'edge')[6 if nxt[8] else 4], 'SAB 边界不连续')
        for vertex in (start, end):
            point = record(vertex, 'vertex')[5]
            points[point] = record(point, 'point')[4]
            if radius is None:
                curve = record(edge[9], 'straight-curve')
                t = edge[5] if vertex == edge[4] else edge[7]
                _match(curve[4] + t * curve[5], points[point], 'SAB 直线端点')
        if radius is not None:
            ellipse = record(edge[9], 'ellipse-curve')
            plane = record(face[8], 'plane-surface')
            _match(ellipse[4:7], [plane[4], plane[5], radius], 'SAB 圆周中心、法向与半径')
            _match([edge[5], edge[7], ellipse[7]], [0, math.tau, 1], 'SAB 圆周参数')
        cur = co[4]
    require(cur == loop[5] and len(points) == count, 'SAB 边界未闭合或顶点数异常')
    return points


def _solid(rows, index):
    def record(i, tag):
        require(0 <= i < len(rows) and rows[i][0] == tag, f'SAB {tag} 引用异常')
        return rows[i][1]

    body = record(index, 'body')
    attrs = {}
    prev, cur = -1, body[0]
    while cur != -1:
        require(0 <= cur < len(rows), 'SAB 实体属性引用越界')
        kind, row = rows[cur]
        require(
            kind.endswith('-name_attrib-gen-attrib') and row[3] == prev and row[4] == index,
            'SAB 实体属性归属异常',
        )
        key, value = row[6:8]
        require(key not in attrs or (key == 'NameOfBody' and value == attrs[key]), 'SAB 基本体属性冲突')
        attrs[key] = value
        prev, cur = cur, row[2]

    kind = {1: 'box', 2: 'cylinder'}[attrs['abb_primitive_type']]
    size = attrs['abb_primitive_size']
    require(size.shape == (3,) and min(size) > 0, 'SAB 基本体尺寸无效')
    correction = np.eye(4)
    if body[7] != -1:
        tr = record(body[7], 'transform')
        require(tr[6] == 1 and not any(tr[8:]), 'SAB 实体有额外缩放、错切或镜像')
        correction[:3, :] = np.array(tr[2:6]).T
        _rigid(correction)

    lump = record(body[5], 'lump')
    shell = record(lump[5], 'shell')
    require(
        body[6] == lump[4] == shell[4] == -1 and lump[6] == index and shell[8] == body[5],
        'SAB 实体、块和壳引用不符',
    )
    surfaces = []
    cur = shell[6]
    while cur != -1:
        face = record(cur, 'face')
        require(len(surfaces) < 6 and face[6] == lump[5], 'SAB 面数量或归属异常')
        tag = 'cone-surface' if kind == 'cylinder' and not surfaces else 'plane-surface'
        surfaces.append((cur, record(face[8], tag)))
        cur = face[4]

    # ABB's first surface is the +Z plane of a box or the circular side of a
    # cylinder. Its parameter direction distinguishes rotations even for a cube.
    top = surfaces[0][1]
    origin, z, x = top[4:7]
    if kind == 'box':
        center = origin - z * size[2] / 2
        planes = surfaces
        corners = np.array(list(product((-0.5, 0.5), repeat=3))) * size
        expected = {(i, sign) for i in range(3) for sign in (-1, 1)}
    else:
        require(size[0] == size[1] and top[7] == 1 and top[10:12] == [0, 1], 'SAB 圆柱侧面异常')
        _match(top[12], size[0], 'SAB 圆柱半径')
        center, x = origin, x / size[0]
        planes = surfaces[1:]
        corners = np.array([[1, 0, -0.5], [1, 0, 0.5]]) * size
        expected = {(2, -1), (2, 1)}
    local = np.eye(4)
    local[:3, :] = np.array([x, np.cross(z, x), z, center]).T
    _rigid(local)
    rot = local[:3, :3]
    point_ids = set()
    for face_id, plane in planes:
        direction = rot.T @ plane[5]
        axis = int(np.argmax(abs(direction)))
        offset = rot.T @ (plane[4] - center)
        sign = 1 if offset[axis] > 0 else -1
        require((axis, sign) in expected, 'SAB 平面重复或归属不符')
        expected.remove((axis, sign))
        normal = -direction if record(face_id, 'face')[9] else direction
        _match(normal, np.eye(3)[axis] * sign, 'SAB 面法线')
        _match(offset, np.eye(3)[axis] * sign * size[axis] / 2, 'SAB 面位置与尺寸')
        points = _boundary(record, face_id, None if kind == 'box' else top[6])
        point_ids.update(points)
        projected = (np.array(list(points.values())) - center) @ rot
        for corner in corners[corners[:, axis] * sign > 0]:
            require(np.any(np.max(abs(projected - corner), axis=1) <= 1e-8), 'SAB 面顶点与尺寸不符')
    require(not expected, 'SAB 基本体缺面')
    require(len(point_ids) == len(corners), 'SAB 实体顶点引用不符')
    half = (
        abs(rot) @ size / 2
        if kind == 'box'
        else np.linalg.norm(rot[:, :2], axis=1) * size[0] + abs(z) * size[2] / 2
    )
    for item in (body, lump, shell):
        _match(item[-2:], [center - half, center + half], 'SAB 实体包围盒')
    dimensions = size if kind == 'box' else size[[0, 2]]
    return (
        attrs['PersistentGfxID'],
        attrs['NameOfBody'],
        kind,
        dimensions,
        correction @ local,
        point_ids,
    )


def _meshes(data):
    # equipment._gfx validates all block boundaries, indices and nested AABBs.
    # Keep the per-body vertices as well, since one part can own many solids.
    info = equipment._gfx(data)
    version, materials = struct.unpack_from('<ii', data)
    cursor = 16 + materials * (140 if version == 19 else 144)

    def integer():
        nonlocal cursor
        (value,) = struct.unpack_from('<i', data, cursor)
        cursor += 4
        return value

    for group in [info, *info['additional']]:
        cursor += 32
        bodies = {}
        for _ in range(group['bodies']):
            key = integer()
            require(key not in bodies, 'GFX 实体编号重复')
            cursor += 24
            vertices = []
            for _ in range(integer()):
                cursor += 40
                n = integer()
                vertices.append(np.frombuffer(data, '<f4', 3 * n, cursor).reshape(n, 3))
                cursor += 12 * n
                for stride in (12, 8):
                    length = integer()
                    cursor += stride * length
                for _ in range(integer()):
                    cursor += 16
                    length = integer()
                    cursor += 4 * length
                for _ in range(3):
                    length = integer()
                    cursor += 12 * length
                cursor += 8
            bodies[key] = np.vstack(vertices).astype(float) / 1000
        yield bodies


def _check_vertices(vertices, kind, size, local):
    xyz = (vertices - local[:3, 3]) @ local[:3, :3]
    tol = max(1e-7, float(np.max(abs(vertices))) * 2e-7)  # millimetre float32 mesh
    if kind == 'box':
        require(
            np.max(abs(abs(xyz) - size / 2)) <= tol and len(set(map(tuple, np.sign(xyz)))) == 8,
            'GFX 箱体角点与 SAB 不符',
        )
    else:
        radial = np.linalg.norm(xyz[:, :2], axis=1)
        require(
            np.max(abs(radial - size[0])) <= tol
            and np.max(abs(abs(xyz[:, 2]) - size[1] / 2)) <= tol
            and xyz[:, 2].min() < 0 < xyz[:, 2].max(),
            'GFX 圆柱顶点与 SAB 不符',
        )


def _solids(z, part, expected, placement, used):
    def read(tag, stream, suffix):
        node = _one(part, tag)
        key = node.get('StreamID')
        path = f'Streams/{key}.{stream}.{suffix}'
        require(node.get('StreamType') == stream and path not in used, f'几何流类型异常或被复用 {path}')
        used.add(path)
        return station.read(z, path, 32)

    if not expected and all(
        val(part, field, 'StreamID') in ('', '-1') for field in ('GeoPart', 'GfxData')
    ):
        return []
    rows = _sab(read('GeoPart', 'GeoDataStream', 'sab'), len(expected))
    meshes = list(_meshes(read('GfxData', 'GfxDataStream', 'gfx')))
    result, points, seen = [], set(), set()
    for index in range(len(expected)):
        key, name, kind, size, local, point_ids = _solid(rows, index)
        require(points.isdisjoint(point_ids), 'SAB 实体间共用顶点')
        points.update(point_ids)
        require(name in expected and name not in seen, f'SAB 实体缺失、重复或归属错误 {name}')
        seen.add(name)
        shape, target = expected[name]
        require(kind == shape['kind'], f'{name} 基本体类型不符')
        _match(size, shape['size'], f'{name} 实体尺寸')
        world = placement @ local
        _match(world, target, f'{name} 实体世界位姿')
        for mesh in meshes:
            require(key in mesh, f'{name} GFX 实体缺失')
            _check_vertices(mesh.pop(key), kind, size, local)
        result.append(
            {
                'name': name,
                'kind': kind,
                'size': size.tolist(),
                'pose': pose(world),
                'world': world.tolist(),
            }
        )
    require(not any(meshes), '多余的 GFX 实体')
    require(len(points) == sum(tag == 'point' for tag, _ in rows), 'SAB 存在未绑定顶点')
    return result


def _named(nodes, names, label):
    result = {val(node, 'Name'): node for node in nodes}
    require(
        len(result) == len(nodes) and set(result) == set(names),
        f'{label} 集合不符或重名，实读 {list(result)}，预期 {list(names)}',
    )
    return result


def _refs(node, tag, children):
    refs = _one(node, tag)
    require(all(ref.tag == 'ObjectRef' for ref in refs), f'{tag} 对象引用类型不符')
    ids = [child.get('ID') for child in refs]
    require(
        len(ids) == len(children)
        and set(ids) == {child.get('ID') for child in children}
        and all(val(child, 'Parent', 'ID') == node.get('ID') for child in children),
        f'{node.tag} 的 {tag} 引用集合或父级异常',
    )
    return ids


def _empty(node, *tags):
    for tag in tags:
        field = _one(node, tag)
        require(not len(field) and not field.get('Value'), f'{node.tag} 存在额外的 {tag}')


def _scene(root, objects, name):
    def single(tag):
        return _one(root, 'Objects/' + tag)

    _empty(root, 'ReferencedDocuments')
    st, base = single('Station'), single('AssemblyRoot')
    mech, model = single('MechanismInstance'), single('MechanismDef')
    kin = single('ForwardKinematicsDH')
    process, code = single('SmartComponentInstance'), single('SmartComponentDef')
    obstacles = root.findall('Objects/ComponentInstance')
    parts = root.findall('Objects/PartDef')
    links = root.findall('Objects/MechanismLinkInstance')
    frames = root.findall('Objects/Frame')
    instances = [mech, process, *obstacles]
    definitions = [model, code, *parts]
    scene = {base, *instances, *definitions, kin, *links, *frames}
    for node in objects.values():
        require(
            str(int(node.get('ID'))) == node.get('ID') and int(node.get('ID')) > 0,
            'PIM 对象编号异常',
        )
        if node.tag.endswith(('Instance', 'Def')) or node.find('Transform') is not None:
            require(node in scene, f'额外的站内对象 {node.tag} @{node.get("ID")}')
    for node in [st, *scene]:
        require(len({c.tag for c in node}) == len(node), f'{node.tag} 有重复字段')
        require(all(e.get('DocID', '-1') == '-1' for e in node.iter()), f'{node.tag} 外部引用')
        require(val(node, 'UIVisible') == 'true', f'{node.tag} 在站中被隐藏')
    require(
        val(st, 'Name') == val(mech, 'Name') == val(model, 'ModelName') == name,
        '站名或机构模型名不符',
    )
    require(
        val(st, 'AssemblyRootRef', 'ID') == base.get('ID')
        and val(base, 'Definition', 'ID') == '-1'
        and val(base, 'Parent', 'ID') == st.get('ID'),
        '装配根引用异常',
    )
    _match(_transform(base), np.eye(4), '装配根位姿')
    require(
        val(base, 'ComponentType') == 'AssemblyRoot'
        and val(mech, 'ComponentType') == 'Mechanism'
        and val(process, 'ComponentType') == 'SmartComponent',
        '机构或装配组件类型不符',
    )
    _empty(base, 'Attachments', 'BidirectionalAttachments', 'PhysicsConstraints')
    _refs(base, 'Instances', instances)
    _refs(base, 'Definitions', definitions)
    ids = _refs(mech, 'ChildInstances', links)
    require(
        val(mech, 'Definition', 'ID') == model.get('ID')
        and val(model, 'ForwardKinematics', 'ID') == kin.get('ID')
        and val(kin, 'Parent', 'ID') == model.get('ID'),
        '机构定义或运动学引用不符',
    )
    require(
        val(process, 'Name') == 'RSQ_Process' and val(process, 'Definition', 'ID') == code.get('ID'),
        '站内驱动组件引用异常',
    )
    require(
        val(model, 'MechanismType') == '5' and val(model, 'UsingCustomFwdKin') == 'false',
        '机构类型异常',
    )
    _match(_transform(model, 'ModelBaseFrame'), np.eye(4), '模型基座偏置')
    _empty(model, 'FwdKinInitData', 'KinematicsCLSID', 'ModelToolData')
    _empty(mech, 'CalibFrames', 'CalibFrameKnownValid', 'JointLimitsMatrix', 'JointLimitsVector')
    _empty(
        kin,
        'JointZeroPosition',
        'JointDependencyFuncs',
        'UserDefinedKinBaseFrame',
        'PolynomialLimits',
    )
    for node in [base, *instances, *links]:
        require(
            val(node, 'Detectable') == 'true'
            and not val(node, 'Source')
            and val(node, 'ClipPlane', 'ID') == '-1'
            and val(node, 'PhysicsMotionControl') == '0',
            f'{val(node, "Name")} 检测、来源或运动控制异常',
        )
    for node in [*links, *obstacles, process]:
        _empty(node, 'ChildInstances')
    for node in [base, *instances]:
        _empty(node, 'AttachmentPoints')
    for node in [*links, *obstacles]:
        _empty(node, 'Skeleton')
        expected_type = 'Part' if node.tag == 'ComponentInstance' else 'PartMechanismLink'
        require(
            val(node, 'ComponentType') == expected_type
            and len(_one(node, 'PhysicsGeometry')) == 1
            and val(node, 'PhysicsGeometry/UseOriginal') == 'false',
            '零件类型或物理几何覆盖异常',
        )
    part_ids = [val(node, 'Definition', 'ID') for node in [*links, *obstacles]]
    require(
        len(part_ids) == len(parts) and set(part_ids) == {p.get('ID') for p in parts},
        'PartDef 引用缺失、被复用或有多余零件',
    )
    return mech, model, kin, [objects[k] for k in ids], obstacles, frames


def _joints(mech, model, kin, links, active, owner, zero):
    n = len(active)
    require(
        int(val(mech, 'NumJoints')) == int(val(kin, 'NumJoints')) == n
        and int(val(mech, 'NumTransforms')) == len(links) == n + 1,
        '机构轴数或刚体数不符',
    )
    require(
        [int(e.get('Value')) for e in _one(model, 'JointMask')] == [1] * n + [0] * max(0, 6 - n),
        '机构关节掩码不符',
    )
    axes = [{'index': i, 'type': None} for i in range(n)]
    missing = []
    tree = equipment._kinematics(kin, {'joints': axes, 'links': links}, missing)
    require(not missing and not tree['coupled_limits'], '关节限位缺失或含耦合')
    _match([j['dependency'] for j in tree['joints']], np.eye(n), '关节依赖')
    pending = [
        (i, 'base', _rigid(np.array(m).T)) for i, m in zip(tree['base_joints'], tree['base_frames_m'])
    ]
    seen = set()
    while pending:
        i, parent, start = pending.pop()
        params = tree['joints'][i]['dh']
        indices = {p['link'] for p in params if p['link'] >= 0}
        require(len(indices) == 1, 'DH 关节未对应唯一刚体')
        part = links[indices.pop()]
        name = val(part, 'Name')
        require(name in active and name not in seen, f'DH 刚体引用错误 {name}')
        seen.add(name)
        link, axis = active[name], axes[i]
        require(
            owner[link['parent']] == parent and link['joint'] == axis['type'],
            f'{name} 父关节或类型不符',
        )
        _match(axis['limits'], link['limits'], name + ' 关节限位')
        correction = _transform(part, 'CorrectionTransform')
        for p in params:
            # RobotStudio's modified DH frame advances along/about X, then Z.
            frame = start @ matrix([p['length_m'], 0, 0, p['twist_rad'], 0, 0])
            frame = frame @ matrix([0, 0, p['offset_m'], 0, 0, p['rotation_rad']])
            _match(frame @ correction, np.eye(4), name + ' DH 零位修正')
            direction, point = frame[:3, 2], frame[:3, 3]
            _match(direction, zero[name][:3, :3] @ link['axis'], name + ' 关节轴方向')
            _match(np.cross(point - zero[name][:3, 3], direction), np.zeros(3), name + ' 关节轴线')
            axis.update(name=name, parent=parent, point=point.tolist(), axis=direction.tolist())
            if p['next_joint'] >= 0:
                pending.append((p['next_joint'], name, frame))
    home = [active[a['name']]['home'] for a in axes]
    for node, key in ((mech, 'JointValues'), (mech, 'HomePos'), (model, 'HomePos')):
        values = [float(v.get('Value')) for v in _one(node, key)]
        _match(values, [0] * n if node is model else home, node.tag + ' ' + key)
        if key == 'JointValues':
            for axis, q in zip(axes, values):
                axis['value'] = q
    return axes


def _flanges(model, frames, links, tools, owner, zero, base, home):
    flanges = _named(model.findall('Flanges/Element'), tools, '机构法兰')
    by_name = _named(frames, tools, '法兰坐标系')
    result = []
    for part in links:
        _refs(
            part,
            'AttachmentPoints',
            [by_name[k] for k, t in tools.items() if owner[t['link']] == val(part, 'Name')],
        )
    for name, flange in flanges.items():
        i = int(val(flange, 'LinkIndex'))
        tool = tools[name]
        require(
            0 <= i < len(links) and val(links[i], 'Name') == owner[tool['link']],
            f'{name} 法兰归属不符',
        )
        offset = _transform(flange, 'OffsetTransform')
        _match(offset, zero[tool['link']] @ matrix(tool['pose']), name + ' 法兰偏置')
        _match(_transform(by_name[name]), offset, name + ' 法兰坐标系')
        world = base @ _transform(links[i]) @ offset
        _match(world, home[name], name + ' 法兰世界位姿')
        result.append({'name': name, 'link': val(links[i], 'Name'), 'world': world.tolist()})
    return result


def _verify(z, recipe):
    root, objects, digest = equipment._pim(z, 'Station')
    mech, model, kin, links, obstacles, frames = _scene(root, objects, recipe['name'])
    assembly = Assembly(recipe['assembly'])
    require(recipe['names'] == assembly.names, '配方轴序异常')
    home, tools = assembly.fk(assembly.home)
    base = _transform(mech)
    _match(base, home['base'], '机构基座世界位姿')
    zero, owner = {'base': np.eye(4)}, {'base': 'base'}
    active = {}
    expected = {key: {} for key in ['base', *assembly.names]}
    for link in assembly.spec['links']:
        key, parent = link['id'], link['parent']
        zero[key] = zero[parent] @ matrix(link['origin'])
        if link['joint'] != 'fixed':
            active[key] = link
        owner[key] = key if key in active else owner[parent]
        for i, shape in enumerate(link['shapes'], 1):
            expected[owner[key]][f'{key}_{i}'] = shape, home[key] @ matrix(shape['pose'])
    calibrated = set()
    for attr in mech.findall('Attributes/Attribute'):
        key = val(attr, 'Key')
        if key.startswith('RSQ_Link_'):
            name = key[len('RSQ_Link_') :]
            require(name in zero and name not in calibrated, f'{key} 标定重复或多余')
            _match(json.loads(val(attr, 'Value/String')), zero[name].flatten(), key + ' 零位标定')
            calibrated.add(name)
    require(calibrated == set(zero), '连杆零位标定缺失')

    used = set()
    planned = {f'RSQ_Obstacle_{i}': validate_shape(s) for i, s in enumerate(recipe['obstacles'], 1)}
    static = _named(obstacles, planned, '静态障碍物')
    measured = []
    for name, shape in planned.items():
        node = static[name]
        part = objects[val(node, 'Definition', 'ID')]
        try:
            (solid,) = _solids(z, part, {'': (shape, matrix(shape['pose']))}, _transform(node), used)
        except ValueError as exc:
            raise ValueError(f'{name} 障碍物 {exc}') from exc
        measured.append(dict(solid, name=name, instance=node.get('ID'), definition=part.get('ID')))

    parts = _named(links, expected, '机构刚体')
    _match(_transform(parts['base'], 'CorrectionTransform'), np.eye(4), '固定基座修正')
    bodies = []
    for name, node in parts.items():
        part = objects[val(node, 'Definition', 'ID')]
        require(val(part, 'Name') == name, f'{name} 零件定义名称不符')
        world = base @ _transform(node)
        _match(world @ zero[name], home[name], name + ' 刚体初始位姿')
        try:
            solids = _solids(z, part, expected[name], world, used)
        except ValueError as exc:
            raise ValueError(f'{name} 零件 {exc}') from exc
        bodies.append(
            {
                'name': name,
                'instance': node.get('ID'),
                'definition': part.get('ID'),
                'world': world.tolist(),
                'solids': solids,
            }
        )
    require(
        used == {path for path in z.namelist() if path.lower().endswith(('.sab', '.gfx'))},
        '站中存在未绑定几何流',
    )
    joints = _joints(mech, model, kin, links, active, owner, zero)
    flanges = _flanges(model, frames, links, assembly.spec['tools'], owner, zero, base, tools)
    return {
        'ok': True,
        'pim_sha256': digest,
        'base': base.tolist(),
        'obstacles': measured,
        'links': bodies,
        'joints': joints,
        'flanges': flanges,
    }


def verify_geometry(package: Path, recipe: dict) -> dict:
    """Verify a single assembly Pack & Go against the caller's independently compiled recipe."""
    try:
        with ZipFile(package) as outer:
            stations = equipment._check_zip(outer)
            require(
                stations == [f'Stations/{recipe["name"]}.rsstn'] and 'PIM.xml' not in outer.namelist(),
                '需匹配规划的单站 .rspag',
            )
            with ZipFile(BytesIO(station.read(outer, stations[0], 96))) as inner:
                require(not equipment._check_zip(inner), '工作站嵌套异常')
                with np.errstate(over='raise', invalid='raise', divide='raise'):
                    return _verify(inner, recipe)
    except (
        OSError,
        BadZipFile,
        EOFError,
        zlib.error,
        ParseError,
        struct.error,
        LookupError,
        AttributeError,
        TypeError,
        RuntimeError,
        ArithmeticError,
    ) as exc:
        raise ValueError(f'原生站几何读取失败，{exc}') from exc
