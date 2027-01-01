"""Native Run transport. All times across the mailbox are simulation ps."""

import math
import re
import time

from . import capture_io
from .evidence_io import EvidenceMissing
from .instruments import InstrumentPlan, RunFixture
from .interaction import Interactions
from .net_targets import Targets
from .runtime import RUN_MODEL, RUN_SHA256
from .signal_time import MAX_PS, MS, PS_PER_SECOND, after_index, ms_to_ps, sample_at
from .signal_time import VSM_LEVELS as _LEVEL
from .stimulus import LIMIT, compile_batch, pin_sample, pot_mv, pot_steps
from .validation import keys, require

MODEL, SHA = RUN_MODEL, RUN_SHA256


def integer(n, lo, hi):
    return type(n) is int and lo <= n <= hi


def serial(text, config):
    baud = config.get("baud", 9600)
    width = config.get("dataBits", 8)
    parity = config.get("parity", "none")
    stops = config.get("stopBits", 1)
    require(
        integer(baud, 1, 5000000)
        and integer(width, 5, 9)
        and parity in ("none", "even", "odd", "mark", "space")
        and integer(stops, 1, 2),
        "串口参数无效",
    )
    bits = []
    for ch in text:
        require(ord(ch) < 1 << width, "字符超出数据位")
        data = [ord(ch) >> i & 1 for i in range(width)]
        bits.extend([0, *data])
        if parity != "none":
            bits.append(
                {
                    "even": sum(data) % 2,
                    "odd": 1 - sum(data) % 2,
                    "mark": 1,
                    "space": 0,
                }[parity]
            )
        bits.extend([1] * stops)
    require(len(bits) <= 65536, "单次串口指令过长")
    return [(i * PS_PER_SECOND // baud, v) for i, v in enumerate(bits)], len(bits) * PS_PER_SECOND // baud


class Wiring:
    def __init__(self, plan, *, interactions=None):
        self.tick = plan.get("tickMs", 5)
        require(integer(self.tick, 1, 100), "tickMs 须为 1–100 的整数")
        self.channels = plan["channels"]
        capture_io.validate_settings(
            {"schemaVersion": 1, "channels": self.channels, "endPs": 1}
        )
        self.digital = {}
        self.analog = {}
        self.inputs = plan.get("inputs", {})
        require(isinstance(self.inputs, dict), "inputs 需要对象")
        for name, d in self.inputs.items():
            require(
                re.fullmatch(r"[A-Za-z_]\w*", name) and isinstance(d, dict),
                "输入名称或配置无效",
            )
            typ = d.get("type")
            allowed = {
                "button": {"active"},
                "serial": {"baud", "dataBits", "parity", "stopBits"},
                "digital": {"idle", "openDrain", "releaseLevel"},
                "pot": {
                    "fullScaleMv",
                    "toleranceMv",
                    "settleTimeoutMs",
                    "sourceOhm",
                    "reference",
                    "minMv",
                    "maxMv",
                },
            }
            require(isinstance(typ, str) and typ in allowed, "未知输入类型")
            keys(d, {"type", "pin"}, allowed[typ], name)
            require(
                isinstance(d["pin"], str) and d["pin"] in self.channels,
                f"{name} 需要 channels 中的引脚",
            )
            if typ == "pot":
                full_scale = d.get("fullScaleMv", 3300)
                require(
                    integer(full_scale, 1, 12000)
                    and integer(d.get("toleranceMv", 20), 1, 250)
                    and integer(d.get("minMv", 0), 0, full_scale)
                    and integer(
                        d.get("maxMv", full_scale), d.get("minMv", 0), full_scale
                    ),
                    "电压范围无效",
                )
                require(
                    integer(d.get("sourceOhm", 1), 1, 1)
                    and d.get("reference", "GND") == "GND",
                    "现有滑端模型固定为对 GND 的 1 Ω 等效源",
                )
                timeout = d.get("settleTimeoutMs", self.tick)
                require(
                    integer(timeout, self.tick, LIMIT * self.tick)
                    and timeout % self.tick == 0,
                    "settleTimeoutMs 须为 1–65536 个完整 tickMs",
                )
                self.analog[name] = 64 + len(self.analog)
            else:
                if typ == "serial":
                    serial("", d)
                if typ == "digital":
                    require(
                        type(d.get("openDrain", False)) is bool
                        and (not d.get("openDrain") or d.get("idle") == "z"),
                        f"{name} 开漏输入需 idle=z",
                    )
                    require(
                        d.get("releaseLevel") == "z"
                        or integer(d.get("releaseLevel", 1), 0, 1),
                        f"{name} 释放回读电平无效",
                    )
                require(
                    integer(d.get("active", 0), 0, 1)
                    and (d.get("idle") == "z" or integer(d.get("idle", 1), 0, 1)),
                    "电平无效",
                )
                self.digital[name] = len(self.digital)
        require(
            len(self.digital) <= 64 and len(self.analog) <= 16, "超出输入通道数量限制"
        )
        self.interactions = Interactions(plan) if interactions is None else interactions
        steps = [
            self.interactions.compile(s) if "interact" in s else s
            for s in plan["steps"]
        ]
        self._stimuli = [step for step in steps if "stimulus" in step]
        self.traced = (
            bool(self.interactions.devices)
            or any(set(step) & {"stimulus", "potSequence"} for step in steps)
            or any(
                d.keys() & {"openDrain", "releaseLevel", "settleTimeoutMs"}
                for d in self.inputs.values()
            )
        )
        for step in steps:
            if "potSequence" in step:
                for point in pot_steps(step, self.tick):
                    self.action(point, 0)
            elif set(step) & {"serial", "drive", "press", "setPot", "stimulus"}:
                self.action(step, 0)

    def initial(self):
        out = []
        for name, n in self.digital.items():
            d = self.inputs[name]
            v = d.get("idle", 1 - d.get("active", 0))
            out.append((2, n, 2 if v == "z" else v))
        return out

    def action(self, step, now):
        if "interact" in step:
            step = self.interactions.compile(step)
        if "stimulus" in step:
            batch, duration = compile_batch(step, self.inputs, self.channels)
            require(now + duration <= MAX_PS, "批次结束时刻超出 VSM 范围")
            return [
                (now + 2 + e.offset, self.digital[e.name], e.level) for e in batch
            ], now + duration
        for key, typ in [
            ("serial", "serial"),
            ("press", "button"),
            ("drive", "digital"),
            ("setPot", "pot"),
        ]:
            if key not in step:
                continue
            name = step.get("input", "RX") if key == "serial" else step[key]
            d = self.inputs.get(name)
            require(d and d["type"] == typ, f"缺少匹配的输入 {name} ({typ})")
            base = now + 2
            if key == "setPot":
                mv = pot_mv(d, step["value"])
                require(
                    d.get("minMv", 0) <= mv <= d.get("maxMv", 12000),
                    f"{name} 滑端设定值 {mv} mV 超限",
                )
                return [(base, self.analog[name], mv)], base
            pin = self.digital[name]
            if key == "serial":
                bits, end = serial(step["serial"], d)
                return [(base + t, pin, v) for t, v in bits], base + end
            if key == "drive":
                v = step["value"]
                require(v == "z" or integer(v, 0, 1), "drive 电平无效")
                require(
                    not d.get("openDrain") or v != 1, f"{name} 开漏输出禁止主动拉高"
                )
                return [(base, pin, 2 if v == "z" else v)], base
            end = base + ms_to_ps(step.get("durationMs", 40))
            active = d.get("active", 0)
            return [(base, pin, active), (end, pin, 1 - active)], end
        return [], now

    def bind(self, _, before):
        from .injection_review import bind

        require(all(x["status"] == "present" for x in before["firmware"]), "固件缺失")
        require(
            not any(
                i["properties"].get("MODDLL", "").upper() == RunFixture.dll
                for i in before["instruments"]
            ),
            "请用未插桩的原件",
        )
        targets = Targets(before)
        driven = set()

        def endpoint(name):
            target = self.channels[self.inputs[name]["pin"]]
            net = targets.net(target)
            require(
                not net["rail"] and net["id"] not in driven,
                f"禁止重复驱动或驱动电源 {target}",
            )
            driven.add(net["id"])
            return target

        rows = []
        groups = []

        def add(group, pins):
            k = "oscilloscope" if "A" in pins else "virtualTerminal"
            config = (
                {"HORIZVAL": "0.001"}
                if k == "oscilloscope"
                else {"BAUDRATE": 9600, "DATABITS": 8, "PARITY": "NONE", "STOPBITS": 1}
            )
            rows.append(
                {"ref": f"PRQRUN{group}", "kind": k, "pins": pins, "config": config}
            )
            groups.append(group)

        for i in range(0, len(self.channels), 4):
            pins = dict.fromkeys("ABCD")
            pins.update(zip("ABCD", list(self.channels.values())[i : i + 4]))
            add(i // 4, pins)
        names = list(self.digital)
        for i in range(0, len(names), 2):
            add(
                100 + i // 2,
                {
                    "RXD": None,
                    "CTS": None,
                    "TXD": endpoint(names[i]),
                    "RTS": endpoint(names[i + 1]) if i + 1 < len(names) else None,
                },
            )
        for name, n in self.analog.items():
            add(200 + n - 64, {"A": endpoint(name), "B": None, "C": None, "D": None})
        self.interactions.bind(targets, driven)
        for step in self._stimuli:
            for track in step["stimulus"]:
                observed = list(track.get("response", {}).get("gpio", {}))
                if "matrix" in track:
                    observed.append(track["row"])
                for name in observed:
                    require(
                        targets.net(self.channels[name])["id"] not in driven,
                        f"{name} 观测与驱动同网",
                    )
        plan, positions, records = bind(rows, before)
        models = tuple(
            RunFixture(
                x.ref, x.kind, x.pins, {"PRQGROUP": g, "PRQTICK": self.tick}, x.sdf_ref
            )
            for x, g in zip(plan.instruments, groups)
        )
        return InstrumentPlan(models, None), positions, records


def reply(folder, now, edges):
    text = f"{now} {-1 if edges is None else len(edges)}\n"
    for t, n, v in edges or []:
        text += f"{t} {n} {v}\n"
    p = folder / "reply.tmp"
    with p.open("xb") as f:
        f.write(text.encode("ascii"))
    p.rename(folder / "reply.txt")


class Stream:
    def __init__(self, wiring):
        self.wiring = wiring
        self.channels = {k: [] for k in wiring.channels}
        self.last = {}
        self.expected = []
        self.now = -wiring.tick * MS
        self.analog = {}
        self._pot_requests = {}
        self.issued = []
        self._requested = {}
        self.frames = 0

    def tick(self, lines):
        now = self.now + self.wiring.tick * MS
        pins = list(self.channels)
        analog = {}
        issued = []
        for line in lines:
            parts = line.split()
            require(
                parts and len(parts) == {"D": 8, "I": 4, "V": 3}.get(parts[0]),
                "记录器事件格式异常",
            )
            kind = parts[0]
            if kind == "V":
                n = int(parts[1])
                v = float(parts[2])
                require(n not in analog and math.isfinite(v), "模拟采样异常")
                analog[n] = v
            elif kind == "I":
                issued.append(tuple(map(int, parts[1:])))
            elif kind == "D":
                t, g, m, *values = map(int, parts[1:])
                self.frames += 1
                require(
                    len(values) == 4
                    and 0 <= g * 4 < len(pins)
                    and self.now < t <= now
                    and t >= self.last.get(g, 0)
                    and (
                        (g not in self.last and m == 1 and t == 0)
                        or (g in self.last and (m == 4 or (t == 0 and m == 2)))
                    ),
                    "记录器时序异常",
                )
                self.last[g] = t
                for name, x in zip(pins[4 * g : 4 * g + 4], values):
                    require(x in _LEVEL, "未知 VSM 电平")
                    rows = self.channels[name]
                    if rows and rows[-1][0] == t:
                        rows.pop()
                    if not rows or rows[-1][1] != _LEVEL[x]:
                        rows.append([t, _LEVEL[x]])
            else:
                raise EvidenceMissing("记录器事件缺失或溢出")
        expected_groups = set(range(len(self.wiring.analog)))
        if self.wiring.traced and (
            not all(self.channels.values()) or expected_groups - analog.keys()
        ):
            raise EvidenceMissing("记录器/模拟驱动组缺失")
        require(
            all(self.channels.values()) and set(analog) == expected_groups,
            "记录器/模拟驱动组缺失",
        )
        cut = after_index(self.expected, now)
        due = self.expected[:cut]
        if self.wiring.traced and len(issued) < cut:
            observed = iter(issued)
            current = next(observed, None)
            missing = None
            for command in due:
                if command == current:
                    current = next(observed, None)
                elif missing is None:
                    missing = command
            if current is None:
                raise EvidenceMissing(f"模型输入回调缺失 {missing}")
        require(issued == due, "模型实际输入与命令不一致")
        del self.expected[:cut]
        self.issued.extend(issued)
        self.now = now
        self.analog = analog

    def sent(self, edges):
        require(len(edges) <= 65536, "单次输入连同初始化超过 65536 个事件")
        require(
            all(self.now + 1 < t <= MAX_PS for t, _, _ in edges), "输入时刻超出 VSM 范围"
        )
        for event in edges:
            t, n, value = event
            if n >= 64:
                require(
                    t == self.now + 2
                    and n < 64 + len(self.wiring.analog)
                    and integer(value, 0, 12000),
                    "模拟输入超出交互窗口或量程",
                )
                name = list(self.wiring.analog)[n - 64]
                timeout = self.wiring.inputs[name].get("settleTimeoutMs")
                if timeout is not None:
                    deadline = self.now + timeout * MS
                    require(deadline <= MAX_PS, "滑端回读截止时刻超出 VSM 范围")
                    self._pot_requests[name] = (self.now, deadline, self.analog[n - 64])
                continue
            require(
                integer(n, 0, len(self.wiring.digital) - 1) and integer(value, 0, 2),
                "数字输入编号或电平无效",
            )
            require(
                not self.expected or t >= self.expected[-1][0],
                "输入边沿必须按仿真时间排列",
            )
            if self.wiring.traced:
                require((t, n) not in self._requested, f"同刻重复驱动 {n} @ {t} ps")
                self._requested[t, n] = self.now
            self.expected.append(event)

    def pot_sample(self, name, target):
        volts = self.analog[self.wiring.analog[name] - 64]
        sample = {"ps": self.now, "kind": "voltage", "source": name, "value": volts}
        cfg = self.wiring.inputs[name]
        if "settleTimeoutMs" in cfg:
            start, deadline, previous = self._pot_requests[name]
            require(start < self.now <= deadline, "滑端回读超出仿真时间窗")
            # V repeats the last SPICE accept. Only an unchanged value can wait.
            status = "fail"
            if abs(volts * 1000 - target) <= cfg.get("toleranceMv", 20):
                status = "pass"
            elif volts == previous and self.now < deadline:
                status = "waiting"
            sample.update(
                requestedPs=start,
                deadlinePs=deadline,
                previousV=previous,
                expectedMv=target,
                status=status,
            )
        return sample

    def input_events(self):
        if not self.wiring.traced:
            return []
        names = list(self.wiring.digital)
        events, stop = [], {}
        for start, n, level in reversed(self.issued):
            cfg = self.wiring.inputs[names[n]]
            pin = cfg["pin"]
            sample = pin_sample(
                self.channels[pin],
                start,
                stop.get(n, self.now),
                level,
                cfg.get("releaseLevel"),
            )
            stop[n] = start
            events.append(
                dict(
                    ps=start,
                    kind="input",
                    source=names[n],
                    pin=pin,
                    requestedPs=self._requested[start, n],
                    executedPs=start,
                    value="z" if level == 2 else level,
                    **sample,
                )
            )
        return events[::-1]

    def verify_inputs(self):
        # Read back the target net at the centre of every driven interval,
        # including consecutive identical bits. A release may leave a pull-up.
        if self.wiring.traced:
            for event in self.input_events():
                t = event.get("violationPs", event["samplePs"])
                actual = event.get("violationLevel", event["observed"])
                detail = f"{event['pin']} 输入回读 {t} ps: {actual}"
                if event["status"] == "untested":
                    raise EvidenceMissing(detail)
                require(
                    event["status"] == "pass", detail + f"，期望 {event['expected']}"
                )
            return
        stop = {}
        names = list(self.wiring.digital)
        for start, n, level in reversed(self.issued):
            end = stop.get(n, self.now)
            stop[n] = start
            if level == 2:
                continue
            pin = self.wiring.inputs[names[n]]["pin"]
            rows = self.channels[pin]
            sample = (start + end) // 2
            require(
                start < end and sample_at(rows, sample) == str(level),
                f"{pin} 在 {sample} ps 的输入回读与驱动不符",
            )


def pump(path, advance, screenshot, live=None):
    """按 T 帧分发原始回调。只有实采允许等待半行和写入应答。"""
    lines = []
    decision = []
    now = None
    with path.open("rb") as stream:
        while True:
            if live:
                live.guard()
            pos = stream.tell()
            line = stream.readline(200)
            if not line.endswith(b"\n"):
                if not live or len(line) >= 200:
                    raise EvidenceMissing("原始回调截断或缺失 END")
                stream.seek(pos)
                time.sleep(0.002)
                continue
            if line.startswith(b"END "):
                require(
                    decision is None
                    and int(line[4:]) == now
                    and not lines
                    and not stream.read(1),
                    "结束标记不符",
                )
                return
            require(decision is not None, "结束之后仍有记录")
            if not line.startswith(b"T "):
                lines.append(line.decode("ascii"))
                continue
            now = int(line[2:])
            decision, image = advance(now, lines)
            lines = []
            if live:
                live.send(now, decision, image)
            if image:
                screenshot(image, now)
