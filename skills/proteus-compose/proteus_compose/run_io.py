"""Native Run transport. All times across the mailbox are simulation ps."""

import math
import re
from bisect import bisect_right
from pathlib import Path

from . import injection, wave
from .instruments import InstrumentPlan, RunFixture, keys, require
from .net_targets import Targets
from .pipeline import EvidenceMissing
from .wave_raw import _LEVEL

MS = 10**9
MODEL = Path(__file__).resolve().parent / "resources/vsm" / RunFixture.dll
SHA = "ce475ca6a774b5af626f9c0e25d81bed009ab6f0e26f37455a43a89260eb4fbf"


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
    return [(i * 10**12 // baud, v) for i, v in enumerate(bits)], len(
        bits
    ) * 10**12 // baud


class Wiring:
    def __init__(self, plan):
        self.tick = plan.get("tickMs", 5)
        require(integer(self.tick, 1, 100), "tickMs 须为 1–100 的整数")
        self.channels = plan["channels"]
        wave._validate_settings(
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
                "digital": {"idle"},
                "pot": {"fullScaleMv", "toleranceMv"},
            }
            require(isinstance(typ, str) and typ in allowed, "未知输入类型")
            keys(d, {"type", "pin"}, allowed[typ], name)
            require(
                isinstance(d["pin"], str) and d["pin"] in self.channels,
                f"{name} 需要 channels 中的引脚",
            )
            if typ == "pot":
                require(
                    integer(d.get("fullScaleMv", 3300), 1, 12000)
                    and integer(d.get("toleranceMv", 20), 1, 250),
                    "电压范围无效",
                )
                self.analog[name] = 64 + len(self.analog)
            else:
                if typ == "serial":
                    serial("", d)
                require(
                    integer(d.get("active", 0), 0, 1)
                    and (d.get("idle") == "z" or integer(d.get("idle", 1), 0, 1)),
                    "电平无效",
                )
                self.digital[name] = len(self.digital)
        require(
            len(self.digital) <= 64 and len(self.analog) <= 16, "超出输入通道数量限制"
        )
        for step in plan["steps"]:
            if set(step) & {"serial", "drive", "press", "setPot"}:
                self.action(step, 0)

    def initial(self):
        out = []
        for name, n in self.digital.items():
            d = self.inputs[name]
            v = d.get("idle", 1 - d.get("active", 0))
            out.append((2, n, 2 if v == "z" else v))
        return out

    def action(self, step, now):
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
                p = step["value"]
                require(type(p) in (float, int) and 0 <= p <= 100, "电位器百分比越界")
                return [
                    (
                        base,
                        self.analog[name],
                        round(d.get("fullScaleMv", 3300) * p / 100),
                    )
                ], base
            pin = self.digital[name]
            if key == "serial":
                bits, end = serial(step["serial"], d)
                return [(base + t, pin, v) for t, v in bits], base + end
            if key == "drive":
                v = step["value"]
                require(v == "z" or integer(v, 0, 1), "drive 电平无效")
                return [(base, pin, 2 if v == "z" else v)], base
            end = base + round(step.get("durationMs", 40) * MS)
            active = d.get("active", 0)
            return [(base, pin, active), (end, pin, 1 - active)], end
        return [], now

    def bind(self, _, before):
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
        plan, positions, records = injection._bind(rows, before)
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
        self.issued = []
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
        require(
            all(self.channels.values())
            and set(analog) == set(range(len(self.wiring.analog))),
            "记录器/模拟驱动组缺失",
        )
        require(
            issued == [e for e in self.expected if e[0] <= now],
            "模型实际输入与命令不一致",
        )
        self.expected = [e for e in self.expected if e[0] > now]
        self.issued.extend(issued)
        self.now = now
        self.analog = analog

    def sent(self, edges):
        require(len(edges) <= 65536, "单次输入连同初始化超过 65536 个事件")
        require(
            all(self.now + 1 < t < 2**63 for t, _, _ in edges), "输入时刻超出 VSM 范围"
        )
        self.expected.extend(e for e in edges if e[1] < 64)

    def verify_inputs(self):
        # Read back the target net at the centre of every driven interval,
        # including consecutive identical bits. A release may leave a pull-up.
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
            i = bisect_right(rows, sample, key=lambda row: row[0]) - 1
            require(
                start < end and i >= 0 and rows[i][1] == str(level),
                f"{pin} 在 {sample} ps 的输入回读与驱动不符",
            )
