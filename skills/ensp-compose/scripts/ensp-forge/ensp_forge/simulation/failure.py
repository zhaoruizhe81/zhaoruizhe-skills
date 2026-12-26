"""在独立规划副本重算故障后的稳态，保留前后双向路径。"""

from copy import deepcopy
from ipaddress import IPv4Address, IPv4Network

from . import Simulator, _evaluate


def scenario(plan, failures, query):
    after = deepcopy(plan)
    withdrawals = []
    down = set()
    names = {d.name for d in plan.devices}
    for expression in failures:
        kind, *fields = expression.split(':')
        if not fields or fields[0] not in names:
            raise ValueError(f'故障设备不存在 {expression}')
        name = fields[0]
        if kind == 'device' and len(fields) == 1:
            down.add(name)
        elif kind == 'link' and len(fields) == 2:
            matches = [l for l in after.links if (name, fields[1]) in ((l.a, l.a_port), (l.b, l.b_port))]
            if len(matches) != 1:
                raise ValueError(f'故障链路端口未连接或不唯一 {expression}')
            after.links.remove(matches[0])
        elif kind == 'route' and len(fields) in (2, 3):
            withdrawals.append((name, IPv4Network(fields[1]), IPv4Address(fields[2]) if len(fields) == 3 else None))
        else:
            raise ValueError('使用 device:设备、link:设备:接口 或 route:设备:前缀[:下一跳]')
    after.links = [l for l in after.links if l.a not in down and l.b not in down]
    for name in down:
        d = after.device(name)
        d.loopback = None
        d.routes = []
        d.ospf = None
    baseline = _evaluate(plan, Simulator(plan), query)
    result = _evaluate(after, Simulator(after, withdrawals, down), query)
    result['failures'] = list(failures)
    result['baseline'] = baseline['flows']
    def path(flow):
        return [(direction, s['device'], s.get('out_port'), s.get('next_hop'), s.get('peer')) for direction in ('forward', 'reverse')
                for s in flow[direction] if s['kind'] in ('route', 'link')]
    for old, flow in zip(baseline['flows'], result['flows']):
        flow['before'] = old['outcome']
        flow['rerouted'] = old['outcome'] == flow['outcome'] == 'allow' and path(old) != path(flow)
    return result
