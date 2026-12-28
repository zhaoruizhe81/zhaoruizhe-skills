"""Offline, allowlisted edits to a copy of one RobotStudio station."""
from contextlib import contextmanager
from copy import copy
import hashlib
from io import BytesIO
import math
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from xml.parsers import expat
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from compile_plan import digest
from planning import load, require
import station


def _request(path):
    request = load(path)
    require(isinstance(request, dict) and set(request) == {'source_sha256', 'poses'},
            '补丁仅接受 source_sha256 和 poses')
    sha, poses = request['source_sha256'], request['poses']
    require(isinstance(sha, str) and re.fullmatch('[0-9a-f]{64}', sha), 'source_sha256 需为 64 位小写十六进制')
    require(isinstance(poses, list) and poses, 'poses 须为非空数组')
    seen = set()
    for op in poses:
        require(isinstance(op, dict) and {'id', 'frame'} <= set(op) <=
                {'id', 'uid', 'role', 'frame', 'xyz_mm', 'yaw_deg'}, 'poses 字段缺失或未知')
        require(isinstance(op['id'], str) and re.fullmatch('@?[1-9][0-9]*', op['id']), 'id 应为 PIM 字符串 ID')
        key = op['id'] = op['id'].removeprefix('@')
        require(key not in seen, '重复目标 @'+key)
        seen.add(key)
        if 'uid' in op:
            require(isinstance(op['uid'], str) and op['uid'].strip(), 'uid 不能为空')
        require(op['frame'] in ('parent', 'world'), 'frame 应为 parent 或 world')
        require(op.get('role', 'unknown') in ('visual', 'unknown', 'base', 'tool', 'surface', 'workpiece'), '未知 role')
        require('xyz_mm' in op or 'yaw_deg' in op, '至少指定 xyz_mm 或 yaw_deg')
        xyz = op.get('xyz_mm', [0, 0, 0])
        require(isinstance(xyz, list) and len(xyz) == 3 and all(type(v) in (int, float) and math.isfinite(v)
                for v in [*xyz, op.get('yaw_deg', 0)]), '位置需三个有限数，偏航需有限数')
    return sha, poses


def _scan(z):
    names = station.scan(z)
    paths = [name.replace('\\', '/').rstrip('/').casefold() for name in names]
    require(len(paths) == len(set(paths)) and all(part and not part.endswith((' ', '.'))
            for path in paths for part in path.split('/')), 'ZIP 路径含歧义')
    for info in z.infolist():
        require(info.orig_filename == info.filename and not info.flag_bits & 1 and
                (info.external_attr >> 16) & 0o170000 != 0o120000, 'ZIP 成员不支持 '+info.filename)
    return [name for name in names if name.lower().endswith('.rsstn')]


@contextmanager
def _open(source):
    with ZipFile(source) as outer:
        stations = _scan(outer)
        if source.suffix.lower() == '.rsstn':
            require(not stations and 'PIM.xml' in outer.namelist(), '需要单站 .rsstn')
            yield None, None, outer
        else:
            require(len(stations) == 1 and 'PIM.xml' not in outer.namelist(), '需要仅含一个 .rsstn 的 .rspag')
            name = stations[0]
            with ZipFile(BytesIO(station.read(outer, name, 96))) as inner:
                require(not _scan(inner) and 'PIM.xml' in inner.namelist(), '嵌套站结构不明确')
                yield outer, name, inner


def _copy(z, dest, name, data):
    with ZipFile(dest, 'w') as output:
        output.comment = z.comment
        for item in z.infolist():
            entry = copy(item)
            if item.filename == name:
                output.writestr(entry, data)
            else:
                with z.open(item) as src, output.open(entry, 'w') as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
            # zipfile supplies default Unix permissions for an all-zero ABB attribute.
            entry.external_attr = item.external_attr


def _write(archives, dest, pim):
    outer, name, inner = archives
    if outer is None:
        _copy(inner, dest, 'PIM.xml', pim)
    else:
        nested = BytesIO()
        _copy(inner, nested, 'PIM.xml', pim)
        _copy(outer, dest, name, nested.getvalue())


def _verify_members(old, new, changed):
    require(old.namelist() == new.namelist() and old.comment == new.comment, 'ZIP 成员、顺序或注释变化')
    for a, b in zip(old.infolist(), new.infolist()):
        fields = ('date_time', 'compress_type', 'comment', 'extra', 'internal_attr', 'external_attr', 'create_system')
        require(all(getattr(a, k) == getattr(b, k) for k in fields), '成员元数据变化 '+a.filename)
        if a.filename != changed:
            with old.open(a) as src, new.open(b) as dst:
                for chunk in iter(lambda: src.read(1024 * 1024), b''):
                    require(chunk == dst.read(len(chunk)), '越界修改成员 '+a.filename)
                require(not dst.read(1), '成员长度变化 '+a.filename)
    return len(old.infolist()) - 1


def _rigid(obj):
    require(len(obj.findall('Transform')) == 1, '变换缺失或重复 @'+obj.get('ID'))
    for axis in 'XYZT':
        rows = obj.findall('Transform/Row'+axis)
        require(len(rows) == 1 and all(len(rows[0].findall(col)) == 1 for col in 'XYZW'), '矩阵行列缺失或重复')
    m = station.matrix(obj)
    require([r[3] for r in m] == [0, 0, 0, 1], '非仿射变换')
    for i in range(3):
        for j in range(3):
            require(abs(sum(m[i][k]*m[j][k] for k in range(3)) - (i == j)) < 1e-10, '存在缩放或剪切')
    (x, y, z, _), (a, b, c, _), (u, v, w, _) = m[:3]
    det = x*(b*w-c*v) + y*(c*u-a*w) + z*(a*v-b*u)
    require(det > 0, '镜像变换')
    return m


def _parent(objects, obj, refs):
    identity = [[int(i == j) for j in range(4)] for i in range(4)]
    parent = identity
    seen = {obj.get('ID')}
    while True:
        links = obj.findall('Parent')
        require(len(links) == 1 and links[0].get('DocID', '-1') == '-1', '父级缺失、重复或跨文档')
        key = links[0].get('ID')
        if key in ('0', '-1'):
            require(not any(e.tag == 'AssemblyRoot' for e in objects.values()), '父链脱离装配根')
            return parent
        require(key in objects and key not in seen and len(seen) < 100, '父级缺失、循环或过深 '+str(key))
        seen.add(key)
        obj = objects[key]
        refs.append(dict(id=key, type=obj.tag, name=station.val(obj, 'Name')))
        if obj.tag in ('AssemblyRoot', 'Station'):
            require(obj.find('Transform') is None or _rigid(obj) == identity, '非单位根变换')
            if obj.tag == 'AssemblyRoot' and obj.find('Parent') is not None:
                owner = objects.get(station.val(obj, 'Parent', 'ID'))
                require(owner is not None and owner.tag == 'Station' and
                        station.val(obj, 'Parent', 'DocID', '-1') == '-1' and
                        station.val(owner, 'AssemblyRootRef', 'ID', key) == key, '装配根所属站不明')
            return parent
        parent = station.product(parent, _rigid(obj))


def _pose(m):
    x, y = m[0][:2]
    xyz = [v * 1000 for v in m[3][:3]]
    require(all(math.isfinite(v) for v in xyz), '坐标溢出')
    return dict(xyz_mm=xyz, yaw_deg=math.degrees(math.atan2(y, x)) if math.hypot(x, y) > 1e-10 else None)


def _move(op, local, parent):
    # PIM uses row vectors. Convert only the requested rows back to the parent frame.
    world = op['frame'] == 'world'
    start = station.product(local, parent) if world else local
    after = [row[:] for row in local]

    def assign(i, vector):
        for j in range(3):
            value = sum(vector[k]*parent[j][k] for k in range(3)) if world else vector[j]
            if abs(value - local[i][j]) > 1e-14:
                after[i][j] = value

    if 'xyz_mm' in op:
        assign(3, [v/1000 - (parent[3][j] if world else 0) for j, v in enumerate(op['xyz_mm'])])
    if 'yaw_deg' in op:
        yaw = _pose(start)['yaw_deg']
        require(yaw is not None, '前向轴垂直，偏航未定义')
        delta = math.radians(math.remainder(op['yaw_deg'], 360) - yaw)
        c, s = math.cos(delta), math.sin(delta)
        for i, (x, y, z, _) in enumerate(start[:3]):
            assign(i, [x*c-y*s, x*s+y*c, z])
    result = _pose(station.product(after, parent) if world else after)
    if 'xyz_mm' in op:
        require(math.dist(result['xyz_mm'], op['xyz_mm']) < 1e-6, '位置换算误差过大')
    if 'yaw_deg' in op:
        require(result['yaw_deg'] is not None and abs(math.remainder(
            result['yaw_deg'] - math.remainder(op['yaw_deg'], 360), 360)) < 1e-7, '朝向换算误差过大')
    return after


_REFERENCE = re.compile('ref|object|target|source|link', re.I)


def _links(objects, obj, ancestor=False):
    """Distinguish structural membership from other references, including unknown owners."""
    key = obj.get('ID')
    parent = objects.get(station.val(obj, 'Parent', 'ID'))
    allowed = set()
    if parent is not None and (parent.find('Instances') is not None or parent.find('ChildInstances') is not None):
        allowed = {e for e in parent.findall('Instances/ObjectRef') + parent.findall('ChildInstances/ObjectRef')
                   if e.get('ID') == key and e.get('DocID', '-1') == '-1'}
        if len(allowed) != 1:
            yield f'@{key} 与父装配清单不一致'
    aliases = {station.val(obj, field).casefold() for field in ('Name', 'UniqueId')} - {''}
    for oid, other in objects.items():
        skip = {other.find('Name'), other.find('UniqueId')}
        if ancestor:
            skip.add(other.find('Parent'))
        for field in other.iter():
            if field in allowed or field in skip:
                continue
            if field.text and _REFERENCE.search(field.tag) and field.text.strip().casefold() in aliases | {key, '@'+key}:
                yield f'@{oid} {other.tag}/{field.tag}'
            for attr, value in field.attrib.items():
                if attr == 'DocID' or (field is other and attr == 'ID'):
                    continue
                value = value.strip()
                ref = attr.lower().endswith('id') or _REFERENCE.search(attr) or _REFERENCE.search(field.tag)
                if (ref and value in (key, '@'+key)) or value.casefold() in aliases:
                    yield f'@{oid} {other.tag}/{field.tag}.{attr}'


def _programs(archives, objects, poses):
    # A literal name hit warrants review. World points encoded as numbers need
    # independent process knowledge, hence the explicit visual-only declaration.
    names = []
    hits = {op['id']: [] for op in poses}
    patterns = {}
    for key in hits.keys() & objects.keys():
        values = [station.val(objects[key], k) for k in ('Name', 'UniqueId')]
        tokens = {re.escape(v.encode('utf-8')) for v in values if v}
        if tokens:
            patterns[key] = re.compile(rb'(?<!\w)(?:'+b'|'.join(tokens)+rb')(?!\w)', re.I)
    for archive in archives:
        if archive is None:
            continue
        for name in archive.namelist():
            if name.lower().endswith(('.mod', '.sys', '.modx', '.sysx', 'eio.cfg')):
                names.append(name)
                data = station.read(archive, name).replace(b'\0', b'')
                for key, pattern in patterns.items():
                    if pattern.search(data):
                        hits[key].append(name)
    return names, hits


def _dynamic(obj):
    return (station.val(obj, 'PhysicsMotionControl', default='0') != '0' or
            station.val(obj, 'PhysicsSurfaceVelocity/Enabled', default='false') != 'false' or
            station.val(obj, 'Source') or any(len(e) for e in obj if e.tag in (
                'Bindings', 'AttachmentPoints', 'Attributes', 'Skeleton', 'IOConnections')))


_STATIC = set('Name Parent UniqueId UIVisible Definition ChildInstances Instances Transform Source SourceFileTime '
              'ComponentType PickingEnabled AttachmentPoints Detectable ClipPlane PhysicsMotionControl Skeleton '
              'PhysicsMaterial PhysicsGeometry PhysicsSurfaceVelocity Attributes GeoPart GfxData'.split())

_NEEDS = {
    'base': '基座与控制器机械单元、基坐标标定、全部关联目标及逆解',
    'tool': '法兰附着、TCP、tooldata、关联目标及逆解',
    'surface': '工作面、工件坐标系、输送交接和槽位对应的作业点',
    'workpiece': '工件原点与尺寸、抓取偏移、落位和支撑面',
}


def _dependencies(row, objects, obj, code, programs):
    reasons = []
    if row['role'] == 'unknown':
        reasons.append('用途未确认，缺少与工艺无关的依据')
    elif row['role'] in _NEEDS:
        reasons.append('缺少重算依据，需核对'+_NEEDS[row['role']]+'，重算接近、作业及撤离点')
    if obj.tag not in ('Part', 'ComponentInstance') or station.val(obj, 'ComponentType', default='Part') != 'Part':
        reasons.append('仅支持静态叶子零件，机构、基座、工具及坐标系需重算关联点位')
    refs = list(_links(objects, obj))
    refs.extend(programs)
    for p in row['parents']:
        if p['type'] in ('AssemblyRoot', 'Station'):
            continue
        ancestor = objects[p['id']]
        if (ancestor.tag not in ('Assembly', 'Part', 'ComponentInstance') or _dynamic(ancestor) or
                station.val(ancestor, 'ComponentType', default='Assembly') not in ('Part', 'Assembly') or
                station.val(ancestor, 'Definition', 'DocID', '-1') != '-1'):
            reasons.append('上级包含机构、运动或未知坐标依赖 @'+p['id'])
        refs.extend(_links(objects, ancestor, ancestor=True))
    tags = [child.tag for child in obj]
    if len(tags) != len(set(tags)):
        reasons.append('目标含重复字段')
    if set(tags) - _STATIC:
        reasons.append('目标含未知字段 '+', '.join(sorted(set(tags) - _STATIC)))
    definition = obj.find('Definition')
    if definition is not None:
        target = objects.get(definition.get('ID'))
        if (definition.get('DocID', '-1') != '-1' or target is None or target.tag != 'PartDef' or
                _dynamic(target) or any(e.tag not in _STATIC for e in target)):
            reasons.append('外部库或零件定义未解析，需确认工具或工作面依赖')
    elif obj.tag == 'ComponentInstance':
        reasons.append('组件缺少本地零件定义')
    if code:
        reasons.append('组件代码可能按名称或数值点位访问布局，依赖未知 '+', '.join(code))
    if (_dynamic(obj) or any(len(e) for e in obj if e.tag in ('ChildInstances', 'Instances')) or
            any(field.get('ID', '-1') != '-1' for field in obj.iter()
                if field is not obj and field.tag not in ('Parent', 'Definition'))):
        reasons.append('含子件、来源、属性、物理运动或绑定')
    if refs:
        reasons.append('存在引用、附着或子级 '+', '.join(refs))
    row['references'] = refs
    return reasons


def _preview(root, layout, poses, report, archives):
    objects = {e.get('ID'): e for e in root.findall('Objects/*')}
    deps = report['dependencies']
    deps['programs'], hits = _programs(archives, objects, poses)
    for key, component in objects.items():
        if component.tag == 'SmartComponentInstance':
            definition = objects.get(station.val(component, 'Definition', 'ID'))
            if (station.val(component, 'Definition', 'DocID', '-1') != '-1' or
                    definition is None or definition.tag != 'SmartComponentDef'):
                report['blockers'].append(f'@{key} SmartComponent 定义缺失或外部代码依赖不明')
    items = {item['id']: item for item in layout['objects']}
    fields = {}
    for op in poses:
        key = op['id']
        row = dict(request=op, role=op.get('role', 'unknown'), parents=[], blockers=[])
        report['poses'].append(row)
        try:
            require(key in objects, '对象不存在')
            obj = objects[key]
            uid = station.val(obj, 'UniqueId')
            row.update(id=key, uid=uid, type=obj.tag, name=station.val(obj, 'Name'), model=items.get(key, {}).get('model'))
            require(op.get('uid', uid) == uid, 'uid 与原站不符')
            require(not uid or sum(station.val(e, 'UniqueId').casefold() == uid.casefold()
                                   for e in objects.values()) == 1, 'uid 不唯一')
            parent = _parent(objects, obj, row['parents'])
            row['blockers'].extend(_dependencies(row, objects, obj, deps['code'], hits[key]))
            local = _rigid(obj)
            require('world' in items.get(key, {}), '世界位姿未知')
            row['before'] = dict(parent=_pose(local), world=_pose(items[key]['world']))
            after = _move(op, local, parent)
            world = after
            for ancestor in row['parents']:
                if ancestor['type'] not in ('Station', 'AssemblyRoot'):
                    world = station.product(world, station.matrix(objects[ancestor['id']]))
            row['after'] = dict(parent=_pose(after), world=_pose(world))
            row['fields'] = []
            for i, axis in enumerate('XYZT'):
                for j, col in enumerate('XYZ'):
                    if local[i][j] != after[i][j]:
                        path = 'Transform/Row'+axis+'/'+col
                        fields[key, path] = (station.val(obj, path), repr(after[i][j]))
                        row['fields'].append(path)
            require(row['fields'], '请求未改变位姿')
        except ValueError as exc:
            row['blockers'].append(str(exc))
        report['blockers'].extend('@'+key+' '+reason for reason in row['blockers'])
    return fields


_CELL = re.compile(rb'''<[^\s<>]+\s+Value\s*=\s*(["'])([-+.0-9Ee]+)\1\s*/?>''')


def _substitute(data, fields, restore=False):
    # Expat locates real elements even with comments, CDATA, namespace prefixes and a BOM.
    parser = expat.ParserCreate(namespace_separator='}')
    stack, pieces, found = [], [], set()
    offset, oid = 0, None

    def start(name, attrs):
        nonlocal offset, oid
        stream, _, tag = name.rpartition('}')
        stack.append((stream, tag))
        if len(stack) == 3:
            oid = attrs.get('ID')
        if len(stack) != 6 or stack[1][1] != 'Objects':
            return
        key = (oid, '/'.join(t for _, t in stack[3:]))
        if key not in fields:
            return
        require(key not in found and stream in ('', 'urn:abb-robotics-pim') and all(ns == stream for ns, _ in stack),
                '重复矩阵字段或未知命名空间')
        old, new = fields[key]
        if restore:
            old, new = new, old
        match = _CELL.match(data, parser.CurrentByteIndex)
        require(match and attrs == {'Value': old} and match[2] == old.encode('ascii'), '矩阵 Value 非预期数值或编码')
        pieces.extend((data[offset:match.start(2)], new.encode('ascii')))
        offset = match.end(2)
        found.add(key)

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda name: stack.pop()
    parser.Parse(data, True)
    require(found == fields.keys(), '矩阵变化集不完整')
    return b''.join([*pieces, data[offset:]])


def _verify(archives, dest, original, layout, fields, poses):
    outer, name, inner = archives
    with _open(dest) as (new_outer, new_name, new_inner):
        require(name == new_name, '工作站路径变化')
        count = _verify_members(inner, new_inner, 'PIM.xml')
        if outer is not None:
            count += _verify_members(outer, new_outer, name)
        data = station.read(new_inner, 'PIM.xml', 48)
        root = station.xml(data)
        actual = station.pim(root)
        require(_substitute(data, fields, restore=True) == original, 'PIM.xml 存在允许集外变化')
        expected = {p['id']: p['after'] for p in poses}
        require({k: v for k, v in layout.items() if k != 'objects'} ==
                {k: v for k, v in actual.items() if k != 'objects'}, '控制器、任务、接线或组件变化')
        for old, obj in zip(layout['objects'], actual['objects'], strict=True):
            key = obj['id']
            if key in expected:
                require(dict(parent=_pose(obj['local']), world=_pose(obj['world'])) == expected[key], '位姿回读不符 @'+key)
            else:
                require(old == obj, '无关对象变化 @'+key)
        return dict(ok=True, unchanged_members=count, unchanged_layout=len(actual['objects']) - len(poses),
                    unchanged_objects=len(root.findall('Objects/*')) - len(poses),
                    tasks=len(actual['tasks']), wires=len(actual['wires']),
                    changed_values=len(fields), pim_sha256=hashlib.sha256(data).hexdigest())


def patch(source: Path, changes: Path, out: Path | None = None, *, audit: Path | None = None):
    """Preview by default. Publish a verified new file only when every requested edit passes."""
    require(source.suffix.lower() in ('.rsstn', '.rspag'), '源文件需为 .rsstn 或 .rspag')
    require(audit is None or out is None, '副本回读与写入不能同时进行')
    if out is not None:
        require(out.suffix.lower() == source.suffix.lower(), '副本扩展名应与原件一致')
        if out.exists() or out.is_symlink():
            raise FileExistsError('输出已存在 '+str(out))
    sha, poses = _request(changes)
    report = dict(ok=False, status='blocked', source_sha256=digest(source), poses=[], blockers=[],
                  recomputed=False, pending=['RobotStudio 独立复开', '点位、碰撞和工艺整轮复验'])
    if sha != report['source_sha256']:
        report['blockers'].append('源指纹不符，补丁期望 '+sha)
        return report
    with _open(source) as archives:
        outer, name, inner = archives
        original = station.read(inner, 'PIM.xml', 48)
        root = station.xml(original)
        require(root.tag == 'PIMDocument' and root.get('DocumentType', 'Station') == 'Station'
                and len(root.findall('Objects')) == 1 and len(root.findall('Objects/Station')) <= 1
                and len(root.findall('Objects/AssemblyRoot')) <= 1, '非单座 PIM 工作站')
        report.update(station=name or source.name, version=root.get('SaveVersion'))
        if not re.match(r'^6\.0?8(?:\.|$)', report['version'] or ''):
            report['blockers'].append('仅支持 RobotStudio 6.08 工作站')
        try:
            layout = station.pim(root)
            deps = {k: layout[k] for k in ('controllers', 'attachments', 'tasks', 'wires')}
            deps['code'] = [e.get('Value') for e in root.iter('CodeBehindLocation') if e.get('Value')]
            report['dependencies'] = deps
            fields = _preview(root, layout, poses, report, (outer, inner))
            if report['blockers']:
                return report
            updated = _substitute(original, fields)
        except (ValueError, KeyError) as exc:
            report['blockers'].append('工作站依赖或变换未解析 '+str(exc))
            return report
        if audit is not None:
            report['readback'] = _verify(archives, audit, original, layout, fields, report['poses'])
            report.update(ok=True, status='verified', sha256=digest(audit))
            return report
        if out is None:
            report.update(ok=True, status='preview')
            return report
        with TemporaryDirectory(dir=out.parent) as tmp:
            candidate = Path(tmp)/out.name
            _write(archives, candidate, updated)
            try:
                report['readback'] = _verify(archives, candidate, original, layout, fields, report['poses'])
                require(digest(source) == sha, '写入期间原件指纹变化')
            except (ValueError, KeyError, BadZipFile, ET.ParseError, expat.ExpatError) as exc:
                report['readback'] = dict(ok=False)
                report['blockers'].append('副本核对失败 '+str(exc))
                return report
            report.update(ok=True, status='patched', output=str(out), sha256=digest(candidate))
            os.link(candidate, out)
    return report
