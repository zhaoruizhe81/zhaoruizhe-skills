"""按题面操作顺序归并目标。表格是约束，保存是一个时点，检查不改变配置。"""
from __future__ import annotations

from collections import defaultdict


def _key(event):
    return event['device'], event['scope'], event['field']


def _equal(a, b):
    return (a['op'] == 'remove') == (b['op'] == 'remove') and a['value'] == b['value']


def reduce_events(events, review):
    """状态引用事件 ID，保留被覆盖的旧值和覆盖它的事件。"""
    declarations = defaultdict(list)
    current, saved, saves = {}, {}, []
    temporary, checks, operations = [], [], []
    issues = set()

    def replace(old, new, reason):
        if old['op'] == 'set':
            temporary.append(dict(event=old['id'], until=new['id'], reason=reason))

    def running(device):
        return {k: v for k, v in current.items() if k[0] == device and k[-1] != 'peer'}

    for event in events:
        key, op, device = _key(event), event['op'], event['device']
        if op in ('reset', 'reload', 'clear', 'stage'):
            operations.append(event['id'])
        if op == 'declare':
            declarations[key].append(event)
        elif op in ('set', 'remove'):
            if not device or not key[1] or not key[2]:
                review.append(dict(code='missing-context', block=event['block']))
                continue
            old = current.get(key)
            if old and not _equal(old, event):
                if (old['op'] == op == 'set' and old['step'] == event['step']
                        and {old['source'], event['source']} == {'prose', 'ios'}):
                    review.append(dict(code='conflicting-requirements', block=event['block'],
                                       related=[old['block']], device=device, scope=key[1], field=key[2]))
                    issues.add(key)
                    continue
                if op == 'remove' and old['op'] == 'set':
                    previous = event.get('removed_value', event['value'])
                    if previous is not None and old['value'] != previous:
                        review.append(dict(code='removal-mismatch', block=event['block'], related=[old['block']]))
                        issues.add(key)
                        continue
                replace(old, event, 'withdrawn' if op == 'remove' else 'replaced')
            current[key] = event
        elif op == 'save':
            saved[device] = (event, running(device))
            saves.append(dict(device=device, event=event['id'], includes=[
                item['id'] for item in saved[device][1].values() if item['op'] == 'set']))
        elif op == 'reset':
            # 删除启动配置并不立刻清空运行配置，删除 vlan.dat 也不是清空 NVRAM。
            if event['value'] in ('erase startup-config', 'write erase', 'erase nvram:'):
                saved.pop(device, None)
        elif op == 'reload':
            restore = saved.get(device, (None, {}))[1]
            for k, old in running(device).items():
                if k not in restore or not _equal(restore[k], old):
                    replace(old, event, 'reload')
                del current[k]
            current.update(restore)
        elif op in ('show', 'check'):
            checks.append(event['id'])
        elif op == 'unknown':
            review.append(dict(code='unrecognized-command', block=event['block']))

    final = dict(configuration=[], absent=[], connections=[])
    for key in dict.fromkeys([*declarations, *current]):
        if key in issues:
            continue
        declared = declarations.get(key, [])
        target = current.get(key) or declared[0]
        if target.get('temporary_hint'):
            review.append(dict(code='temporary-without-restoration', block=target['block'],
                               device=key[0], scope=key[1], field=key[2]))
            issues.add(key)
            continue
        if any(not _equal(d, target) for d in declared):
            review.append(dict(code='conflicting-requirements', block=target['block'],
                               related=[d['block'] for d in declared], device=key[0],
                               scope=key[1], field=key[2]))
            issues.add(key)
            continue
        group = 'connections' if key[2] == 'peer' else (
            'absent' if target['op'] == 'remove' else 'configuration')
        final[group].append(dict(device=key[0], scope=key[1], field=key[2], value=target['value'],
                                 event=target['id'], declarations=[d['id'] for d in declared]))

    # 保存点只包含当时已给出的 IOS 操作，排除表格声明、终端地址和物理换线。
    persistence = []
    devices = dict.fromkeys([*saved, *(k[0] for k, e in current.items() if e['source'] == 'ios')])
    for device in devices:
        last_save, at_save = saved.get(device, (None, {}))
        changes = []
        for key, event in running(device).items():
            if key in issues or key in at_save and _equal(event, at_save[key]):
                continue
            if key not in at_save and event['op'] == 'remove':
                # 一个临时值在下次保存前已撤销，不能推出上次保存时默认值是什么。
                continue
            changes.append(event['id'])
        persistence.append(dict(device=device, last_save=last_save['id'] if last_save else None,
                                not_confirmed_saved=changes))
    return dict(final=final, temporary=temporary, saves=saves, persistence=persistence,
                checks=checks, operations=operations)
