"""Contracts over every completed integration step in (start, end]."""

import math
import re

from planning import require

from .behaviors import exact, name, real
from .limits import delta


def validate(c, axes=None, bodies=None):
    require(isinstance(c, dict) and c.get('kind') == 'window', '缺少窗口判据')
    key = c.get('metric')
    pair = key in ('normal', 'gap')
    exact(c, 'kind metric start end minimum maximum ' + ('a b' if pair else 'axis'), '工艺窗口')
    if pair:
        require(c['a'] != c['b'], '窗口接触对象须不同')
        for k in ('a', 'b'):
            obj = c[k]
            if not (isinstance(obj, str) and re.fullmatch(r'obstacle/(0|[1-9][0-9]*)', obj)):
                name(obj)
            require(bodies is None or obj in bodies, f'窗口对象不存在 {obj}')
    else:
        require(key in ('force', 'position', 'effort', 'speed', 'tracking'), '未知窗口指标')
        axis = name(c['axis'])
        require(axes is None or axis in axes, f'窗口轴不存在 {axis}')
    start = real(c['start'], 'start', 0)
    end = real(c['end'], 'end', 0)
    require(end > start, '窗口结束时间须大于起点')
    lo = real(c['minimum'], 'minimum', -1e9, 1e9)
    hi = real(c['maximum'], 'maximum', -1e9, 1e9)
    require(lo <= hi, '窗口上下限相反')
    if key == 'gap':
        require(lo in (0, 1) and hi in (0, 1), 'gap 上下限只能为 0 或 1')


def _same_tick(a, b):
    # The logged clock is integer_tick * dt. Do not expand the physical tolerances.
    return abs(a - b) <= max(math.ulp(a), math.ulp(b))


def includes(c, t):
    return (t > c['start'] and not _same_tick(t, c['start']) and
            (t <= c['end'] or _same_tick(t, c['end'])))


def complete(c, t):
    return t >= c['end'] or _same_tick(t, c['end'])


def sample(c, state, reference):
    key = c['metric']
    if key in ('gap', 'normal'):
        pair = {c['a'], c['b']}
        points = [p for p in state['contacts'] if {p['a'], p['b']} == pair]
        if key == 'gap':
            return int(not points)
        return math.fsum(p['normal'] for p in points)
    axis = c['axis']
    if key == 'tracking':
        return abs(float(delta(state['q'][axis], reference[axis])))
    if key == 'speed':
        return abs(state['v'][axis])
    return state['q' if key == 'position' else key][axis]


class Window:
    def __init__(self, c):
        self.c = c
        self.low = self.high = self.first = None
        self.count = self.failed = 0

    def record(self, state, reference):
        c, t = self.c, state['t']
        if not includes(c, t):
            return
        x = sample(c, state, reference)
        self.count += 1
        if self.low is None or x < self.low['value']:
            self.low = dict(t=t, value=x)
        if self.high is None or x > self.high['value']:
            self.high = dict(t=t, value=x)
        if not c['minimum'] <= x <= c['maximum']:
            self.failed += 1
            self.first = self.first or dict(t=t, value=x)

    def result(self, t):
        covered = complete(self.c, t) and self.count > 0
        return dict(ok=covered and not self.failed, check=self.c,
                    actual=dict(complete=covered, samples=self.count, failed=self.failed,
                                minimum=self.low, maximum=self.high, first_unmet=self.first))
