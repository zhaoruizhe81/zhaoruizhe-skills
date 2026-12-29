"""只把已核实的 PT 端口安全学习行带回原格式编辑件。"""
from __future__ import annotations

from pathlib import Path
import re

import pkt_core
from pkt_edit import element, one, splice
from pkt_topology import PORT_TYPE_PREFIX, Topology, device_references, parse_devices

from . import pka, pka_audit, pka_edit, pka_ios, pka_pages, pka_requirements
from .files import publish_file


_TAGS = ('RUNNINGCONFIG', 'STARTUPCONFIG')
_STICKY = 'switchport port-security mac-address sticky'
_ADDRESS = re.compile(rf'{_STICKY} ({pka_ios._MAC})', re.I)


def _mac(value):
    if not re.fullmatch(pka_ios._MAC, value or '', re.I):
        raise ValueError('网卡或 Sticky 地址为空或格式无效')
    digits = re.sub(r'[.:-]', '', value).lower()
    if not int(digits, 16) or int(digits[:2], 16) & 1:
        raise ValueError('需要有效的单播网卡地址')
    return digits


def _hardware(engines, wires):
    # PT 升级会补电源和蓝牙模块，并重建引用。比较有线设备身份和归一化后的实际接线。
    cards = {}
    for name, engine in engines.items():
        kind = one(engine, 'TYPE')
        if kind.text not in ('Switch', 'Pc'):
            continue
        addresses = []
        for port in engine.iter('PORT'):
            if port.findtext('TYPE') not in PORT_TYPE_PREFIX:
                continue
            mac = one(port, 'MACADDRESS', optional=True)
            bia = one(port, 'BIA', optional=True)
            addresses.append((port.findtext('TYPE'), _mac(mac.text) if mac is not None else '',
                              _mac(bia.text) if bia is not None else ''))
        cards[name] = (kind.text, kind.get('model'), addresses)

    def endpoint(point):
        name, port = point
        if engines[name].findtext('TYPE') == 'Pc' and port in PORT_TYPE_PREFIX.values():
            port += '0'
        return name, port

    return cards, sorted((endpoint(a), endpoint(b), active) for a, (b, active) in wires.items())


def _tables(engine):
    parents = [engine] + [one(f, 'FILE_CONTENT') for f in engine.findall('FILE_MANAGER//FILE')
                          if f.findtext('NAME') == 'vlan.dat']
    return [sorted((v.get('number', ''), v.get('name', ''), v.get('rspan', '0'))
                   for v in node.findall('VLANS/VLAN')) for node in parents]


def _network(doc, index, target):
    if type(index) is not int or not 1 <= index <= len(doc.snapshots):
        raise ValueError('请指定从 1 起算的有效作答快照索引')
    snapshot = doc.snapshots[index - 1]
    network = one(snapshot, 'NETWORK')
    engines = {}
    for node in network.findall('DEVICES/DEVICE'):
        engine = one(node, 'ENGINE')
        name = one(engine, 'NAME').text
        if not name or name in engines:
            raise ValueError('设备身份缺失或重复')
        one(engine, 'SAVE_REF_ID', optional=True)
        engines[name] = engine
    issues = []
    refs = device_references(Topology(snapshot.findtext('VERSION', doc.version), parse_devices(network), [], []), issues)
    if issues:
        raise ValueError('作答快照的终端标识不唯一')
    switch, peer = target['device'], target['peer']
    if (switch not in engines or peer not in engines or one(engines[switch], 'TYPE').text != 'Switch'
            or one(engines[peer], 'TYPE').text != 'Pc'):
        raise ValueError('题面指定的交换机或终端缺失')
    nic, names = pka_edit._nic(engines[peer])
    wires = pka_edit._wires(network, refs)
    port = target['scope'].partition(':')[2].lower()
    other, active = wires.get((switch, port), ((None, None), False))
    if not active or other[0] != peer or other[1] not in names or sum((peer, name) in wires for name in names) != 1:
        raise ValueError('实际接线与最终接线不符')
    address = _mac(one(nic, 'MACADDRESS').text)
    owners = [p for e in engines.values() for p in e.iter('PORT') if p.find('MACADDRESS') is not None
              and re.sub(r'[.:-]', '', one(p, 'MACADDRESS').text or '').lower() == address]
    if owners != [nic]:
        raise ValueError('终端网卡地址未唯一对应到实际对端')
    return engines[switch], address, _hardware(engines, wires)


def _sticky(engine, tag, scope, *, learned):
    """逐行计数，重复命令即使地址相同也不视作唯一学习证据。"""
    current = anchor = entry = None
    matches, settings = 0, {}
    for line in one(engine, tag):
        if line.tag != 'LINE' or len(line) or re.search(r'[\r\n]', line.text or ''):
            raise ValueError('配置行结构不明确')
        cmd = ' '.join((line.text or '').lower().split())
        if cmd.startswith(('interface ', 'int ')):
            port = pka_ios._interface(cmd.partition(' ')[2])
            current = 'interface:' + port if port else None
            matches += current == scope
        elif cmd.startswith(('!', 'line ', 'vlan ', 'exit', 'end')):
            current = None
        elif cmd.removeprefix('no ').startswith('switchport port-security mac-address'):
            if current != scope:
                raise ValueError('发现目标接口以外的安全地址配置')
            if cmd == _STICKY and anchor is None:
                anchor = line
            elif anchor is not None and entry is None and _ADDRESS.fullmatch((line.text or '').strip()):
                entry = line
            else:
                raise ValueError('Sticky 命令存在冲突、重复或未识别的地址')
        elif current == scope and (action := pka_ios._port(cmd, scope)):
            field = action[2]
            if field in settings and settings[field] != action:
                raise ValueError('目标端口存在相互冲突的配置')
            settings[field] = action
    if matches != 1 or anchor is None or (entry is not None) != learned:
        raise ValueError('目标接口、Sticky 启用行或学习行数量不符')
    return anchor, entry


def _validate(original, index, base, native, native_index):
    spec, expected = pka_edit._prepare(original, index, True)
    if (not spec['ok'] or not spec['changed'] or base.container.format_name != original.container.format_name
            or base.xml != expected):
        raise ValueError('编辑件与原稿按 P6.3 重算的完整载荷或格式不一致')
    if len(spec['runtime']) != 1 or not spec['runtime'][0]['peer']:
        raise ValueError('需要唯一的 Sticky 学习目标及已确认的最终接线')
    target = spec['runtime'][0]
    pages, other = pka_pages.extract(original), pka_pages.extract(native)
    if (not pages['blocks'] or len(pages['pages']) != len(other['pages'])
            or pages['blocks'] != other['blocks']):
        raise ValueError('原稿和 PT 回存件的可见题面不一致')
    model = pka_requirements.analyze(original)
    if not pka_audit.audit(base, index, requirements=model)['ok']:
        raise ValueError('原格式编辑件的配置或持久化检查未通过')
    switch, address, hardware = _network(base, index, target)
    actual, observed, current = _network(native, native_index, target)
    if address != observed or hardware != current:
        raise ValueError('回存件的有线设备、网卡身份或物理接线已改变')
    if _tables(actual) != _tables(switch):
        raise ValueError('回存件 VLAN 表与编辑件不同')
    audit = pka_audit.audit(native, native_index, requirements=model)
    for diff in audit['differences']:
        # 原生回存会改变运行配置的特权口令表示。原始启动配置仍须逐行一致。
        if not (diff['field'] == 'enable_secret' and diff['phase'] == 'startup' and
                diff['status'] == 'UNKNOWN' and diff.get('same_representation') is False):
            raise ValueError('回存件的接线、运行配置或启动配置与原题目标不符')
    if audit['review'] or audit['summary']['running']['status'] != 'PASS':
        raise ValueError('回存件运行状态仍有待确认项')
    counts = [(c['running'].get('stored_addresses'), c['startup'].get('stored_addresses'))
              for c in audit['checks'] if c['event'] == target['event']]
    if counts != [(1, 0)]:
        raise ValueError('未在指定接口核实唯一、尚未保存的 Sticky 地址')
    if [n.text for n in one(switch, 'STARTUPCONFIG')] != [n.text for n in one(actual, 'STARTUPCONFIG')]:
        raise ValueError('回存件启动配置与编辑件不同，来源待确认')
    scope = target['scope']
    _, entry = _sticky(actual, 'RUNNINGCONFIG', scope, learned=True)
    if _mac(_ADDRESS.fullmatch(entry.text.strip())[1]) != address:
        raise ValueError('实际学习地址与终端网卡不符')
    edits = []
    for tag in _TAGS:
        anchor, _ = _sticky(switch, tag, scope, learned=False)
        offset = base.bounds(anchor)[3]
        edits.append((offset, offset, element('LINE', entry.text)))
    return splice(base.xml, edits), target, model, bool(audit['differences'])


def persist(source, index, edited, learned, output=None, *, native_index=None) -> dict:
    """核验三份活动，只同步回存件中唯一、真实且可归属的 Sticky 学习行。"""
    paths = tuple(Path(p) for p in (source, edited, learned))
    original, base, native = docs = tuple(pka.read_activity(p) for p in paths)
    if native_index is None:
        native_index = index
    xml, target, model, auth_changed = _validate(original, index, base, native, native_index)
    report = dict(schema=1, kind='activity-persist', status='PASS', ok=True, dry_run=output is None,
                  source=original.identity(), edited=base.identity(), learned=native.identity(),
                  index=index, native_index=native_index, device=target['device'], scope=target['scope'],
                  peer=target['peer'], event=target['event'], changed=True, changes=list(_TAGS),
                  native_auth_changed=auth_changed, authentication='UNKNOWN', verified=False,
                  output=None, delivery_ready=False)
    if output is None:
        return report
    dest = pka._path(output)

    def stage(path):
        fmt = base.container.format_name
        path.write_bytes(pkt_core.encode_bytes(xml, fmt))
        saved = pka.read_activity(path)
        if saved.container.format_name != fmt or saved.xml != xml:
            raise ValueError('回读后的活动格式或载荷不符')
        engine, address, _ = _network(saved, index, target)
        remove = []
        for tag in _TAGS:
            anchor, entry = _sticky(engine, tag, target['scope'], learned=True)
            start, _, _, end = saved.bounds(entry)
            if saved.bounds(anchor)[3] != start or _mac(_ADDRESS.fullmatch(entry.text.strip())[1]) != address:
                raise ValueError('回读后的学习行位置或实际网卡地址不符')
            remove.append((start, end, b''))
        if splice(saved.xml, remove) != base.xml or not pka_audit.audit(saved, index, requirements=model)['ok']:
            raise ValueError('回读件出现额外修改或目标配置差异')
        if any(p.read_bytes() != doc.container.raw for p, doc in zip(paths, docs)):
            raise ValueError('另存期间输入文件发生变化')
        return saved.identity()

    return dict(report, output=str(dest), result=publish_file(dest, stage), verified=True, outside_unchanged=True)
