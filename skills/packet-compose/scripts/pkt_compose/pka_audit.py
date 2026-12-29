"""对照题面逐项核验一份作答快照。离线结论与实机检查相互独立。"""
from __future__ import annotations

from collections import Counter

from . import pka_requirements
from .pka_state import AUTH, Snapshot


_GROUPS = ('configuration', 'absent', 'connections')
_HINTS = {
    'ipv4': '核对网卡或接口的地址、掩码及 DHCP 模式。',
    'default_gateway': '核对默认网关，终端需要同时检查设备和网卡两处记录。',
    'hostname': '核对 IOS hostname，画布名称与主机名分别保存。',
    'vlan': '核对 VLAN 数据库和 show vlan brief，确认目标 VLAN 存在或已按题意删除。',
    'access_vlan': '核对端口的接入 VLAN，检查是否误设为 Trunk 或三层接口。',
    'mode': '核对 switchport mode 和接口类型。',
    'enabled': '核对电源与接口管理状态，再用 show ip interface brief 检查链路。',
    'peer': '按最终接线恢复两端的物理接口，检查端口占用、线缆和电源。',
    'login': '核对整段线路的 login 设置与认证方式。',
    'port_security': '核对端口安全开关、上限、违规动作和 Sticky 学习，再实测端口状态。',
    'static_mac': '核对指定 VLAN 中的静态 MAC 绑定，区分动态学习与 Sticky 记录。',
    'speed': '核对接口速率设置和物理口自动协商开关。',
    'duplex': '核对接口双工设置和物理口自动协商开关。',
}


def _status(items):
    values = {item['status'] for item in items}
    if 'FAIL' in values:
        return 'FAIL'
    return 'PASS' if values == {'PASS'} else 'UNKNOWN'


def _counts(items):
    counts = Counter(item['status'] for item in items)
    return dict(total=sum(counts.values()), passed=counts['PASS'], failed=counts['FAIL'], unknown=counts['UNKNOWN'])


def _origin(event):
    return {k: event[k] for k in ('page', 'task', 'step', 'block', 'support', 'mentions') if k in event}


def _expect(target, absent):
    field = target['field']
    if field in AUTH or field == 'vlan':
        return not absent
    return None if absent else target['value']


def _compare(fact, expected):
    if 'status' not in fact:
        if type(fact['actual']) is type(expected) and fact['actual'] == expected:
            fact['status'] = 'PASS'
        else:
            fact.update(status='FAIL', reason='未找到对应设置' if fact['actual'] is None else '实际值与目标不符')
    return fact


def _check(network, target, group, events, connections):
    name, scope, field = (target[k] for k in ('device', 'scope', 'field'))
    absent = group == 'absent'
    expected = _expect(target, absent)
    matches = network.find(name)
    saved = None
    if len(matches) != 1:
        current = dict(path='DEVICES', actual=None, status='UNKNOWN' if matches else 'FAIL',
                       reason='设备名有歧义' if matches else '找不到目标设备')
    else:
        device = matches[0]
        if group == 'connections':
            current = _compare(network.connection(device, scope), expected)
        else:
            current = _compare(device.read(device.running, scope, field, absent), expected)
            if not device.host:
                saved = _compare(device.read(device.startup, scope, field, absent), expected)
                if field in AUTH and not absent and current['status'] == saved['status'] == 'PASS':
                    saved.update(device.running.compare_auth(device.startup, scope, field))
                if field == 'port_security.sticky' and expected:
                    peers = [c for c in connections if c['device'] == name and c['scope'] == scope]
                    for config, fact in ((device.running, current), (device.startup, saved)):
                        if fact['status'] != 'FAIL' and fact.get('stored_addresses'):
                            fact.update(network.sticky_peer(device, scope, config, peers))
    status = _status([current] if saved is None else [current, saved])
    return dict(group=group, device=name, scope=scope, field=field, event=target['event'],
                source=_origin(events[target['event']]), declarations=target.get('declarations', []),
                expected=expected, running=current, startup=saved, status=status)


def _differences(checks):
    for row in checks:
        field = row['field'].partition('.')[0]
        for phase in ('running', 'startup'):
            fact = row[phase]
            if fact is None or fact['status'] == 'PASS':
                continue
            if fact['path'] == 'DEVICES':
                hint = '核对作答快照、设备名称和 IOS 主机名，排除重名。'
            elif row['field'] == 'port_security.sticky' and fact.get('stored_addresses'):
                hint = '对照最终接线网卡、地址上限和学习行，核实端口安全表后保存并重开复查。'
            elif phase == 'startup' and field == 'vlan':
                hint = '核对 flash:vlan.dat 中的 VLAN 表，重开和断电后再查 show vlan brief。'
            elif phase == 'startup':
                hint = '先确认运行配置，再执行 copy running-config startup-config，另存并重开核对。'
            elif field in AUTH:
                hint = '按原题核对认证范围和口令设置，实机验证登录。'
            else:
                hint = _HINTS.get(field, '对照题面来源，在目标 PT 中逐项核实。')
            detail = {k: row[k] for k in ('device', 'scope', 'field', 'event', 'source', 'expected', 'group')}
            yield dict(detail, phase=phase, suggestion=hint, **fact)


def _persistence(checks, model):
    timeline = {row['device']: row for row in model['persistence']}
    names = dict.fromkeys([*timeline, *(r['device'] for r in checks if r['startup'] is not None)])
    for name in names:
        rows = [c for c in checks if c['device'] == name and c['startup'] is not None]
        source = timeline.get(name, {})
        yield dict(device=name, last_save=source.get('last_save'),
                   not_confirmed_saved=source.get('not_confirmed_saved', []),
                   status=_status(c['startup'] for c in rows),
                   verified=[c['event'] for c in rows if c['startup']['status'] == 'PASS'],
                   failed=[c['event'] for c in rows if c['startup']['status'] == 'FAIL'],
                   restore=[c['event'] for c in rows if c['running']['status'] == 'PASS'
                            and c['startup']['status'] == 'FAIL'],
                   unknown=[c['event'] for c in rows if c['startup']['status'] == 'UNKNOWN'])


def _pending(model, events, checks):
    groups = {key: [] for key in ('learning', 'connectivity', 'observations', 'authentication', 'restore', 'scoring')}

    def add(group, action, event=None, **details):
        item = dict(status='UNKNOWN', action=action, **details)
        if event:
            item.update(event=event['id'], device=event['device'], source=_origin(event))
        groups[group].append(item)

    for key in model['checks']:
        event = events[key]
        value = event['value']
        if event['field'] == 'ping':
            fields = ('ip', 'target', 'via', 'expect', 'conditional', 'condition', 'recheck')
            add('connectivity', '按题面阶段和条件核对 ping 及回显。', event,
                **{k: value[k] for k in fields if k in value})
        elif event['op'] == 'show':
            cmd = value.replace('mac address-table', 'mac-address-table')
            learning = 'mac-address-table' in cmd or 'port-security' in cmd
            add('learning' if learning else 'observations', value, event)
    for row in checks:
        event = events[row['event']]
        if row['field'] in AUTH and row['expected']:
            add('authentication', '离线仅核对是否配置及两份记录是否一致，按原题实测认证。', event, scope=row['scope'])
        elif row['field'] == 'port_security.sticky' and row['expected']:
            saved = (row['startup'] or {}).get('stored_addresses')
            add('learning', '恢复最终接线后发起流量，检查 Sticky 地址、违规计数和端口恢复状态。', event,
                scope=row['scope'], running_addresses=row['running'].get('stored_addresses'), startup_addresses=saved)
            if saved == 0:
                add('restore', '启动配置中没有 Sticky 地址。重启后由预期主机发送流量并复核学习结果。',
                    event, scope=row['scope'])
        elif row['field'] == 'ipv4' and row['expected'] == 'dhcp':
            add('connectivity', '核验当前 DHCP 租约、网关及可达性。', event, scope=row['scope'])
    add('restore', '另存副本并独立重开，核对接口、VLAN 和地址。需要断电恢复时另测重启及重新学习。')
    add('scoring', '在目标版本读取原生评分、连通性结果和可见反馈，保存重开后再次核对。')
    return groups


def _events(model):
    events = {event['id']: event for event in model['events']}
    if len(events) != len(model['events']):
        raise ValueError('题面事件编号重复')
    for group in _GROUPS:
        targets = model['final'][group]
        if not isinstance(targets, list) or len(targets) != model['summary'][group]:
            raise ValueError('最终配置、撤销或接线条数与题面摘要不符')
        for row in targets:
            event = events[row['event']]
            if any(event[key] != row[key] for key in ('device', 'scope', 'field', 'value')):
                raise ValueError('题面目标与所引用的事件不符')
            if (group == 'connections') != (row['field'] == 'peer') or (group == 'absent') != (event['op'] == 'remove'):
                raise ValueError('题面最终目标分组错误')
    return events


def audit(activity, index, *, requirements=None) -> dict:
    """index 从 1 开始，由调用方确认。外部模型适用于题面在 PT 回存时改变的情况。"""
    if type(index) is not int or not 1 <= index <= len(activity.snapshots):
        raise ValueError('作答网络索引须为从 1 开始的有效整数')
    model = pka_requirements.analyze(activity) if requirements is None else requirements
    if not isinstance(model, dict) or model.get('kind') != 'activity-requirements' or model.get('schema') != 1:
        raise ValueError('需要完整的 PKA 题面目标模型（schema 1）')
    network = Snapshot(activity.snapshots[index - 1], activity.version)
    try:
        events = _events(model)
        final = model['final']
        checks = [_check(network, target, group, events, final['connections'])
                  for group in _GROUPS for target in final[group]]
        review = [{k: item[k] for k in ('code', 'reason', 'block', 'related') if k in item} for item in model['review']]
        pending = _pending(model, events, checks)
        persistence = list(_persistence(checks, model))
        origin = dict(external=requirements is not None, sha256=model['source']['sha256'],
                      version=model['source']['version'])
    except (KeyError, TypeError, AttributeError):
        raise ValueError('题面目标模型不完整或事件引用无效') from None
    if not checks:
        review.append(dict(code='no-targets', reason='没有可离线核验的最终配置或接线'))
    if not review and (model.get('status') != 'PASS' or not model.get('ok')):
        review.append(dict(code='requirements-unknown', reason='原题面仍有待确认项'))
    differences = list(_differences(checks))
    summary = _counts(checks)
    summary.update({group: len(model['final'][group]) for group in _GROUPS})
    for phase in ('running', 'startup'):
        facts = [c[phase] for c in checks if c[phase] is not None]
        summary[phase] = dict(_counts(facts), status=_status(facts))
    summary.update(differences=len(differences), review=len(review), pending=sum(map(len, pending.values())))
    status = _status(checks + ([{'status': 'UNKNOWN'}] if review else []))
    return dict(schema=1, kind='activity-audit', source=activity.identity(), index=index, version=network.version,
                requirements=origin, status=status, ok=status == 'PASS', summary=summary, checks=checks,
                differences=differences, review=review, persistence=persistence, pending=pending, delivery_ready=False)
