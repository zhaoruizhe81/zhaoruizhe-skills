"""按图纸定义改值。一个 DSN 对象对应每个引用页各一条 CDB 封装记录。"""
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from .evidence_io import EvidenceMissing, digest
from .pages_binary import read_database, read_directory, read_objects


MEMBERS = {'ROOT.DSN', 'ROOT.CDB', 'SCRIPTS/PWRRAILS.DAT', 'GRAPHS.DAT', 'PROJECT.XML'}
RES_PROPERTIES = ['{PACKAGE=RES40}', '{PRIMITIVE=PASSIVE}', '{PRIMTYPE=RESISTOR}']
RES_VALUE = re.compile('[1-9](?:[0-9]{0,3}|k)')
# 目录后的模型与仿真选项未解码。只允许实测的资源区和尾部组合，修改日期与时间戳除外。
ENVELOPES = {
    'f81f832827282ac8cd05c08029180772a14256e9c22c8058e632a7843cc4d2b4':
        'c3bfbb7c05b7f05b4378b57a8dd9c1ce4271379b5316a2cd465acb86dad37e64',
    '574ecedfd0bb3f79a4c3d6815cd56c7f150f2fd81ae28b748d500c008722d145':
        'd3beb5b4cde0c0cd1621c4da4fa8802435e01574a4999e46696fd6d65dac142f',
}


def _check(condition, reason):
    if not condition:
        raise EvidenceMissing(reason)


def _targets(result, args):
    page_id, scope = args.page_id, args.scope
    sheet = next(d for d in result['definitions'] if page_id in d['pageIds'])
    instances = {p['id']: p['instancePath'] for p in result['pages'] if p['id'] in sheet['pageIds']}
    paths = list(instances.values())
    changes = []
    for ref, old, new in args.set_resistor:
        hits = [p for p in result['parts'] if p['pageId'] == page_id and p['ref'] == ref]
        if len(hits) != 1:
            raise ValueError(f'页 {page_id} 中位号 {ref} 应唯一，实有 {len(hits)} 个')
        part = hits[0]
        if old != part['value'] or old == new:
            raise ValueError(f'{ref} 需要主值 {part["value"]} 及不同的新值')
        if any(change['ref'] == ref for change in changes):
            raise ValueError(f'重复改值 {ref}')
        obj = next(o for o in sheet['components'] if o['dsnOffset'] == part['dsnOffset'])
        peers = [p for p in result['parts'] if p['dsnOffset'] == obj['dsnOffset']]
        _check(sorted(p['pageId'] for p in peers) == sorted(sheet['pageIds'])
               and all(p['uid'] == obj['uid'] and p['value'] == old for p in peers), '定义实例记录或旧值不一致')
        affected = [{k: p[k] for k in ('pageId', 'instancePath', 'ref', 'eid', 'packageId')} for p in peers]
        changes.append(dict(ref=ref, uid=obj['uid'], old=old, new=new, dsnValueOffset=obj['valueOffset'],
                            affected=affected))
    allowed = args.allow_instance or []
    result['editTarget'] = dict(scope=scope, pageId=page_id, ref=changes[0]['ref'], definition=sheet['name'],
                                instancePath=instances[page_id], definitionInstances=paths,
                                allowedInstances=allowed, changes=changes)
    if sheet['shared']:
        _check(scope == 'definition', f'实例 {paths} 共享记录，禁止单页或单实例写入')
        _check(len(set(paths)) == len(paths) and sorted(allowed) == sorted(paths),
               f'须用 --allow-instance 逐一且仅一次授权 {paths}')
    else:
        if allowed:
            raise ValueError('--allow-instance 仅用于共享定义')
        if paths == ['/ROOT']:
            _check(scope == 'page', '根页需要 --scope page')
        else:
            _check(scope == 'instance' and args.instance == paths[0], f'独立子图需要 --scope instance --instance {paths[0]}')
    return sheet, changes


def _divider_terminals(root, child):
    def terminals(sheet):
        by_wire = {t['wireOffset']: t for t in sheet['terminals']}
        wires = [w for obj in sheet['components'] for w in obj['wireOffsets']]
        _check(len(by_wire) == len(wires) and set(wires) == by_wire.keys(), '每只电阻的两脚须各接一个端子')
        return [by_wire[w] for w in wires]

    feeds, divider = terminals(root), terminals(child)
    _check([t['symbol'] for t in feeds] == ['$TERPOWER', '$SCPINPUT'] * len(root['components'])
           and [t['symbol'] for t in divider] == ['$TERINPUT', '$TEROUTPUT', '$TERINPUT', '$TERGROUND']
           and all(not t['name'] for t in feeds[::2]) and not divider[3]['name']
           and all(t['name'] == divider[0]['name'] for t in feeds[1::2])
           and divider[1]['name'] == divider[2]['name'] != divider[0]['name']
           and all(re.fullmatch('[A-Za-z][A-Za-z0-9_]*', t['name']) for t in divider[:2]),
           '仅覆盖未命名电源和地、单输入端口、实例内同名信号的分压支路')


def _profile(result, members, changes):
    _check((result['release'], result['fileVersion'], result['cdbRevision']) == ('817', '847', 7),
           '仅支持 8.17 / FILEVER 847 / CDB 7')
    defs, parts, modules = result['definitions'], result['parts'], result['modules']
    _check(len(defs) == 3 and sum(bool(p.get('master')) for p in result['pages']) == 1
           and not result['warnings'] and not any(p['flags'] for p in result['pages'])
           and all(d['id'] and not d['annotations'] and not d['wireLabels'] and not d['junctions']
                   and d['flags'] == (0 if d['name'] == '__DEFAULT__' else 2)
                   and len(d['wires']) == len(d['terminals']) == 2 * len(d['components']) for d in defs),
           '仅覆盖空主图、普通电阻和成对接线的两份电路定义')
    _check(len({p['ref'].upper() for p in parts}) == len(parts) and result['counts']['pins'] == 2 * len(parts)
           and all(p['device'] == 'RES' for p in parts) and modules[0]['path'] == '/ROOT'
           and all(not m['mode'] and m['flags'] == int(not m['parentPage']) for m in modules),
           '需要唯一位号、普通 RES 和内部模块')
    children = len(modules) - 1
    if not children:
        cross = [n for n in result['nets'] if len({p['pageId'] for p in n['pins']}) == 2]
        _check(len(result['pages']) == 3 and len(parts) == 2 and len(result['nets']) == 3
               and all(len(d['components']) == 1 for d in defs if d['name'] != '__DEFAULT__')
               and len(cross) == 1 and not cross[0]['rail'] and len(cross[0]['names']) == 1,
               '只覆盖各一只普通 RES 和唯一同名信号的双页电路')
    else:
        root, child, master = defs
        _check(children in (1, 2) and master['name'] == '__DEFAULT__' and len(root['pageIds']) == 1
               and len(child['pageIds']) == children and len(parts) == children * 3
               and len(root['components']) == len(root['modules']) == len(result['portMap']) == children
               and len(child['components']) == 2 and not child['modules'] and len(result['nets']) == 2 + 2 * children
               and all(not m['properties'] and len(m['ports']) == 1 for m in root['modules'])
               and all(link['parentConnected'] and link['parentPage'] == root['pageIds'][0]
                       and link['childPage'] in child['pageIds'] and link['parentType'] == link['childType'] == 'INPUT'
                       for link in result['portMap']), '仅覆盖一至两个同定义、单输入的独立分压支路')
        _divider_terminals(root, child)
    legacy = not children and all(re.fullmatch('[1-9][0-9]{2}', changes[0][k]) for k in ('old', 'new'))
    if not legacy:
        _check(result['sdf']['plainRes40PartList'], '需要 8.0 SDF 的完整 RES40 封装和电阻类型')
        data = members['ROOT.DSN']
        prefix = data[:139] + data[147:177] + data[181:defs[0]['dsnOffset'] - 4]
        tail = data[defs[-1]['directoryOffset'] + 11 + len(defs[-1]['name']):]
        _check(re.fullmatch(rb'\d\d/\d\d/\d\d', data[139:147])
               and ENVELOPES.get(sha256(prefix).hexdigest()) == sha256(tail).hexdigest(),
               '未经验证的 DSN 资源区或目录尾部')
    xml = ET.fromstring(members['PROJECT.XML'])
    _check([n.tag for n in xml] == ['TIMESTAMP', 'VARIANTS', 'SCRIPTS']
           and len(xml.find('VARIANTS')) == 0 and not xml.find('VARIANTS').attrib
           and not (xml.findtext('VARIANTS') or '').strip() and len(xml.find('SCRIPTS')) == 1
           and members['GRAPHS.DAT'] == b'ISIS SCHEMATIC FILE\x1a' + bytes(5)
           and members['SCRIPTS/PWRRAILS.DAT'] == b'*RAILS\n*BINDINGS\n',
           '未覆盖的脚本、变体或图表')
    db = dict(modules=[], pages=[], parts=[], packages=[])
    read_database(members['ROOT.CDB'], db)
    packages = {pkg['id']: pkg for pkg in db['packages']}
    _check(len(packages) == len(db['parts']) == len(parts) and {p['packageId'] for p in parts} == packages.keys()
           and all(p['packageId'] and not p['unit'] and not p['extraBytes'] and p['pins'] == [('1', ''), ('2', '')]
                   for p in db['parts']),
           '需要一对一的普通封装记录')
    for d in defs:
        for obj in d['components']:
            peers = [p for p in parts if p['dsnOffset'] == obj['dsnOffset']]
            # 原生另存会将 DSN 位号切换到最后一个实例，CDB 位号各自保留。
            _check(obj['ref'] in {p['ref'] for p in peers} and obj['circuit'] == 'RES' and not any(obj['flags'])
                   and obj['properties'].splitlines() == RES_PROPERTIES and all(obj['wireOffsets'])
                   and RES_VALUE.fullmatch(obj['value'])
                   and members['ROOT.DSN'][obj['dsnOffset']] == 0, '器件记录、引用位号、主值或属性未经验证')
            for p in peers:
                package = packages[p['packageId']]
                _check(package['owner'] == modules[0]['id'] and not any(package['flags'])
                       and package['ref'] == p['ref'] and package['value'] == obj['value']
                       and package['properties'] == obj['properties'] and package['package'] == 'RES40',
                       f'{p["ref"]} 封装、属性或主值不一致')
    return packages


def _slots(data):
    slots = {}
    for sheet in read_directory(data, slots=slots)[0]:
        read_objects(data, sheet, slots=slots)
    return slots


def _rewrite(data, edits, *, dsn=False):
    def move(position):
        return position + sum(len(new) - len(old) for offset, old, new in edits if offset < position)

    def field(value):
        return bytes([len(value)]) + value.encode('ascii')

    patches = [(offset - 1, field(old), field(new)) for offset, old, new in edits]
    pointers, slots = [], {}
    if dsn and any(len(old) != len(new) for _, old, new in edits):
        slots = _slots(data)
        for offset, target in slots.items():
            if move(target) != target:
                pointers.append(dict(offset=offset, old=target, new=move(target)))
                patches.append((offset, target.to_bytes(4, 'little'), move(target).to_bytes(4, 'little')))
    cursor, chunks = 0, []
    for offset, old, new in sorted(patches):
        if offset < cursor or data[offset:offset + len(old)] != old:
            raise ValueError(f'主值或绝对指针不符 @{offset}')
        chunks.extend((data[cursor:offset], new))
        cursor = offset + len(old)
    updated = b''.join(chunks) + data[cursor:]
    if slots and _slots(updated) != {move(offset): move(value) for offset, value in slots.items()}:
        raise ValueError('副本绝对指针回读不符')
    return updated, move, pointers


def _verify(result, checked, changes, move, members, sdf, compare):
    values = {p['eid']: c['new'] for c in changes for p in c['affected']}
    expected = [dict(p, value=values.get(p['eid'], p['value']), dsnOffset=move(p['dsnOffset'])) for p in result['parts']]
    nets = [dict(n, wires=[[pid, move(w)] for pid, w in n['wires']]) for n in result['nets']]
    ports = [dict(p, parentOffset=move(p['parentOffset']), childOffset=move(p['childOffset'])) for p in result['portMap']]
    if (not checked['complete'] or checked['parts'] != expected or checked['nets'] != nets or checked['portMap'] != ports
            or any(checked[k] != result[k] for k in ('pages', 'modules', 'bindings', 'warnings', 'counts'))
            or checked['source']['hashes'] != {k: sha256(v).hexdigest() for k, v in members.items()}):
        raise ValueError('副本回读出现非目标差异')
    objects = {obj['valueOffset']: obj for d in checked['definitions'] for obj in d['components']}
    db = dict(modules=[], pages=[], parts=[], packages=[])
    read_database(members['ROOT.CDB'], db)
    packages = {pkg['id']: pkg for pkg in db['packages']}
    for change in changes:
        obj = objects.get(change['copyDsnValueOffset'])
        if not obj or obj['uid'] != change['uid'] or obj['value'] != change['new']:
            raise ValueError('副本 DSN 主值或偏移不符')
        for peer in change['affected']:
            package = packages.get(peer['packageId'])
            if (not package or package['ref'] != peer['ref'] or package['value'] != change['new']
                    or package['valueOffset'] != peer['copyCdbValueOffset']):
                raise ValueError(f'副本 {peer["ref"]} 的 CDB 封装主值或偏移不符')
    # 仅将已核对的新值及副本文件名还原为基线，再按 EID、供电、网名和整网端点重比原 SDF。
    old = {p['eid']: c['old'] for c in changes for p in c['affected']}
    baseline = [dict(p, value=old.get(p['eid'], p['value'])) for p in checked['parts']]
    if compare(dict(checked, title=result['title'], parts=baseline), sdf) != result['sdf']:
        raise ValueError('副本与原件 SDF 的非目标字段不符')


def write_copy(args, report, inspect, compare):
    result = report['result']
    report['stage'] = 'binding'
    if args.source_sha256 != result['source']['sha256']:
        raise ValueError('原件 SHA-256 与指定摘要不一致')
    sheet, changes = _targets(result, args)
    _check(result.get('sdf', {}).get('verified') and not result['sdf']['uncheckedResistorValues'],
           '缺少原件完整展开 SDF 和直接主值验证')
    resize = any(len(c['old']) != len(c['new']) for c in changes)
    _check(not resize or args.resize_values, '异长主值需要 --resize-values')
    _check(all(RES_VALUE.fullmatch(c[key]) for c in changes for key in ('old', 'new')),
           '只支持 1 至 9999 整数欧姆值或 1k 至 9k')
    _check(set(result['source']['members']) == MEMBERS, '含 PCB、其他关联成员或缺少标准成员，保持只读')
    dest = args.copy_to
    if dest.suffix.lower() != '.pdsprj' or dest.is_symlink() or dest.exists():
        raise ValueError('副本须为新 .pdsprj 路径')
    with ZipFile(args.project) as source:
        members = {k: source.read(k) for k in result['source']['members']}
    if {k: sha256(v).hexdigest() for k, v in members.items()} != result['source']['hashes']:
        raise ValueError('读取后工程成员发生变化')
    packages = _profile(result, members, changes)
    dsn, cdb = [], []
    for change in changes:
        old, new = change['old'], change['new']
        dsn.append((change['dsnValueOffset'], old, new))
        for part in change['affected']:
            part['cdbValueOffset'] = packages[part['packageId']]['valueOffset']
            cdb.append((part['cdbValueOffset'], old, new))
    members['ROOT.DSN'], move, pointers = _rewrite(members['ROOT.DSN'], dsn, dsn=True)
    members['ROOT.CDB'], move_cdb, _ = _rewrite(members['ROOT.CDB'], cdb)
    for change in changes:
        change['copyDsnValueOffset'] = move(change['dsnValueOffset'])
        for part in change['affected']:
            part['copyCdbValueOffset'] = move_cdb(part['cdbValueOffset'])
    report['stage'] = 'copy'
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        staged = Path(temp) / dest.name
        with ZipFile(staged, 'x') as z:
            for key, data in members.items():
                z.writestr(ZipInfo(key), data, compress_type=ZIP_DEFLATED)
        checked = inspect(staged)
        _verify(result, checked, changes, move, members, args.sdf, compare)
        if digest(staged) != checked['source']['sha256']:
            raise ValueError('副本在回读后发生变化')
        if digest(args.project) != args.source_sha256 or digest(args.sdf) != report['inputs']['sdf']:
            raise ValueError('发布前原件或 SDF 已变化')
        # 同卷硬链接只发布完整且已复核的内容，已有目标由系统拒绝覆盖。
        dest.hardlink_to(staged)
    report['checks']['copy'] = dict(status='pass')
    result['copy'] = dict(path=str(dest.absolute()), sha256=checked['source']['sha256'],
                          memberHashes=checked['source']['hashes'], changes=changes, relocatedPointers=pointers,
                          baselineSdfSha256=result['sdf']['sha256'], affectedPages=sheet['pageIds'],
                          changedDefinition=sheet['id'], unchangedNets=len(result['nets']),
                          byteChangedDefinitions=[a['id'] for a, b in zip(result['definitions'], checked['definitions'])
                                                  if a['sha256'] != b['sha256']],
                          unchangedPages=[p['id'] for p in result['pages'] if p['id'] not in sheet['pageIds']])
    if len(dsn) == len(cdb) == 1:
        result['copy'].update(offsets={'ROOT.DSN': dsn[0][0], 'ROOT.CDB': cdb[0][0]}, old=dsn[0][1], new=dsn[0][2])
