"""Bind electrical controls to visible component pins and read actual D/V samples."""

from .decode_edges import Quadrature
from .instruments import endpoint
from .signal_time import BINARY, MS, after_index, ms_to_ps, sample_index
from .stimulus import pot_mv, step_difference
from .validation import keys, require

__all__ = ['MS', 'Interactions', 'capabilities', 'difference']

_CAPABILITIES = {
    "button": ("press", "hold", "release", "read"),
    "digital": ("drive", "read"),
    "pot": ("set", "read"),
    "encoder": ("rotate", "read"),
    "matrix": ("press", "read"),
    "probe": ("read",),
}


def capabilities():
    return _CAPABILITIES.copy()


class Interactions:
    def __init__(self, plan):
        self.inputs = plan.get("inputs", {})
        self.channels = plan.get("channels", {})
        self.devices = {}
        if "interactions" not in plan:
            return
        specs = plan["interactions"]
        require(
            isinstance(specs, dict) and specs, "interactions 需要按位号声明的非空对象"
        )
        require(
            isinstance(self.channels, dict)
            and isinstance(self.inputs, dict)
            and all(isinstance(d, dict) for d in self.inputs.values()),
            "交互通道或输入无效",
        )
        self.pots = [n for n, d in self.inputs.items() if d.get("type") == "pot"]
        refs = set()
        for ref, spec in specs.items():
            require(
                isinstance(ref, str) and ref and ref.casefold() not in refs,
                f"交互位号无效或重复 {ref!r}",
            )
            refs.add(ref.casefold())
            self.devices[ref] = self._device(ref, spec)

    def _device(self, ref, spec):
        kind = spec.get("type") if isinstance(spec, dict) else None
        require(isinstance(kind, str) and kind in _CAPABILITIES, f"{ref} 交互类型无效")
        if kind == "encoder":
            keys(spec, {"type", "inputs"}, {"endpoints"}, ref)
            names = spec["inputs"]
            require(
                isinstance(names, list) and len(names) == 2, f"{ref} 需要 A、B 两路输入"
            )
        elif kind == "probe":
            keys(spec, {"type", "channel"}, {"endpoint"}, ref)
            names = []
        else:
            if kind == "matrix":
                keys(spec, {"type", "input", "row"}, {"endpoint", "rowEndpoint"}, ref)
            else:
                keys(spec, {"type", "input"}, {"endpoint"}, ref)
            names = [spec["input"]]
        pins = []
        for name in names:
            require(
                isinstance(name, str) and name in self.inputs,
                f"{ref} 需要已声明的输入 {name!r}",
            )
            cfg = self.inputs[name]
            required = "digital" if kind in ("matrix", "encoder") else kind
            if (
                kind == "button"
                and cfg.get("openDrain") is True
                and cfg.get("idle") == "z"
            ):
                required = "digital"
            require(
                cfg.get("type") == required, f"{ref} 的 {name} 需要 {required} 输入"
            )
            if kind == "encoder":
                require(not cfg.get("openDrain"), f"{ref} AB 输入须能拉高")
            if kind == "matrix":
                require(cfg.get("idle") == "z", f"{ref} 矩阵列需要 idle=z")
            if kind == "button":
                require(
                    type(cfg.get("active", 0)) is int
                    and cfg.get("active", 0) in (0, 1),
                    f"{ref} 按键有效电平无效",
                )
            pins.append(cfg.get("pin"))
        if kind == "matrix":
            pins.insert(0, spec["row"])
        if kind == "probe":
            pins.append(spec["channel"])
        require(
            all(isinstance(p, str) and p in self.channels for p in pins)
            and len(set(pins)) == len(pins),
            f"{ref} 需要已定义且互异的通道",
        )
        if kind == "encoder":
            targets = spec.get("endpoints", [self.channels[p] for p in pins])
            require(
                isinstance(targets, list) and len(targets) == 2, f"{ref} 需要两个端点"
            )
        else:
            targets = [spec.get("endpoint", self.channels[pins[-1]])]
            if kind == "matrix":
                targets.insert(0, spec.get("rowEndpoint", self.channels[pins[0]]))
        require(
            all(endpoint(t)[0] == ref.upper() for t in targets), f"端点不属于位号 {ref}"
        )
        return {
            "ref": ref,
            "type": kind,
            "inputs": names,
            "pins": dict(zip(pins, targets)),
            "capabilities": list(_CAPABILITIES[kind]),
        }

    def bind(self, targets, driven):
        """Resolve aliases against the extraction, never infer a pin from a net name."""
        for dev in self.devices.values():
            for i, (pin, target) in enumerate(dev["pins"].items()):
                net = targets.net(target)
                require(
                    targets.pins.get(target.casefold())
                    and tuple(s.upper() for s in targets.endpoint(target))
                    == endpoint(target)
                    and net["id"] == targets.net(self.channels[pin])["id"],
                    f"{target} 与通道 {pin} 的可见端点或网络不符",
                )
                if i == 0 and dev["type"] in ("probe", "matrix"):
                    require(net["id"] not in driven, f"{target} 观测与驱动同网")

    def compile(self, step):
        """Return a legacy wire command, or an empty command for a snapshot."""
        ref, op = step.get("interact"), step.get("op")
        require(isinstance(ref, str) and ref in self.devices, f"未声明交互位号 {ref!r}")
        dev = self.devices[ref]
        kind, names = dev["type"], dev["inputs"]
        require(
            op in dev["capabilities"],
            f"{ref} ({kind}) 不支持 {op!r}，可用 {dev['capabilities']}",
        )

        def fields(required=(), optional=()):
            keys(step, {"interact", "op", *required}, set(optional), f"{ref}.{op}")

        if op == "read":
            if kind == "pot":
                fields(optional=["mv"])
                mv = step.get("mv", 0)
                full = self.inputs[names[0]].get("fullScaleMv", 3300)
                require(
                    type(mv) is int and type(full) is int and 0 <= mv <= full,
                    f"{ref} 回读期望须为量程内的整数 mV",
                )
            else:
                fields(optional=["value"])
                if "value" in step:
                    value = step["value"]
                    choices = {
                        "button": ("pressed", "released"),
                        "matrix": ("00", "01", "10", "11"),
                        "encoder": ("00", "01", "10", "11"),
                    }.get(kind, (0, 1, "z"))
                    require(
                        type(value) in (int, str) and value in choices,
                        f"{ref} 状态应在 {choices} 中",
                    )
            return {}
        name = names[0]
        if op == "set":
            fields(["value"])
            return {"setPot": name, "value": step["value"]}
        timing = {"atMs", "untilMs"}
        if op == "rotate":
            fields(["phaseMs", "cycles"], timing | {"direction"})
            track = {
                "ab": names,
                "phaseMs": step["phaseMs"],
                "cycles": step["cycles"],
                "direction": step.get("direction", 1),
            }
        elif op == "press":
            fields(
                ["durationMs"] if kind == "matrix" else [],
                timing | {"durationMs", "response"},
            )
            track = (
                {"matrix": name, "row": next(iter(dev["pins"]))}
                if kind == "matrix"
                else {"pulse": name}
            )
            track["widthMs"] = step.get("durationMs", 40)
        else:
            fields(["value"] if op == "drive" else [], timing | {"response"})
            if op == "drive":
                value = step["value"]
            else:
                cfg = self.inputs[name]
                active = cfg.get("active", 0)
                value = active if op == "hold" else cfg.get("idle", 1 - active)
            track = {"edge": name, "value": value}
        track.update({k: step[k] for k in ("atMs", "response") if k in step})
        command = {"stimulus": [track]}
        if "untilMs" in step:
            command["untilMs"] = step["untilMs"]
        return command

    def observe(self, step, now, channels, analog, *, command=None, dispatched=None):
        dev = self.devices[step["interact"]]
        kind, pins = dev["type"], list(dev["pins"])
        state = {"samplePs": now, "source": "D"}
        evidence = {"binding": dev, "mode": "observation", "state": state}
        if command:
            evidence.update(
                mode="equivalentStimulus",
                command=command,
                requestedPs=dispatched,
                verifiedPs=now,
            )
        if kind == "pot":
            name = dev["inputs"][0]
            cfg = self.inputs[name]
            group = self.pots.index(name)
            volts = (analog or {}).get(group)
            target = pot_mv(cfg, step["value"]) if command else step.get("mv")
            tolerance = cfg.get("toleranceMv", 20)
            state.update(
                source="V",
                group=group,
                volts=volts,
                unit="mV",
                expected=target,
                value=None if volts is None else volts * 1000,
                toleranceMv=tolerance,
            )
            if volts is None:
                return "untested", evidence
            ok = target is None or abs(state["value"] - target) <= tolerance
            return "pass" if ok else "fail", evidence

        samples = [_latest(channels.get(p, []), now) for p in pins]
        levels = [v for _, v in samples]
        state.update(
            levels=dict(zip(pins, levels)),
            lastChangePs={p: s[0] for p, s in zip(pins, samples)},
        )
        value = None
        if kind in ("encoder", "matrix"):
            if all(v in BINARY for v in levels):
                value = "".join(levels)
        elif levels[0] in BINARY:
            value = int(levels[0])
            if kind == "button":
                active = self.inputs[dev["inputs"][0]].get("active", 0)
                value = "pressed" if value == active else "released"
        elif levels[0] == "z" and kind in ("digital", "probe"):
            value = "z"
        target = step.get("value")
        if command and kind == "button":
            target = "pressed" if step["op"] == "hold" else "released"
        if command and kind == "digital" and target == "z":
            target = self.inputs[dev["inputs"][0]].get("releaseLevel")
        state.update(value=value, expected=target)
        if value is None or (value == "z" and target in (0, 1)):
            return "untested", evidence
        if command and kind == "encoder":
            status = _rotation(step, pins, channels, dispatched, now, evidence)
            return status, evidence
        return "pass" if target in (None, value) else "fail", evidence


def _latest(trace, now):
    i = sample_index(trace, now)
    return trace[i] if i >= 0 else (None, None)


def _rotation(step, pins, channels, dispatched, now, evidence):
    """Count measured transitions independently, including extra edges between samples."""
    start = dispatched + ms_to_ps(step.get("atMs", 0)) + 2
    baseline = start + ms_to_ps(step["phaseMs"]) - 1
    decoder = Quadrature({"type": "quadrature", "a": pins[0], "b": pins[1]})
    rows = []
    for pin in pins:
        trace = channels.get(pin, [])
        left = after_index(trace, baseline)
        right = after_index(trace, now)
        rows.append(trace[max(0, left - 1) : right])
    errors = []
    count = 0
    direction = step.get("direction", 1)
    wrong_way = None

    def record(ps, kind, value):
        nonlocal count, wrong_way
        if kind == "error":
            errors.append({"ps": ps, "reason": value})
        elif value["delta"]:
            count += 1
            if value["delta"] != direction and wrong_way is None:
                wrong_way = {"ps": ps, "expected": direction, "actual": value["delta"]}

    decoder.update(*rows, now, record)
    expected = step["cycles"] * 4 * direction
    evidence["rotation"] = {
        "baselinePs": baseline,
        "expected": expected,
        "value": decoder.count,
        "transitions": count,
        "errors": errors,
        "unit": "AB edges",
    }
    if errors or not all(
        r and r[0][0] <= baseline and r[0][1] in BINARY for r in rows
    ):
        return "untested"
    if wrong_way:
        evidence["rotation"]["wrongWay"] = wrong_way
        return "fail"
    return "pass" if count == abs(expected) and decoder.count == expected else "fail"


def difference(last, channels):
    evidence = last["evidence"]
    if evidence.get("firstDifference"):
        return step_difference(dict(last, step=evidence["command"]), channels)
    sample = evidence.get("rotation", evidence["state"])
    diff = {
        "session": last["session"],
        "step": last["index"],
        "ps": evidence["state"]["samplePs"],
        "signal": last["step"]["interact"],
        "stage": "state",
        "event": sample,
        "expected": sample["expected"],
        "actual": sample["value"],
        "reason": "器件状态缺少有效观测"
        if last["status"] == "untested"
        else "器件电气状态不符",
    }
    if "wrongWay" in sample:
        diff.update(sample["wrongWay"], reason="AB 相出现反向边沿")
    elif sample.get("errors"):
        diff.update(sample["errors"][0])
    return diff
