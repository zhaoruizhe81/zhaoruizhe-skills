"""有限的图页改值操作。保留所有原始记录，仅替换两个已解析的等长主值字段。"""
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from .pages_binary import read_database
from .pipeline import digest, EvidenceMissing


MEMBERS = {'ROOT.DSN', 'ROOT.CDB', 'SCRIPTS/PWRRAILS.DAT', 'GRAPHS.DAT', 'PROJECT.XML'}


def _check(condition, reason):
    if not condition:
        raise EvidenceMissing(reason)


def _target(result, page_id, ref, scope):
    hits = [p for p in result['parts'] if p['pageId'] == page_id and p['ref'] == ref]
    if len(hits) != 1:
        raise ValueError(f'页 {page_id} 中位号 {ref} 应唯一，实有 {len(hits)} 个')
    part = hits[0]
    sheet = next(d for d in result['definitions'] if page_id in d['pageIds'])
    affected = [p['instancePath'] for p in result['pages'] if p['id'] in sheet['pageIds']]
    result['editTarget'] = dict(scope=scope, pageId=page_id, ref=ref, definition=sheet['name'],
                                instancePath=part['instancePath'], definitionInstances=affected)
    if sheet['shared']:
        if scope == 'definition':
            raise EvidenceMissing(f'修改共享定义将影响 {affected}，保持只读')
        raise EvidenceMissing(f'单实例 {part["instancePath"]} 与 {affected} 共享记录，尚未证明隔离')
    _check(scope == 'page' and part['instancePath'] == '/ROOT', '只支持独立的平铺页')
    obj = next(o for o in sheet['components'] if o['dsnOffset'] == part['dsnOffset'])
    return part, sheet, obj


def _fields(result, part, sheet, obj, members):
    _check((result['release'], result['fileVersion'], result['cdbRevision']) == ('817', '847', 7),
           '仅支持 8.17 / FILEVER 847 / CDB 7')
    pages = [p for p in result['pages'] if not p.get('master')]
    _check(len(pages) == 2 and len(result['modules']) == 1 and len(result['definitions']) == 3
           and len(result['pages']) == 3 and not result['warnings']
           and all(not d.get('shared') and d['id'] and not d['annotations'] and not d['wireLabels']
                   and not d['junctions'] for d in result['definitions']), '只支持无附加记录的独立双页')
    _check(len(result['parts']) == 2 and len({p['ref'].upper() for p in result['parts']}) == 2
           and {p['pageId'] for p in result['parts']} == {p['id'] for p in pages}
           and all(p['device'] == 'RES' for p in result['parts'])
           and len(result['nets']) == 3 and result['counts']['pins'] == 4
           and sum(len(d['components']) for d in result['definitions']) == 2
           and all(len(d['wires']) == 2 and len(d['terminals']) == 2
                   for d in result['definitions'] if d['name'] != '__DEFAULT__'),
           '仅覆盖各一只普通 RES、两根导线的双页电路')
    cross = [n for n in result['nets'] if len({p['pageId'] for p in n['pins']}) == 2]
    _check(len(cross) == 1 and not cross[0]['rail'] and len(cross[0]['names']) == 1,
           '缺少唯一的同名跨页信号')
    xml = ET.fromstring(members['PROJECT.XML'])
    _check([n.tag for n in xml] == ['TIMESTAMP', 'VARIANTS', 'SCRIPTS']
           and len(xml.find('VARIANTS')) == 0 and len(xml.find('SCRIPTS')) == 1
           and members['GRAPHS.DAT'] == b'ISIS SCHEMATIC FILE\x1a' + bytes(5)
           and members['SCRIPTS/PWRRAILS.DAT'] == b'*RAILS\n*BINDINGS\n',
           '未覆盖的脚本、变体或图表')
    db = dict(modules=[], pages=[], parts=[], packages=[])
    read_database(members['ROOT.CDB'], db)
    packages = [pkg for pkg in db['packages'] if pkg['id'] == part['packageId']]
    _check(len(db['packages']) == len(db['parts']) == 2 and len(packages) == 1
           and len({p['packageId'] for p in db['parts']}) == 2
           and all(p['packageId'] and not p['unit'] and not p['extraBytes'] for p in db['parts']),
           '需要一对一的普通封装记录')
    package = packages[0]
    _check(package['owner'] == result['modules'][0]['id'] and not any(package['flags'])
           and package['ref'] == obj['ref'] == part['ref'] and package['value'] == obj['value']
           and package['properties'] == obj['properties'] and package['package'] == 'RES40'
           and obj['properties'].splitlines() == ['{PACKAGE=RES40}', '{PRIMITIVE=PASSIVE}', '{PRIMTYPE=RESISTOR}']
           and obj['circuit'] == 'RES' and not any(obj['flags'])
           and sheet['dsnOffset'] < obj['valueOffset'] < sheet['endOffset'],
           '目标主值、器件标识、封装或属性存在未验证差异')
    return {'ROOT.DSN': obj['valueOffset'], 'ROOT.CDB': package['valueOffset']}


def write_copy(args, report, inspect):
    result = report['result']
    report['stage'] = 'binding'
    ref, old, new = args.set_resistor
    if args.source_sha256 != result['source']['sha256']:
        raise ValueError('原件 SHA-256 与指定摘要不一致')
    part, sheet, obj = _target(result, args.page_id, ref, args.scope)
    if old != part['value'] or old == new:
        raise ValueError(f'需要主值 {part["value"]} 及不同的新值')
    _check(result.get('sdf', {}).get('verified'), '缺少原件完整展开 SDF 验证')
    _check(len(old) == len(new) and all(re.fullmatch('[1-9][0-9]{2}', v) for v in (old, new)),
           '只支持三位正整数欧姆值的等长替换')
    _check(set(result['source']['members']) == MEMBERS, '含 PCB、其他关联成员或缺少标准成员，保持只读')
    dest = args.copy_to
    if dest.suffix.lower() != '.pdsprj' or dest.is_symlink() or dest.exists():
        raise ValueError('副本须为新 .pdsprj 路径')
    with ZipFile(args.project) as source:
        members = {k: source.read(k) for k in result['source']['members']}
    if {k: sha256(v).hexdigest() for k, v in members.items()} != result['source']['hashes']:
        raise ValueError('读取后工程成员发生变化')
    offsets = _fields(result, part, sheet, obj, members)
    for name, offset in offsets.items():
        data = members[name]
        if data[offset-1:offset+len(old)] != bytes([len(old)]) + old.encode('ascii'):
            raise ValueError(f'{name} @{offset} 主值字段不符')
        members[name] = data[:offset] + new.encode('ascii') + data[offset+len(old):]
    report['stage'] = 'copy'
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        staged = Path(temp) / dest.name
        with ZipFile(staged, 'x') as z:
            for key, data in members.items():
                z.writestr(ZipInfo(key), data, compress_type=ZIP_DEFLATED)
        checked = inspect(staged)
        expected = [dict(p, value=new) if p is part else p for p in result['parts']]
        changed = [d['id'] for d in checked['definitions'] if d not in result['definitions']]
        if (not checked['complete'] or checked['parts'] != expected or changed != [sheet['id']]
                or any(checked[k] != result[k] for k in ('pages', 'modules', 'nets', 'portMap', 'bindings'))
                or checked['source']['hashes'] != {k: sha256(v).hexdigest() for k, v in members.items()}):
            raise ValueError('副本回读出现非目标差异')
        if digest(args.project) != args.source_sha256 or digest(args.sdf) != report['inputs']['sdf']:
            raise ValueError('发布前原件或 SDF 已变化')
        # 同卷硬链接只发布完整且已复核的内容，已有目标由系统拒绝覆盖。
        dest.hardlink_to(staged)
    report['checks']['copy'] = dict(status='pass')
    result['copy'] = dict(path=str(dest.absolute()), sha256=checked['source']['sha256'],
                          memberHashes=checked['source']['hashes'], offsets=offsets, old=old, new=new,
                          changedDefinition=sheet['id'], unchangedNets=len(result['nets']),
                          unchangedPages=[p['id'] for p in result['pages'] if p['id'] != args.page_id])
