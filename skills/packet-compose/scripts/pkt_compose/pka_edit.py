"""按外部已确认的作答快照编译题面，预演或独占另存。"""
from __future__ import annotations

from collections import defaultdict
from ipaddress import IPv4Interface
import json
from pathlib import Path
import re

import pkt_core
from pkt_edit import Fragment, element, one, splice
from pkt_topology import PORT_TYPE_PREFIX, Topology, device_references, parse_devices, parse_port_table

from . import pka, pka_plan
from .files import publish_file
from .pka_plan import Unsupported


def _nic(engine):
    ports = [p for p in engine.iter('PORT') if p.find('IP') is not None
             and p.findtext('TYPE') != 'eBluetooth']
    if len(ports) != 1 or ports[0].findtext('TYPE') not in PORT_TYPE_PREFIX:
        raise Unsupported('终端需要唯一可识别的有线 IPv4 网卡')
    port = ports[0]
    name = PORT_TYPE_PREFIX[one(port, 'TYPE').text]
    if 'ethernet' not in name:
        raise Unsupported('终端网卡类型不受支持')
    return port, {name, name + '0'}


def _put(part, node, tag, value, *, add=False):
    field = one(node, tag, optional=True)
    if field is not None:
        part.set_text(field, value)
    elif add:
        part.append(node, element(tag, value))


def _host(part, engine, rows, modern):
    port, names = _nic(engine)
    for row in rows:
        field, value = row['field'], row['value']
        if field == 'ipv4' and row['scope'] == 'interface:NIC' and value and value != 'dhcp':
            ip = IPv4Interface(value)
            part.set_text(one(port, 'IP'), str(ip.ip))
            part.set_text(one(port, 'SUBNET'), str(ip.netmask))
            _put(part, port, 'PORT_DHCP_ENABLE', 'false', add=modern)
            for entry in engine.findall('DHCP_CLIENT/PORT_DATA_MAP/PORT_DATA_ENTRY'):
                if (one(entry, 'PORT').text or '').lower() in names:
                    part.replace(entry, b'')
        elif field == 'default_gateway' and row['scope'] == 'global' and value:
            _put(part, engine, 'GATEWAY', value, add=True)
            _put(part, port, 'PORT_GATEWAY', value, add=modern)
        else:
            raise Unsupported(f"{row['event']} 暂不支持该终端目标")


def _wires(network, refs):
    wires = {}
    for link in network.findall('LINKS/LINK'):
        cable = one(link, 'CABLE')
        fields = [f for f in cable if f.tag in ('FROM', 'PORT', 'TO')]
        if [f.tag for f in fields] != ['FROM', 'PORT', 'TO', 'PORT']:
            raise Unsupported('链路端点结构不明确')
        ends = []
        for dev, port in ((fields[0], fields[1]), (fields[2], fields[3])):
            if dev.text not in refs or not port.text or len(dev) or len(port):
                raise Unsupported('链路引用未对应唯一设备与接口')
            ends.append((refs[dev.text]['name'], port.text.lower()))
        functional = one(cable, 'FUNCTIONAL', optional=True)
        valid = (one(link, 'TYPE').text == 'eCopper' and one(cable, 'TYPE').text in
                 ('eStraightThrough', 'eCrossOver') and (functional is None or functional.text == 'true'))
        for a, b in (ends, ends[::-1]):
            if a in wires:
                raise Unsupported('现有链路重复占用同一端口')
            wires[a] = b, valid
    return wires


def _confirm(network, refs, engines, plan):
    """核对原线两端。动态学习只能在 PT 中观察，不离线写入已学习地址。"""
    connections = plan['final']['connections']
    sticky = [r for r in plan['final']['configuration'] if r['field'] == 'port_security.sticky' and r['value']]
    if not connections and not sticky:
        return
    wires = _wires(network, refs)
    checked = {}
    for row in connections:
        device, scope, peer = row['device'], row['scope'], row['value']
        port = scope.partition(':')[2].lower()
        if (device not in engines or peer not in engines or engines[device].findtext('TYPE', '').lower() != 'switch'
                or engines[peer].findtext('TYPE', '').lower() != 'pc'):
            raise Unsupported(f"{row['event']} 需要已知交换机和 PC")
        _, names = _nic(engines[peer])
        opposite, valid = wires.get((device, port), ((None, None), False))
        if (not valid or opposite[0] != peer or opposite[1] not in names
                or sum((peer, name) in wires for name in names) != 1):
            raise Unsupported(f"{row['event']} 现有链路与最终接线不符，请在 PT 核对")
        checked[device, scope] = row
    for row in sticky:
        peer = checked.get((row['device'], row['scope']))
        plan['runtime'].append(dict(kind='sticky-learning', status='UNKNOWN', event=row['event'],
                                    device=row['device'], scope=row['scope'], peer=peer['value'] if peer else None,
                                    connection=peer['event'] if peer else None))


def _vlan_table(part, root, wanted, reset):
    table = one(root, 'VLANS', optional=True)
    existing = {}
    if table is not None:
        for node in table.findall('VLAN'):
            vid = node.get('number', '')
            if not re.fullmatch('[1-9][0-9]{0,3}', vid) or int(vid) > 4094 or int(vid) in existing:
                raise Unsupported('原有 VLAN 表编号异常或重复')
            existing[int(vid)] = node
    if reset:
        for vid in set(existing) - wanted - {1, 1002, 1003, 1004, 1005}:
            part.replace(existing.pop(vid), b'')
    extra = ' rspan="0"' if any('rspan' in v.attrib for v in existing.values()) else ''
    additions = b''.join(f'<VLAN number="{n}" name="VLAN{n:04d}"{extra}/>'.encode()
                         for n in sorted(wanted - set(existing)))
    if additions:
        if table is None:
            part.append(root, b'<VLANS>' + additions + b'</VLANS>')
        else:
            part.append(table, additions)
    ids = set(existing) | wanted
    _put(part, root, 'VLAN_COUNT', str(len(ids)))
    return {n: (existing[n].get('name') if n in existing else f'VLAN{n:04d}') for n in ids}


def _vlans(part, engine, rows, reset, persist):
    wanted = {int(r['scope'].split(':')[1]) for r in rows if r['field'] == 'vlan' and r['value'] is True}
    access = {r['value'] for r in rows if r['field'] == 'access_vlan' and r['value']}
    if not (wanted or access or reset):
        return
    vlans = _vlan_table(part, engine, wanted, reset)
    if access - vlans.keys() - {1}:
        raise Unsupported('接入口所需 VLAN 未声明且原表中不存在')
    if persist:
        files = [f for f in engine.findall('FILE_MANAGER//FILE') if f.findtext('NAME') == 'vlan.dat']
        if len(files) > 1:
            raise Unsupported('存在多份 vlan.dat')
        if files:
            flash = one(files[0], 'FILE_CONTENT')
            if _vlan_table(part, flash, wanted, reset) != vlans:
                raise Unsupported('运行 VLAN 表与 vlan.dat 存在未解释的差异')


def _ios(part, engine, goals, persist):
    running = one(engine, 'RUNNINGCONFIG')
    startup = one(engine, 'STARTUPCONFIG', optional=True)
    for tag in (running, startup if persist else None):
        if tag is None:
            continue
        _, start, end, _ = part.bounds(tag)
        if ((tag.text or '').strip() or any(start <= pos < end for _, pos, _ in part.markup)
                or any(n.tag != 'LINE' or len(n) or n.attrib or (n.tail or '').strip()
                       or '\n' in (n.text or '') or '\r' in (n.text or '') for n in tag)):
            raise Unsupported('IOS 配置中含有扩展字段或混合文本')
    old = [line.text or '' for line in running]
    lines = pka_plan.merge(old, goals)
    body = b''.join(element('LINE', line) for line in lines)
    if old != lines:
        part.set_inner(running, body)
    if persist:
        if startup is None:
            part.after(running, b'<STARTUPCONFIG>' + body + b'</STARTUPCONFIG>')
        elif [line.text or '' for line in startup] != lines:
            part.set_inner(startup, body)


def _switch(part, node, engine, rows, auth, absent, reset, persist):
    physical = [p for p in engine.iter('PORT') if len(p)]
    ports = parse_port_table(node)[0]['ports']
    for row in rows:
        scope, field = row['scope'], row['field']
        if field == 'hostname' and row['value']:
            _put(part, engine, 'SYS_NAME', row['value'])
        if not scope.startswith('interface:') or scope.startswith('interface:Vlan'):
            continue
        record = ports.get(scope.split(':')[1].lower())
        if not record or 'port_index' not in record:
            raise Unsupported(f"{row['event']} 交换机端口未由原稿硬件确认")
        port = physical[record['port_index']]
        if field == 'enabled':
            _put(part, port, 'POWER', str(row['value']).lower())
        if row['event'] in absent and field in ('speed', 'duplex'):
            tag = 'AUTONEGOTIATEBANDWIDTH' if field == 'speed' else 'AUTONEGOTIATEDUPLEX'
            _put(part, port, tag, 'true')
    config = [r for r in rows if r['field'] != 'peer']
    if config:
        _vlans(part, engine, config, reset, persist)
        _ios(part, engine, pka_plan.targets(config, auth, absent), persist)


def _compile(activity, plan, persist):
    snapshot = plan['snapshot']
    network = one(activity.snapshots[snapshot['index'] - 1], 'NETWORK')
    devices = one(network, 'DEVICES')
    part = Fragment(activity.raw(devices))
    nodes, engines = {}, {}
    for node in part.root.findall('DEVICE'):
        engine = one(node, 'ENGINE')
        name = one(engine, 'NAME').text
        one(engine, 'TYPE')
        one(engine, 'SAVE_REF_ID', optional=True)
        if not name or name in nodes:
            raise Unsupported('设备名缺失或重复')
        nodes[name], engines[name] = node, engine
    issues = []
    refs = device_references(Topology(snapshot['version'], parse_devices(part.root), [], []), issues)
    if issues:
        raise Unsupported('作答网络设备标识不完整或不唯一')
    _confirm(network, refs, engines, plan)
    grouped = defaultdict(list)
    for rows in plan['final'].values():
        for row in rows:
            grouped[row['device']].append(row)
    if not grouped:
        raise Unsupported('题面没有可应用的最终目标')
    absent = {r['event'] for r in plan['final']['absent']}
    auth = pka_plan.credentials(activity, plan)
    changes = []
    for name, rows in grouped.items():
        engine = engines.get(name)
        if engine is None:
            raise Unsupported(f"{rows[0]['event']} 题面设备未在作答网络中找到")
        start = len(part.changes)
        kind = engine.findtext('TYPE', '').lower()
        if kind == 'pc':
            _host(part, engine, rows, snapshot['tag'] == 'PACKETTRACER5')
        elif kind == 'switch':
            _switch(part, nodes[name], engine, rows, auth, absent, name in plan['vlan_resets'], persist)
        else:
            raise Unsupported(f"{rows[0]['event']} 设备类型尚不支持")
        if len(part.changes) > start:
            changes.append(dict(device=name, edits=len(part.changes) - start,
                                events=[r['event'] for r in rows if r['field'] != 'peer']))
    begin, _, _, end = activity.bounds(devices)
    return splice(activity.xml, [(begin, end, part.finish())]), changes


def _prepare(activity, index, persist):
    report = pka_plan.describe(activity, index)
    xml, changes = activity.xml, []
    if not report['review']:
        try:
            xml, changes = _compile(activity, report, persist)
        except Unsupported as exc:
            report['review'].append(dict(code='unsupported-edit', reason=str(exc)))
        except ValueError:
            report['review'].append(dict(code='ambiguous-structure', reason='设备、配置或接口字段缺失或不唯一'))
    report['summary'].update(review=len(report['review']), runtime=len(report['runtime']),
                             changed_devices=len(changes))
    ok = not report['review']
    report.update(ok=ok, status='PASS' if ok else 'UNKNOWN', changes=changes, changed=xml != activity.xml)
    return report, xml


def plan(activity, index) -> dict:
    """索引从 1 起，由调用方确认身份。返回可经 JSON 往返的脱敏规划。"""
    return _prepare(activity, index, True)[0]


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def apply(source, index, plan, output=None, *, persist=True) -> dict:
    """重新编译原稿并核对完整规划。预览不写文件，正式输出先独立解码回读。"""
    if type(persist) is not bool:
        raise ValueError('persist 须为布尔值')
    if isinstance(source, pka.Activity):
        if output is not None:
            raise ValueError('另存须传原稿路径，以便发布前复核原稿')
        original = source
    else:
        original = pka.read_activity(source)
    if (not isinstance(plan, dict) or plan.get('source') != original.identity()
            or not isinstance(plan.get('snapshot'), dict) or plan['snapshot'].get('index') != index):
        raise ValueError('规划与原稿或作答快照索引不符')
    expected, xml = _prepare(original, index, True)
    if _canonical(plan) != _canonical(expected):
        raise ValueError('规划已改变，请从同一原稿和作答快照重新生成')
    if not persist and expected['ok']:
        expected, xml = _prepare(original, index, False)
    report = {k: expected[k] for k in ('schema', 'ok', 'status', 'source', 'snapshot', 'changed', 'changes',
                                        'summary', 'runtime', 'review')}
    report.update(kind='activity-edit', persist=persist, output=None, verified=False, dry_run=output is None)
    if output is None or not report['ok']:
        return report
    dest = pka._path(output)

    def stage(path):
        container = original.container
        path.write_bytes(pkt_core.encode_bytes(xml, container.format_name) if report['changed'] else container.raw)
        saved = pka.read_activity(path)
        if saved.container.format_name != container.format_name or saved.xml != xml:
            raise ValueError('另存件格式或载荷与预演不一致')
        # 用两次解析得到的各自区间比较，覆盖活动定义、其他快照、接线和末尾 NUL。
        def outside(activity):
            node = one(activity.snapshots[index - 1], 'NETWORK/DEVICES')
            start, _, _, end = activity.bounds(node)
            return activity.xml[:start], activity.xml[end:]

        if outside(original) != outside(saved):
            raise ValueError('作答网络设备区外的字节有变化')
        check, _ = _prepare(saved, index, persist)
        if not check['ok'] or check['changed']:
            raise ValueError('另存件回读后仍有待应用目标')
        if Path(source).read_bytes() != container.raw:
            raise ValueError('另存期间原稿发生变化，已停止发布')
        return saved.identity()

    result = publish_file(dest, stage)
    return dict(report, output=str(dest), result=result, verified=True, outside_unchanged=True)
