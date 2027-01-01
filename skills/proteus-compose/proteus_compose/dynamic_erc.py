"""按原始网与绝对皮秒窗口复核声明。网电平不反推端口模式或驱动主体。"""

import re
from bisect import bisect_left, bisect_right
from itertools import pairwise
from operator import itemgetter

from .project_erc_model import status
from .project_erc_rules import SOURCES, _fields, _modes, _rails

_TIME = itemgetter(0)
_WINDOW = {'source', 'pins', 'startPs', 'endPs'}
_OPTIONAL = {'digital', 'analog', 'rails', 'limits', 'maxGapPs', 'releaseByPs'}
_F401_PADS = {'PA0': '10', 'PB6': '42', 'PB7': '43'}


def _sha(value, path):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError(f'{path} 需要小写 SHA-256')
    return value


def _bind(c, project, spec, capture):
    required = {'schemaVersion', 'projectSha256', 'windows'}
    _fields(spec, required, required | {'firmwareSha256', 'captureSha256'}, '/dynamic')
    if type(spec['schemaVersion']) is not int or spec['schemaVersion'] != 1:
        raise ValueError('/dynamic/schemaVersion 需要整数 1')
    if _sha(spec['projectSha256'], 'projectSha256') != project:
        raise ValueError('动态工况与原工程摘要不符')
    if capture and (capture['projectSha256'] != project or capture['firmware'] != list(c.firmware.values())):
        raise ValueError('采集与成品工程或固件不匹配')
    if 'captureSha256' in spec:
        expected = _sha(spec['captureSha256'], 'captureSha256')
        if capture and expected != capture['reportSha256']:
            raise ValueError('动态工况与指定采集回执摘要不符')
    firmware = spec.get('firmwareSha256', {})
    if not isinstance(firmware, dict) or firmware.keys() - c.firmware.keys():
        raise ValueError('/dynamic/firmwareSha256 需要工程内的固件位号')
    for ref, sha in firmware.items():
        actual = c.firmware[ref].get('sha256')
        if _sha(sha, f'firmwareSha256/{ref}') != actual and actual is not None:
            raise ValueError(f'{ref} 动态工况与固件摘要不符')
    if not isinstance(spec['windows'], list) or not spec['windows']:
        raise ValueError('/dynamic/windows 需要非空数组')


def _validate(c, row, path):
    _fields(row, _WINDOW, _WINDOW | _OPTIONAL, path)
    start, end = row['startPs'], row['endPs']
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= 3600 * 10**12:
        raise ValueError(f'{path} 需要绝对整数皮秒 0 ≤ startPs < endPs ≤ 3600000000000000')
    if not isinstance(row['source'], str) or not row['source'].strip():
        raise ValueError(f'{path}/source 需要工况依据')
    if 'releaseByPs' in row and (type(row['releaseByPs']) is not int or not start <= row['releaseByPs'] < end):
        raise ValueError(f'{path}/releaseByPs 必须是窗内绝对整数皮秒')
    if 'maxGapPs' in row and (type(row['maxGapPs']) is not int or row['maxGapPs'] <= 0):
        raise ValueError(f'{path}/maxGapPs 需要正整数皮秒')
    if 'limits' in row:
        limits = row['limits']
        _fields(limits, {'minV', 'maxV'}, {'minV', 'maxV', 'source'}, path + '/limits')
        if (any(type(limits[k]) not in (int, float) for k in ('minV', 'maxV')) or
                not -1e10 <= limits['minV'] < limits['maxV'] <= 1e10 or
                'source' in limits and (not isinstance(limits['source'], str) or not limits['source'].strip())):
            raise ValueError(f'{path}/limits 需要有限递增的电压范围与非空来源')
    states = _modes(c, row['pins'], path + '/pins')
    keys = {c.pins[ep]['raw'] for ep in states}
    if len(keys) != 1:
        raise ValueError(f'{path}/pins 必须都在同一个原始网络')
    return keys.pop(), states, _rails(c, row, path)


def _stream(capture, key, row, kind, path):
    if kind not in row:
        return None
    name = row[kind]
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f'{path}/{kind} 需要原始通道名称')
    if not capture or not capture[kind]:
        return None
    stream = capture[kind].get(name)
    if not stream or stream['net'] != key:
        raise ValueError(f'{path}/{kind} {name!r} 未绑定到原工程的 {key}')
    return stream


def _drivers(c, pins, states):
    drive = {k: [] for k in ('pushPull', 'high', 'low', 'released', 'openDrain', 'unknown')}
    for ep in pins:
        entry = states.get(ep, {})
        kind = c.pins[ep]['type']
        mode = entry.get('mode', {'OUTPUT': 'pushPull', 'OPEN_DRAIN': 'openDrain',
                                  'OPEN_COLLECTOR': 'openDrain'}.get(kind))
        if mode == 'triState':
            mode = {True: 'pushPull', False: 'highZ'}.get(entry.get('enable'))
        level = entry.get('level')
        if mode == 'pushPull':
            drive['pushPull'].append(ep)
        if mode == 'openDrain':
            drive['openDrain'].append(ep)
        if mode in ('openDrain', 'pushPull', 'quasi'):
            if level == 'high' and mode != 'pushPull':
                if mode == 'openDrain':
                    drive['released'].append(ep)
            else:
                drive[level or 'unknown'].append(ep)
        elif mode is None and kind not in ('INPUT', 'PASSIVE', 'POWER'):
            drive['unknown'].append(ep)
    return drive


def _rail(c, ep):
    return c.raw[c.pins[ep]['raw']]['rail'] if ep else None


def _bias(c, key, pins, states, rails):
    resistors, other = {}, []
    for ep in pins:
        if c.pins[ep]['type'] != 'PASSIVE':
            continue
        ref = ep.split('.')[0]
        if c.device(ref) == 'RES' and c.ohms(ref):
            rail = next((_rail(c, p) for p in c.pair(ref) if p and c.pins[p]['raw'] != key and _rail(c, p)), None)
            if rail:
                resistors[ref] = {'rail': rail, 'ohms': c.ohms(ref), 'voltage': rails.get(rail)}
                continue
        other.append(ep)
    potentials = {r['voltage'] for r in resistors.values()}
    uncertain = [ep for ep in pins if (states.get(ep, {}).get('pull') in ('up', 'down') or
                 states.get(ep, {}).get('mode') == 'quasi' or
                 c.pins[ep]['type'] == 'BIDIR' and 'pull' not in states.get(ep, {}))]
    valid = bool(potentials and 0 not in potentials)
    if other or uncertain or None in potentials or len(potentials) > 1 or c.raw[key]['rail']:
        valid = None
    return valid, {'resistors': resistors, 'passive': other, 'internalOrUnknown': uncertain}


def _logic(stream, capture, start, end, expected, deadline):
    """半开窗取初态和所有变化。仅在起点有实测沿时查其前一状态。"""
    if not stream:
        return None, {'reason': '缺少同网数字原始记录'}
    rows = stream['rows']
    a, b = max(start, capture['startPs']), min(end, capture['endPs'])
    if a >= b:
        return None, {'reason': '数字记录未覆盖该窗口'}
    i = bisect_right(rows, a, key=_TIME) - 1
    j = bisect_left(rows, b, key=_TIME)
    samples = [(a, rows[i][1]), *rows[i+1:j]]
    unknown = next((t for t, v in samples if v in 'xz'), None)
    proof = {'file': stream['file'], 'endpoint': stream['endpoint'], 'observedPs': [a, b], 'initial': samples[0][1],
             'final': samples[-1][1], 'changes': len(samples)-1, 'firstUnknownPs': unknown}
    complete = (a, b) == (start, end) and unknown is None
    if deadline is None:
        bad = next((t for t, v in samples if v in '01' and v != expected), None) if expected else None
        proof['firstMismatchPs'] = bad
        return (False if bad is not None else True if complete and expected else None), proof

    previous = rows[i-1][1] if i and rows[i][0] == a else rows[i][1]
    rise = bad = None
    for n, (t, level) in enumerate(samples):
        if rise is None and previous == '0' and level == '1':
            rise = t
        until = samples[n+1][0] if n+1 < len(samples) else b
        if bad is None and level == '0' and (until > deadline or rise is not None):
            bad = t if rise is not None else max(deadline, t)
        previous = level
    proof.update(risePs=rise, delayPs=rise-start if rise is not None else None, firstMismatchPs=bad)
    if bad is not None:
        return False, proof
    if not complete or rise is None or samples[0][1] == '1' and rise != start:
        return None, proof
    return rise <= deadline, proof


def _samples(stream, capture, start, end, allowed):
    if not stream:
        return [], None, {'reason': '缺少同网模拟原始记录'}
    rows = stream['rows']
    i = bisect_left(rows, max(start, capture['startPs']), key=_TIME)
    j = bisect_left(rows, min(end, capture['endPs']), key=_TIME)
    points = rows[i:j]
    # 边界落在解算点之间时，按包围它的完整采样间隔核对分辨率。
    left = i-1 if i and (not points or points[0][0] > start) else i
    gap = max((b[0]-a[0] for a, b in pairwise(rows[left:j+1])), default=0)
    proof = {'file': stream['file'], 'endpoint': stream['endpoint'], 'samples': len(points), 'maxGapPs': gap,
             'reference': 'GND', 'unit': 'V', 'sourceOnNet': capture.get('sourceNet') == stream['net']}
    if points:
        tmin, vmin = min(points, key=itemgetter(1))
        tmax, vmax = max(points, key=itemgetter(1))
        proof.update(minV=vmin, minAtPs=tmin, maxV=vmax, maxAtPs=tmax, indices=[i, j-1])
    covered = (capture['startPs'] <= start < end <= capture['endPs'] and rows[0][0] <= start and
               rows[-1][0] >= end and len(points) >= 2 and points[0][0] < points[-1][0] and gap <= allowed)
    return points, True if covered else None, proof


def _range(points, covered, bounds):
    if bounds is None:
        return None, None
    bad = next(({'atPs': t, 'volts': v} for t, v in points if not bounds[0] <= v <= bounds[1]), None)
    return (False if bad else covered), bad


def _domain(c, ep, state, rails, points, covered):
    ref, name = ep.split('.', 1)
    vdd = rails.get(_rail(c, c.pin(ref, 'VDD')))
    info = {'device': c.device(ref), 'package': c.prop(ref, 'PACKAGE'), 'pads': c.pins[ep]['pads'],
            'mode': state['mode'], 'pull': state.get('pull'), 'vddV': vdd}
    if (info['device'] not in ('STM32F401CB', 'STM32F401CC') or info['package'] != 'QFN50P700X700X60-49'
            or name not in _F401_PADS or info['pads'] != [_F401_PADS[name]] or vdd is None
            or _rail(c, c.pin(ref, 'VSS')) != 'GND'):
        return None, dict(info, reason='缺少对应型号、封装、焊盘或供电条件的限值依据')
    info.update(source=SOURCES['F401']['url'], section='DS9716 Rev 11 tables 8, 11')
    if state['mode'] != 'analog':
        info['absoluteV'] = [-0.3, vdd + 4]
        _, bad = _range(points, covered, info['absoluteV'])
        if bad:
            return False, dict(info, firstViolation=bad)
    if not 2 <= vdd <= 3.6:
        return None, dict(info, reason='绝对最大值未越界不足以确认该供电状态的工作范围')
    if name == 'PA0' and state['mode'] == 'analog':
        upper, lower = c.pin(ref, 'VREF+'), c.pin(ref, 'VSSA')
        vref = rails.get(_rail(c, upper))
        info.update(vrefV=vref, section='DS9716 Rev 11 tables 8, 14, 66 (VAIN)')
        if (vref != vdd or _rail(c, lower) != 'GND' or state.get('pull') != 'none'
                or c.pins[upper]['pads'] != ['9'] or c.pins[lower]['pads'] != ['8']):
            return None, dict(info, reason='需确认 VDDA/VREF+ 与 VDD 同电压、模拟地和内部偏置')
        bounds = [0, vref]
    elif state['mode'] == 'input' and state.get('pull') is not None:
        # 以十进制声明值计算阈值，避免把 3.3 V + 0.3 V 的边界误判为低于 3.6 V。
        from decimal import Decimal
        bounds = [-0.3, 5.5 if state['pull'] == 'none' else float(Decimal(str(vdd)) + Decimal('0.3'))]
        info.update(section='DS9716 Rev 11 tables 8, 14 note 6')
    else:
        return None, dict(info, reason='缺少该工作模式的适用范围，输出释放不套用 FT 数字输入条件',
                          guidance=SOURCES['GPIO']['url'])
    ok, bad = _range(points, covered, bounds)
    return ok, dict(info, operatingV=bounds, firstViolation=bad)


def _window(c, row, key, states, rails, path, capture):
    start, end = row['startPs'], row['endPs']
    pins = c.raw[key]['pins']
    digital = _stream(capture, key, row, 'digital', path)
    analog = _stream(capture, key, row, 'analog', path)
    first = len(c.assessments)

    def test(rule, ok, expected, actual, message, targets=pins):
        c.test('DYNAMIC.' + rule, ok, targets, message, '核对该时窗的端口声明、实接网络和原始记录。',
               origin=path, startPs=start, endPs=end, net=key, source=row['source'], expected=expected, actual=actual)

    drive = _drivers(c, pins, states)
    pp, low, high = drive['pushPull'], drive['low'], drive['high']
    unknown, released = drive['unknown'], drive['released']
    direct = c.raw[key]['rail']
    direct_v = rails.get(direct)
    source = capture.get('sourceNet') == key
    drive.update(rail=direct, railV=direct_v, analogSource=source)
    active = set(pp + low)
    parallel = bool(pp and (len(active) > 1 or direct))
    conflict = bool(high and low or high and direct_v == 0 or low and direct_v)
    pending = unknown or (source and active) or (direct and direct_v is None and active)
    test('PARALLEL', False if parallel else None if unknown else True,
         '推挽独占且不直连供电', drive, '推挽并驱或使能状态不明确')
    test('CONTENTION', False if conflict else None if pending else True,
         '无相反极性驱动', drive, '存在相反驱动或缺少驱动状态')
    for ref in sorted({ep.split('.')[0] for ep in states}):
        supply = c.pin(ref, 'VDD') or c.pin(ref, 'VCC')
        if not supply:
            continue
        rail = _rail(c, supply)
        voltage = rails.get(rail)
        outputs = sorted(p for p in active if p.split('.')[0] == ref)
        powered = None if voltage is None else voltage > 0 or not outputs
        test('POWER', powered, '显式声明供电，掉电时无有效驱动',
             {'ref': ref, 'supply': supply, 'rail': rail, 'voltage': voltage, 'drivers': outputs}, '供电缺证或掉电仍驱动')

    bias_ok, bias = _bias(c, key, pins, states, rails)
    deadline = row.get('releaseByPs')
    if deadline is not None and not released:
        raise ValueError(f'{path}/releaseByPs 需要开漏释放声明')
    if released:
        test('BIAS', None if source else bias_ok, '正阻值电阻至单一有电正轨，无混合或未知偏置', bias,
             '开漏释放偏置缺失或路径不明确')
    if (released and not active) or deadline is not None:
        if deadline is None or unknown or active or source:
            ok, obs = None, {'reason': '缺少截止时刻、仍有有效驱动或其他驱动状态不明', 'drivers': drive}
        else:
            ok, obs = _logic(digital, capture, start, end, '1', deadline)
        test('RELEASE', ok, {'releaseByPs': deadline, 'stableUntilPs': end}, obs,
             '开漏释放未按时形成持续高电平或缺少可确认的低到高转换')
    if active or ('digital' in row and not released) or unknown:
        expected = None if conflict else '0' if low else '1' if high else None
        ok, obs = _logic(digital, capture, start, end, expected, None)
        test('LEVEL', ok, expected, obs, '窗内数字电平与声明不符或缺少确定电平')

    # 电压通道由案例如实指定。数字沿和上拉轨值均不能充当实测电压。
    voltage_test = any(k in row for k in ('analog', 'limits', 'maxGapPs')) or any(
        s['mode'] == 'analog' for s in states.values())
    points, covered = [], None
    if voltage_test:
        gap = row.get('maxGapPs', capture.get('maxStepPs'))
        points, covered, obs = _samples(analog, capture, start, end, gap)
        test('SAMPLES', covered, {'maxGapPs': gap, 'reference': 'GND', 'unit': 'V'}, obs, '模拟窗口或采样分辨率不足')
        if 'limits' in row:
            limits = row['limits']
            bounds = [limits['minV'], limits['maxV']] if limits.get('source') else None
            ok, bad = _range(points, covered, bounds)
            test('LIMIT', ok, limits, dict(obs, firstViolation=bad), '实测点越过项目限值或缺少限值依据与采样')
    paths = [v for v in [direct_v, *(r['voltage'] for r in bias['resistors'].values())] if v is not None]
    for ep, state in states.items():
        vdd = rails.get(_rail(c, c.pin(ep.split('.')[0], 'VDD')))
        cross = vdd is not None and any(v > vdd for v in paths)
        if voltage_test or cross:
            ok, info = _domain(c, ep, state, rails, points, covered)
            test('DOMAIN', ok, '满足该引脚当前模式下的电压范围', dict(info, sampled=bool(points), pathsV=paths),
                 '引脚实测电压越界或缺少适用条件、模拟证据和器件依据', [ep])
    if not voltage_test and not ('digital' in row or active or released or unknown):
        test('LEVEL', None, '同网数字或模拟记录', {}, '该窗口缺少观测通道')
    rows = c.assessments[first:]
    return dict(row, pins=states, net=key, status=status(rows), assessments=list(range(first, len(c.assessments))))


def evaluate(c, project, spec, capture):
    capture = capture or {}
    _bind(c, project, spec, capture)
    first = len(c.assessments)
    windows, last = [], {}
    for i, row in enumerate(spec['windows']):
        path = f'/dynamic/windows/{i}'
        key, states, rails = _validate(c, row, path)
        if row['startPs'] < last.get(key, 0):
            raise ValueError(f'{path} 同一原始网的窗口重叠或倒序')
        last[key] = row['endPs']
        c.phase = f'dynamic/{i}'
        try:
            windows.append(_window(c, row, key, states, {'GND': 0, **rails}, path, capture))
        finally:
            c.phase = None
    rows = c.assessments[first:]
    groups = {'drive': ('PARALLEL', 'CONTENTION', 'POWER'), 'level': ('LEVEL',), 'release': ('RELEASE',),
              'bias': ('BIAS',), 'voltage': ('SAMPLES', 'LIMIT', 'DOMAIN')}
    checks = {k: status([r for r in rows if r['rule'].split('.')[1] in names]) for k, names in groups.items()}
    return {'status': status(rows), 'checks': checks, 'windows': windows, 'projectSha256': project,
            'captureSha256': capture.get('reportSha256'), 'timeUnit': 'ps', 'interval': '[startPs,endPs)',
            'scope': '仅所列时窗。驱动、使能、供电来自声明。网电平不证明驱动主体，解算点之间的峰值未测。'}
