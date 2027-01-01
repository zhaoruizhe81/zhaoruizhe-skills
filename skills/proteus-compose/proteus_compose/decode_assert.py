"""按仿真皮秒检查已解码的事件，保留首个偏差两侧的采样。"""

from bisect import bisect_left, bisect_right
from operator import itemgetter

from .validation import keys, require



_KINDS = {
    'uart': ('uart',), 'edge': ('edge',), 'pwm': ('pwm',),
    'oled': ('pixel', 'oled'), 'i2c': ('start', 'restart', 'i2c', 'stop'),
    'spi': ('spiSelect', 'spi', 'spiDeselect'), 'quadrature': ('quadrature',),
}
_BOUNDARY = dict(transaction=(0, None), segment=(0, None))
_VALUES = {
    'i2c': dict(address=(0, 127), read=bool, index=(-1, None), byte=(0, 255), ack=bool),
    'spi': dict(index=(0, None), mosi=(0, 2**32 - 1), miso=(0, 2**32 - 1)),
    'quadrature': dict(count=(None, None), delta=(-1, 1), continuous=bool),
    'pixel': dict(page=(0, 7), x=(0, 255), byte=(0, 255)),
    'start': _BOUNDARY, 'restart': _BOUNDARY, 'stop': _BOUNDARY,
}
_STAMP = itemgetter(0)


def _time(ps, field):
    require(type(ps) is int and ps >= 0, f'{field} 须为非负整数皮秒')
    return ps


def _selector(spec, config):
    keys(spec, {'source', 'kind'}, {'value'}, '事件选择器')
    name, kind = spec['source'], spec['kind']
    require(isinstance(name, str) and name in config, f'未定义的来源 {name}')
    cfg = config[name]
    require(kind in _KINDS[cfg['type']], f'{name} 不产生 {kind}')
    if 'value' not in spec:
        return
    value = spec['value']
    if kind in _VALUES:
        fields = _VALUES[kind]
        require(isinstance(value, dict) and value and value.keys() <= fields.keys(), f'{kind} 匹配字段无效')
        for k, v in value.items():
            bounds = fields[k]
            if bounds is bool:
                require(type(v) is bool, f'{kind}.{k} 须为布尔值')
            else:
                lo, hi = bounds
                if k in ('mosi', 'miso'):
                    require(k in cfg, f'{name} 未采集 {k}')
                    hi = 2**cfg.get('wordBits', 8) - 1
                require(type(v) is int and (lo is None or v >= lo) and (hi is None or v <= hi),
                        f'{kind}.{k} 超出范围')
    elif kind == 'edge':
        require(value in ('0', '1'), '边沿目标电平须为字符串 0 或 1')
    elif kind in ('uart', 'oled'):
        require(isinstance(value, str) and (kind == 'oled' or
                len(value) == 1 and ord(value) < 2**cfg.get('dataBits', 8)), '文本或字符无效')
    elif kind in ('spiSelect', 'spiDeselect'):
        require(type(value) is int and value >= 0, '片选序号无效')
    else:
        raise ValueError(f'{kind} 仅支持按事件类型匹配')


def _matches(event, spec):
    if event['source'] != spec['source'] or event['kind'] != spec['kind']:
        return False
    if 'value' not in spec:
        return True
    value = spec['value']
    if isinstance(value, dict):
        return value.items() <= event['value'].items()
    return event['value'] == value


def _diff(at, source, reason, expected, actual, *, gap=False):
    return dict(status='untested' if gap else 'fail', atPs=at, signal=source,
                reason=reason, expected=expected, actual=actual)


def _context(issue, events, channels, sources):
    at = issue['atPs']
    i = bisect_left(events, at, key=itemgetter('ps'))
    issue['nearbyEvents'] = events[max(0, i - 2): i + 3]
    raw = issue['raw'] = {}
    for pin in sources[issue['signal']].pins:
        rows = channels[pin]
        i = bisect_left(rows, at, key=_STAMP)
        j = bisect_right(rows, at, key=_STAMP)
        raw[pin] = dict(before=rows[max(0, i - 2):i], at=rows[i:j], after=rows[j:j + 2])
    return issue


class _Window:
    def __init__(self, decoder, events, channels, start, end, complete):
        self.sources = decoder.sources
        self.config = decoder.config
        self.events, self.channels = events, channels
        self.start, self.end, self.complete = start, end, complete

    def covered(self, name, start, end):
        if not self.complete or not self.start <= start <= end <= self.end:
            return False
        for pin in self.sources[name].pins:
            rows = self.channels[pin]
            i = bisect_right(rows, start, key=_STAMP) - 1
            j = bisect_right(rows, end, key=_STAMP)
            # 负断言包含触发时刻。x→1 同刻恢复时，没有足够证据排除上升沿。
            if i > 0 and rows[i][0] == start:
                i -= 1
            if i < 0 or any(rows[k][1] not in ('0', '1') for k in range(i, j)):
                return False
        return not any(e['source'] == name and e['kind'] in ('error', 'incomplete')
                       and e['startPs'] <= end and e['ps'] >= start for e in self.events)

    def sequence(self, rule):
        keys(rule, {'type', 'source', 'events'}, {'exact'}, 'sequence')
        name, expected, exact = rule['source'], rule['events'], rule.get('exact', True)
        require(type(exact) is bool and isinstance(expected, list) and expected, 'sequence 需要非空帧序列与布尔 exact')
        for want in expected:
            keys(want, {'kind'}, {'value'}, 'sequence.events')
            _selector(dict(want, source=name), self.config)
        actual = [e for e in self.events if e['source'] == name and e['kind'] not in ('error', 'incomplete')]
        for i, want in enumerate(expected):
            if i >= len(actual):
                return _diff(self.end, name, f'序列缺少第 {i + 1} 个事件', want, None,
                             gap=not self.covered(name, self.start, self.end))
            if not _matches(actual[i], dict(want, source=name)):
                return _diff(actual[i]['ps'], name, f'序列第 {i + 1} 个事件不同', want, actual[i])
        if exact:
            if len(actual) > len(expected):
                extra = actual[len(expected)]
                return _diff(extra['ps'], name, '序列出现额外事件', None, extra)
            if not self.covered(name, self.start, self.end):
                return _diff(self.end, name, '缺少完整序列观察窗', expected[-1], None, gap=True)

    def pulse(self, rule):
        keys(rule, {'type', 'source', 'level', 'minPs'}, set(), 'minPulse')
        name, level = rule['source'], rule['level']
        _selector(dict(source=name, kind='edge', value=level), self.config)
        minimum = _time(rule['minPs'], 'minPs')
        rows = self.channels[self.sources[name].pins[0]]
        rise = None
        count = 0
        for i in range(1, len(rows)):
            at, new = rows[i]
            old = rows[i - 1][1]
            if new == old:
                continue
            if new not in ('0', '1') or old not in ('0', '1'):
                rise = None
            elif new == level:
                rise = at
            elif rise is not None:
                if at - rise < minimum:
                    return _diff(at, name, '脉宽低于下限', minimum, at - rise)
                count += 1
                rise = None
        if not count or (rise is not None and self.end - rise < minimum) or not self.covered(name, self.start, self.end):
            return _diff(self.end, name, '完整脉冲或观察窗不足', minimum, None, gap=True)

    def relation(self, rule):
        op = rule['type']
        fields = {'order': set(), 'delay': {'minPs', 'maxPs'}, 'timeout': {'withinPs'}, 'forbid': {'withinPs'}}
        require(isinstance(op, str) and op in fields, f'未知断言 {op}')
        keys(rule, {'type', 'trigger', 'target'} | fields[op], set(), op)
        trigger, target = rule['trigger'], rule['target']
        for spec in (trigger, target):
            _selector(spec, self.config)
        lower = _time(rule.get('minPs', 0), 'minPs')
        upper = _time(rule.get('maxPs', rule.get('withinPs', self.end - self.start)), 'maxPs/withinPs')
        require(lower <= upper, '相对延迟区间倒置')
        first = next((e for e in self.events if _matches(e, trigger)), None)
        if first is None:
            return _diff(self.end, trigger['source'], '未观察到触发前提', trigger, None, gap=True)
        start, name = first['ps'], target['source']
        end = self.end if op == 'order' else start + upper
        hit = next((e for e in self.events if (op == 'order' or e['ps'] >= start) and _matches(e, target)), None)
        if hit is not None and hit['ps'] <= end:
            delay = hit['ps'] - start
            if op == 'forbid':
                return _diff(hit['ps'], name, '观察窗内出现禁止事件', None, hit)
            if op == 'order' and delay <= 0:
                return _diff(hit['ps'], name, '边沿未严格先后发生', trigger, hit)
            if delay < lower:
                return _diff(hit['ps'], name, '相对延迟低于下限', lower, delay)
        elif not self.covered(name, start, end):
            return _diff(min(self.end, end), name, '观察窗不完整或存在未知电平', end, self.end, gap=True)
        elif op != 'forbid':
            return _diff(end, name, '截止时刻未观察到目标事件', target, hit)


def evaluate(decoder, events, channels, assertions, start_ps, end_ps, *, complete):
    """检查本次会话。只用带详证的解码结果，错误优先于证据不足。"""
    require(isinstance(assertions, list), 'assertions 须为数组')
    require(decoder.closed and decoder.now == end_ps and type(complete) is bool and
            decoder.sources and all(src.evidence for src in decoder.sources.values()), '断言需要已结束的详证解码会话')
    # 即使调用方预载了完整档案，断言和前后文也只使用已经消费的部分。
    channels = {pin: channels[pin][:count] for pin, count in decoder.positions.items()}
    require(all(rows and rows[0][0] == start_ps for rows in channels.values()), '通道缺少窗口初值')
    window = _Window(decoder, events, channels, start_ps, end_ps, complete)
    problems, results = [], []
    for i, rule in enumerate(assertions):
        require(isinstance(rule, dict) and isinstance(rule.get('type'), str), '断言需要 type')
        action = {'sequence': window.sequence, 'minPulse': window.pulse}.get(rule['type'], window.relation)
        issue = action(rule)
        results.append(dict(index=i, type=rule['type'], status=issue['status'] if issue else 'pass'))
        if issue:
            problems.append(dict(issue, assertion=i))
    seen = set()
    for e in events:
        name = e['source']
        if e['kind'] == 'error':
            problems.append(_diff(e['ps'], name, e['value'], '有效信号', e))
        elif e['kind'] == 'incomplete':
            # PWM 每个闭合沿也开启下一周期，已测周期仍有效。
            if decoder.config[name]['type'] != 'pwm' or name not in seen:
                problems.append(_diff(e['ps'], name, e['value'], '完整事件', e, gap=True))
        else:
            seen.add(name)
    if not events and not assertions:
        problems.append(_diff(end_ps, next(iter(decoder.sources)), '没有可解码事件', '有效事件', None, gap=True))
    first = min(problems, key=lambda p: (p['status'] != 'fail', p['atPs']), default=None)
    return dict(status=first['status'] if first else 'pass', assertions=results,
                firstDifference=_context(first, events, channels, decoder.sources) if first else None)
