"""Rebuild selectors and evidence intervals on one absolute picosecond axis."""

import re
from bisect import bisect_left
from itertools import pairwise
from operator import itemgetter

from .analog_stats import _hit
from .decode_assert import _matches, _selector
from .digital_wave import _validate
from .instruments import keys, require
from .run_decode import Decoder

_PLACES = {'ps': 0, 'ns': 3, 'us': 6, 'µs': 6, 'ms': 9, 's': 12}
_FIELDS = {
    'edge': {'pin'}, 'pwm': {'pin'}, 'uart': {'pin', 'baud', 'dataBits', 'parity', 'stopBits'},
    'i2c': {'scl', 'sda'}, 'spi': {'cs', 'sck', 'mosi', 'miso', 'mode', 'csActive', 'wordBits', 'bitOrder'},
    'quadrature': {'a', 'b'},
}


def ps(value):
    if type(value) is int and value >= 0:
        return value
    match = re.fullmatch(r'([0-9]+)(?:\.([0-9]+))?\s*(ps|ns|us|µs|ms|s)', value) if isinstance(value, str) else None
    require(match, '时间需非负整数皮秒或带 ps/ns/us/µs/ms/s 单位的十进制字符串')
    digits = _PLACES[match[3]]
    fraction = (match[2] or '').rstrip('0')
    require(len(fraction) <= digits, '时间无法精确表示为整数皮秒')
    return int(match[1] + fraction.ljust(digits, '0'))


def bounds(value):
    require(isinstance(value, list) and len(value) == 2, '时窗需要 [下界, 上界]')
    low, high = map(ps, value)
    require(low <= high, '时窗上下界颠倒')
    return low, high


def validate_decoders(config):
    require(isinstance(config, dict) and config, '需要非空 decoders 映射')
    for name, cfg in config.items():
        require(isinstance(name, str) and name.strip() and isinstance(cfg, dict), '解码器名或配置无效')
        kind = cfg.get('type')
        if kind == 'crossing':
            keys(cfg, {'type', 'pin', 'thresholdV', 'direction', 'maxGap'}, set(), name)
            require(isinstance(cfg['pin'], str) and cfg['pin'].strip() and cfg['direction'] in ('rising', 'falling')
                    and type(cfg['thresholdV']) in (float, int) and abs(cfg['thresholdV']) <= 1e10
                    and ps(cfg['maxGap']) > 0, f'{name} 需要电压阈值、方向与正采样间隔上限')
        else:
            require(isinstance(kind, str) and kind in _FIELDS, f'{name} 解码器类型无效')
            keys(cfg, {'type'}, _FIELDS[kind] | {'evidence'}, name)
            Decoder({name: cfg}, evidence=True)


def validate_selector(spec, config):
    keys(spec, {'source', 'kind'}, {'value', 'high', 'period', 'text', 'at'}, '时序选择器')
    name, kind = spec['source'], spec['kind']
    require(isinstance(name, str) and name in config and isinstance(kind, str), '未定义的信号或事件类型')
    require(spec.get('at', 'end') in ('start', 'end') and
            ('at' not in spec or kind in ('uart', 'pwm', 'i2c', 'spi')), 'at 只用于帧、字节和周期的 start/end')
    if config[name]['type'] == 'crossing':
        require(kind == 'crossing' and len(spec) == 2, '模拟穿越选择器只需 source、kind=crossing')
        return
    _selector({k: spec[k] for k in ('source', 'kind', 'value') if k in spec}, config)
    if 'text' in spec:
        text = spec['text']
        require(kind == 'uart' and 'value' not in spec and isinstance(text, str) and text
                and all(ord(c) < 2**config[name].get('dataBits', 8) for c in text), 'text 需要串口连续字符')
    for key in ('high', 'period'):
        if key in spec:
            require(kind == 'pwm' and bounds(spec[key])[0] > 0, f'{key} 需要 PWM 正时长范围')


def _strings(events, text):
    # A malformed or unfinished frame is a separator, never an omitted byte.
    data = ''.join(e['value'] if e['kind'] == 'uart' else '\uffff' for e in events)
    i = data.find(text)
    while i >= 0:
        first, last = events[i], events[i + len(text) - 1]
        ranges = {k: [r[0], last['edgeRanges'][k][1]] for k, r in first['edgeRanges'].items()}
        yield {'kind': 'uart', 'source': first['source'], 'value': text, 'ps': last['ps'], 'startPs': first['startPs'],
               'endPs': last['ps'], 'edgeRanges': ranges, 'firstEvent': i, 'byteCount': len(text)}
        i = data.find(text, i + len(text))


class Timeline:
    def __init__(self, config, channels, analog, start, end, complete):
        require(type(start) is int and type(end) is int and 0 <= start < end and type(complete) is bool,
                '需单段严格递增的整数皮秒时窗')
        require(isinstance(channels, dict) and isinstance(analog, dict) and not channels.keys() & analog.keys(),
                '数字与模拟通道须为互异映射')
        if channels:
            _validate(channels, start, end)
        self.start, self.end, self.complete = start, end, complete
        self.channels, self.analog = channels, analog
        self.events, self.gaps, self.pins = {}, {}, {}
        for name, cfg in config.items():
            self.gaps[name], self.events[name] = [], []
            if cfg['type'] == 'crossing':
                self._analog(name, cfg)
            else:
                self._digital(name, cfg)
            # Sort and coalesce before many overlapping repeated-trigger queries.
            gaps = []
            for a, b, why in sorted(self.gaps[name]):
                if gaps and a <= gaps[-1][1]:
                    gaps[-1][1] = max(b, gaps[-1][1])
                else:
                    gaps.append([a, b, why])
            self.gaps[name] = gaps

    def _digital(self, name, cfg):
        decoder = Decoder({name: cfg}, evidence=True)
        self.pins[name] = list(decoder.positions)
        gaps = self.gaps[name]
        for pin in decoder.positions:
            if pin not in self.channels:
                gaps.append((self.start, self.end, f'缺少数字通道 {pin}'))
                return
            rows = self.channels[pin]
            for i, (at, level) in enumerate(rows):
                if level in ('x', 'z'):
                    until = rows[i+1][0] if i+1 < len(rows) else self.end
                    gaps.append((at, until, f'{pin} 电平 {level}'))
        events = self.events[name] = decoder.update(self.channels, self.end, final=True)
        boundary = None
        for e in events:
            if e['kind'] in ('start', 'restart', 'spiSelect'):
                boundary = e['ps']
            if boundary is not None and e['kind'] in ('i2c', 'spi'):
                e['boundaryPs'] = boundary
            if e['kind'] == 'pwm':
                e.update(highPs=e['fallPs'] - e['startPs'], periodPs=e['ps'] - e['startPs'])
            if e['kind'] in ('error', 'incomplete'):
                a = min(e['startPs'], e.get('unclosedAckPs', e['ps']))
                # A PWM rise closes one measured cycle and opens the next.
                if e['kind'] == 'incomplete' and cfg['type'] == 'pwm':
                    a += 1
                if a <= e['ps']:
                    gaps.append((a, e['ps'], e['value']))
            if e['kind'] == 'quadrature' and not e['value']['continuous']:
                gaps.append((e['ps'], self.end, '正交计数连续性中断'))

    def _analog(self, name, cfg):
        pin = cfg['pin']
        self.pins[name] = [pin]
        rows, gaps = self.analog.get(pin), self.gaps[name]
        if not rows or len(rows) < 2:
            gaps.append((self.start, self.end, f'缺少模拟通道或夹逼点 {pin}'))
            return
        require(all(type(t) is int and t >= 0 and type(v) in (int, float) and abs(v) <= 1e10 for t, v in rows),
                f'{pin} 时刻或电压无效')
        if rows[0][0] > self.start:
            gaps.append((self.start, rows[0][0], f'{pin} 缺少窗前基线'))
        if rows[-1][0] < self.end:
            gaps.append((rows[-1][0], self.end, f'{pin} 尾段未覆盖'))
        level, limit = cfg['thresholdV'], ps(cfg['maxGap'])
        rising = cfg['direction'] == 'rising'
        for i, (a, b) in enumerate(pairwise(rows)):
            require(b[0] > a[0], f'{pin} 采样时间须严格递增')
            if b[0] < self.start or a[0] > self.end:
                continue
            if b[0] - a[0] > limit:
                gaps.append((a[0], b[0], f'{pin} 采样间隔超过 {limit} ps'))
                continue
            crossed = a[1] < level <= b[1] if rising else a[1] > level >= b[1]
            if crossed:
                hit = _hit(a, b, level, a[0], i)
                lo, hi = (t + a[0] for t in hit['rangePs'])
                self.events[name].append({
                    'source': name, 'kind': 'crossing', 'value': level,
                    'ps': a[0] + round(hit['delayPs']), 'startPs': lo, 'endPs': hi, 'rangePs': [lo, hi],
                    'points': hit['points'], 'sampleIndices': hit['sampleIndices'],
                })

    def gap(self, name, start, end):
        gaps = self.gaps[name]
        i = bisect_left(gaps, start, key=itemgetter(1))
        if i < len(gaps) and gaps[i][0] <= end:
            return gaps[i]
        if start < self.start or end > self.end:
            return [start, end, '所需时间窗超出采集范围']

    def selection_gap(self, spec, start, end):
        name = spec['source']
        missing = self.gap(name, start, end)
        if missing or spec.get('at') != 'start':
            return missing
        # The last rise may still turn into a qualifying PWM cycle. A UART
        # suffix can similarly become a longer response after the capture ends.
        events = self.events[name]
        if events and events[-1]['kind'] == 'incomplete' and spec['kind'] == 'pwm':
            at = events[-1]['startPs']
            if start <= at <= end:
                return [at, self.end, events[-1]['value']]
        text = spec.get('text', '')
        if len(text) > 1:
            limit = len(events) - int(bool(events) and events[-1]['kind'] == 'incomplete')
            tail = events[max(0, limit-len(text)+1):limit]
            data = ''.join(e['value'] if e['kind'] == 'uart' else '\uffff' for e in tail)
            for i, event in enumerate(tail):
                if start <= event['startPs'] <= end and text.startswith(data[i:]):
                    return [event['startPs'], self.end, '串口仅收到目标文本的前缀']

    def select(self, spec):
        events = self.events[spec['source']]
        if 'text' in spec:
            events = _strings(events, spec['text'])
        filters = {k + 'Ps': bounds(spec[k]) for k in ('high', 'period') if k in spec}
        for event in events:
            if not _matches(event, spec) or any(not a <= event[k] <= b for k, (a, b) in filters.items()):
                continue
            at = event['startPs'] if spec.get('at') == 'start' else event['ps']
            yield dict(event, atPs=at, rangePs=event.get('rangePs', [at, at]))
