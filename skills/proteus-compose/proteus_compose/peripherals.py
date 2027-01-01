"""数字外设只解释 GPIO 波形。器件接线和电气安全仍由电路与 ERC 检查。"""
import re
from bisect import bisect_left, bisect_right
from operator import itemgetter

from .validation import choice as _choice, fields as _fields



def _decoder(kind):
    if kind == 'seven_segment':
        from . import seven_segment
        return seven_segment
    if kind in ('pwm', 'buzzer'):
        from . import pulse
        return pulse
    if kind == 'matrix_keypad':
        from . import keypad
        return keypad


def endpoints(device):
    if device['type'] == 'seven_segment':
        return device['segments'] + device.get('digits', [])
    if device['type'] == 'matrix_keypad':
        return device['rows'] + device['columns']
    return [device['pin']]


def bind(mapping):
    """按物理脚判重。允许一条输出线同时作为 PWM 与蜂鸣器的测量点。"""
    devices, owners = {}, {}
    for i, d in enumerate(mapping.manifest.get('peripherals', [])):
        path = f'/peripherals/{i}'
        if not mapping.profile or not isinstance(d, dict):
            raise ValueError(f'{path}: 外设需要 MCU 和对象声明')
        name, kind = d.get('id'), d.get('type')
        if not isinstance(name, str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_-]*', name) or name in devices:
            raise ValueError(f'{path}/id: 名称非法或重复')
        _choice(kind, path + '/type', ('led', 'button', 'pwm', 'buzzer', 'matrix_keypad', 'seven_segment'))
        decoder = _decoder(kind)
        if decoder:
            decoder.validate_device(d, path)
        else:
            _fields(d, path, ('id', 'type', 'pin', 'active'))
            _choice(d['active'], path + '/active', ('high', 'low'))
        pins = []
        for ep in endpoints(d):
            try:
                pin = mapping.pin(ep)
            except ValueError as e:
                raise ValueError(f'{path}: {e}') from e
            old = owners.setdefault(pin, set())
            if kind in old or (old and old | {kind} != {'pwm', 'buzzer'}):
                raise ValueError(f'{path}: 重复占用 {pin.name}')
            use = mapping.uses.get(pin.name)
            if use:
                module = next(m for m in mapping.manifest['modules'] if m['type'] == use)
                if kind != {'keys': 'button', 'led_bar': 'led'}[use] or d['active'] != module['active']:
                    raise ValueError(f'{path}: {pin.name} 与模块用途或极性不符')
            old.add(kind)
            pins.append(pin)
        if kind == 'button' and d['active'] == 'high':
            mapping.initial[pins[0].port] &= ~pins[0].mask
        if kind == 'matrix_keypad':
            if any(x['type'] == kind for x in devices.values()):
                raise ValueError(f'{path}: 每个 MCU 当前只支持一组矩阵')
            decoder.layout(d, mapping)
        devices[name] = d
    return devices


def lookup(mapping, item, path):
    name = item.get('peripheral')
    if not isinstance(name, str) or name not in mapping.devices:
        raise ValueError(f'{path}/peripheral: 未声明的外设 {name!r}')
    return mapping.devices[name]


def validate_rule(mapping, r, path, duration):
    d = lookup(mapping, r, path)
    start, end = r.get('fromMs'), r.get('untilMs')
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= duration:
        raise ValueError(f'{path}: 断言窗口必须在仿真时间内，且起点早于终点')
    decoder = _decoder(d['type'])
    if decoder:
        decoder.validate_rule(d, r, path)
    else:
        _fields(r, path, ('peripheral', 'fromMs', 'untilMs', 'state'))
        states = ('pressed', 'released') if d['type'] == 'button' else ('on', 'off')
        _choice(r['state'], path + '/state', states)


def _level(d, r, start, until, waves):
    wave = waves[d['pin']]
    initial = bisect_right(wave, start, key=itemgetter(0)) - 1
    states = ('released', 'pressed') if d['type'] == 'button' else ('off', 'on')
    actual = {'transitions': 0, 'active': d['active']}
    for i in range(initial, len(wave)):
        at, bit = wave[i]
        if at >= until:
            break
        state = states[bit == int(d['active'] == 'high')]
        actual.update(state=state, transitions=i-initial)
        if r['state'] != state:
            return dict(status='fail', actual=actual, firstDifference=dict(
                kind='state', atUs=max(at, start), expected=r['state'], actual=state))
    return dict(status='pass', actual=actual)


def evaluate_one(index, rule, devices, waves, end, missing):
    name = rule['peripheral']
    d = devices[name]
    start, until = rule['fromMs'] * 1000, rule['untilMs'] * 1000
    item = dict(index=index, peripheral=name, type=d['type'], expected=rule, status='untested',
                actual=dict(fromUs=start, untilUs=until))
    if end < until:
        return dict(item, reason='波形未覆盖完整断言窗口')
    if missing and missing[0] < until:
        return dict(item, reason=f'动作 {missing[1]} 未证实')
    bits = {}
    for pin in endpoints(d):
        wave = waves[pin]
        left = bisect_left(wave, start, key=itemgetter(0))
        right = bisect_left(wave, until, key=itemgetter(0))
        first = left if left < right and wave[left][0] == start else max(0, left-1)
        if not right or wave[0][0] != 0 or any(v not in ('00', '01') for _, v in wave[first:right]):
            return dict(item, reason=f'{pin} 缺少已知电平')
        bits[pin] = [[t, int(v) if v is not None else None] for t, v in wave[:right]]
    decoder = _decoder(d['type'])
    result = (decoder.evaluate if decoder else _level)(d, rule, start, until, bits)
    item['actual'].update(result.pop('actual'))
    item.update(result)
    if item['status'] == 'fail':
        item['firstDifference'].update(index=index, peripheral=name)
    return item
