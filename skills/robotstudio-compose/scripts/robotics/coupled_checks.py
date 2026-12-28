"""Acceptance against measured positions, reactions and loads on the physics clock."""

from planning import require

from . import assembly_audit, controller, process_window
from .behaviors import CHECKS, exact, name, real, value
from .limits import delta, within


def validate(checks, a, p, physics):
    require(isinstance(checks, list) and 1 <= len(checks) <= 256, '闭环需要 1~256 项外部判据')
    for c in checks:
        kind = c.get('kind') if isinstance(c, dict) else None
        require(isinstance(kind, str), '判据缺少 kind')
        if kind in CHECKS:
            controller.fields(c, a)
            if 'signal' in c:
                require(c['signal'] in p['signals'], '判据信号不存在')
        elif kind == 'load':
            exact(c, 'kind load target tolerance', kind)
            require(name(c['load']) in physics.get('loads', {}), '未知工件')
            value('pose', c['target'])
            value('positive', c['tolerance'])
        elif kind in ('effort', 'tracking', 'speed'):
            exact(c, 'kind axis maximum', kind)
            require(name(c['axis']) in a.names, '未知测量轴')
            real(c['maximum'], 'maximum', 0, 1e9)
        elif kind == 'force':
            exact(c, 'kind axis value tolerance seconds', kind)
            require(name(c['axis']) in a.names, '未知测力轴')
            real(c['value'], 'force')
            value('positive', c['tolerance'])
            value('positive', c['seconds'])
        elif kind == 'window':
            bodies = {x['id'] for x in a.spec['links']} | set(physics.get('loads', {}))
            bodies.update(f'obstacle/{i}' for i in range(len(p['obstacles'])))
            process_window.validate(c, a.names, bodies)
        else:
            raise ValueError(f'未知闭环判据 {kind}')


class Measurements:
    def __init__(self, a, checks):
        self.a = a
        self.checks = checks
        self.frames = []
        self.peaks = {k: dict.fromkeys(a.names, 0.0) for k in ('effort', 'speed', 'tracking')}
        self.forces = {c['axis']: [] for c in checks if c['kind'] == 'force'}
        self.windows = {id(c): process_window.Window(c) for c in checks if c['kind'] == 'window'}

    def record(self, state, reference):
        if self.windows:
            ref = dict(zip(self.a.names, reference))
            for w in self.windows.values():
                w.record(state, ref)
        for i, k in enumerate(self.a.names):
            for kind, x in (('effort', state['effort'][k]), ('speed', state['v'][k]),
                            ('tracking', float(delta(state['q'][k], reference[i])))):
                self.peaks[kind][k] = max(self.peaks[kind][k], abs(x))
        for k in self.forces:
            self.forces[k].append((state['t'], state['force'][k]))
        self.loads = state['loads']
        self.frames.append(dict(t=state['t'], q=[state['q'][k] for k in self.a.names],
                                tools=state['tools']))

    def measure(self, c, stride):
        kind = c['kind']
        if kind == 'window':
            return self.windows[id(c)].result(self.frames[-1]['t'])
        if kind in CHECKS:
            rows = self.frames[::stride] if kind == 'visits' else self.frames
            return assembly_audit.measure(self.a, rows, c, measured=True)
        if kind == 'load':
            actual = controller.difference(self.loads[c['load']], c['target'])
            ok = actual <= c['tolerance']
        elif kind == 'force':
            history = self.forces[c['axis']]
            start = history[-1][0] - c['seconds']
            rows = [(t, x) for t, x in history if t >= start - 1e-12]
            t, peak = max(rows, key=lambda pair: abs(pair[1] - c['value']))
            actual = dict(worst=peak, t=t, samples=len(rows))
            ok = start >= -1e-12 and within(peak, c['value'], c['tolerance'])
        else:
            actual = self.peaks[kind][c['axis']]
            ok = actual <= c['maximum']
        return dict(ok=bool(ok), check=c, actual=actual)

    def finish(self, trace, stride):
        # Latch outputs on complete scan boundaries only. A truncated step keeps old outputs.
        for i, frame in enumerate(self.frames):
            frame['signals'] = trace['frames'][i // stride]['signals']
        checks = [self.measure(c, stride) for c in self.checks]
        for call in trace['calls']:
            lo, hi = call['start'] * stride, call['end'] * stride
            if hi < len(self.frames):
                for c in call['checks']:
                    step = stride if c['kind'] == 'visits' else 1
                    checks.append(dict(assembly_audit.measure(self.a, self.frames[lo:hi + 1:step], c, measured=True),
                                       module=call['name'], task=call['task'], start=lo, end=hi))
        return checks
