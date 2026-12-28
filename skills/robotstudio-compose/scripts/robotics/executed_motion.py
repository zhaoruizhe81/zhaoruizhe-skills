"""Measure completed physical strokes independently of optional end-state checks."""

import math

from .assembly import pose
from .controller import difference


def _span(values):
    return max(values) - min(values)


def _limit(stroke, rotary, contact_end=False):
    return min(0.025 if rotary else 0.003, stroke / (3 if contact_end else 4))


def _held_ranges(targets, j):
    lo = 0
    for i in range(1, len(targets)):
        if not math.isclose(targets[i][j], targets[lo][j], rel_tol=1e-12, abs_tol=1e-12):
            if i > lo + 1:
                yield lo, i - 1
            lo = i
    if lo < len(targets) - 1:
        yield lo, len(targets) - 1


class Motion:
    def __init__(self, a, loop, checks, generated):
        self.a = a
        self.generated = generated
        self.rotary = {x['id'] for x in a.spec['links'] if x['joint'] == 'revolute'}
        self.mode = {k: axis.mode for k, axis in loop.axes.items()}
        self.corrections = set(loop.corrections)
        self.pressing = {}
        for c in checks:
            if self.mode.get(c.get('axis')) not in ('force', 'impedance'):
                continue
            if c['kind'] == 'force' and abs(c['value']) > c['tolerance']:
                direction = c['value']
            elif c['kind'] == 'window' and c['metric'] == 'force' and c['minimum'] * c['maximum'] > 0:
                direction = c['minimum']
            else:
                continue
            self.pressing.setdefault(c['axis'], set()).add(math.copysign(1, direction))
        for k, axis in loop.axes.items():
            if axis.mode == 'force' and axis.goal:
                self.pressing[k] = {math.copysign(1, axis.goal)}
        self.reference = []
        self.corrected = []
        self.reactions = {k: [] for k in self.a.names if k in self.pressing}
        self.online = set()

    def record(self, state, ref, cmd):
        self.reference.append(ref)
        corrected = cmd['corrected'] if cmd else {}
        self.corrected.append([corrected.get(k, r) for k, r in zip(self.a.names, ref)])
        if cmd and cmd.get('online') and not cmd['recovering']:
            self.online.update(k for k, v in corrected.items() if v != cmd['targets'][k])
        for k, forces in self.reactions.items():
            forces.append(state['force'][k])

    def _axis(self, frames, j, lo, hi, *, corrected_only=False, inverse=False):
        k = self.a.names[j]
        interval = range(lo, hi + 1)
        actual = [frames[i]['q'][j] for i in interval]
        target = [self.corrected[i][j] for i in interval]
        planned = _span([self.reference[i][j] for i in interval])
        stroke = _span(target)
        if corrected_only:
            planned = stroke
        # A virtual spring can compress after the jaw meets the workpiece. It still
        # needs a measured approach and an opposing reaction, including at the end.
        supported = set()
        if k in self.reactions and not self.generated:
            for i in interval:
                reaction = self.reactions[k][i]
                if (reaction and math.copysign(1, reaction) in self.pressing[k] and
                        reaction * (self.corrected[i][j] - frames[i]['q'][j]) < 0):
                    supported.add(i)
        # An orthogonal axis can pick up roundoff from the IK solve. Keep explicit
        # joint commands, correction strokes and the independent TCP check exact.
        residual = inverse and max(stroke, planned) <= 1e-12 and all(
            self.corrected[i][j] == self.reference[i][j] for i in interval)
        if not max(stroke, planned) or residual:
            # Keep an already compressed axis in the TCP transform during lateral travel.
            return None, supported
        span = _span(actual)
        free = [i for i in interval if i not in supported]
        peak, worst = max(((abs(frames[i]['q'][j] - self.corrected[i][j]), i) for i in free),
                          default=(0, lo))
        endpoint = abs(actual[-1] - target[-1])
        contact = hi in supported
        limit = _limit(max(stroke, planned), k in self.rotary, contact)
        required = max(stroke, planned) * (0.05 if contact else 0.5)
        # Detours may delay arrival, but a corrected reference cannot erase or
        # reverse a programmed stroke. Measure progress on the requested axis.
        travel = self.reference[hi][j] - self.reference[lo][j]
        progress = (actual[-1] - actual[0]) * (1 if travel >= 0 else -1)
        minimum = 0 if corrected_only or self.generated else abs(travel) * (0.05 if contact else 0.5)
        direction_ok = minimum == 0 or progress >= minimum
        ok = peak <= limit and span >= required and direction_ok and (contact or endpoint <= limit)
        return dict(axis=k, ok=ok, planned=planned, corrected=stroke, measured=span,
                    progress=progress, minimum_progress=minimum,
                    required=required, maximum=limit, peak=peak, worst_at=frames[worst]['t'],
                    endpoint=endpoint, supported=len(supported), contact_end=contact), supported

    def _tool(self, frames, event, lo, hi, indices, support, trace):
        action = event['action']
        tool = action['tool']
        start = trace['frames'][event['start']]['tools'][tool]
        goal = action['target']
        distance = math.dist(start[:3], goal[:3])
        limit = _limit(distance, False) if distance > 1e-10 else 0.003
        peak, angle, worst = 0.0, 0.0, lo
        line = event['op'] == 'line'
        for i in range(lo + 1, hi + 1):
            ref = self.reference[i]
            adjusted = self.corrected[i]
            if any(j in support.get(i, ()) or adjusted[j] != ref[j] for j in indices):
                # Only replace the compliant coordinates. Lateral and angular errors
                # on other axes must remain observable while contact is established.
                q = list(adjusted)
                for j in support.get(i, ()):
                    q[j] = min(max(frames[i]['q'][j], self.a.limits[j][0]), self.a.limits[j][1])
                expected = pose(self.a.fk(q)[1][tool])
            elif line:
                f = (i - lo) / (hi - lo)
                expected = [u + f * (v - u) for u, v in zip(start[:3], goal[:3])] + start[3:]
            elif i == hi:
                expected = goal
            else:
                expected = pose(self.a.fk(ref)[1][tool])
            actual = frames[i]['tools'][tool]
            error = math.dist(actual[:3], expected[:3])
            if error > peak:
                peak, worst = error, i
            if len(goal) == 6 and len(expected) == 6:
                angle = max(angle, difference(actual, actual[:3] + expected[3:]))
        return dict(tool=tool, ok=peak <= limit and angle <= 0.025, maximum=limit,
                    peak=peak, worst_at=frames[worst]['t'], angular_peak=angle)

    def _transport(self, frames, intervals):
        rows = []
        boundaries = {end for _, end, _ in intervals}
        # Include motion during a wait or delay. Split at changes in the pressing
        # reference so a preceding approach cannot mask a later transport stroke.
        correction = [self.a.names.index(k) for k in self.corrections | self.online]
        for k, reactions in self.reactions.items():
            j = self.a.names.index(k)
            active = bytearray(len(frames))
            for lo, hi, axes in intervals:
                if any(axis != k for axis in axes):
                    active[lo+1:hi+1] = b'\x01' * (hi-lo)
            for lo, hi in _held_ranges(self.corrected, j):
                first, last = None, None
                for step in range(lo + 1, hi + 1):
                    if any(i != j and abs(self.corrected[step][i] - self.corrected[step-1][i]) > 1e-12
                           for i in correction):
                        first = first or step
                        last = step
                if first:
                    active[first:last+1] = b'\x01' * (last-first+1)
                i = lo
                while i < hi:
                    if not active[i+1] or not reactions[i] or math.copysign(1, reactions[i]) not in self.pressing[k]:
                        i += 1
                        continue
                    start, direction = i, math.copysign(1, reactions[i])
                    lost = []
                    while i < hi and active[i+1]:
                        i += 1
                        if reactions[i] * direction <= 0:
                            lost.append(i)
                        if i in boundaries:
                            break
                    rows.append(dict(ok=not lost, axis=k, start=frames[start]['t'], end=frames[i]['t'],
                                     samples=i-start, lost=len(lost), first_loss=frames[lost[0]]['t'] if lost else None))
        return sorted(rows, key=lambda row: row['start'])

    def finish(self, frames, trace, stride):
        motions, intervals = [], []
        events = [e for e in trace['events'] if e['op'] in ('joint', 'move', 'line')]
        if self.generated and events:
            # The synthesizer emits a waypoint per scan for one continuous drive law.
            events = [dict(task='Linkage', op='drive', start=0, end=events[-1]['end'])]
        for event in events:
            lo, hi = event['start'] * stride, event['end'] * stride
            if hi >= len(frames):
                continue  # The physical fault already owns this incomplete prefix.
            action = event.get('action', {})
            if event['op'] == 'drive':
                indices = list(range(len(self.a.names)))
            elif event['op'] == 'joint':
                indices = [self.a.names.index(k) for k in action['to']]
            else:
                indices = self.a.indices(action['tool'])
            axes, support = [], {}
            for j in indices:
                info, loaded = self._axis(frames, j, lo, hi, inverse='tool' in action)
                if info:
                    axes.append(info)
                for i in loaded:
                    support.setdefault(i, []).append(j)
            row = dict(task=event['task'], op=event['op'], start=lo, end=hi, axes=axes,
                       ok=all(r['ok'] for r in axes))
            if 'tool' in action:
                row['tool'] = self._tool(frames, event, lo, hi, indices, support, trace)
                row['ok'] &= row['tool']['ok']
            if axes:
                intervals.append((lo, hi, {x['axis'] for x in axes}))
            motions.append(row)
        for k in sorted(self.corrections | self.online):
            info, _ = self._axis(frames, self.a.names.index(k), 0, len(frames) - 1, corrected_only=True)
            if info:
                motions.append(dict(op='correction', start=0, end=len(frames)-1,
                                     ok=info['ok'], axes=[info]))
        return motions, self._transport(frames, intervals)
