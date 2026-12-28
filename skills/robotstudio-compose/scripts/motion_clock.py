"""Propagate elapsed-time bounds along task order and the actual signal dependencies."""

from scheduler import Rejected


class Clock:
    def __init__(self, p, warn):
        self.limits = {c['expect']: c['timeout_ms'] for c in p['cases']}
        self.warn = warn
        self.windows = []
        self.estimated = {role: 0 for role in [*p['controllers'], 'cell']}
        self.since = {role: {'start': 0} for role in self.estimated}
        self.since['cell'][1, 'begin'] = 0
        self.origins = {(1, 'begin'): 0}
        self.published = {}
        self.dispatch=p['process'].get('dispatch')
        self.arrivals={}
        self.schedule={}
        # An exact local origin survives fixed delays but not an unbounded motion.
        self.local = {role: ('start', 0) for role in self.estimated}

    def check(self, name, limit, lower, estimate):
        row = dict(window=name, limit_ms=limit, minimum_ms=lower, estimate_ms=estimate)
        self.windows.append(
            dict(task=self.entry['task'], step=self.entry['step'], piece=self.entry['piece'], **row)
        )
        suggestion = '检查动作路径、速度、应答前的延时及等待起点，保持验收时限不变'
        if lower > limit:
            raise Rejected(
                'timeout', f'{name} 等待超时，耗时下界 {lower} ms 超过 {limit} ms', suggestion, **row
            )
        if estimate > limit:
            self.warn('time_risk', f'{name} 估算耗时超过时限，需原生核实', suggestion=suggestion, **row)

    def tick(self, entry, line, channel, lower, estimate):
        self.entry = entry
        op, role, piece = line[0], entry['task'], entry['piece']
        elapsed = self.since[role]
        before = self.estimated[role]
        predicted = before
        if self.dispatch:
            order=self.dispatch['orders'][piece-1]
            if op=='wait' and channel.endswith('Prep'):
                predicted=max(before,self.estimated['cell'])
            elif op=='set' and channel.endswith('Request') and line[2]:
                self.arrivals.setdefault(piece,{})[role.title()]=before
            elif op=='wait' and channel.endswith('Grant') and line[2] and len(self.arrivals[piece])==2:
                if piece not in self.schedule:
                    from robotics.factory_dispatch import forecast
                    self.schedule[piece]=forecast(self.dispatch,order,self.arrivals[piece])
                grants=[x for x in self.schedule[piece]['grants'] if x['role']==role.title()]
                predicted=grants[int(entry['step'].split('.')[1])-1]['grant_ms']
            elif op=='dispatch':
                row=self.schedule[piece]
                estimate=row['end_ms']-before
                row.update(piece=piece,start_ms=before,timeout_ms=line[5])
                self.check('dispatch',line[5],lower,estimate)
            elif op=='complete':
                self.schedule[piece].update(completed_ms=predicted,due_ms=order['due_ms'],
                                            slack_ms=order['due_ms']-predicted)
                self.check('due',order['due_ms'],entry['ms'],predicted)
        if op == 'wait' and channel in self.published:
            when, history, edge = self.published[channel]
            predicted = max(before, when)
            # Only a dependency *after* the request proves a minimum wait. Independent
            # earliest timestamps may shift by different amounts on the controller.
            if len(line) == 4:
                bound = 0
                if role == 'cell':
                    ready = channel.removesuffix('Done') + 'Ready'
                    if channel == 'PickDone' and line[2] and (piece, 'GripReady') in history:
                        ready = 'GripReady'
                    if channel == 'PickDone' and line[2] and (piece, 'CoatReady') in history:
                        ready = 'CoatReady'
                    anchor = (piece, ready) if line[2] else (piece, ready, 0)
                    bound = history.get(anchor, 0)
                elif role in self.local:
                    anchor, fixed = self.local[role]
                    bound = max(0, history.get(anchor, 0) - fixed)
                self.check(channel, line[3], bound, predicted - before)
            # The edge may already precede the last synchronization. A second
            # WaitDI on that level cannot restart the local clock.
            if edge not in elapsed:
                local = self.local.pop(role, None)
                if local and history.get(local[0], -1) >= local[1]:
                    self.local[role] = (edge, 0)
            for anchor, duration in history.items():
                elapsed[anchor] = max(duration, elapsed.get(anchor, 0))
        if op == 'set':
            if line[2] and channel.endswith('Ready'):
                if channel == 'PickReady' and 'spray' in self.limits:
                    origin = (piece, 'begin')
                    self.check(
                        'spray', self.limits['spray'], elapsed[origin], predicted - self.origins[origin]
                    )
                self.origins[piece, channel] = predicted
            elif not line[2]:
                if channel == 'PickDone':
                    origin = (piece, 'PickReady')
                    self.check(
                        'release',
                        self.limits['release'],
                        elapsed.get(origin, 0),
                        predicted - self.origins[origin],
                    )
            if channel.endswith(('Ready', 'Done')):
                edge = (piece, channel) if line[2] else (piece, channel, 0)
                elapsed[edge] = 0
                self.local[role] = (edge, 0)
                self.published[channel] = predicted, elapsed.copy(), edge
        elif op == 'complete':
            elapsed[piece + 1, 'begin'] = 0
            self.origins[piece + 1, 'begin'] = predicted
        entry.update(estimate_ms=predicted, duration_min_ms=lower, duration_estimate_ms=estimate)
        if op in ('linear', 'joint'):
            self.local.pop(role, None)
        elif role in self.local and lower:
            anchor, fixed = self.local[role]
            self.local[role] = (anchor, fixed + lower)
        self.estimated[role] = predicted + estimate
        if lower:
            for anchor in elapsed:
                elapsed[anchor] += lower
        return lower
