"""Cross-signal assertions for a single recorded simulation session."""

from bisect import bisect_left, bisect_right
from operator import itemgetter
from pathlib import Path

from .command_registry import add_command
from .evidence_io import digest
from .validation import keys, read_json, require
from .timing_capture import check_decoded, load
from .timing_events import Timeline, bounds, ps, validate_decoders, validate_selector


def register(sub):
    cmd = add_command(sub, 'timing')
    cmd.add_argument('capture', type=Path, help='run、analog 或 wave 目录，单个 VCD 或 PRQ1 文件')
    cmd.add_argument('--plan', required=True, type=Path, help='解码器与时序断言 JSON')
    cmd.add_argument('--session', type=int, help='run 会话编号，从 0 开始，多段必选')
    cmd.add_argument('--scenario', type=Path, help='run 原始场景，附加逐点核对回调与 VCD')
    cmd.add_argument('--decoded', type=Path, help='核对同一输入的 decode 回执及重算事件')
    cmd.add_argument('--pins', nargs='+', help='独立 PRQ1 按 A–D 的通道名')
    cmd.add_argument('-o', '--output', type=Path, help='新建 JSON 报告')


def validate(plan):
    keys(plan, {'schemaVersion', 'decoders', 'assertions'}, set(), 'timing')
    require(type(plan['schemaVersion']) is int and plan['schemaVersion'] == 1
            and isinstance(plan['assertions'], list) and plan['assertions'], '需要 schemaVersion=1 和非空断言')
    validate_decoders(plan['decoders'])
    for rule in plan['assertions']:
        keys(rule, {'type', 'trigger', 'target'}, {'observe', 'window', 'match', 'hold', 'count'}, 'timing.assertion')
        kind = rule['type']
        require(kind in ('delay', 'forbid', 'order'), 'type 需要 delay、forbid 或 order')
        validate_selector(rule['trigger'], plan['decoders'])
        validate_selector(rule['target'], plan['decoders'])
        if 'observe' in rule:
            bounds(rule['observe'])
        if kind == 'order':
            require(not {'window', 'match', 'count'}.intersection(rule), 'order 比较 observe 中双方首个事件')
        else:
            require('window' in rule and rule.get('match', 'each') in ('each', 'first'), '需要 window 和 each/first 匹配')
            bounds(rule['window'])
        if 'hold' in rule:
            require(kind == 'delay' and rule['target']['kind'] == 'edge' and ps(rule['hold']) > 0,
                    'hold 只用于 delay 的目标数字边沿，时长须为正')
        if 'count' in rule:
            require(type(rule['count']) is int and rule['count'] > 0 and rule.get('match', 'each') == 'each',
                    'count 是 each 的正整数触发次数')


def _hold(axis, event, duration):
    pin, = axis.pins[event['source']]
    rows = axis.channels[pin]
    start = event['atPs']
    finish = start + duration
    proof = {'pin': pin, 'level': event['value'], 'untilPs': finish}
    i = bisect_right(rows, start, key=itemgetter(0))
    while i < len(rows) and rows[i][1] == event['value']:
        i += 1
    if i < len(rows):
        at, level = rows[i]
        proof.update(nextPs=at, nextLevel=level)
        if level in ('0', '1'):
            proof['durationPs'] = at - start
        if at < finish:
            if level not in ('0', '1'):
                return 'untested', '保持期间电平未知', at, proof
            return 'fail', '目标电平保持时间不足', at, proof
    if finish > axis.end or (not axis.complete and i == len(rows)):
        return 'untested', '尾段不足以证明保持时间', min(finish, axis.end), proof
    return 'pass', '', finish, proof


def _right(event):
    return event['rangePs'][1]


def _proof_gap(axis, event):
    return axis.gap(event['source'], event.get('boundaryPs', event['startPs']), event['endPs'])


def _pair(axis, rule, trigger, target, window):
    kind, name = rule['type'], rule['target']['source']
    low, high = window
    ta, tb = trigger['rangePs']
    deadline = tb + high
    row = {'trigger': trigger, 'target': target, 'deadlinePs': deadline}

    def verdict(status, reason, at):
        return dict(row, status=status, reason=reason, atPs=at)

    if target is not None:
        a, b = target['rangePs']
        left, right = a - tb, b - ta
        row.update(delayPs=target['atPs'] - trigger['atPs'], delayRangePs=[left, right])
        if kind == 'forbid' and low <= left <= right <= high and not _proof_gap(axis, target):
            return verdict('fail', '禁止窗内出现目标事件', target['atPs'])
    if target is None or left > high:
        if target is not None:
            row.update(target=None, nextTarget=target)
        gap = axis.selection_gap(rule['target'], ta + (low if kind == 'forbid' else 0), deadline)
        if gap or not axis.complete:
            row['gap'] = gap or [ta, deadline, '外部 VCD 未声明完整窗口']
            at = gap[0] if gap and deadline <= axis.end else min(deadline, axis.end)
            return verdict('untested', row['gap'][2], max(ta, at))
        if kind == 'forbid':
            return verdict('pass', '', deadline)
        return verdict('fail', '截止时刻未观察到目标事件', deadline)
    gap = _proof_gap(axis, target) or axis.gap(name, ta, b)
    if gap:
        row['gap'] = gap
        return verdict('untested', gap[2], max(ta, gap[0]))
    if kind == 'forbid' or left < 0 <= right or left < low <= right or left <= high < right:
        return verdict('untested', '采样夹逼区间与判定边界相交', target['atPs'])
    if right < low:
        return verdict('fail', '首个响应早于下限', target['atPs'])
    if 'hold' in rule:
        status, reason, at, row['hold'] = _hold(axis, target, ps(rule['hold']))
        return verdict(status, reason, at)
    return verdict('pass', '', target['atPs'])


def _order(axis, rule, trigger, targets, observe):
    start, end = observe
    target = next((e for e in targets if _right(e) >= start and e['rangePs'][0] <= end), None)
    row = {'trigger': trigger, 'target': target, 'atPs': target['atPs'] if target else end}
    gap = axis.selection_gap(rule['target'], start, _right(target) if target else end)
    if target:
        gap = gap or _proof_gap(axis, target)
    if gap:
        return dict(row, status='untested', reason=gap[2], gap=gap)
    if not target:
        return dict(row, status='fail' if axis.complete else 'untested', reason='次序窗内未观察到目标事件')
    a, b = target['rangePs']
    x, y = trigger['rangePs']
    row.update(delayPs=target['atPs'] - trigger['atPs'], delayRangePs=[a - y, b - x])
    if a < start or b > end or (a <= y and b > x):
        return dict(row, status='untested', reason='采样夹逼区间不足以确定次序')
    if b <= x:
        return dict(row, status='fail', reason='触发未严格早于目标事件')
    return dict(row, status='pass', reason='')


def _assertion(axis, rule, index):
    kind = rule['type']
    start, end = bounds(rule.get('observe', [axis.start, axis.end]))
    each = kind != 'order' and rule.get('match', 'each') == 'each'
    source, dest = rule['trigger']['source'], rule['target']['source']
    rows = []
    issues = []

    def issue(status, signal, reason, at, actual):
        issues.append({'status': status, 'assertion': index, 'signal': signal, 'reason': reason,
                       'atPs': at, 'expected': rule, 'actual': actual})

    triggers = []
    for event in axis.select(rule['trigger']):
        a, b = event['rangePs']
        if b < start or a > end:
            continue
        if a < start or b > end:
            issue('untested', source, '触发夹逼区间横跨观察窗边界', event['atPs'], event)
            if not each:
                break
            continue
        triggers.append(event)
        if not each:
            break
    gap = axis.selection_gap(rule['trigger'], start, end if each or not triggers else _right(triggers[0]))
    if gap:
        issue('untested', source, gap[2], max(start, gap[0]), gap)
    if not triggers and not issues:
        issue('untested', source, '未观察到触发前提', end, None)
    if 'count' in rule and len(triggers) != rule['count'] and triggers:
        excess = len(triggers) > rule['count']
        status = 'fail' if excess or (not issues and axis.complete) else 'untested'
        issue(status, source, '触发次数与要求不符', triggers[rule['count']]['atPs'] if excess else end, len(triggers))

    targets = list(axis.select(rule['target']))
    window = bounds(rule.get('window', [0, 0]))
    lower, upper = window
    cursor = 0
    uncertain_until = -1
    for trigger in triggers:
        ta, tb = trigger['rangePs']
        prior = _proof_gap(axis, trigger) or axis.gap(source, start, tb)
        if prior:
            row = {'status': 'untested', 'reason': prior[2], 'gap': prior, 'atPs': ta, 'trigger': trigger, 'target': None}
        elif kind == 'order':
            row = _order(axis, rule, trigger, targets, (start, end))
        else:
            # FIFO: an early response counts as the first response. A late one
            # stays available to the next trigger. Prohibitions never consume.
            i = bisect_left(targets, ta + (lower if kind == 'forbid' else 0), lo=cursor, key=_right)
            hit = targets[i] if i < len(targets) else None
            if kind == 'forbid' and hit and hit['rangePs'][0] < tb + lower:
                # An uncertain boundary hit must not hide a later definite violation.
                j = bisect_left(targets, tb + lower, lo=i + 1, key=lambda e: e['rangePs'][0])
                if j < len(targets) and _right(targets[j]) <= ta + upper:
                    hit = targets[j]
            row = _pair(axis, rule, trigger, hit, window)
            if ta <= uncertain_until:
                row.update(status='untested', reason='前一次匹配不确定，响应归属未定')
            if kind == 'delay' and hit and hit['rangePs'][0] <= tb + upper:
                cursor = i + 1
                if row['status'] == 'untested':
                    uncertain_until = _right(hit)
        rows.append(row)
        if row['status'] != 'pass':
            issue(row['status'], source if prior else dest, row['reason'], row['atPs'], row)
    first = min(issues, key=_priority, default=None)
    delays = [p['delayPs'] for p in rows if p['status'] == 'pass' and kind != 'forbid']
    result = {'index': index, 'type': kind, 'observePs': [start, end], 'triggerCount': len(triggers),
              'status': first['status'] if first else 'pass', 'matches': rows}
    if kind != 'order':
        result['windowPs'] = list(window)
    if first:
        result['reason'] = first['reason']
    if delays:
        result.update(minDelayPs=min(delays), maxDelayPs=max(delays))
    return result, first


def _priority(issue):
    return issue['status'] != 'fail', issue['atPs']


def evaluate(plan, channels, start_ps, end_ps, *, analog=None, complete=True):
    """Evaluate one closed session. Supply normalized digital columns and optional volts."""
    validate(plan)
    axis = Timeline(plan['decoders'], channels, {} if analog is None else analog, start_ps, end_ps, complete)
    assertions, problems = [], []
    for i, rule in enumerate(plan['assertions']):
        result, issue = _assertion(axis, rule, i)
        assertions.append(result)
        if issue:
            problems.append(issue)
    first = min(problems, key=_priority, default=None)
    if first:
        raw = first['raw'] = {}
        for selector in ('trigger', 'target'):
            for pin in axis.pins[first['expected'][selector]['source']]:
                rows = channels.get(pin, axis.analog.get(pin, []))
                i = bisect_left(rows, first['atPs'], key=itemgetter(0))
                raw[pin] = rows[max(0, i - 2):i + 3]
    sources = {k: {'pins': axis.pins[k], 'events': len(v), 'gaps': axis.gaps[k]} for k, v in axis.events.items()}
    return {'status': first['status'] if first else 'pass', 'firstDifference': first, 'assertions': assertions,
            'timeUnit': 'ps', 'startPs': start_ps, 'endPs': end_ps, 'completeWindow': complete, 'sources': sources}


def execute(args, report):
    report.update(stage='plan', source='replay')
    report['checks'].update(execution='untested', function='untested', timing='untested')
    paths = {'plan': args.plan}
    if args.scenario is not None:
        paths['scenario'] = args.scenario
    if args.decoded is not None:
        paths['decoded'] = args.decoded
    inputs = report['inputs']
    inputs.update({k: digest(p) for k, p in paths.items()})
    plan = read_json(args.plan)
    validate(plan)
    report['stage'] = 'binding'
    channels, analog, start, end, info, inputs['capture'] = load(
        args.capture, session=args.session, scenario=args.scenario, pins=args.pins)
    if args.decoded is not None:
        info['verifiedEvents'] = check_decoded(args.decoded, inputs['capture'], channels, start, end,
                                               info['completeWindow'], plan['decoders'])
    require(all(digest(p) == inputs[k] for k, p in paths.items()), '处理期间计划或场景发生变化')
    report['result'] = dict(capture=str(args.capture), timeUnit='ps', startPs=start, endPs=end, plan=plan, **info)
    report['stage'] = 'assertions'
    result = report['evaluation'] = evaluate(plan, channels, start, end, analog=analog, complete=info['completeWindow'])
    report['checks']['timing'] = result['status']
    if result['status'] == 'pass':
        report['stage'] = 'complete'
    return {'pass': 0, 'fail': 1, 'untested': 3}[result['status']]
