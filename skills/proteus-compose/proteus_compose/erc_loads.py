"""静态电源和稳态灌电流。只读随包登记的模型条件。"""
import json
import math
from pathlib import Path
import re

STATIC = json.loads((Path(__file__).resolve().parents[1] / 'profiles/static_erc.json').read_bytes())
SINK = STATIC['sink']
MANUAL, SDF, PORT_LIMITS, VCC = (SINK[k] for k in ('manual', 'sdf', 'portMa', 'nominalV'))


def check_model_supplies(circuit):
    """Check explicit supply terminals for the supported Proteus models."""
    checked = set()
    for ref, part in sorted(circuit.parts.items()):
        rails = STATIC["modelRails"].get(circuit.device(ref))
        if rails is None:
            continue
        for name, expected in (("VCC", rails), ("GND", ("GND",))):
            ep = circuit.pin(ref, name)
            key = circuit.on.get(ep)
            actual = circuit.supply(ep)
            visible = bool(ep and not circuit.pins[ep]["hidden"])
            terminals = sorted(set(circuit.terminals.get(key, {}).values()))
            if ep:
                checked.add(ep)
            circuit.test("MODEL.SUPPLY", visible and actual in expected and actual in terminals,
                         [ep], f"{ref}.{name} 未显式接到 {' / '.join(expected)}",
                         "核对器件库中可接线的电源脚和清单中的独立电源端子。",
                         origin=part.get("origin"), pin=name, expected=list(expected),
                         actual=actual, visible=visible, terminals=terminals)
    return checked


def quantity(value, units):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([a-zA-ZΩ]*)", str(value).strip())
    if not match or match[2] not in units:
        return None
    result = float(match[1]) * units[match[2]]
    return result if math.isfinite(result) else None


def _model(circuit, led):
    props = circuit.parts.get(led, {}).get("properties", {})
    model = STATIC["leds"].get(circuit.device(led))
    if model and not {"VF", "IMAX", "RS"}.intersection(props):
        return model["vfV"], model["imaxMa"], model["source"]
    vf = quantity(props.get("VF"), {"V": 1, "mV": .001, "": 1})
    imax = quantity(props.get("IMAX"), {"mA": 1, "A": 1000})
    return vf or None, imax or None, f"/components/{led}/properties"


def _compare(circuit, rule, label, group, current, limit, source, **parameters):
    pins = [p for branch in group for p in branch["pins"]]
    if current is None or limit is None:
        ok = None
        message = f"{label} 缺少完整的电流估算参数或限值"
        suggestion = "核对供电、LED 型号、VF、IMAX、限流路径及其他同时工作的负载。"
    else:
        ok = current <= limit
        message = f"{label} 估算需求 {current:.1f} mA 超过 {limit:g} mA"
        suggestion = "复核最坏工况，调整限流电阻、同时点亮数量或使用外部驱动。"
    circuit.test(rule, ok, pins, message, suggestion, severity="warning", origin=group[0]["origin"],
                 estimatedMa=current, limitMa=limit, source=source, supplyV=VCC, **parameters)
    return "untested" if ok is None else ("pass" if ok else "warning")


def _total(circuit, rule, label, group, limit, extra):
    values = [b["estimatedMa"] for b in group]
    known = math.fsum(value for value in values if value is not None)
    total = None if None in values or extra else known
    status = _compare(circuit, rule, label, group, total, limit, MANUAL,
                      otherOutputs=extra, knownSubtotalMa=known, scenario="allOn")
    return dict(status=status, estimatedMa=total, knownSubtotalMa=known, limitMa=limit,
                otherOutputs=extra, count=len(group))


def _other_outputs(circuit, ref):
    # 独立按键只读，晶振走模拟反馈。其余有负载的输出不能按 0 mA 处理。
    extra = list(circuit.missing_sinks)
    for name, pin in circuit.parts[ref]["pins"].items():
        ep = f"{ref}.{name}"
        if name.upper() == SINK["crystal"][1] or circuit.uses.get(ep) == "keys":
            continue
        # 已知 GPIO 可能标为开漏或无源，显式外接支路仍需计入未建模负载。
        if name.partition(".")[0].upper() in circuit.ports or pin["type"].upper() in ("OUTPUT", "BIDIR"):
            members = circuit.nets[circuit.on[ep]]
            if len(members) > (2 if ep in circuit.uses else 1):
                extra.append(ep)
    return sorted(extra)


def _assumptions(circuit):
    legacy = circuit.manifest.get("schemaVersion") == 1
    if not legacy and not any(b["low"] for b in circuit.branches):
        return {}
    return {
        "supplyV": VCC, "supplySource": SDF + "#L205" if legacy else "清单 v2 的 5 V 单电源假设",
        "limitSource": MANUAL + " (注 1)",
        "formula": "I (mA) = 1000 × max(0, VCC − VF) / R (Ω)",
        "scope": ("按键作输入，" if legacy or "keys" in circuit.uses.values() else "")
                 + "仅估算声明的低有效 LED 稳态灌电流。单灯取最大支路，全亮按未舍入值求和。",
        "ignored": "忽略输出低电平压降、LED 串联内阻及器件离散性。未实测同时点亮情况和电流。",
    }


def estimate(circuit):
    loads = dict(branches=[], ports={}, chip=None, scenarios={}, assumptions=_assumptions(circuit))
    if not circuit.branches:
        return loads

    ref = circuit.mcu_ref
    extra = _other_outputs(circuit, ref)
    for branch in circuit.branches:
        led, io, ohms = branch["led"], branch["io"], branch["ohms"]
        if not branch["low"]:
            circuit.test("LOAD.SOURCE", None, branch["pins"], f"{io} 高有效灯组需核对拉电流能力",
                         "另查高电平输出特性和上拉电阻，灌电流限值不适用。", origin=branch["origin"], led=led)
            continue
        vf, imax, source = _model(circuit, led)
        current = None
        if branch["valid"] and vf and ohms:
            current = 1000 * max(0, VCC - vf) / ohms
            if not math.isfinite(current):
                current = None
        row = dict(led=led, pin=io, port=branch["port"], resistanceOhm=ohms, vfV=vf,
                   estimatedMa=current, ledLimitMa=imax, pinLimitMa=SINK["pinMa"], modelSource=source)
        params = dict(vfV=vf, resistanceOhm=ohms, led=led)
        row["ledStatus"] = _compare(circuit, "LOAD.LED", led, [branch], current, imax, source, **params)
        pin_current = None if io in extra else current
        row["pinStatus"] = _compare(circuit, "LOAD.PIN", io, [branch], pin_current, SINK["pinMa"], MANUAL,
                                    otherLoad=io in extra, **params)
        loads["branches"].append(row)
        branch["estimatedMa"] = current

    sinks = [b for b in circuit.branches if b["low"]]
    if not sinks:
        return loads
    for port in sorted({b["port"] for b in sinks}):
        group = [b for b in sinks if b["port"] == port]
        others = [p for p in extra if p.split(".", 2)[1].upper() == port]
        loads["ports"][port] = _total(circuit, "LOAD.PORT", f"{port} 全亮", group, PORT_LIMITS[port], others)
    loads["chip"] = _total(circuit, "LOAD.CHIP", f"{ref} 全部输出", sinks, SINK["chipMa"], extra)
    current = [b["estimatedMa"] for b in sinks]
    loads["scenarios"] = {
        "singleOn": dict(count=1, estimatedMa=None if None in current or circuit.missing_sinks else max(current)),
        "allOn": dict(count=len(sinks) + len(circuit.missing_sinks), estimatedMa=loads["chip"]["estimatedMa"]),
    }
    return loads
