"""Compile one deterministic VSM mailbox batch, then assess observed pin edges."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import pairwise
from math import isfinite
from random import Random

from .validation import keys, require


MS = 10**9
LIMIT = 65536
MAX_PS = 2**63 - 1


def _count(value, field, lo=1, hi=LIMIT):
    require(type(value) is int and lo <= value <= hi, f"{field} 须为 {lo}–{hi} 的整数")
    return value


def _ms(value, field, minimum=0):
    require(
        type(value) in (float, int)
        and 0 <= value <= MAX_PS / MS
        and isfinite(value)
        and value * MS >= minimum,
        f"{field} 仿真时间无效",
    )
    return round(value * MS)


def _level(value, allow_z=True):
    require(
        (value == "z" and allow_z) or (type(value) is int and value in (0, 1)),
        f"电平无效 {value!r}",
    )
    return 2 if value == "z" else value


@dataclass(frozen=True)
class Edge:
    offset: int
    name: str
    level: int
    row: str | None = None
    response: dict | None = None


def _train(track, inputs, channels, rng):
    fields = {
        "edge": ({"value"}, {"response"}),
        "pulse": ({"widthMs"}, {"value", "release", "response"}),
        "bounce": ({"intervalsMs"}, {"value", "release", "jitterMs", "response"}),
        "ab": ({"phaseMs", "cycles"}, {"direction"}),
        "matrix": ({"row", "widthMs"}, {"response"}),
    }
    require(
        isinstance(track, dict) and len(track.keys() & fields.keys()) == 1,
        "需要 edge、pulse、bounce、ab 或 matrix 中的一项",
    )
    kind = next(k for k in fields if k in track)
    required, optional = fields[kind]
    keys(track, {kind, *required}, {"atMs", "repeat", "periodMs", *optional}, kind)
    names = track[kind] if kind == "ab" else [track[kind]]
    require(
        isinstance(names, list)
        and len(names) == (2 if kind == "ab" else 1)
        and all(
            isinstance(n, str)
            and isinstance(inputs.get(n), dict)
            and inputs[n].get("type") in ("digital", "button")
            for n in names
        )
        and len(set(names)) == len(names),
        f"{kind} 需要独立数字输入",
    )
    name = names[0]
    cfg = inputs[name]
    start = _ms(track.get("atMs", 0), "atMs")
    count = _count(track.get("repeat", 1), "repeat")
    period = _ms(track.get("periodMs", 0), "periodMs", int(count > 1))
    response = track.get("response")
    if "response" in track:
        keys(response, {"gpio", "withinMs"}, set(), "response")
        gpio = response["gpio"]
        require(
            isinstance(gpio, dict)
            and gpio
            and gpio.keys() <= channels.keys()
            and not gpio.keys() & {d["pin"] for d in inputs.values()},
            "response.gpio 需要独立的观测通道",
        )
        for value in gpio.values():
            _level(value, False)
        _ms(response["withinMs"], "withinMs", 1)
    active = _level(
        track.get("value", cfg.get("active", int(cfg.get("idle") == 0))), kind == "edge"
    )
    release = _level(track.get("release", cfg.get("idle", 1 - cfg.get("active", 0))))
    if kind == "matrix":
        row = track["row"]
        require(
            isinstance(row, str)
            and row in channels
            and row != cfg["pin"]
            and release == 2
            and active == 0,
            "matrix 需要独立低有效行与高阻空闲列",
        )
    if kind == "bounce":
        intervals = track["intervalsMs"]
        require(
            isinstance(intervals, list)
            and len(intervals) % 2 == 1
            and len(intervals) < LIMIT,
            "intervalsMs 需奇数段，末段后释放",
        )
        jitter = _ms(track.get("jitterMs", 0), "jitterMs")
        widths = [_ms(v, "intervalsMs", jitter + 1) for v in intervals]
    if kind in ("pulse", "bounce"):
        require(active != release, "脉冲激活与释放电平相同")
    for cycle in range(count):
        t = start + period * cycle
        if kind == "ab":
            phase = _ms(track["phaseMs"], "phaseMs", 1)
            direction = track.get("direction", 1)
            require(
                type(direction) is int and direction in (-1, 1),
                "direction 须为 1 或 -1",
            )
            first, second = names[::direction]
            yield Edge(t, first, 0)
            yield Edge(t, second, 0)
            for _ in range(_count(track["cycles"], "cycles")):
                for pin, value in ((first, 1), (second, 1), (first, 0), (second, 0)):
                    t += phase
                    yield Edge(t, pin, value)
        else:
            yield Edge(t, name, active, track.get("row"), response)
            if kind in ("pulse", "matrix"):
                yield Edge(t + _ms(track["widthMs"], "widthMs", 1), name, release)
            elif kind == "bounce":
                for i, width in enumerate(widths):
                    t += width + int(rng.random() * (2 * jitter + 1)) - jitter
                    yield Edge(t, name, active if i % 2 else release)


def compile_batch(step, inputs, channels):
    """Keep track boundaries so one train cannot silently cut into another."""
    keys(step, {"stimulus"}, {"seed", "minPulsePs", "untilMs"}, "stimulus")
    require(
        isinstance(inputs, dict)
        and isinstance(channels, dict)
        and all(
            isinstance(d, dict)
            and isinstance(d.get("pin"), str)
            and d["pin"] in channels
            and type(d.get("active", 0)) is int
            and d.get("active", 0) in (0, 1)
            for d in inputs.values()
        ),
        "stimulus 需要有效 inputs 和 channels",
    )
    tracks = step["stimulus"]
    require(isinstance(tracks, list) and tracks, "stimulus 需要非空数组")
    rng = Random(_count(step.get("seed", 0), "seed", 0, 2**32 - 1))
    minimum = _count(step.get("minPulsePs", 1), "minPulsePs", 1, MAX_PS)
    edges, windows = [], {}
    for i, track in enumerate(tracks):
        spans = {}
        try:
            for edge in _train(track, inputs, channels, rng):
                require(len(edges) < LIMIT, "激励超过 65536 个事件")
                require(edge.offset <= MAX_PS - 2, "输入时刻超出 VSM 范围")
                require(
                    not inputs[edge.name].get("openDrain") or edge.level != 1,
                    f"{edge.name} 开漏输出禁止主动拉高",
                )
                first, last = spans.get(edge.name, (edge.offset, None))
                require(
                    last is None or edge.offset - last >= minimum,
                    f"{edge.name} 重复重叠或短于最小脉宽",
                )
                spans[edge.name] = (first, edge.offset)
                edges.append(edge)
        except ValueError as exc:
            raise ValueError(f"stimulus[{i}]: {exc}") from exc
        for name, span in spans.items():
            windows.setdefault(name, []).append((*span, i))
    for name, intervals in windows.items():
        intervals.sort()
        for (_, end, i), (start, _, j) in pairwise(intervals):
            require(
                start - end >= minimum,
                f"{name} {start} ps: stimulus[{i}] 与 [{j}] 冲突或短于最小脉宽",
            )
    edges.sort(key=lambda e: e.offset)
    # Keep the last drive observable even when it lies exactly on a T boundary.
    duration = max(edges[-1].offset + 3, _ms(step.get("untilMs", 0), "untilMs"))
    for edge in edges:
        if edge.response:
            duration = max(
                duration, edge.offset + 2 + _ms(edge.response["withinMs"], "withinMs")
            )
    require(duration <= MAX_PS, "批次结束时刻超出 VSM 范围")
    return edges, duration


def _index(trace, t):
    return bisect_right(trace, t, key=lambda row: row[0]) - 1


def pin_sample(trace, start, end, level, release=None):
    """A Z command removes the source. Only an explicit release level constrains the net."""
    sample = (start + end) // 2
    i = _index(trace, sample)
    actual = trace[i][1] if i >= 0 and start < end else None
    expected = str(level) if level != 2 else None if release is None else str(release)
    if actual in (None, "x") or (actual == "z" and expected in ("0", "1")):
        status = "untested"
    else:
        status = "pass" if expected in (None, actual) else "fail"
    result = {
        "samplePs": sample,
        "observed": actual,
        "expected": expected,
        "status": status,
        "pinPs": trace[i][0] if actual is not None and trace[i][0] >= start else None,
    }
    if status == "pass" and expected is not None:
        for j in range(i + 1, len(trace)):
            t, value = trace[j]
            if t >= end:
                break
            if value != expected:
                result.update(
                    status="fail" if value in ("0", "1") else "untested",
                    violationPs=t,
                    violationLevel=value,
                )
                break
    return result


def _response(spec, channels, onset, end):
    target = {name: str(value) for name, value in spec["gpio"].items()}
    result = {"expected": target, "status": "untested", "responsePs": None}
    if onset is None:
        return result
    deadline = onset + _ms(spec["withinMs"], "withinMs")
    changes = set()
    for pin in target:
        trace = channels.get(pin, [])
        left = bisect_left(trace, onset, key=lambda r: r[0])
        right = _index(trace, min(deadline, end)) + 1
        changes.update(t for t, _ in trace[left:right])
    unknown = False
    previous = None
    for t in [onset - 1, *sorted(changes)]:
        actual = {}
        for pin in target:
            trace = channels.get(pin, [])
            i = _index(trace, t)
            actual[pin] = trace[i][1] if i >= 0 else None
        unknown |= any(v not in ("0", "1") for v in actual.values())
        if t >= onset and actual == target and previous != target and not unknown:
            return dict(
                result, status="pass", responsePs=t, latencyPs=t - onset, actual=actual
            )
        previous = actual
    return dict(
        result,
        actual=actual,
        deadlinePs=deadline,
        status="untested" if unknown or end < deadline else "fail",
    )


def assess(edges, inputs, channels, dispatch, end):
    """Evaluate the same batch on the cumulative traces, after Stream.tick checked I."""
    records, stop, responses = [], {}, {}
    for edge in reversed(edges):
        cfg = inputs[edge.name]
        pin = cfg["pin"]
        start = dispatch + 2 + edge.offset
        until = stop.get(pin, end)
        stop[pin] = start
        sample = pin_sample(
            channels.get(pin, []), start, until, edge.level, cfg.get("releaseLevel")
        )
        item = dict(
            input=edge.name,
            pin=pin,
            requestedPs=dispatch,
            scheduledPs=start,
            drive="z" if edge.level == 2 else edge.level,
            **sample,
        )
        if edge.row:
            row = channels.get(edge.row, [])
            i, j = _index(row, start), _index(row, until - 1)
            levels = {v for _, v in row[max(0, i) : j + 1]}
            item.update(row=edge.row, rowLevels=sorted(levels))
            if i < 0 or levels != {"0"}:
                item["status"] = "fail" if "1" in levels else "untested"
        if edge.response:
            onset = item["pinPs"] if item["status"] == "pass" else None
            response = item["response"] = _response(edge.response, channels, onset, end)
            if response["status"] == "pass":
                key = (
                    response["responsePs"],
                    tuple(sorted(response["expected"].items())),
                )
                if key in responses:
                    for duplicate in (response, responses[key]):
                        duplicate.update(
                            status="untested", reason="同一响应匹配了多个输入"
                        )
                responses[key] = response
        records.append(item)
    records.reverse()
    for item in records:
        if item["status"] != "pass":
            return item["status"], {
                "events": records,
                "firstDifference": item,
                "stage": "input",
            }
    for item in records:
        status = item.get("response", {}).get("status", "pass")
        if status != "pass":
            return status, {
                "events": records,
                "firstDifference": item,
                "stage": "response",
            }
    return "pass", {"events": records}


def step_difference(last, channels):
    signal = f"steps[{last['index']}]"
    evidence = last.get('evidence')
    common = dict(session=last['session'], ps=last['endPs'])
    if 'stimulus' not in last['step'] or not isinstance(evidence, dict) or not evidence.get('firstDifference'):
        return dict(common, signal=signal, expected=last['step'], actual=evidence, reason='仿真等待超时')

    event = evidence['firstDifference']
    uncertain = last['status'] == 'untested'
    common.update(step=last['index'], stage=evidence['stage'], event=event)
    if evidence['stage'] == 'response':
        response = event['response']
        reason = response.get('reason') or ('响应缺少有效观测' if uncertain else '未在指定时间内观察到响应')
        common['ps'] = response.get('responsePs') or min(last['endPs'], response.get('deadlinePs', last['endPs']))
        return dict(common, signal=','.join(response['expected']), expected=response['expected'], actual=response.get('actual'),
                    reason=reason)
    if 'row' in event:
        # Locate a late deselection without changing the historical replay receipt.
        trace = channels.get(event['row'], [])
        start = event['scheduledPs']
        level = next((v for t, v in reversed(trace) if t <= start), None)
        if level is None or event['rowLevels'] != ['0']:
            common['ps'] = start
            if level == '0':
                common['ps'] = next(t for t, v in trace if t > start and v != '0')
            return dict(common, signal=event['row'], expected=['0'], actual=event['rowLevels'] if level is not None else None,
                        reason='行选通证据不足' if uncertain else '矩阵行未在整个驱动窗口内选通')
    common['ps'] = event.get('violationPs', event['samplePs'])
    return dict(common, signal=event['pin'], expected=event['expected'],
                actual=event.get('violationLevel', event['observed']),
                reason='输入电平缺少有效观测' if uncertain else '输入回读与驱动不符')


def pot_mv(config, percent):
    require(type(percent) in (float, int) and 0 <= percent <= 100, "电位器百分比越界")
    return round(config.get("fullScaleMv", 3300) * percent / 100)


def pot_steps(step, tick):
    """Expand a staircase into existing setPot actions, one at each T exchange."""
    keys(step, {"potSequence", "points"}, {"repeat"}, "potSequence")
    _count(tick, "tickMs", 1, 100)
    points = step["points"]
    require(isinstance(points, list) and points, "points 需要非空数组")
    out = []
    previous = last = 0
    for i, point in enumerate(points):
        keys(point, {"atMs", "value"}, {"mode"}, f"points[{i}]")
        at = _count(point["atMs"], "atMs", 0, LIMIT * tick)
        value = point["value"]
        require(type(value) in (float, int) and 0 <= value <= 100, "电位器百分比越界")
        mode = point.get("mode", "step")
        require(
            mode in ("linear", "step")
            and at % tick == 0
            and (at > previous if i else at == 0),
            "points 从 0 开始，按 tickMs 严格递增",
        )
        if i:
            for t in range(previous + tick, at, tick):
                v = (
                    last
                    if mode == "step"
                    else last + (value - last) * (t - previous) / (at - previous)
                )
                out.append({"setPot": step["potSequence"], "value": v})
        out.append({"setPot": step["potSequence"], "value": value})
        previous, last = at, value
    count = _count(step.get("repeat", 1), "repeat")
    require(len(out) * count <= LIMIT, "potSequence 超过 65536 次交互")
    return out * count
