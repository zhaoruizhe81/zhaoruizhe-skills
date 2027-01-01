"""复判高有效舵机脉冲、STEP/DIR 和 PWM/DIR 命令，不推算机械运动。"""

from .validation import choice as _choice, fields as _fields
from . import pulse
from .manifest import _positive


_DRIVE = {'servo': 'pin', 'stepper': 'stepPin', 'dc_motor': 'pwmPin'}
_FIELDS = {
    'servo': ('frequencyHz', 'hzTolerance', 'pulseUs', 'toleranceUs'),
    'stepper': ('dirPin', 'direction', 'steps'),
    'dc_motor': ('dirPin', 'direction', 'frequencyHz', 'hzTolerance', 'dutyPercent', 'dutyTolerance'),
}


def validate_rule(rule, path=''):
    kind = rule.get('type') if isinstance(rule, dict) else None
    _choice(kind, path + '/type', _DRIVE)
    _fields(rule, path, ('type', 'fromMs', 'untilMs', _DRIVE[kind], *_FIELDS[kind]))
    start, until = rule['fromMs'], rule['untilMs']
    if type(start) is not int or type(until) is not int or not 0 <= start < until:
        raise ValueError(f'{path}: 断言窗口须为非负整数毫秒且起点早于终点')
    for field in (_DRIVE[kind], 'dirPin'):
        if field in rule and (not isinstance(rule[field], str) or not rule[field].strip()):
            raise ValueError(f'{path}/{field}: 需要非空 GPIO 名称')
    if 'direction' in rule:
        if rule['dirPin'] == rule[_DRIVE[kind]]:
            raise ValueError(f'{path}/dirPin: 方向和驱动须使用不同引脚')
        if type(rule['direction']) is not int or rule['direction'] not in (0, 1):
            raise ValueError(f'{path}/direction: 须为 DIR 电平 0 或 1')
    if kind == 'stepper':
        if type(rule['steps']) is not int or rule['steps'] < 0:
            raise ValueError(f'{path}/steps: 须为非负整数')
        return
    if kind == 'servo':
        _positive(rule['pulseUs'], path + '/pulseUs')
        if type(rule['toleranceUs']) is not int or not 0 <= rule['toleranceUs'] < rule['pulseUs']:
            raise ValueError(f'{path}/toleranceUs: 须为非负整数且小于脉宽')
    timing = {k: rule[k] for k in ('frequencyHz', 'hzTolerance', 'dutyPercent', 'dutyTolerance') if k in rule}
    pulse.validate_rule({'type': kind}, dict(peripheral=kind, fromMs=start, untilMs=until, **timing), path)


def _difference(at, kind, expected, actual):
    return dict(atUs=at, kind=kind, expected=expected, actual=actual)


def _servo(rule, rows, actual):
    # pulse 的样本表会截断。另查全部脉宽，包括最后一次释放沿。
    start, until = actual['fromUs'], actual['untilUs']
    _, edges = pulse._window(rows, start, until)
    target, tolerance = rule['pulseUs'], rule['toleranceUs']
    low, high = target - tolerance, target + tolerance
    onset = None
    actual.update(pulseCount=0, pulseUs=[])
    diff = None
    for at, level in edges:
        if level:
            onset = at
            continue
        begin = start if onset is None else onset
        width = at - begin
        if onset is not None:
            actual['pulseCount'] += 1
            if len(actual['pulseUs']) < pulse._SAMPLE_LIMIT:
                actual['pulseUs'].append(width)
        # 左侧被窗口截断的高电平只能证明脉宽过长。
        if diff is None and (width > high or (onset is not None and width < low)):
            diff = _difference(min(at, begin + high), 'pulseUs', target, width)
        onset = None
    if diff is None and onset is not None and until - onset > high:
        diff = _difference(onset + high, 'pulseUs', target, until - onset)
    return diff


def _stepper(rule, rows, actual):
    start, until = actual['fromUs'], actual['untilUs']
    initial, edges = pulse._window(rows, start, until)
    count = 0
    previous = diff = None
    actual.update(initial=initial, firstStepUs=None, lastStepUs=None)
    for at, level in edges:
        if previous == at and diff is None:
            diff = _difference(at, 'pulseWidthUs', '>0', 0)
        previous = at
        if level:
            count += 1
            if count == 1:
                actual['firstStepUs'] = at
            actual['lastStepUs'] = at
            if count > rule['steps'] and diff is None:
                diff = _difference(at, 'steps', rule['steps'], count)
    actual['steps'] = count
    if count < rule['steps'] and diff is None:
        # 只约定总步数时，到窗口结束才能确认缺脉冲。
        diff = _difference(until - 1, 'steps', rule['steps'], count)
    return diff


def _direction(rule, rows, actual):
    start, until = actual['fromUs'], actual['untilUs']
    initial, edges = pulse._window(rows, start, until)
    expected = rule['direction']
    actual.update(dirPin=rule['dirPin'], direction=initial)
    diff = None if initial == expected else _difference(start, 'direction', expected, initial)
    for at, level in edges:
        if level != initial:
            actual['direction'] = 'mixed'
        if level != expected and diff is None:
            diff = _difference(at, 'direction', expected, level)
    return diff


def evaluate(rule, events):
    """检查 [fromMs, untilMs) 的命令。STEP 按实测上升沿计数，DIR 整窗稳定。"""
    validate_rule(rule)
    kind = rule['type']
    pin = rule[_DRIVE[kind]]
    start, until = rule['fromMs'] * 1000, rule['untilMs'] * 1000
    actual = dict(fromUs=start, untilUs=until, pin=pin)
    result = dict(status='untested', actual=actual, firstDifference=None)
    waves = {pin: []}
    if 'dirPin' in rule:
        waves[rule['dirPin']] = []
    end = -1
    for event in events:
        at = event['atUs']
        if event['kind'] == 'end':
            end = at
            break
        if event['kind'] != 'gpio' or event['pin'] not in waves or at >= until:
            continue
        rows = waves[event['pin']]
        if at < start:
            rows.clear()  # 保留起点之前的最后一次写入，识别恰在起点的沿。
        rows.append((at, event.get('level')))
    if end < until:
        return dict(result, reason='波形未覆盖完整断言窗口')
    for name, rows in waves.items():
        if rows and rows[0][0] < start and rows[0][1] is None:
            rows.pop(0)  # 恰在起点恢复的已知值只作基线。
        if not rows or rows[0][0] > start or any(v not in (0, 1) for _, v in rows):
            return dict(result, reason=f'{name} 缺少已知电平')

    differences = []
    if kind == 'stepper':
        differences.append(_stepper(rule, waves[pin], actual))
    else:
        measurement = pulse.evaluate(dict(pin=pin, active='high'), rule, start, until, waves)
        actual.update(measurement['actual'])
        differences.append(measurement.get('firstDifference'))
        if 'reason' in measurement:
            result['reason'] = measurement['reason']
        if kind == 'servo':
            differences.append(_servo(rule, waves[pin], actual))
    if 'dirPin' in rule:
        differences.append(_direction(rule, waves[rule['dirPin']], actual))
    first = min((d for d in differences if d), key=lambda d: d['atUs'], default=None)
    if first:
        return dict(status='fail', actual=actual, firstDifference=first)
    if 'reason' not in result:
        result['status'] = 'pass'
    return result
