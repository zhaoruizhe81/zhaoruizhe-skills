"""Pure simulation-time step evaluator. One millisecond is 10**9 ps.

Legacy actions are returned unchanged. The caller applies them (press defaults to
40 ms, serial input to RX) and acknowledges dispatch by calling advance again.
Events are deltas, in wire order for equal timestamps. GPIO traces are cumulative
within one session. Both restart and reopen start a new simulation clock.
"""

import re
from bisect import bisect_right
from heapq import merge
from itertools import groupby
from math import isfinite

from .interaction import Interactions
from .stimulus import assess, compile_batch, pot_steps

_MS = 10**9
_POSITION = re.compile(r"\bPOS(?:[ \t]*[:=][ \t]*|[ \t]+)([+-]?\d+)[^\w.]")
_ACTIONS = {"action", "press", "serial", "drive", "setPot", "screenshot", "stimulus"}
_PWM = (
    ("frequencyHz", "frequencyToleranceHz"),
    ("dutyPercent", "dutyTolerancePercent"),
)
_EVENT_FIELDS = {
    "i2c": {
        "address": (0, 127),
        "read": bool,
        "index": (-1, None),
        "byte": (0, 255),
        "ack": bool,
    },
    "pixel": {"x": (0, None), "page": (0, None), "byte": (0, 255)},
    "spi": {"index": (0, None), "mosi": (0, 0xFFFFFFFF), "miso": (0, 0xFFFFFFFF)},
    "quadrature": {"count": (None, None), "delta": (-1, 1), "continuous": bool},
}
_FIELDS = {
    "action": set(),
    "press": {"durationMs"},
    "serial": {"input"},
    "drive": {"value"},
    "setPot": {"value"},
    "stimulus": {"seed", "minPulsePs", "untilMs"},
    "screenshot": set(),
    "delayMs": set(),
    "uart": {"source"},
    "oled": {"source", "row"},
    "gpio": {"value"},
    "regex": {"source", "value", "tolerance"},
    "expectPosition": {"source", "tolerance"},
    "pwm": {
        "frequencyHz",
        "dutyPercent",
        "frequencyToleranceHz",
        "dutyTolerancePercent",
    },
    "i2c": {"source"},
    "pixel": {"source"},
    "spi": {"source"},
    "quadrature": {"source"},
}


def _number(value, field, minimum=None, maximum=None):
    if (
        type(value) not in (int, float)
        or (type(value) is float and not isfinite(value))
        or (minimum is not None and value < minimum)
        or (maximum is not None and value > maximum)
    ):
        raise ValueError(f"invalid {field}: {value!r}")
    return value


def _time(value, field):
    ps = _number(value, field, 0 if field == "delayMs" else 1 / _MS) * _MS
    return round(_number(ps, field))


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")


def _level(value):
    if type(value) not in (str, int) or str(value) not in ("0", "1", "x", "z"):
        raise ValueError("expected a GPIO level (0, 1, x, z)")
    return str(value)


def _validate(step, index):
    if not isinstance(step, dict):
        raise ValueError("expected an object")  # noqa: TRY004 - CLI input validation
    # Both text shorthands and structured waitFor/expect share the same checks.
    wrappers = step.keys() & {"waitFor", "expect"}
    if wrappers:
        if len(wrappers) != 1:
            raise ValueError("ambiguous condition")
        step = step.copy()
        condition = step.pop(wrappers.pop())
        if not isinstance(condition, dict):
            condition = {"uart": condition}
        if not (condition.keys() & _FIELDS.keys()) - _ACTIONS - {"delayMs"}:
            raise ValueError("expected a condition")
        if condition.keys() & step.keys():
            raise ValueError("duplicate condition fields")
        step.update(condition)
    ops = step.keys() & _FIELDS.keys()
    if len(ops) != 1:
        raise ValueError("expected exactly one operation")
    op = ops.pop()
    value = step[op]
    extra = step.keys() - _FIELDS[op] - {op}
    if op not in _ACTIONS and op != "delayMs":
        extra.discard("timeoutMs")
    if extra:
        raise ValueError(f"unexpected fields: {sorted(extra)}")
    if "timeoutMs" in step:
        _time(step["timeoutMs"], "timeoutMs")
    if "source" in step:
        _text(step["source"], "source")
    if "tolerance" in step:
        _number(step["tolerance"], "tolerance", 0)

    if op == "action":
        if value not in ("restart", "reopen") and not (value == "start" and index == 0):
            raise ValueError("expected initial start, restart or reopen")
    elif op == "stimulus":
        if not isinstance(value, list) or not value:
            raise ValueError("stimulus requires a nonempty list")
    elif op == "delayMs":
        _time(value, op)
    elif op in ("serial", "uart", "oled"):
        if not isinstance(value, str) or not value:
            raise ValueError(f"{op} requires nonempty text")
        if "input" in step:
            _text(step["input"], "input")
        if "row" in step and (type(step["row"]) is not int or step["row"] < 0):
            raise ValueError("row must be a nonnegative integer")
    elif op == "gpio":
        if isinstance(value, str):
            value = {value: step.get("value")}
        elif not isinstance(value, dict) or not value or "value" in step:
            raise ValueError("expected a nonempty GPIO map or channel and value")
        for name in value:
            _text(name, "channel")
        step = {**step, "gpio": {k: _level(v) for k, v in value.items()}}
    elif op == "expectPosition":
        if type(value) is not int:
            raise ValueError("expectPosition must be an integer")
    elif op == "regex":
        _text(value, op)
        try:
            pattern = re.compile(value)
        except (re.error, OverflowError) as exc:
            raise ValueError(f"invalid regex: {exc}") from exc
        if "value" in step or "tolerance" in step:
            _number(step.get("value"), "value")
            if not pattern.groups:
                raise ValueError("regex needs a numeric capture group")
        step = {**step, "regex": pattern}
    elif op in _EVENT_FIELDS:
        if not isinstance(value, dict) or not value:
            raise ValueError(f"expected {op} event fields")
        for key, expected in value.items():
            bounds = _EVENT_FIELDS[op].get(key)
            if bounds is bool:
                if type(expected) is not bool:
                    raise ValueError(f"{op}.{key} must be boolean")
            elif bounds is None or type(expected) is not int:
                raise ValueError(f"invalid {op}.{key}")
            else:
                _number(expected, f"{op}.{key}", *bounds)
    else:
        _text(value, op)
        if op == "press":
            _time(step.get("durationMs", 40), "durationMs")
        elif op == "drive":
            _level(step.get("value"))
        elif op == "setPot":
            _number(step.get("value"), "value", 0, 100)
        elif op == "screenshot":
            if not re.fullmatch(r'[^/\\:*?"<>|\x00-\x1f]+\.png', value, re.IGNORECASE):
                raise ValueError("expected a PNG filename")
        elif op == "pwm":
            if not step.keys() & {"frequencyHz", "dutyPercent"}:
                raise ValueError("expected frequencyHz or dutyPercent")
            for key, tol in _PWM:
                if key in step or tol in step:
                    _number(
                        step.get(key), key, 0, 100 if key == "dutyPercent" else None
                    )
                    _number(step.get(tol, 0), tol, 0)
    return op, step


class Engine:
    """Consume observations once, stopping at the first unresolved step or action."""

    def __init__(self, plan: dict):
        if (
            not isinstance(plan, dict)
            or not isinstance(plan.get("steps"), list)
            or not plan["steps"]
        ):
            raise ValueError("steps must be a nonempty list")
        self._timeout = _time(plan.get("timeoutMs", 2000), "timeoutMs")
        self._steps = []
        self._batches = {}
        self._inputs = plan.get("inputs", {})
        self.interactions = Interactions(plan)
        for index, step in enumerate(plan["steps"]):
            try:
                expanded = (
                    pot_steps(step, plan.get("tickMs", 5))
                    if isinstance(step, dict) and "potSequence" in step
                    else [step]
                )
                for action in expanded:
                    if isinstance(action, dict) and "interact" in action:
                        op, spec = "interact", self.interactions.compile(action)
                        if spec:
                            _validate(spec, index)
                    else:
                        op, spec = _validate(action, index)
                    if "stimulus" in spec:
                        self._batches[len(self._steps)] = compile_batch(
                            spec, self._inputs, plan.get("channels", {})
                        )
                    self._steps.append((op, spec, action))
            except ValueError as exc:
                raise ValueError(f"steps[{index}]: {exc}") from exc
        self.results = []
        self.status = "running"
        self.index = 0
        self._since = self._now = 0
        self._pending = False
        self._buffers = {}
        self._last = None

    def operations(self):
        """Validated operations with waitFor/expect wrappers removed."""
        return ((op, spec) for op, spec, _ in self._steps)

    def _finish(self, ps, status="pass", **details):
        step = self._steps[self.index][2]
        self.results.append(
            dict(
                index=self.index,
                step=step,
                status=status,
                startPs=self._since,
                endPs=ps,
                **details,
            )
        )
        if status != "pass":
            self.status = status
            return
        self.index += 1
        self._since = ps
        self._last = None
        self._buffers.clear()
        if self.index == len(self._steps):
            self.status = "pass"

    def advance(
        self, now_ps: int, events: list[dict], channels: dict, *, analog=None
    ) -> list[dict]:
        if self.status != "running":
            return []
        if self._pending:
            op, spec, original = self._steps[self.index]
            restart = op == "action"
            status, evidence = "pass", {}
            if self.index in self._batches:
                edges, duration = self._batches[self.index]
                if now_ps < self._now + duration:
                    raise ValueError("批次尚未执行完毕")
                status, evidence = assess(
                    edges, self._inputs, channels, self._now, now_ps
                )
                # As for press/serial, let subsequent conditions consume feedback
                # collected during the action. A new dispatch still uses now_ps.
                evidence["verifiedPs"] = now_ps
            if op == "interact":
                observed, details = self.interactions.observe(
                    original,
                    now_ps,
                    channels,
                    analog,
                    command=spec,
                    dispatched=self._now,
                )
                evidence.update(details)
                if status == "pass":
                    status = observed
            if evidence:
                self._finish(
                    self._now if status == "pass" else now_ps, status, evidence=evidence
                )
            else:
                self._finish(self._now)
            self._pending = False
            if restart:
                self._since = self._now = 0
        if type(now_ps) is not int or now_ps < self._now:
            raise ValueError("now_ps must be monotonic within a session")
        self._now = now_ps
        events = sorted(events, key=lambda e: e["ps"])
        cursor = 0
        while self.status == "running":
            op, spec, original = self._steps[self.index]
            if op == "action" and spec[op] == "start":
                self._finish(0)
            elif op == "interact" and not spec:
                status, evidence = self.interactions.observe(
                    original, now_ps, channels, analog
                )
                self._finish(now_ps, status, evidence=evidence)
            elif op in _ACTIONS or op == "interact":
                # Everything already observed in this batch predates dispatch.
                self._pending = True
                return [spec if op == "interact" else original]
            elif op == "delayMs":
                end = self._since + _time(spec[op], op)
                if now_ps < end:
                    break
                self._finish(end)
            else:
                timeout = (
                    _time(spec["timeoutMs"], "timeoutMs")
                    if "timeoutMs" in spec
                    else self._timeout
                )
                deadline = self._since + timeout
                until = min(deadline, now_ps)
                if op == "gpio":
                    match = self._gpio(spec[op], channels, until)
                else:
                    match, cursor = self._events(op, spec, events, cursor, until)
                if match is not None:
                    self._finish(match["ps"], evidence=match)
                elif now_ps >= deadline:
                    self._finish(
                        deadline,
                        "fail" if self._last else "untested",
                        reason="timeout",
                        evidence=self._last,
                    )
                else:
                    break
        return []

    def _gpio(self, target, channels, until):
        # Reconstruct the held levels at entry, then apply simultaneous edges
        # together. A short pulse between two advance calls still counts.
        start = self._last["ps"] if self._last else self._since
        levels = {}
        streams = []
        for name in target:
            trace = channels.get(name, [])
            left = bisect_right(trace, start, key=lambda sample: sample[0])
            right = bisect_right(trace, until, key=lambda sample: sample[0])
            if left:
                levels[name] = trace[left - 1][1]
            streams.append([(ps, name, level) for ps, level in trace[left:right]])
        if levels == target:
            return {"ps": start, "value": levels}
        for ps, edges in groupby(
            merge(*streams, key=lambda e: e[0]), key=lambda e: e[0]
        ):
            for _, name, level in edges:
                levels[name] = level
            if levels == target:
                return {"ps": ps, "value": levels}
        if len(levels) == len(target):
            self._last = {"ps": until, "value": levels}
        return None

    def _events(self, op, spec, events, cursor, until):
        kind = "uart" if op in ("regex", "expectPosition") else op
        source = spec[op] if op == "pwm" else spec.get("source")
        batches = {}
        for i in range(cursor, len(events)):
            event = events[i]
            if event["ps"] > until:
                break
            if event["ps"] < self._since or event["kind"] != kind:
                continue
            name, value = event["source"], event["value"]
            if source is not None and source != name:
                continue
            if "row" in spec and event.get("row") != spec["row"]:
                continue
            self._last = event
            if kind == "uart":
                batches.setdefault(name, []).append(i)
            elif (
                kind == "oled"
                and spec[op] in value
                or kind in _EVENT_FIELDS
                and all(value.get(k) == v for k, v in spec[op].items())
                or kind == "pwm"
                and all(
                    k in value and abs(value[k] - spec[k]) <= spec.get(tol, 0)
                    for k, tol in _PWM
                    if k in spec
                )
            ):
                return event, i + 1

        # Search each UART independently. Commit only through the earliest
        # matching character, leaving later bytes for the next condition.
        best = None
        for name, indices in batches.items():
            prefix = self._buffers.get(name, "")
            text = prefix + "".join(events[i]["value"] for i in indices)
            found = _search(op, spec, text)
            if found:
                end, value = found
                # A lookahead may complete in this batch with its match ending
                # inside the previous prefix. Never index from the batch tail.
                i = indices[max(0, end - len(prefix) - 1)]
                if best is None or i < best[0]:
                    best = i, {**events[i], "value": value}
            self._buffers[name] = text[-len(spec[op]) :] if op == "uart" else text
        if best is not None:
            return best[1], best[0] + 1
        return None, cursor


def _search(op, spec, text):
    if op == "uart":
        pos = text.find(spec[op])
        if pos >= 0:
            return pos + len(spec[op]), spec[op]
        return None
    if op == "expectPosition":
        # Keep the POS delimiter and exact integer evidence for the legacy step.
        pattern, target, parse = _POSITION, spec[op], int
    else:
        pattern, target, parse = spec[op], spec.get("value"), float
    for match in pattern.finditer(text):
        if target is None:
            if match.end() > match.start():
                return match.end(), match.group()
            continue
        end = match.end()
        if match.end(1) == end:
            # A number at the live end of the stream can still grow.
            if end == len(text) or text[end] in "0123456789.eE":
                continue
            end += 1
        try:
            number = parse(match[1])
        except (TypeError, ValueError):
            continue
        if abs(number - target) <= spec.get("tolerance", 0):
            return end, number
    return None
