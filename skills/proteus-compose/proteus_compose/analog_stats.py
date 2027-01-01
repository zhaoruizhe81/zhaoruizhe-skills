"""按原始皮秒间隔复算模拟量。只在相邻有效样本之间插值。"""

from bisect import bisect_left, bisect_right
from itertools import pairwise
import math
from operator import itemgetter

from .instruments import keys, require


_TIME = itemgetter(0)
_VALUE = itemgetter(1)
_LEVELS = {'min', 'max', 'initial', 'final', 'mean', 'rms', 'peakToPeak', 'ripple'}
_TIMES = {'minGapPs', 'maxGapPs', 'crossingPs', 'riseTimePs', 'alignmentErrorPs'}
_OPTIONS = {'startPs', 'endPs', 'triggerPs', 'steadyStartPs', 'minPulsePs',
            'low', 'high', 'threshold', 'edge'}


def _finite(x):
    try:
        return type(x) in (int, float) and math.isfinite(x)
    except OverflowError:
        return False


def _window(plan, cfg):
    return cfg.get('startPs', plan.get('startPs', 0)), cfg.get('endPs', plan['endPs'])


def _bounds(rule):
    if 'value' in rule:
        v, tol = rule['value'], rule['tolerance']
        return v - tol, v + tol
    return rule.get('min', -math.inf), rule.get('max', math.inf)


def validate(plan: dict) -> None:
    """供采集前和离线复判共用。接线、激励和文件格式由调用方校验。"""
    require(isinstance(plan, dict) and type(plan.get('schemaVersion')) is int
            and plan['schemaVersion'] == 1, 'analog 需要 schemaVersion=1')
    raw, derive, measure = plan.get('channels'), plan.get('derive', {}), plan.get('measure', {})
    require(isinstance(raw, dict) and raw and isinstance(derive, dict) and isinstance(measure, dict),
            '需要非空 channels，derive 和 measure 须为对象')
    begin, stop, step = plan.get('startPs', 0), plan.get('endPs'), plan.get('maxStepPs')
    require(all(type(x) is int for x in (begin, stop, step)) and 0 <= begin < stop and step > 0,
            '需要整数皮秒 0 <= startPs < endPs 且 maxStepPs > 0')
    units = dict.fromkeys(raw, 'V')
    for name, spec in derive.items():
        path = f'derive.{name}'
        keys(spec, {'positive', 'negative'}, {'ohms'}, path)
        p, n = spec['positive'], spec['negative']
        require(isinstance(name, str) and name.strip() and name not in raw, f'{path} 名称为空或冲突')
        require(all(isinstance(k, str) and k in raw for k in (p, n)) and p != n,
                f'{path} 需要两路不同的原始电压通道')
        if 'ohms' in spec:
            require(_finite(spec['ohms']) and spec['ohms'] > 0, f'{path}.ohms 应为有限正数')
        units[name] = 'A' if 'ohms' in spec else 'V'
    for name, cfg in measure.items():
        path = f'measure.{name}'
        require(name in units, f'{path} 未知通道')
        keys(cfg, set(), _OPTIONS, path)
        start, end = _window(plan, cfg)
        require(all(type(v) is int for k, v in cfg.items() if k.endswith('Ps'))
                and begin <= start < end <= stop and start <= cfg.get('triggerPs', start) < end
                and start <= cfg.get('steadyStartPs', start) < end and cfg.get('minPulsePs', 1) > 0,
                f'{path} 时间窗口或脉宽无效')
        require(all(_finite(cfg[k]) for k in ('low', 'high', 'threshold') if k in cfg),
                f'{path} 电平须为有限数值')
        require(('low' in cfg) == ('high' in cfg) and ('low' not in cfg or
                cfg['low'] < cfg['high'] and _finite(cfg['high'] - cfg['low'])),
                f'{path} 须成对指定 low < high')
        require('edge' not in cfg or 'threshold' in cfg and cfg['edge'] in ('rising', 'falling'),
                f'{path}.edge 需要 threshold 和 rising 或 falling')
    rules = plan.get('assertions', [])
    require(isinstance(rules, list), 'assertions 需要数组')
    for i, rule in enumerate(rules):
        path = f'assertions[{i}]'
        keys(rule, {'channel', 'metric'}, {'value', 'tolerance', 'min', 'max', 'unit'}, path)
        name, metric = rule['channel'], rule['metric']
        require(isinstance(name, str) and name in units and isinstance(metric, str)
                and metric in _LEVELS | _TIMES, f'{path} 通道或指标未知')
        cfg = measure.get(name, {})
        require(metric != 'crossingPs' or 'threshold' in cfg, f'{path} 需要 threshold')
        require(metric != 'riseTimePs' or 'low' in cfg, f'{path} 需要 low 和 high')
        require(metric != 'alignmentErrorPs' or name in derive, f'{path} 需要推导通道')
        unit = 'ps' if metric in _TIMES else units[name]
        require(rule.get('unit', unit) == unit, f'{path}.unit 应为 {unit}')
        limits = rule.keys() - {'channel', 'metric', 'unit'}
        require((limits == {'value', 'tolerance'} or limits and limits <= {'min', 'max'})
                and all(_finite(rule[k]) for k in limits) and rule.get('tolerance', 0) >= 0,
                f'{path} 需要 value 和非负绝对 tolerance，或 min/max')
        lo, hi = _bounds(rule)
        require(lo <= hi and ('value' not in rule or _finite(lo) and _finite(hi)), f'{path} 界限无效')


def _missing(code, reason, at, expected, actual, **details):
    return dict(status='untested', code=code, reason=reason, atPs=at,
                expected=expected, actual=actual, **details)


def _check_samples(rows, start, end):
    if not rows:
        return _missing('noSamples', '缺少原始样本', start, [start, end], None)
    previous = -1
    for i, row in enumerate(rows):
        if not (isinstance(row, (tuple, list)) and len(row) == 2 and type(row[0]) is int
                and row[0] > previous and _finite(row[1])):
            return dict(status='fail', code='invalidSample', reason='样本时刻或数值无效',
                        atPs=previous if i else start, sampleIndex=i,
                        expected='严格递增的非负整数 ps、有限 V', actual=repr(row))
        previous = row[0]
    if rows[0][0] > start or rows[-1][0] < end:
        left, right = rows[0][0], rows[-1][0]
        gap = [start, min(end, left)] if start < left else [max(start, right), end]
        return _missing('incompleteWindow', '采样未覆盖请求窗口', gap[0], [start, end],
                        [left, right], missingPs=gap)


def _alignment(positive, negative, start):
    first = None
    skew = 0
    for i, (p, n) in enumerate(zip(positive, negative)):
        delta = abs(p[0] - n[0])
        skew = max(skew, delta)
        if delta and first is None:
            first = i
    if len(positive) != len(negative):
        skew = None
        if first is None:
            first = min(len(positive), len(negative))
    if first is not None:
        times = [rows[first][0] if first < len(rows) else None for rows in (positive, negative)]
        at = min((t for t in times if t is not None), default=start)
        return _missing('unaligned', '正负端样本未逐点对齐', at, '相同帧数与时刻', times,
                        sampleIndex=first, alignmentErrorPs=skew)


def _interpolate(a, b, t):
    ratio = (t - a[0]) / (b[0] - a[0])
    if a[1] < 0 < b[1] or b[1] < 0 < a[1]:
        return (t, a[1] * (1 - ratio) + b[1] * ratio)
    return (t, a[1] + (b[1] - a[1]) * ratio)


def _hidden_pulse(rows, pwl, start, end):
    # 激励只用于标识缺口，绝不拿设定电平代替节点实测值。
    previous = None
    for a, b in pairwise(pwl):
        if a[1] == b[1]:
            continue
        up = b[1] > a[1]
        if previous and previous[1] != up and start <= previous[0] < b[0] <= end:
            i = bisect_right(rows, previous[0], key=_TIME)
            if rows[i][0] >= b[0]:
                gap = [rows[i-1][0], rows[i][0]]
                return _missing('unresolvedPulse', '激励转折区间内没有采样', gap[0],
                                [previous[0], b[0]], gap, sampleIndex=i-1, missingPs=gap)
        previous = a[0], up


def _clip(rows, start, end, step, pulse, result):
    # 先核对支撑窗口的原始间隔。裁掉边界再判会把大缺口误报成密采样。
    i = bisect_right(rows, start, key=_TIME) - 1
    j = bisect_left(rows, end, key=_TIME)
    points = rows[i:j + 1]
    smallest, largest, missing = None, 0, None
    count = 0
    for k, ((a, _), (b, _)) in enumerate(pairwise(points), i):
        dt = b - a
        if smallest is None or dt < smallest:
            smallest = dt
        if dt > largest:
            largest = dt
            result['maxGapWindowPs'] = [a, b]
        if dt > step or pulse is not None and dt >= pulse:
            count += 1
            if missing is None:
                missing = _missing('sampleGap' if dt > step else 'unresolvedPulse',
                                   '间隔超过步长' if dt > step else '采样间隙可容纳目标脉冲',
                                   a, dict(maxStepPs=step, minPulsePs=pulse), dt,
                                   sampleIndex=k, missingPs=[a, b])
    left, right = points[0][0] < start, points[-1][0] > end
    result.update(minGapPs=smallest, maxGapPs=largest, gapCount=count,
                  sampleCount=len(points) - left - right, sampleIndices=[i, j],
                  interpolatedBoundariesPs=([start] if left else []) + ([end] if right else []))
    if missing:
        return None, missing
    if result['sampleCount'] < 2:
        return None, _missing('fewSamples', '窗口内实测点不足', start, 2, result['sampleCount'])
    if left:
        points[0] = _interpolate(rows[i], rows[i + 1], start)
    if right:
        points[-1] = _interpolate(rows[j - 1], rows[j], end)
    return points, None


def _statistics(points, steady, result):
    low, high = min(points, key=_VALUE), max(points, key=_VALUE)
    if not _finite(high[1] - low[1]):
        return dict(status='fail', code='numericOverflow', reason='峰峰值超出可表示范围',
                    atPs=max(low[0], high[0]), expected='有限峰峰值', actual=[low[1], high[1]])
    span = points[-1][0] - points[0][0]
    # 每段线性信号的平方是二次式，对其精确积分。归一化避免平方溢出。
    scale = max(abs(low[1]), abs(high[1])) or 1
    mean = math.fsum((b-a) * (x/scale + y/scale) for (a, x), (b, y) in pairwise(points))
    squares = math.fsum((b-a) * (x*x + x*y + y*y) for (a, x), (b, y) in
                        pairwise((t, v/scale) for t, v in points))
    result.update(initial=points[0][1], final=points[-1][1], min=low[1], minAtPs=low[0],
                  max=high[1], maxAtPs=high[0], peakToPeak=high[1] - low[1],
                  mean=scale * (mean / (2*span)), rms=scale * math.sqrt(squares / (3*span)))
    if steady == points[0][0]:
        result['ripple'] = result['peakToPeak']
    else:
        i = bisect_left(points, steady, key=_TIME)
        tail = points[i:]
        if points[i][0] != steady:
            tail.insert(0, _interpolate(points[i-1], points[i], steady))
        result['ripple'] = max(tail, key=_VALUE)[1] - min(tail, key=_VALUE)[1]


def _hit(a, b, threshold, trigger, index):
    left, right = a[0] - trigger, b[0] - trigger
    if b[1] == threshold:
        delay = left = right
    else:
        delay = left + (right - left) * ((threshold - a[1]) / (b[1] - a[1]))
    return dict(level=threshold, delayPs=delay, rangePs=[left, right],
                sampleIndices=[index, index + 1], points=[list(a), list(b)])


def _edges(rows, cfg, result):
    threshold = cfg.get('threshold')
    rise = 'low' in cfg
    if threshold is None and not rise:
        return
    trigger, end = result['triggerPs'], result['endPs']
    rising = cfg.get('edge', 'rising') == 'rising'
    if rise:
        span = cfg['high'] - cfg['low']
        low, high = cfg['low'] + span * .1, cfg['low'] + span * .9
    ten = None
    # 只取触发后有实测点夹住的沿，下降回 10% 以下即放弃这次未完成的上升。
    for i in range(bisect_left(rows, trigger, key=_TIME), bisect_right(rows, end, key=_TIME) - 1):
        a, b = rows[i], rows[i+1]
        x, y = a[1], b[1]
        if threshold is not None and (x < threshold <= y if rising else x > threshold >= y):
            hit = _hit(a, b, threshold, trigger, i)
            result.update(crossing=hit, crossingPs=hit['delayPs'], crossingRangePs=hit['rangePs'])
            threshold = None
        if rise:
            if y < low:
                ten = None
            if x < low <= y:
                ten = _hit(a, b, low, trigger, i)
            if ten and x < high <= y:
                ninety = _hit(a, b, high, trigger, i)
                lo, hi = ten['rangePs'], ninety['rangePs']
                result.update(rise10=ten, rise90=ninety, riseTimePs=ninety['delayPs'] - ten['delayPs'],
                              riseTimeRangePs=[max(0, hi[0] - lo[1]), hi[1] - lo[0]])
                rise = False
        if threshold is None and not rise:
            break
    if threshold is not None or rise:
        metrics = [k for k, absent in [('crossingPs', threshold is not None), ('riseTimePs', rise)] if absent]
        return _missing('noBracket', '缺少触发后夹住目标电平的原始点', end, metrics, None,
                        windowPs=[trigger, end])


def _measure(rows, plan, cfg, result, pwl):
    start, end = result['startPs'], result['endPs']
    points, issue = _clip(rows, start, end, plan['maxStepPs'], cfg.get('minPulsePs'), result)
    if not issue and pwl:
        issue = _hidden_pulse(rows, pwl, start, end)
    if issue:
        return issue
    steady = result['steadyStartPs']
    issue = _statistics(points, steady, result)
    if issue:
        return issue
    issue = _edges(rows, cfg, result)
    count = bisect_right(rows, end, key=_TIME) - bisect_left(rows, steady, key=_TIME)
    if count < 2:
        result['ripple'] = None
        return _missing('fewSamples', '纹波窗口内实测点不足', steady, 2, count, windowPs=[steady, end])
    return issue


def _assertion(i, rule, channel):
    metric = rule['metric']
    value = channel[metric]
    unit = 'ps' if metric in _TIMES else channel['unit']
    start, end = channel['startPs'], channel['endPs']
    expected = {k: v for k, v in rule.items() if k in ('value', 'tolerance', 'min', 'max')}
    check = dict(index=i, channel=rule['channel'], metric=metric, unit=unit, expected=expected,
                 actual=value, windowPs=[start, end], atPs=channel.get(metric + 'AtPs', end))
    if value is None:
        issue = channel['firstDifference']
        return dict(check, status=issue['status'], code=issue['code'], reason=issue['reason'], atPs=issue['atPs'])
    if 'value' in rule:
        reference = rule['value']
        error = abs(value - reference)
        relative = error / abs(reference) if reference else None
        check.update(absoluteError=error if _finite(error) else None,
                     relativeError=relative if _finite(relative) else None)
    lo, hi = _bounds(rule)
    a, b = channel.get(metric.removesuffix('Ps') + 'RangePs', [value, value])
    if metric in ('crossingPs', 'riseTimePs'):
        hit = channel['crossing' if metric == 'crossingPs' else 'rise90']
        check.update(rangePs=[a, b], atPs=hit['points'][-1][0], windowPs=[channel['triggerPs'], end])
    elif metric == 'ripple':
        check['windowPs'] = [channel['steadyStartPs'], end]
    elif metric == 'initial':
        check['atPs'] = start
    elif metric == 'maxGapPs':
        check['atPs'] = channel['maxGapWindowPs'][0]
    if lo <= a and b <= hi:
        return dict(check, status='pass')
    if b < lo or a > hi:
        return dict(check, status='fail', code='outOfRange', reason='测量值超出断言范围')
    return dict(check, status='untested', code='uncertainTiming', reason='采样区间跨越容差边界')


def analyze(channels: dict[str, list[tuple[int, float]]], plan: dict) -> dict:
    """从已去重的电压样本重算。配置错误抛 ValueError，缺测和断言结果随报告返回。"""
    validate(plan)
    raw, derive = plan['channels'], plan.get('derive', {})
    require(isinstance(channels, dict) and channels.keys() <= raw.keys(), '存在未声明的原始通道')
    results, problems = {}, []
    start, end = plan.get('startPs', 0), plan['endPs']
    source = plan.get('source', {})
    invalid = {k: _check_samples(channels.get(k), start, end) for k in raw}
    for name in [*raw, *derive]:
        cfg = plan.get('measure', {}).get(name, {})
        left, right = _window(plan, cfg)
        spec = derive.get(name)
        result = dict.fromkeys(sorted((_LEVELS | _TIMES) - {'alignmentErrorPs'}))
        result.update(startPs=left, endPs=right, steadyStartPs=cfg.get('steadyStartPs', left),
                      triggerPs=cfg.get('triggerPs', left), measure=dict(cfg), sampleCount=0,
                      unit='V', kind='measured', pin=raw.get(name))
        rows, issue = channels.get(name), invalid.get(name)
        if spec:
            p, n = spec['positive'], spec['negative']
            result.update(kind='shunt' if 'ohms' in spec else 'difference', derive=dict(spec),
                          unit='A' if 'ohms' in spec else 'V', alignmentErrorPs=None)
            issue = invalid[p] or invalid[n] or _alignment(channels[p], channels[n], start)
            if issue:
                result['alignmentErrorPs'] = issue.get('alignmentErrorPs')
            else:
                result['alignmentErrorPs'] = 0
                r = spec.get('ohms', 1)
                rows = [(t, (vp - vn) / r) for (t, vp), (_, vn) in zip(channels[p], channels[n])]
                issue = _check_samples(rows, start, end)
        if not issue:
            pwl = source.get('pwl') if name == source.get('channel') else None
            issue = _measure(rows, plan, cfg, result, pwl)
        result['status'] = issue['status'] if issue else 'pass'
        if issue:
            result['firstDifference'] = dict(issue, channel=name)
            problems.append(result['firstDifference'])
        results[name] = result
    checks = [_assertion(i, rule, results[rule['channel']]) for i, rule in enumerate(plan.get('assertions', []))]
    problems.extend(c for c in checks if c['status'] != 'pass')
    first = min(problems, key=lambda c: (c['status'] != 'fail', c['atPs']), default=None)
    return dict(status=first['status'] if first else 'pass', firstDifference=first, timeUnit='ps',
                startPs=start, endPs=end, maxStepPs=plan['maxStepPs'], channels=results, assertions=checks,
                algorithm=dict(interpolation='piecewiseLinear', mean='timeIntegral',
                               rms='integratedSquaredLinear', ripple='steadyPeakToPeak',
                               riseTime='10%-90%', timing='rawBracketRelativeToTrigger'))
