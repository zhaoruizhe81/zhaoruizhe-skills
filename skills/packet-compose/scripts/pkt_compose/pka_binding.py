"""通过活动副本上的一次终端地址变更定位作答网络。快照序号不能单独作为证据。"""
from __future__ import annotations

from base64 import b64encode
from hashlib import sha256
from ipaddress import IPv4Address
import json
import re

from .pka import read_activity
from .pka_pages import extract
from .plan import read_json


_EMPTY_DIR = b64encode(b'\x00\x00\x00\x01\x00\x00\x00\x2e' + 'PROGRAMMING_EDITING_DIR'.encode('utf-16be')
                       + b'\x00\x00\x00\x0a\x00\x00\x00\x00\x00').decode('ascii')


def _digest(value):
    return sha256(value).hexdigest()


def _pages(doc):
    pages = extract(doc)
    return [(b['page'], b['kind'], b['text']) for b in pages['blocks']]


def _notes(snapshot):
    # 旧版重存会补充设备并改写引用，但本题逻辑图注记的顺序及坐标保留。
    return tuple(tuple(n.findtext(k) for k in ('X', 'Y', 'Z', 'TEXT'))
                 for n in snapshot.findall('PHYSICALWORKSPACE/NOTES/NOTE'))


def _ports(snapshot):
    ports = {}
    for engine in snapshot.findall('NETWORK/DEVICES/DEVICE/ENGINE'):
        if engine.findtext('TYPE') not in ('Pc', 'Laptop', 'Server'):
            continue
        name = engine.findtext('NAME')
        for port in engine.iter('PORT'):
            if port.findtext('TYPE') == 'eBluetooth':
                continue
            mac = re.sub(r'[.:-]', '', port.findtext('MACADDRESS', '')).lower()
            if not name or not re.fullmatch('[0-9a-f]{12}', mac):
                continue
            key = (name, mac)
            if key in ports:
                raise ValueError('活动中终端名称和网卡身份重复')
            ports[key] = ((port.findtext('IP') or '').strip(), (port.findtext('SUBNET') or '').strip())
    return ports


def _probe_network(snapshot, key):
    """忽略单张网卡的地址与掩码。其余设备、接口配置和线缆必须一致。"""
    name, mac = key
    network, = snapshot.findall('NETWORK')
    engine, = [e for e in network.findall('DEVICES/DEVICE/ENGINE') if e.findtext('NAME') == name]
    port, = [p for p in engine.iter('PORT') if re.sub(r'[.:-]', '', p.findtext('MACADDRESS', '')).lower() == mac]
    ip, = port.findall('IP')
    mask, = port.findall('SUBNET')
    # 8.2.0 打开 PC 的 Desktop 会给这台设备记下空的编程编辑器目录。
    cache = engine.find('CUSTOM_VARS')
    ignored = {ip, mask}
    if cache is not None and cache.text in ('AAAAAA==', _EMPTY_DIR):
        ignored.add(cache)
    return [(n.tag, n.attrib, len(n), None if n in ignored else (n.text or '').strip(), (n.tail or '').strip())
            for n in network.iter()]


def _definition(doc, index):
    """原生回存对照。仅忽略 PT 写入的计时、最近文件及物理环境运行状态。"""
    active = doc.snapshots[index - 1]
    fields = {}
    def visit(node, path):
        if node is active:
            return
        if re.fullmatch(r'(?:/PACKETTRACER5?)?/OPTIONS/RECENT_FILES', path):
            return
        attrs = dict(node.attrib)
        if node is doc.root.find('ACTIVITY'):
            attrs.pop('ELAPSED', None)
        if path == '/ACTIVITY/INSTRUCTION_DIALOG':
            return
        value = [node.tag, sorted(attrs.items()), (node.text or '').strip(), (node.tail or '').strip()]
        for n in node:
            child_path = path + '/' + n.tag
            if re.fullmatch(r'/PACKETTRACER5?/PHYSICALWORKSPACE/NODE(?:/CHILDREN/NODE)*/ENVIRONMENT/TIME_IN_SECONDS', child_path):
                continue
            result = visit(n, child_path)
            if result is not None:
                value.append(result)
        return value
    for i, n in enumerate(doc.root):
        if n is active:
            continue
        fields[f'{i + 1}:{n.tag}'] = _digest(json.dumps(visit(n, '/' + n.tag), ensure_ascii=False).encode())
    fields['root'] = (doc.root.tag, sorted(doc.root.attrib.items()))
    return fields


def _mismatch(left, right):
    return sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))


def _outside(doc, index):
    devices, = doc.snapshots[index - 1].findall('NETWORK/DEVICES')
    start, _, _, end = doc.bounds(devices)
    return _digest(doc.xml[:start]), _digest(doc.xml[end:])


def _find(doc, ports, notes, *, original=False):
    matches = [i for i, s in enumerate(doc.snapshots, 1) if _ports(s) == ports]
    if original and len(matches) > 1 and notes:
        matches = [i for i in matches if _notes(doc.snapshots[i - 1]) == notes]
    return matches


def locate(source, control, probe, device, address):
    """对照 PT 未改回存与同一会话中仅修改一个终端地址后的回存。"""
    marker = str(IPv4Address(address))
    if not device or not isinstance(device, str) or IPv4Address(marker).is_unspecified:
        raise ValueError('请指定测试终端及非零 IPv4 地址')
    doc, before, after = (read_activity(p) for p in (source, control, probe))
    record = dict(schema=1, kind='activity-binding', source=doc.identity(), device=device,
                  address=marker, control=before.identity(), probe=after.identity())

    def unknown(reason):
        return dict(record, ok=False, status='UNKNOWN', reason=reason)

    pages = _pages(doc)
    if not pages or _pages(before) != pages or _pages(after) != pages:
        return unknown('对照件、变更件和原题的可见说明不一致或为空')
    if len({len(x.snapshots) for x in (doc, before, after)}) != 1 or before.version != after.version:
        return unknown('对照件与变更件版本不同，或快照数已改变')
    changed = []
    for i, (s, t) in enumerate(zip(before.snapshots, after.snapshots), 1):
        left, right = _ports(s), _ports(t)
        if left.keys() != right.keys() or any(ip == marker for ip, _ in left.values()):
            return unknown('终端身份变化或测试地址已存在')
        for key, value in left.items():
            if value != right[key]:
                changed.append((i, key, right[key][0]))
    if len(changed) != 1 or changed[0][1][0] != device or changed[0][2] != marker:
        return unknown('未在指定设备的唯一网卡上发现单项地址变更')
    i, key, _ = changed[0]
    base = before.snapshots[i - 1]
    try:
        if _probe_network(base, key) != _probe_network(after.snapshots[i - 1], key):
            return unknown('对照网络还有地址和掩码以外的改动，请只修改指定网卡的地址')
    except ValueError:
        return unknown('测试设备、网卡或地址字段缺失或不唯一')
    fields = _definition(before, i)
    diffs = _mismatch(fields, _definition(after, i))
    if diffs:
        return unknown(f'原生对照件除作答网络外还有未解释变化 {diffs}')
    matches = _find(doc, _ports(base), _notes(base), original=True)
    if len(matches) != 1:
        return unknown('终端、网卡、地址和图注无法唯一定位原稿中的作答网络')
    ix = matches[0]
    if ix != i:
        return unknown('PT 迁移后快照顺序改变，需人工核对')
    return dict(record, ok=True, status='PASS', index=ix, native_index=i, mac=key[1],
                snapshot_sha256=_digest(doc.raw(doc.snapshots[ix - 1])),
                path=doc.locate(doc.bounds(doc.snapshots[ix - 1])[0]),
                proof='single-host-ip-change', native_version=before.version)


def bind(source, control, probe, proof):
    """每次用原件和两个独立的磁盘对照件复算，拒绝单凭手填序号写入。"""
    saved = read_json(proof)
    if not isinstance(saved, dict) or saved.get('kind') != 'activity-binding':
        raise ValueError('请提供 pka locate 生成的定位报告')
    new = locate(source, control, probe, saved['device'], saved['address'])
    if not new['ok'] or json.dumps(new, sort_keys=True) != json.dumps(saved, sort_keys=True):
        raise ValueError('作答网络定位证据与原稿或对照件不符，请重新定位')
    return new


def compare_definition(original, candidate, control, binding):
    """编辑件要求设备区以外逐字节相等。PT 原生回存则跟同版本未编辑回存比较。"""
    ix = binding['index']
    if original.identity() != binding['source'] or control.identity() != binding['control']:
        raise ValueError('原稿或未编辑原生对照件身份已变')
    if len(candidate.snapshots) != len(original.snapshots):
        raise ValueError('候选活动快照数量已变化')
    if (original.container.format_name == candidate.container.format_name and
            _outside(original, ix) == _outside(candidate, ix)):
        return dict(ok=True, mode='exact-outside', index=ix, differences=[])
    native = binding['native_index']
    if candidate.version != control.version or candidate.container.format_name != control.container.format_name:
        raise ValueError('非作答区域字节变化，且未匹配原生回存版本')
    diffs = _mismatch(_definition(control, native), _definition(candidate, native))
    if _pages(original) != _pages(candidate):
        diffs.append('instructions')
    return dict(ok=not diffs, mode='native-control', index=native, differences=diffs)
