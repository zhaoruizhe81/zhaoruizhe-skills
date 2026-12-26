"""终端摘要。完整逐跳数据保留在 JSON。"""


def _path(steps):
    parts = []
    for step in steps:
        device = step['device']
        kind = step['kind']
        if kind == 'route':
            route = step['selection']
            parts.append(f"{device} {step['outgoing']} {route['kind']} {route['prefix'] or 'default'} via {step['next_hop']}")
        elif kind == 'link':
            tag = step['tag'] if step['tag'] is not None else '无标签'
            parts.append(f"{device} {step['out_port']} → {step['peer']} {step['in_port']} ({tag})")
        elif kind in ('acl', 'nat'):
            text = f"{device} {step['interface']} {step['direction']} ACL {step['acl']} rule {step['rule']} {step['action']}"
            if 'translated_source' in step:
                text += f" NAT {step['source']} → {step['translated_source']}"
            parts.append(text)
        elif kind == 'reverse_nat':
            parts.append(f"{device} 反向 NAT {step['destination']} → {step['translated_destination']}")
        elif kind == 'session_reply':
            parts.append(f"{device} {step['interface']} 已有会话应答，保留源地址 {step['source']}")
        else:
            parts.append(f"到达 {device} {step['address']}")
    return '\n    '.join(parts)


def render(report):
    lines = ['离线推演 · ' + ('磁盘工程' if report.get('input') == 'topo' else '规划稳定态')]
    for item in report.get('issues', []):
        lines.append(f"{item['level']} {item['where']} {item['message']}")
    for host, lease in report.get('leases', {}).items():
        lines.append(f"模拟 DHCP {host} {lease.get('address') or lease.get('reason')}")
    for row in report.get('inactive', []):
        lines.append(f"未接通 {row['device']} {row['interface']} {row['prefix']}")
    for item in report.get('conflicts', []):
        lines.append(f"DHCP {item['server']} {item['interface']} {item['reason']} {item['address']} {item['owner']}")
    if 'ospf' in report:
        lines.append(f"OSPF 邻接 {len(report['ospf']['adjacencies'])} 对，详细路由见 --json")
        for note in report['ospf']['notes']:
            lines.append(f"{note['device']} {note.get('interface', '')} {note['reason']}")
    if 'matrix' in report:
        labels = dict(allow='放通', deny='阻断', abnormal='异常', pending='待验')
        if not report['matrix']:
            lines.append('至少需要两个终端')
        for row in report['matrix']:
            lines.append(f"IPv{row['family']} {row['source']} → {row['destination']} "
                         f"{labels[row['status']]} {row['reason']}".rstrip())
        lines.append(' · '.join(f'{labels[k]} {v}' for k, v in report['summary'].items()))
    if report.get('failures'):
        lines.append('故障 ' + '、'.join(report['failures']))
    for flow in report.get('flows', []):
        if 'before' in flow:
            lines.append(f"故障前 {flow['before']}，故障后 {flow['outcome']}" + ('，切换至备用路径' if flow['rerouted'] else ''))
        lines.append(f"[{flow['status']}] {flow['source']} → {flow['destination']} IPv{flow['family']} "
                     f"{flow['protocol'] or '协议未指定'} 预期 {flow['expect'] or '未指定'} 推演 {flow['outcome']}")
        for direction, title in [('forward', '去程'), ('reverse', '回程')]:
            if flow[direction]:
                lines.append(f"  {title}\n    {_path(flow[direction])}")
        if 'failure' in flow:
            failure = flow['failure']
            lines.append(f"  {failure['direction']} {failure['device']} {failure['interface']} {failure['reason']}")
        if 'control' in flow:
            lines.append(f"  对照 {flow['control']['source']} {flow['control']['outcome']}")
        if flow.get('reason') and flow['reason'] != flow.get('failure', {}).get('reason'):
            lines.append('  ' + flow['reason'])
    return '\n'.join(lines)
