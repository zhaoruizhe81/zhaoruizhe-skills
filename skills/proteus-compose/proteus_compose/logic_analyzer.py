"""Software logic analysis of recorded edges. No claims about a VSM panel's memory."""

from collections import deque
from itertools import groupby
from operator import itemgetter

from .evidence_io import EvidenceMissing, digest
from .validation import keys, read_json, require
from .capture_review import read_digital
from .run_decode import Decoder
from .signal_time import BINARY, UNKNOWN, after_index, simultaneous


def _integer(value, minimum=0):
    return type(value) is int and value >= minimum


def _name(value):
    return isinstance(value, str) and value.strip() and value.isprintable()


def _plan(plan):
    keys(plan, {'schemaVersion', 'capacity'}, {'signals', 'buses', 'trigger', 'i2c'}, 'capture')
    require(_integer(plan['schemaVersion']) and plan['schemaVersion'] == 1, '需要 schemaVersion=1')
    require(_integer(plan['capacity'], 1) and plan['capacity'] <= 1_000_000, 'capacity 应为 1–1000000')
    signals = plan.get('signals', [])
    require(isinstance(signals, list) and all(map(_name, signals)) and len(signals) == len(set(signals)),
            'signals 应为不重复的通道名数组')
    pins = set(signals)
    buses = {}
    require(isinstance(plan.get('buses', {}), dict), 'buses 应为名称到总线的映射')
    for name, bus in plan.get('buses', {}).items():
        keys(bus, {'pins', 'bitOrder'}, set(), f'buses.{name}')
        lines = bus['pins']
        require(_name(name) and isinstance(lines, list) and 1 <= len(lines) <= 64 and all(map(_name, lines))
                and len(lines) == len(set(lines)), f'{name} 需要 1–64 个不同的通道')
        require(bus['bitOrder'] in ('lsb', 'msb'), 'bitOrder 指定 pins 首位为 lsb 或 msb')
        buses[name] = lines[::-1] if bus['bitOrder'] == 'lsb' else lines
        pins.update(lines)
    if 'trigger' in plan:
        trigger = plan['trigger']
        keys(trigger, {'all', 'prePs', 'postPs'}, {'occurrence'}, 'trigger')
        require(_integer(trigger['prePs']) and _integer(trigger['postPs']) and _integer(trigger.get('occurrence', 1), 1),
                '触发前后窗须为非负整数皮秒，occurrence 从 1 起')
        require(isinstance(trigger['all'], list) and trigger['all'], 'trigger.all 须为非空条件数组')
        for condition in trigger['all']:
            require(isinstance(condition, dict), '触发条件须为对象')
            if 'bus' in condition:
                keys(condition, {'bus', 'value'}, set(), 'trigger.bus')
                name, value = condition['bus'], condition['value']
                require(_name(name) and name in buses and _integer(value) and value < 1 << len(buses[name]),
                        '触发总线未定义或值超出位宽')
            else:
                keys(condition, {'pin'}, {'level', 'edge'}, 'trigger.pin')
                require(_name(condition['pin']) and len(condition) == 2 and (
                    condition.get('level') in BINARY or condition.get('edge') in ('rising', 'falling', 'either')),
                    'pin 需要一种电平或边沿条件')
                pins.add(condition['pin'])
    if 'i2c' in plan:
        bus = plan['i2c']
        keys(bus, {'scl', 'sda'}, {'minTransactions', 'minRepeatedStarts'}, 'i2c')
        require(_name(bus['scl']) and _name(bus['sda']) and bus['scl'] != bus['sda'], '需不同的 SCL 和 SDA 通道')
        require(_integer(bus.get('minTransactions', 1), 1) and _integer(bus.get('minRepeatedStarts', 0)),
                'minTransactions 须为正整数，minRepeatedStarts 须为非负整数')
        pins.update((bus['scl'], bus['sda']))
    require(pins, '至少指定一个观测通道')
    return sorted(pins), buses


def _changes(rows, name, first, end):
    for index in range(first, len(rows)):
        at, value = rows[index]
        if at > end:
            break
        if rows[index - 1][1] != value:
            yield at, name, value


def _frames(channels, pins, start, end):
    state, streams = {}, []
    for name in pins:
        rows = channels[name]
        first = after_index(rows, start)
        if not first:
            raise EvidenceMissing(f'{name} 在 {start} ps 缺少窗口初值')
        state[name] = rows[first - 1][1]
        streams.append(_changes(rows, name, first, end))
    yield start, state
    for at, updates in simultaneous(*streams):
        # Evaluate all simultaneous changes once, regardless of VCD declaration order.
        state = state.copy()
        for _, name, value in updates:
            state[name] = value
        yield at, state


def _word(state, lines):
    bits = ''.join(state[pin] for pin in lines)
    return bits, None if 'x' in bits or 'z' in bits else int(bits, 2)


def _match(condition, buses, old, new):
    if 'bus' in condition:
        return _word(new, buses[condition['bus']])[1] == condition['value']
    pin = condition['pin']
    if 'level' in condition:
        return new[pin] == condition['level']
    pair = old[pin] + new[pin] if old else ''
    return pair in {'rising': ('01',), 'falling': ('10',), 'either': ('01', '10')}[condition['edge']]


def _find_trigger(frames, buses, trigger):
    old, active, matches = None, False, 0
    edge = any('edge' in c for c in trigger['all'])
    for at, state in frames:
        matched = all(_match(c, buses, old, state) for c in trigger['all'])
        if matched and (edge or not active):
            matches += 1
            if matches == trigger.get('occurrence', 1):
                return {'atPs': at, 'matches': matches, 'before': old, 'after': state}
        old, active = state, matched
    return {'atPs': None, 'matches': matches}


def _buffer(frames, capacity, trigger):
    rows = deque()
    before = after = 0
    for at, state in frames:
        if len(rows) == capacity:
            # A triggered ring may evict pre-trigger history, never the trigger itself.
            if trigger is None or rows[0][0] == trigger:
                after += 1
                continue
            before += 1
            rows.popleft()
        rows.append((at, state))
    return rows, {'unit': 'changeTimesWithBaseline', 'capacity': capacity, 'retained': len(rows),
                  'droppedBefore': before, 'droppedAfter': after, 'truncated': bool(before or after)}


def _i2c(channels, config, left, right):
    """Use original prefix for synchronization. Publish only whole transactions within the buffer."""
    decoder = Decoder({'bus': {'type': 'i2c', 'scl': config['scl'], 'sda': config['sda']}}, evidence=True)
    events = decoder.update(channels, right, final=True)
    transactions, gaps = [], []
    restarts = byte_count = 0
    for number, group in groupby(events, key=itemgetter('transaction')):
        rows = list(group)
        if rows[-1]['ps'] < left:
            continue
        first, last = rows[0], rows[-1]
        if first['ps'] < left or last['kind'] != 'stop':
            gaps.append({'transaction': number, 'atPs': first['ps'], 'endPs': last['ps'],
                         'reason': '左端截入事务' if first['ps'] < left else last['value'],
                         'errorBit': last.get('errorBit'), 'unclosedAckPs': last.get('unclosedAckPs')})
            continue
        segments, tokens = [], []
        for event in rows:
            kind, value = event['kind'], event['value']
            if kind in ('start', 'restart'):
                if segments:
                    segments[-1]['endPs'] = event['ps']
                    restarts += 1
                tokens.append('S' if kind == 'start' else 'Sr')
                segments.append({'start': tokens[-1], 'atPs': event['ps'], 'bytes': []})
            elif kind == 'stop':
                segments[-1]['endPs'] = event['ps']
                tokens.append('P')
            else:
                if value['index'] == -1:
                    segments[-1].update(address7=value['address'], direction='read' if value['read'] else 'write',
                                        addressAck=value['ack'])
                byte_count += 1
                tokens.extend((f"{value['byte']:02X}", 'A' if value['ack'] else 'N'))
                segments[-1]['bytes'].append({'value': value['byte'], 'ack': value['ack'], 'ackBy': event['ackBy'],
                                              'samplesPs': event['samplesPs'], 'edgeRanges': event['edgeRanges']})
        transactions.append({'transaction': number, 'atPs': first['ps'], 'endPs': last['ps'],
                             'segments': segments, 'summary': ' '.join(tokens)})
    return {'scl': config['scl'], 'sda': config['sda'], 'transactions': transactions, 'gaps': gaps,
            'transactionCount': len(transactions), 'repeatedStarts': restarts, 'byteCount': byte_count}


def execute(args, report):
    report.update(stage='plan', source='replay')
    report['inputs']['plan'] = digest(args.plan)
    plan = read_json(args.plan)
    pins, buses = _plan(plan)
    report['stage'] = 'binding'
    channels, start, end, complete, inputs = read_digital(args.capture, args.pins).digital_tuple()
    report['inputs']['capture'] = inputs
    require(report['inputs']['plan'] == digest(args.plan), '读取期间清单有变更')
    if missing := set(pins) - channels.keys():
        raise EvidenceMissing(f'缺少观测通道 {sorted(missing)}')
    source = 'wave' if args.capture.is_dir() else 'PRQ1' if args.pins else 'VCD'
    checks = report['checks']
    checks.update(execution='untested', nativeAnalyzer='untested', window='untested', buffer='untested')
    result = report['result'] = {
        'source': 'softwareLogicAnalyzer', 'timeUnit': 'ps', 'capture': str(args.capture),
        'sourceFormat': source, 'sourceStartPs': start, 'sourceEndPs': end,
        'completeWindow': complete, 'nativeBufferTruncation': 'unknown', 'channels': pins,
    }
    gaps = []
    lo, hi, at = start, end, None
    if 'trigger' in plan:
        report['stage'] = 'trigger'
        trigger = plan['trigger']
        hit = _find_trigger(_frames(channels, pins, start, end), buses, trigger)
        result['trigger'] = dict(trigger, **hit)
        at = hit['atPs']
        if at is None:
            checks['trigger'] = 'untested'
            raise EvidenceMissing('未观察到指定次数的触发条件')
        checks['trigger'] = 'pass'
        lo, hi = at - trigger['prePs'], at + trigger['postPs']
    report['stage'] = 'window'
    left, right = max(start, lo), min(end, hi)
    rows, buffer = _buffer(_frames(channels, pins, left, right), plan['capacity'], at)
    result['buffer'] = buffer
    checks['buffer'] = 'untested' if buffer['truncated'] else 'pass'
    if buffer['truncated']:
        gaps.append('软件缓存不足，已保留可复核的部分样本')
    if lo < start or hi > end:
        gaps.append('请求的前后窗超出原始记录')
    left = rows[0][0]
    if buffer['droppedAfter']:
        right = rows[-1][0]
    result['window'] = {'requestedStartPs': lo, 'requestedEndPs': hi, 'startPs': left, 'endPs': right,
                        'missingBeforePs': left - lo, 'missingAfterPs': hi - right}
    checks['window'] = 'untested' if gaps else 'pass'
    result['samples'] = [[stamp, ''.join(state[p] for p in pins)] for stamp, state in rows]
    unknown = sorted({pin for _, state in rows for pin, level in state.items() if level in UNKNOWN})
    if unknown:
        result['unknownChannels'] = unknown
        gaps.append(f'窗口内有 x/z 电平 {unknown}，仅保留已知读数')
    if at is not None:
        result['trigger']['sampleIndex'] = next(i for i, row in enumerate(rows) if row[0] == at)
    if buses:
        result['buses'] = {}
        checks['buses'] = 'pass'
        for name, lines in buses.items():
            changes = []
            for stamp, state in rows:
                bits, value = _word(state, lines)
                if not changes or changes[-1]['bits'] != bits:
                    changes.append({'atPs': stamp, 'bits': bits, 'value': value})
            result['buses'][name] = dict(plan['buses'][name], msbFirst=lines, changes=changes)
            if any(c['value'] is None for c in changes):
                checks['buses'] = 'untested'
    if 'i2c' in plan:
        report['stage'] = 'i2c'
        config = plan['i2c']
        bus = result['i2c'] = _i2c(channels, config, left, right)
        checks['i2c'] = 'untested'
        if bus['gaps'] or not bus['transactions']:
            gaps.append('I²C 事务截断、采样缺失或未见完整事务')
        elif not gaps:
            for field, expected in [('transactionCount', config.get('minTransactions', 1)),
                                    ('repeatedStarts', config.get('minRepeatedStarts', 0))]:
                if bus[field] < expected:
                    if not complete:
                        gaps.append('原始记录未声明完整窗口，I²C 数量不足以确认期望')
                        break
                    checks['i2c'] = 'fail'
                    report['evaluation'] = {'firstDifference': {
                        'signal': field, 'expected': expected, 'actual': bus[field],
                        'message': '完整观察窗内的 I²C 计数低于要求',
                    }}
                    return 1
            if not gaps:
                checks['i2c'] = 'pass'
    if gaps:
        report['gaps'] = gaps
        return 3
    report['stage'] = 'complete'
    return 0
