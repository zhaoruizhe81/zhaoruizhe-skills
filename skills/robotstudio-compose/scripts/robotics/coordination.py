"""Snapshot-based ownership, wait-for edges and compact records for the v2 clock."""

import math
from bisect import bisect_left
from collections import defaultdict

FAILURES = {
    'deadlock': '任务等待成环',
    'wait_timeout': '等待超时',
    'occupied': '物料或夹具已占用',
    'release_empty': '未持有指定物料',
    'grip_miss': '夹具未到达物料中心',
    'lock': '未持有资源',
}


def dependency(p, sid, cmd, owner_step, since, t):
    """Identify the acquisition or pending write as well as the blocked action."""
    task = sid.split('/')[0]
    owner = owner_op = None
    if owner_step:
        owner, index = owner_step.split('/')
        owner_op = p['tasks'][owner]['steps'][int(index) - 1]['op']
    field = next(k for k in ('resource', 'signal', 'item') if k in cmd)
    row = {
        't': t,
        'since': since,
        'elapsed': round(t - since, 9),
        'waiter': task,
        'step': sid,
        'op': cmd['op'],
        'robot': p['tasks'][task].get('robot'),
        'target': cmd[field],
        'owner': owner,
        'owner_step': owner_step,
        'owner_robot': p['tasks'][owner].get('robot') if owner else None,
        'owner_op': owner_op,
        field: cmd[field],
    }
    if field == 'signal':
        row['value'] = cmd['value']
    return row


def failure(code, row, **extra):
    return dict(row, code=code, detail=f'{FAILURES[code]} {row["target"]}', **extra)


def cycle(edges):
    """Each task has at most one outgoing edge. Exclude tails and order disjoint rings."""
    seen = set()
    rings = []
    for node in edges:
        path = {}
        while node in edges and node not in seen:
            path[node] = len(path)
            seen.add(node)
            node = edges[node]['owner']
        if node in path:
            ring = list(path)[path[node] :]
            i = ring.index(min(ring))
            rings.append(ring[i:] + ring[:i])
    return [edges[k] for k in min(rings)] if rings else []


class Evidence:
    """Coalesce adjacent intervals without storing one graph per frame."""

    def __init__(self):
        self.waits = []
        self.latest = {}
        self.arbitration = []
        self.parallel = []
        self.shared = False

    def wait(self, row, start):
        last = self.latest.get(row['waiter'])
        if last and last['owner_step'] == row['owner_step'] and last['t'] == start:
            last.update(t=row['t'], elapsed=row['elapsed'])
        else:
            self.latest[row['waiter']] = dict(row, start=start)
            self.waits.append(self.latest[row['waiter']])

    def grant(self, t, resource, contenders):
        winner = contenders[0]
        self.shared |= len(contenders) > 1
        self.arbitration.append(
            {
                't': t,
                'resource': resource,
                'owner': winner.split('/')[0],
                'step': winner,
                'contenders': contenders,
            }
        )

    def holding(self, start, end, holders):
        if len(holders) < 2:
            return
        last = self.parallel[-1] if self.parallel else None
        if last and last['holders'] == holders and last['end'] == start:
            last['end'] = end
        else:
            self.parallel.append({'start': start, 'end': end, 'holders': holders})

    def export(self, failed):
        if self.parallel or self.shared or failed:
            return {'parallel': self.parallel, 'arbitration': self.arbitration, 'waits': self.waits}
        return None


class Coordinator:
    def __init__(self, p, block):
        self.p = p
        self.log = Evidence()
        self.grips, self.locks = {}, {}
        self.writers = {}
        for name, task in p['tasks'].items():
            for i, cmd in enumerate(task['steps']):
                if cmd['op'] not in ('set', 'sample') or cmd.get('signal') in (None, block):
                    continue
                for value in (True, False) if cmd['op'] == 'sample' else (cmd['value'],):
                    self.writers.setdefault((cmd['signal'], value), (name, []))[1].append(i)

    def begin(self, jobs):
        self.positions = {k: job['i'] for k, job in jobs.items()}
        self.requests = defaultdict(list)
        self.edges = {}
        self.conflicts = []
        self.expired = []

    def writer(self, cmd):
        source = self.writers.get((cmd['signal'], cmd['value']))
        if source:
            task, indices = source
            i = bisect_left(indices, self.positions[task])
            if i < len(indices):
                return f'{task}/{indices[i] + 1}'
        return None

    def tick(self, sid, cmd, since, elapsed, prev, new):
        name = sid.split('/')[0]
        op = cmd['op']
        if op == 'wait':
            if prev['signals'][cmd['signal']] == cmd['value']:
                return True
            owner = self.writer(cmd)
        elif op in ('acquire', 'free'):
            res = cmd['resource']
            if op == 'free':
                if prev['locks'].get(res) != name:
                    row = dependency(self.p, sid, cmd, self.locks.get(res), since, new['t'])
                    self.conflicts.append(failure('lock', row))
                    return False
                del new['locks'][res]
                return True
            if res not in prev['locks']:
                self.requests[res].append(sid)
                if res not in new['locks']:
                    new['locks'][res] = name
                    self.locks[res] = sid
                    return True
            owner = self.locks[res]
        else:
            return self.payload(sid, self.p['tasks'][name]['robot'], cmd, prev, new)

        edge = dependency(self.p, sid, cmd, owner, since, new['t'])
        self.edges[name] = edge
        self.log.wait(edge, prev['t'])
        if elapsed + 1e-10 >= cmd.get('timeout', self.p['timeout']):
            self.expired.append(edge)
        return False

    def payload(self, sid, rid, cmd, prev, new):
        item = cmd['item']
        state = new['robots'][rid]
        held = state['held']
        occupied = any(r['held'] == item for f in (prev, new) for r in f['robots'].values())
        if cmd['op'] == 'release':
            if held == item:
                state['held'] = None
                return True
            code = 'release_empty'
        elif held or occupied:
            code = 'occupied'
        elif math.dist(state['tcp'], prev['items'][item]) > 0.001:
            code = 'grip_miss'
        else:
            self.grips[item] = sid
            state['held'] = item
            new['items'][item] = state['tcp']
            return True
        owner = self.grips.get(item if occupied else held)
        row = dependency(self.p, sid, cmd, owner, prev['t'], new['t'])
        self.conflicts.append(
            failure(code, row, held=held, tcp=state['tcp'], position=prev['items'][item])
        )
        return False

    def finish(self, prev, new):
        for resource, contenders in self.requests.items():
            self.log.grant(new['t'], resource, contenders)
        holders = {rid: r['held'] for rid, r in prev['robots'].items() if r['held']}
        self.log.holding(prev['t'], new['t'], holders)
        if self.conflicts:
            return self.conflicts[0]
        ring = cycle(self.edges)
        if ring:
            return failure('deadlock', ring[0], cycle=ring)
        if self.expired:
            return failure('wait_timeout', self.expired[0])
        return None
