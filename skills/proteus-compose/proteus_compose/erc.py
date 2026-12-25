"""离线检查完整电气快照。只读输入，规则不依赖器件库、布线或原生 ERC。"""

import hashlib
import json
from collections import Counter, defaultdict

from .erc_loads import check_model_supplies, estimate, quantity
from .erc_stm32 import check_stm32
from .profiles import profile_for


RULE_VERSION = 1
VOLTAGES = {"3V3": 3.3, "5V": 5.0, "VCC": 5.0, "GND": 0.0}
POWER_LABELS = {"VDD": "3V3", "+3.3V": "3V3", "+5V": "5V"}
CONDITIONAL = {"BIDIR", "TRISTATE", "OPEN_COLLECTOR", "OPEN_EMITTER", "OPEN_DRAIN"}
KNOWN_TYPES = CONDITIONAL | {"INPUT", "OUTPUT", "PASSIVE", "POWER"}
GPIO_SOURCE = "https://ww1.microchip.com/downloads/en/DeviceDoc/doc0265.pdf#page=3"


def _ref(pin):
    return pin.split(".", 1)[0]


def _name(pin):
    return pin.split(".", 1)[1].upper().lstrip("/~").replace("$", "").split("/")[0]


def _status(issues):
    severities = {issue["severity"] for issue in issues}
    if "error" in severities:
        return "fail"
    return "untested" if "untested" in severities else "pass"


def _apply_waivers(issues, waivers):
    if not isinstance(waivers, list):
        raise ValueError("waivers 应为数组")
    by_id = {issue["fingerprint"]: issue for issue in issues}
    reviewed = {"applied": [], "stale": [], "ineligible": []}
    seen = set()
    for i, waiver in enumerate(waivers):
        if not isinstance(waiver, dict) or set(waiver) != {"fingerprint", "reason"}:
            raise ValueError(f"waivers/{i} 需指定 fingerprint 和 reason")
        key, reason = waiver["fingerprint"], waiver["reason"]
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError(f"waivers/{i}/fingerprint 为空或重复")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"waivers/{i}/reason 需填写豁免理由")
        seen.add(key)
        issue = by_id.get(key)
        if issue is None:
            bucket = "stale"
        elif issue["severity"] not in ("error", "warning"):
            bucket = "ineligible"
        else:
            bucket = "applied"
            issue.update(waived=True, waiverReason=reason.strip())
        reviewed[bucket].append(dict(fingerprint=key, reason=reason.strip()))
    return reviewed


class _Circuit:
    def __init__(self, electrical):
        self.manifest = electrical["manifest"]
        self.parts = electrical["components"]
        # 显式器件即使与主控同型号，也不继承最小系统和模块的接线约定。
        self.mcu = self.manifest.get("mcu") or {}
        ref = self.mcu.get("ref")
        self.mcu_ref = None
        self.ports = {}
        if (self.mcu.get("device") == self.device(ref) == "AT89C51"
                and self.mcu.get("profile", "at89c51") == "at89c51"):
            self.mcu_ref = ref
            self.ports = profile_for(self.manifest)["ports"]
        self.pins = {f"{ref}.{name}": pin for ref, part in self.parts.items()
                     for name, pin in part["pins"].items()}
        self.issues = []
        self.rules = defaultdict(Counter)
        self.single = {}
        self.nets = {}
        self.rail = {}
        self.voltage = {}
        has_voltages = any(n["supply"] in ("3V3", "5V") or "voltage" in n for n in electrical["nets"])
        self.on = {}
        self.uses = {}
        self.system_pins = {}
        self.branches = []
        self.missing_sinks = []
        for net in electrical["nets"]:
            key = net["id"]
            if key in self.nets:
                raise ValueError(f"重复网络标识 {key}")
            self.nets[key] = sorted(net["pins"])
            self.rail[key] = net["supply"]
            if has_voltages and net["supply"]:
                self.voltage[key] = net.get("voltage")
            for ep in net["pins"]:
                if ep in self.on:
                    raise ValueError(f"重复端点 {ep}，与已有网络 {self.on[ep]} 冲突")
                self.on[ep] = key
        if self.pins.keys() != self.on.keys():
            raise ValueError(f"器件引脚与网络端点不一致 {sorted(self.pins.keys() ^ self.on.keys())}")
        mismatch = [p for p, key in self.on.items() if self.pins[p].get("net") != key]
        self.test("NET.COVERAGE", True if self.pins and not mismatch else None, mismatch,
                  "快照缺少引脚或两处网络记录不一致", "核对引脚的 net 字段与 nets 列表。",
                  mismatch=sorted(mismatch), pinCount=len(self.pins))
        self.terminals = {key: self.supply_terminals(key) for key in self.nets}

    def test(self, rule, ok, pins, message, suggestion, *, origin=None, severity="error", **evidence):
        """True 通过，False 产生指定级别的诊断，None 表示缺证据。"""
        if ok is True:
            self.rules[rule]["pass"] += 1
            return
        if ok is None:
            severity = "untested"
        self.rules[rule][severity] += 1
        pins = sorted(set(pins) & self.pins.keys())
        refs = sorted({_ref(p) for p in pins})
        nets = sorted({self.on[p] for p in pins})
        paths = sorted({self.parts[ref].get("origin") or "/" for ref in refs})
        # 自动网名和临时路径不参与豁免。用连接关系、器件和本条规则的参数识别问题。
        context = []
        for ep in pins:
            part = self.parts[_ref(ep)]
            pin = self.pins[ep]
            net = self.on[ep]
            context.append([ep, part["device"], part.get("part"), pin.get("number"), pin["type"],
                            self.rail[net], self.nets[net], part.get("properties", {})])
            if net in self.voltage:
                context[-1].append(self.voltage[net])
        identity = [RULE_VERSION, rule, severity, context, evidence]
        payload = json.dumps(identity, sort_keys=True, separators=(",", ":"), allow_nan=False)
        self.issues.append(dict(rule=rule, severity=severity, message=message, suggestion=suggestion,
                                refs=refs, pins=pins, nets=nets, origin=origin or next(iter(paths), "/"),
                                evidence=evidence, fingerprint=hashlib.sha256(payload.encode()).hexdigest(),
                                waived=False))

    def pin(self, ref, name):
        choices = [f"{ref}.{n}" for n in self.parts.get(ref, {}).get("pins", {})]
        matches = [p for p in choices if _name(p) == name]
        return matches[0] if len(matches) == 1 else None

    def device(self, ref):
        return self.parts.get(ref, {}).get("device", "").upper()

    def prop(self, ref, name):
        return self.parts.get(ref, {}).get("properties", {}).get(name)

    def supply(self, ep):
        return self.rail.get(self.on.get(ep))

    def pair(self, ref):
        return [self.pin(ref, "1"), self.pin(ref, "2")]

    def ends(self, ref):
        return [self.on.get(p) for p in self.pair(ref)]

    def ohms(self, ref):
        return quantity(self.prop(ref, "VALUE"), {"": 1, "R": 1, "Ω": 1, "k": 1000,
                                                  "K": 1000, "M": 1e6, "m": 1e-3})

    def pulls(self, key):
        """只接受一端直连电源、另一端直连本网络的正阻值电阻。"""
        result = {}
        for ep in self.nets.get(key, []):
            ref = _ref(ep)
            if self.device(ref) != "RES":
                continue
            for other in self.ends(ref):
                if other != key and self.rail.get(other):
                    result[ref] = self.rail[other] if self.ohms(ref) else None
        return result

    def supply_terminals(self, key):
        members, terminals = self.nets[key], {}
        rail = self.rail[key]
        for ep in members:
            ref = _ref(ep)
            device = self.device(ref)
            if device == "GROUND":
                terminals[ep] = "GND"
            elif device == "POWER":
                label = self.prop(ref, "LABEL")
                # 旧 51 快照把 VDD 作为 VCC 别名。STM32 的 VDD 绑定到独立 3.3 V 轨。
                supply = POWER_LABELS.get(str(label))
                if self.manifest.get('vccRail') == '3V3' and label in ('VCC', 'VDD'):
                    supply = '3V3'
                    self.test('NET.SUPPLY_LABEL', label == 'VCC', [ep],
                              '同一电源轨须统一端子名', '将 3V3 的所有可见端子统一为 VCC。', label=label)
                if rail == "VCC" and (supply == "5V" or (label == "VDD" and not self.voltage)):
                    supply = "VCC"
                elif rail in ("3V3", "5V") and not supply:
                    self.test("NET.SUPPLY_LABEL", None if not label else False, [ep],
                              "电源端子缺少有效电压标签", "核对 POWER 的 LABEL 为 VDD 或 +5V，旧快照也接受 +3.3V。",
                              label=label, supply=rail)
                    supply = rail
                terminals[ep] = supply or "VCC"
        supplies = set(terminals.values()) | ({rail} if rail else set())
        self.test("NET.SUPPLY_SHORT", len(supplies) < 2, terminals or members,
                  "不同电源轨短接", "分开各电压的电源网络和地线。", supplies=sorted(supplies))
        if terminals and not rail:
            self.test("NET.SUPPLY", None, terminals, "电源网络缺少供电标识", "核对供电合并记录。")
        if key in self.voltage:
            voltage = self.voltage[key]
            ok = type(voltage) in (int, float) and voltage == VOLTAGES.get(rail)
            self.test("NET.VOLTAGE", None if voltage is None else ok, terminals or members,
                      f"{rail} 网络电压缺失或不符", "核对供电标识和 voltage 字段。",
                      supply=rail, expectedV=VOLTAGES.get(rail), actualV=voltage)
        return terminals

    def network(self, key, model_supplies):
        members = self.nets[key]
        types = {ep: self.pins[ep]["type"].upper() for ep in members}
        terminals = self.terminals[key]
        rail = self.rail[key]

        unknown = []
        inputs = []
        outputs = []
        conditional = []
        for ep, kind in types.items():
            if ep in terminals or ep in self.system_pins or ep in model_supplies:
                continue
            mcu = _ref(ep) == self.mcu_ref
            name = _name(ep)
            if mcu and name in ("VCC", "GND"):
                self.test("MCU.POWER", rail == name, [ep], f"{ep} 未接 {name}",
                          "复核隐藏电源脚及全局供电别名。", expected=name, actual=rail)
            elif kind == "POWER" or kind not in KNOWN_TYPES:
                unknown.append(ep)
            elif kind == "OUTPUT":
                outputs.append(ep)
            elif kind == "INPUT":
                # 晶振是模拟反馈回路，由最小系统规则同时核对两端。
                if not (mcu and name == "XTAL1" and self.mcu.get("minimalSystem")):
                    inputs.append(ep)
            elif kind in CONDITIONAL:
                conditional.append(ep)
        if unknown:
            self.test("NET.PIN_TYPE", None, unknown, "引脚类型或电源方向未知",
                      "补充器件手册中的方向与用途。", types={p: types[p] for p in unknown})
        if len(members) == 1 and not rail:
            ep = members[0]
            role = self.uses.get(ep) or self.system_pins.get(ep)
            if not role:
                role = {"OUTPUT": "unusedOutput", "BIDIR": "unusedBidir",
                        "INPUT": "requiredInput"}.get(types[ep], "other")
            self.single[ep] = role
        self.test("NET.OUTPUT_CONFLICT", len(outputs) <= 1, outputs, "多个推挽输出同网",
                  "分离输出，核对实际驱动方式。", outputs=outputs)
        self.test("NET.OUTPUT_RAIL", not (outputs and rail), outputs + list(terminals),
                  "推挽输出直连电源轨", "断开输出与固定电平的直连。", supply=rail)
        if conditional and (outputs or len(conditional) > 1 or rail):
            self.test("NET.CONDITIONAL", None, members, "缺少双向口、三态或开漏的驱动条件",
                      "核对输出使能、上拉和同时驱动时序。", types=types)
        if not inputs or unknown:
            return
        if rail or outputs:
            driven = True
        elif conditional:
            driven = None
        elif len(inputs) == len(members):
            driven = False
        else:
            pulls = set(self.pulls(key).values())
            driven = True if len(pulls) == 1 and None not in pulls else None
        self.test("NET.INPUT_DRIVE", driven, members,
                  "必需输入悬空" if driven is False else "尚无证据确认输入的驱动条件",
                  "核对信号源、方向及偏置。", inputs=inputs, types=types)

    def minimal(self, mcu):
        ref = mcu["ref"]
        label = "v1" if self.manifest.get("schemaVersion") == 1 else "AT89C51"
        for name, rail in (("RST", "GND"), ("EA", "VCC"), ("VCC", "VCC"), ("GND", "GND")):
            ep = self.pin(ref, name)
            if name in ("VCC", "GND") and ep:
                continue  # 隐藏脚的实际电源网络由 network 核对。
            self.test(f"MCU.{name}", self.supply(ep) == rail, [ep], f"{ref}.{name} 未接 {rail}",
                      f"按 {label} 最小系统核对复位、内部程序存储器选择及供电。",
                      origin="/mcu", pin=name, expected=rail, actual=self.supply(ep))

        xtals = [self.pin(ref, name) for name in ("XTAL1", "XTAL2")]
        nodes = [self.on.get(pin) for pin in xtals]
        crystal = (self.device("Y1") == "CRYSTAL" and None not in nodes and len(set(nodes)) == 2
                   and not any(self.rail[n] for n in nodes) and set(self.ends("Y1")) == set(nodes))
        self.test("MCU.CRYSTAL", crystal, xtals + self.pair("Y1"), "晶振未跨接两个独立的 XTAL 网络",
                  "将 Y1 两端分别接 XTAL1 和 XTAL2，排除短接。", origin="/mcu", crystal="Y1")
        units = {"": 1, "Hz": 1, "kHz": 1000, "MHz": 1e6}
        observed = {"CLOCK": quantity(self.prop(ref, "CLOCK"), units),
                    "FREQ": quantity(self.prop("Y1", "FREQ"), units)}
        if self.prop("Y1", "VALUE") is not None:
            observed["VALUE"] = quantity(self.prop("Y1", "VALUE"), units)
        expected = mcu.get("clockHz")
        match = None if expected is None or None in observed.values() else set(observed.values()) == {expected}
        self.test("MCU.CLOCK", match, xtals + self.pair("Y1"), "时钟与晶振频率不一致或缺少参数",
                  "核对 CLOCK、FREQ、VALUE 和 clockHz。", origin="/mcu/clockHz", expectedHz=expected, actualHz=observed)
        for cap, node, pin in zip(("C1", "C2"), nodes, xtals):
            ends = self.ends(cap)
            valid = (self.device(cap) == "CAP" and node is not None and not self.rail[node]
                     and node in ends and any(self.rail.get(n) == "GND" for n in ends))
            self.test("MCU.CAP_PATH", valid, [pin] + self.pair(cap), f"{cap} 未跨接对应的晶振脚与地",
                      "核对电容两端，排除同网、悬空或接错电源。", origin="/mcu", capacitor=cap)
            pf = quantity(self.prop(cap, "VALUE"), {"pF": 1, "nF": 1000, "uF": 1e6})
            self.test("MCU.CAP_VALUE", None if pf is None else pf == 22, self.pair(cap),
                      f"{cap} 容值缺失或与 {label} 最小系统不符", "核对 22 pF 负载电容。",
                      origin="/mcu", capacitor=cap, expectedPF=22, actualPF=pf)

    def key(self, io, index, low, path, port):
        key = f"K{index}"
        signal = self.on[io]
        switched, bias = ("GND", "VCC") if low else ("VCC", "GND")
        ends = self.ends(key)
        valid = (self.device(key) == "BUTTON" and not self.rail[signal] and signal in ends
                 and any(self.rail.get(other) == switched for other in ends))
        self.test("KEY.CONNECTION", valid, [io] + self.pair(key), f"{key} 与声明的按键输入不匹配",
                  f"核对 {key} 是否接在 {io} 与 {switched} 之间。", origin=path, key=key, activeRail=switched)
        if not valid:
            return
        pulls = self.pulls(signal)
        pins = [io] + [ep for r in pulls for ep in self.pair(r)]
        internal = low and self.ports[port]["pullup"]
        if internal and not pulls:
            self.test("KEY.INTERNAL_PULLUP", False, pins, f"{io} 释放时依靠内部上拉",
                      "核对声明的外部上拉和端口锁存状态。", severity="info", origin=path, source=GPIO_SOURCE)
            return
        ok = None if None in pulls.values() else set(pulls.values()) == {bias}
        self.test("KEY.BIAS", ok, pins, f"{key} 释放电平缺少可靠偏置",
                  f"检查 {io} 到 {bias} 的偏置电阻。", origin=path, pulls=pulls, expected=bias)

    def led(self, io, index, low, path, port):
        led, resistor = f"LED{index}", f"R{index}"
        a, k = self.pin(led, "A"), self.pin(led, "K")
        near, far = (k, a) if low else (a, k)
        rail = "VCC" if low else "GND"
        signal = self.on[io]
        pins = [io, a, k] + self.pair(resistor)
        ends = self.ends(resistor)
        ohms = self.ohms(resistor)
        if not low and self.ports[port]["openDrain"]:
            pulls = self.pulls(signal)
            ok = None if None in pulls.values() else "VCC" in pulls.values()
            self.test("MCU.P0_PULLUP", ok, [io] + [p for r in pulls for p in self.pair(r)],
                      f"{io} 高电平点亮需要外部上拉", "核对 P0 开漏口的外部上拉和驱动能力。",
                      origin=path, source=GPIO_SOURCE, pulls=pulls)

        def series(first, second):
            # 电阻可放在 LED 的任一侧。中间节点必须专用，两个电阻脚也必须分网。
            left, right = self.on.get(first), self.on.get(second)
            if None in (left, right, *ends) or left == right or self.rail[signal]:
                return False
            if signal == left and right in ends and any(self.rail[n] == rail for n in ends):
                return not self.rail[right] and len(self.nets[right]) == 2
            return (self.rail[right] == rail and set(ends) == {signal, left} and signal != left
                    and not self.rail[left] and len(self.nets[left]) == 2)

        reverse = series(far, near)
        topology = series(near, far)
        polarity = topology if topology or reverse else None
        self.test("LED.POLARITY", polarity, pins, f"{led} 极性反接" if reverse else f"{led} 支路不完整，极性待验",
                  "核对 A 为阳极、K 为阴极及点亮电平。", origin=path, led=led, activeLow=low)
        path_ok = (topology or reverse) and self.device(resistor) == "RES" and ohms != 0
        if path_ok and ohms is None:
            path_ok = None
        message = f"{resistor} 阻值未知" if path_ok is None else f"{led} 缺少独立串联限流路径或电阻被旁路"
        self.test("LED.SERIES", path_ok, pins, message,
                  f"检查 {io}、{led}、{resistor} 与 {rail} 的完整串联路径。",
                  origin=path, led=led, resistor=resistor, supply=rail, resistanceOhm=ohms)
        self.branches.append(dict(led=led, io=io, port=port, pins=[p for p in pins if p],
                                  origin=path, low=low, ohms=ohms, valid=path_ok and topology))

    def modules(self):
        from .stm32 import arm_device
        if arm_device(self.mcu.get('device')):
            check_stm32(self)
        elif self.mcu.get("minimalSystem"):
            if self.mcu_ref:
                self.minimal(self.mcu)
            else:
                self.test("MCU.MODEL", None, [], "缺少受支持的最小系统型号", "核对 AT89C51 型号及位号。",
                          origin="/mcu", ref=self.mcu.get("ref"))
        for i, module in enumerate(self.manifest.get("modules", [])):
            path = f"/modules/{i}"
            kind, ref, port = module["type"], module["target"], module.get("port")
            if kind not in ("keys", "led_bar") or ref != self.mcu_ref or port not in self.ports:
                self.test("MODULE.MODEL", None, [], "模块用途或目标型号未覆盖", "补充对应的器件规则。",
                          origin=path, module=kind, target=ref)
                continue
            for j in range(module["count"]):
                name = f'{port}.{module["start"] + j}'
                io = self.pin(ref, name)
                self.test("MODULE.IO", io is not None and io not in self.uses, [io],
                          f"{ref}.{name} 缺失、歧义或有多个独占用途", "核对模块端口、起始位和数量。",
                          origin=path, target=ref, pin=name, module=kind)
                if io:
                    self.uses[io] = kind
                    handler = self.key if kind == "keys" else self.led
                    handler(io, j + 1, module["active"] == "low", path, port)
                elif kind == "led_bar" and module["active"] == "low":
                    self.missing_sinks.append(f"{ref}.{name}")
        for members in self.nets.values():
            used = [pin for pin in members if pin in self.uses]
            if len(used) > 1:
                self.test("MODULE.IO_SHORT", False, used, "独占模块的 IO 意外同网",
                          "分离相邻按键或灯组的控制线。", uses={p: self.uses[p] for p in used})


def check(electrical: dict, waivers: list | None = None) -> dict:
    """返回独立的离线 ERC 结果。错误优先于待验，豁免保留原诊断及理由。"""
    circuit = _Circuit(electrical)
    circuit.modules()
    model_supplies = check_model_supplies(circuit)
    for key in sorted(circuit.nets):
        circuit.network(key, model_supplies)
    loads = estimate(circuit)
    issues = sorted(circuit.issues, key=lambda i: (i["rule"], i["pins"], i["fingerprint"]))
    reviewed = _apply_waivers(issues, [] if waivers is None else waivers)
    coverage = dict(components=sum(p.get("kind") != "terminal" for p in circuit.parts.values()),
                    nets=len(circuit.nets), pins=len(circuit.pins), singlePins=dict(sorted(circuit.single.items())),
                    rules={r: dict(counts) for r, counts in sorted(circuit.rules.items())})
    if circuit.voltage:
        coverage["supplies"] = {k: dict(supply=circuit.rail[k], voltage=v)
                                for k, v in sorted(circuit.voltage.items())}
    return dict(status=_status(i for i in issues if not i["waived"]), rawStatus=_status(issues),
                ruleVersion=RULE_VERSION, issues=issues, waivers=reviewed, coverage=coverage, loads=loads)
