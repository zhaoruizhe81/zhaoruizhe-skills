"""校验场景，按仿真时钟推进会话。调度只处理回调和动作，不读写工程或证据。"""

from .interaction import difference as interaction_difference
from .run_decode import Decoder
from .run_io import Stream, Wiring, integer
from .run_steps import Engine
from .stimulus import step_difference
from .validation import keys, require


def validate(plan):
    keys(
        plan,
        {"schemaVersion", "channels", "steps"},
        {"inputs", "decoders", "timeoutMs", "tickMs", "interactions"},
        "run",
    )
    require(integer(plan["schemaVersion"], 1, 1), "需要 schemaVersion=1")
    engine = Engine(plan)
    wiring = Wiring(plan, interactions=engine.interactions)
    decoder = Decoder(plan.get("decoders", {}))
    require(decoder.positions.keys() <= wiring.channels.keys(), "解码引脚未定义")
    images = set()
    sources = {k: v["type"] for k, v in plan.get("decoders", {}).items()}
    for op, spec in engine.operations():
        if op in ("uart", "expectPosition", "regex", "oled", "pixel", "i2c", "pwm", "spi", "quadrature"):
            kind = {"expectPosition": "uart", "regex": "uart", "pixel": "oled"}.get(
                op, op
            )
            source = spec.get("source", spec.get("pwm"))
            require(
                any(
                    t == kind and (source is None or name == source)
                    for name, t in sources.items()
                ),
                f"{op} 缺少匹配的解码器",
            )
        if "gpio" in spec:
            names = [spec["gpio"]] if isinstance(spec["gpio"], str) else spec["gpio"]
            require(set(names) <= wiring.channels.keys(), "未定义 GPIO")
        if "screenshot" in spec:
            name = spec["screenshot"].casefold()
            require(
                name not in images and not name.startswith("clock-"),
                "重复或保留的截图名称",
            )
            images.add(name)
    return engine, wiring


class Scheduler:
    """每次 begin 重置单段采样与解码器，步骤和会话编号跨段保留。"""

    def __init__(self, plan):
        self.engine, self.wiring = validate(plan)
        self.plan = plan
        self.events = []
        self.sessions = []
        self.transitions = []

    def begin(self):
        self.decoder = Decoder(self.plan.get("decoders", {}))
        self.stream = Stream(self.wiring)
        self.session = len(self.sessions)
        self.busy = 0
        self.buffer = []
        self.pot = None
        self.restart_pending = False

    def record(self, events):
        self.events.extend(dict(session=self.session, **e) for e in events)

    def advance(self, now, lines):
        """返回待发边沿及截图名。空数组表示继续，None 表示本段结束。"""
        s = self.stream
        s.tick(lines)
        require(s.now == now, "仿真时间步长不符")
        events = self.decoder.update(s.channels, now)
        self.record(events)
        self.buffer.extend(events)
        if self.pot:
            name, target = self.pot
            sample = s.pot_sample(name, target)
            self.record([sample])
            if sample.get("status") == "waiting":
                return [], None
            volts = sample["value"]
            require(
                abs(volts * 1000 - target)
                <= self.wiring.inputs[name].get("toleranceMv", 20),
                f"{name} 滑端实测 {volts} V，期望 {target} mV",
            )
            self.pot = None
        if now < self.busy:
            return [], None
        count = len(self.engine.results)
        actions = (
            []
            if self.restart_pending
            else self.engine.advance(now, self.buffer, s.channels, analog=s.analog)
        )
        self.buffer = []
        for r in self.engine.results[count:]:
            r["session"] = self.session - int(r["step"].get("action") in ("restart", "reopen"))
        step = actions[0] if actions else {}
        if actions:
            self.record(
                [{"ps": now, "kind": "action", "source": "controller", "value": step}]
            )
        # An immediate restart still needs a non-empty first VCD window.
        if step.get("action") in ("restart", "reopen"):
            self.restart_pending = step["action"]
        if now > 0 and (self.restart_pending or self.engine.status != "running"):
            require(not s.expected, "会话结束前仍有未执行输入")
            s.verify_inputs()
            self.record(s.input_events())
            self.record(self.decoder.update(s.channels, now, final=True))
            self.transitions.append(self.restart_pending or "stop")
            self.sessions.append(
                {
                    "index": self.session,
                    "endPs": now,
                    "frames": s.frames,
                    "inputs": len(s.issued),
                }
            )
            return None, None
        edges, self.busy = self.wiring.action(step, now)
        if now == 0:
            initial = self.wiring.initial()
            edges = [
                e for e in initial if not any(q[:2] == e[:2] for q in edges)
            ] + edges
        if "setPot" in step:
            self.pot = step["setPot"], edges[-1][2]
        s.sent(edges)
        return edges, step.get("screenshot")


def first_difference(last, channels):
    if 'interact' in last['step']:
        return interaction_difference(last, channels)
    return step_difference(last, channels)
