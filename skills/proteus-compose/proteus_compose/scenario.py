"""校验场景并编译输入事件，不推断实测电平。"""

import json
import re
from pathlib import Path

from .validation import choice as _choice, fields as _fields, unpack as _unpack
from . import snapshots
from .circuit import _ohms
from .profiles import V1_DEVICE, device_profile
from .manifest import _modules
from .signals import CircuitMap
from . import keypad, peripherals


def _integer(value, path, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{path}: 必须是大于等于 {minimum} 的整数")
    return value


def _byte(value, path):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9A-F]{2}", value):
        raise ValueError(f"{path}: 必须是两位大写十六进制字节")


def _key_masks(manifest):
    if (not isinstance(manifest, dict) or type(manifest.get("schemaVersion")) is not int
            or manifest["schemaVersion"] != 1):
        raise ValueError("/schemaVersion: 仅支持清单 v1")
    mcu = manifest.get("mcu")
    if (not isinstance(mcu, dict) or mcu.get("ref") != "U1" or mcu.get("device") != V1_DEVICE
            or mcu.get("minimalSystem") is not True):
        raise ValueError(f"/mcu: 仅支持 U1 {V1_DEVICE} 最小系统")
    if type(mcu.get("clockHz")) is not int or mcu["clockHz"] != 12_000_000:
        raise ValueError("/mcu/clockHz: 仅支持 12 MHz")
    _modules(manifest.get("modules"))
    modules = {m["type"]: m for m in manifest["modules"]}
    wiring = {kind: (m["port"], m["start"], m["count"], m["active"]) for kind, m in modules.items()}
    if wiring != {"keys": ("P1", 0, 4, "low"), "led_bar": ("P3", 0, 8, "low")}:
        raise ValueError("/modules: 仅支持 U1.P1.0–3 四键和 U1.P3.0–7 八灯，均低有效")
    keys = modules["keys"]
    masks = {}
    for bit in range(keys["count"]):
        name = f"K{bit + 1}"
        masks[name] = masks[f"{keys['id']}.{name}"] = 1 << bit
    return masks


def groups(scenario: dict, manifest: dict) -> list[dict]:
    """按请求时刻和端口合并动作，保留原下标。value 是整口外部驱动值。"""
    if scenario.get('schemaVersion') == 2:
        return drive_events(scenario, CircuitMap(manifest))
    masks = _key_masks(manifest)
    duration = _integer(scenario.get("durationMs"), "/durationMs", 1)
    if not isinstance(scenario.get("actions"), list):
        raise ValueError("/actions: 必须是数组")
    batches = []
    value = 0xFF
    seen = set()
    for i, action in enumerate(scenario["actions"]):
        path = f"/actions/{i}"
        _fields(action, path, ("atMs", "key", "state"))
        at = _integer(action["atMs"], f"{path}/atMs")
        if at >= duration:
            raise ValueError(f"{path}/atMs: 必须早于 durationMs")
        if batches and at < batches[-1]["atMs"]:
            raise ValueError(f"{path}/atMs: 动作必须按时间非递减排列")
        if not batches or at != batches[-1]["atMs"]:
            batches.append(dict(atMs=at, indices=[], value=value))
            seen.clear()
        key = action["key"]
        if not isinstance(key, str) or key not in masks:
            raise ValueError(f"{path}/key: 未知按键 {key!r}")
        mask = masks[key]
        if mask in seen:
            raise ValueError(f"{path}/key: {key} 同刻重复或冲突")
        seen.add(mask)
        _choice(action["state"], f"{path}/state", ("pressed", "released"))
        new_value = value & ~mask if action["state"] == "pressed" else value | mask
        if new_value == value:
            raise ValueError(f"{path}/state: {key} 已处于该状态")
        value = new_value
        batches[-1]["value"] = value
        batches[-1]["indices"].append(i)
    return batches


def drive_events(spec, mapping):
    """按 (时间, 端口) 聚合，初始下拉和同刻动作合成一次写入。"""
    duration = _integer(spec.get('durationMs'), '/durationMs', 1)
    if not isinstance(spec.get('actions'), list):
        raise ValueError('/actions: 必须是数组')
    levels = mapping.initial.copy()
    matrix = next((keypad.layout(d, mapping) for d in mapping.devices.values() if d['type'] == 'matrix_keypad'), None)
    pins = {mapping.pin(ep): d['type'] for d in mapping.devices.values() for ep in peripherals.endpoints(d)}
    pressed = set()
    batches = {}
    previous = 0
    seen = set()

    def event(at, port):
        return batches.setdefault((at, port), dict(atMs=at, port=port, value=levels[port], indices=[], mask=0))

    for port, value in levels.items():
        if value != 255:
            event(0, port)['mask'] = value ^ 255
    for i, item in enumerate(spec['actions']):
        path = f'/actions/{i}'
        device = peripherals.lookup(mapping, item, path) if isinstance(item, dict) and 'peripheral' in item else None
        field = 'peripheral' if device else 'key' if isinstance(item, dict) and 'key' in item else 'pin'
        is_matrix = device and device['type'] == 'matrix_keypad'
        _fields(item, path, ('atMs', field, 'state') + (('key',) if is_matrix else ()))
        at = _integer(item['atMs'], path + '/atMs')
        if at < previous or at >= duration:
            raise ValueError(f'{path}/atMs: 动作须按时间排列且早于结束时间')
        if at != previous:
            seen.clear()
        previous = at
        if is_matrix:
            key = item['key']
            _choice(item['state'], path + '/state', ('pressed', 'released'))
            if not any(key in row for row in matrix['keys']):
                raise ValueError(f'{path}: 未知矩阵键')
            if key in seen or (key in pressed) == (item['state'] == 'pressed'):
                raise ValueError(f'{path}: 同刻冲突或矩阵键状态重复')
            seen.add(key)
            pressed.symmetric_difference_update([key])
            group = batches.setdefault((at, 'matrix'), dict(atMs=at, port=matrix['columnsPort'], indices=[]))
            group['indices'].append(i)
            group['pressed'] = sorted(pressed)
            continue
        if device:
            if device['type'] != 'button':
                raise ValueError(f'{path}: 只能操作按键和矩阵键')
            pin = mapping.pin(device['pin'])
            _choice(item['state'], path + '/state', ('pressed', 'released'))
            low = (item['state'] == 'pressed') == (device['active'] == 'low')
        elif field == 'key':
            if not isinstance(item[field], str) or item[field] not in mapping.keys:
                raise ValueError(f'{path}/key: 未知按键')
            pin, active_low = mapping.keys[item[field]]
            _choice(item['state'], path + '/state', ('pressed', 'released'))
            low = (item['state'] == 'pressed') == active_low
        else:
            pin = mapping.pin(item[field])
            _choice(item['state'], path + '/state', ('low', 'released'))
            low = item['state'] == 'low'
        if pin.name in mapping.fixed:
            raise ValueError(f'{path}: {pin.name} 已直连电源或其他 GPIO')
        if pin in pins and pins[pin] != 'button':
            raise ValueError(f'{path}: 禁止直接驱动外设输出或矩阵扫描线 {pin.name}')
        if pin in seen:
            raise ValueError(f'{path}: {pin.name} 同刻重复或冲突')
        seen.add(pin)
        value = levels[pin.port]
        if bool(value & pin.mask) == (not low):
            raise ValueError(f'{path}/state: {pin.name} 已处于该状态')
        group = event(at, pin.port)
        group['value'] = levels[pin.port] = value ^ pin.mask
        group['mask'] |= pin.mask
        group['indices'].append(i)
    if matrix:
        for group in batches.values():
            if 'pressed' in group:
                group['matrixMasks'] = keypad.switches(matrix, group.pop('pressed'))
            elif group['port'] == matrix['columnsPort']:
                raise ValueError('/actions: 矩阵列端口不支持额外外部驱动，请换用其他端口')
    return list(batches.values())


def _sequence(item, path):
    _integer(item["firstWithinMs"], f"{path}/firstWithinMs")
    values = item["sequence"]
    if not isinstance(values, list) or not values:
        raise ValueError(f"{path}/sequence: 必须是非空数组")
    for i, value in enumerate(values):
        _byte(value, f"{path}/sequence/{i}")
        if i and values[i - 1] == value:
            raise ValueError(f"{path}/sequence/{i}: 相邻两步必须有电平变化")
    if len(values) > 1 or "stepMs" in item or "toleranceMs" in item:
        step = _integer(item.get("stepMs"), f"{path}/stepMs", 1)
        tolerance = _integer(item.get("toleranceMs"), f"{path}/toleranceMs")
        if tolerance >= step:
            raise ValueError(f"{path}/toleranceMs: 必须小于 stepMs")
    if "cycleSteps" in item:
        cycle = _integer(item["cycleSteps"], f"{path}/cycleSteps", 1)
        if cycle >= len(values) or values[cycle:] != values[:-cycle]:
            raise ValueError(f"{path}/cycleSteps: 序列必须回绕且每隔指定步数回到同值")


def _expect(item, path, actions, duration, mapping=None):
    if not isinstance(item, dict) or ("holds" in item) == ("sequence" in item):
        raise ValueError(f"{path}: 断言必须指定 holds 或 sequence 其中之一")
    if "holds" in item:
        required = ("signal", "fromMs", "untilMs", "holds")
        optional = ("requireReads",)
    else:
        if ("fromMs" in item) == ("afterAction" in item):
            raise ValueError(f"{path}: 起点必须指定 fromMs 或 afterAction 其中之一")
        required = ("signal", "sequence", "firstWithinMs")
        optional = ("fromMs", "afterAction", "untilMs", "stepMs", "toleranceMs", "cycleSteps", "requireReads")
    _fields(item, path, required + tuple(k for k in optional if k in item))
    single = False
    if mapping is None:
        _choice(item["signal"], f"{path}/signal", ("U1.P1", "U1.P3"))
    elif not isinstance(item['signal'], str) or item['signal'] not in mapping.ports:
        mapping.pin(item['signal'])
        single = True
    if "requireReads" in item and type(item["requireReads"]) is not bool:
        raise ValueError(f"{path}/requireReads: 必须是布尔值")
    if "afterAction" in item:
        index = _integer(item["afterAction"], f"{path}/afterAction")
        if index >= len(actions):
            raise ValueError(f"{path}/afterAction: 动作下标越界")
        # 此处只校验请求起点。实际响应从输入生效时刻算起。
        start = actions[index]["atMs"]
    else:
        start = _integer(item["fromMs"], f"{path}/fromMs")
    end = _integer(item.get("untilMs", duration), f"{path}/untilMs", 1)
    if not start < end <= duration:
        raise ValueError(f"{path}/untilMs: 必须晚于起点且不超过 durationMs")
    if "holds" in item:
        _byte(item["holds"], f"{path}/holds")
    else:
        _sequence(item, path)
    if single and any(v not in ('00', '01') for v in item.get('sequence', [item.get('holds')])):
        raise ValueError(f'{path}: 单脚电平只接受 00 或 01')


def _check_electrical(doc):
    """快照已验证内部一致性，再按位核对清单定义的物理支路。"""
    parts = doc["components"]
    nets = {ep: net for net in doc["nets"] for ep in net["pins"]}

    def part(ref, device, module, origin):
        component = parts.get(ref)
        kind = "terminal" if device in ("GROUND", "POWER") else "component"
        if (not component or component["device"] != device or component["kind"] != kind
                or component["part"] != "A" or component["module"] != module or component["origin"] != origin):
            raise ValueError(f"{origin}: {ref} 器件或模块归属不符，应为 {module} 的 {device}")
        if kind == "terminal":
            names, pin_type, number = {device}, "POWER", "1"
        elif device == V1_DEVICE:
            return component
        else:
            names = {"A", "K"} if device == "LED-GREEN" else {"1", "2"}
            pin_type, number = "PASSIVE", ""
        if component["pins"].keys() != names:
            raise ValueError(f"{origin}: {ref} 物理端点不符")
        for name, pin in component["pins"].items():
            if (pin["hidden"] or pin["type"] != pin_type or pin["number"] != number or pin["use"] is not None):
                raise ValueError(f"{origin}: {ref}.{name} 物理引脚或用途不符")
        return component

    def port_pin(port, bit, use):
        name = f"{port}.{bit}"
        matches = [p for p in mcu["pins"] if p.split("/", 1)[0] == name]
        if len(matches) != 1:
            raise ValueError(f"U1.{name} 端点缺失或重复")
        pin = mcu["pins"][matches[0]]
        io = f"U1.{matches[0]}"
        if (pin["use"] != use or pin["hidden"] or pin["type"] != "BIDIR"
                or pin["number"] != str(ports[port]['pins'][bit])):
            raise ValueError(f"{io} 物理引脚或用途不符")
        return io

    def signal(*pins):
        net = nets.get(pins[0])
        if not net or net["supply"] is not None or set(net["pins"]) != set(pins):
            raise ValueError(f"电气快照信号网络端点不符，应为 {', '.join(pins)}")

    def rail(supply, *pins):
        for ep in pins:
            if ep not in nets or nets[ep]["supply"] != supply:
                raise ValueError(f"电气快照 {ep} 应接 {supply}")

    ports = device_profile(V1_DEVICE)['ports']
    mcu = part("U1", V1_DEVICE, "mcu", "/mcu")
    if mcu["properties"].get("CLOCK") != "12000000":
        raise ValueError("/mcu/clockHz: 快照 U1 时钟应为 12 MHz")
    rail("VCC", "U1.VCC")
    rail("GND", "U1.GND")
    # groups 以 FF 释放整口，P1 高四位必须没有其他外接驱动。
    for bit in range(4, 8):
        signal(port_pin("P1", bit, None))
    for index, module in enumerate(doc["manifest"]["modules"]):
        origin, ident = f"/modules/{index}", module["id"]
        keys = module["type"] == "keys"
        ohms = _ohms(module["pullOhm" if keys else "resistanceOhm"])
        for bit in range(module["count"]):
            io = port_pin(module["port"], bit, module["type"])
            resistor = f"R{bit + (9 if keys else 1)}"
            power = f"PWR{bit + (2 if keys else 6)}"
            if part(resistor, "RES", ident, origin)["properties"].get("VALUE") != ohms:
                raise ValueError(f"{origin}: {resistor} 阻值与清单不符")
            part(power, "POWER", ident, origin)
            rail("VCC", f"{resistor}.2", f"{power}.POWER")
            if keys:
                key, ground = f"K{bit + 1}", f"GND{bit + 3}"
                part(key, "BUTTON", ident, origin)
                part(ground, "GROUND", ident, origin)
                signal(io, f"{key}.1", f"{resistor}.1")
                rail("GND", f"{key}.2", f"{ground}.GROUND")
            else:
                led = f"LED{bit + 1}"
                part(led, "LED-GREEN", ident, origin)
                signal(io, f"{led}.K")
                signal(f"{led}.A", f"{resistor}.1")


def load_scenario(path: Path, manifest: dict, electrical: Path | None = None) -> dict:
    """验证场景文件，原样返回，不补默认值或派生字段。"""
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=tuple)
        data = _unpack(raw)
    except (OSError, json.JSONDecodeError, UnicodeError, RecursionError) as exc:
        raise ValueError(f"/: 读取 JSON 场景失败 ({exc})") from exc
    _fields(data, "", ("schemaVersion", "name", "durationMs", "actions", "expect"))
    if type(data['schemaVersion']) is not int or data['schemaVersion'] not in (1, 2):
        raise ValueError('/schemaVersion: 仅支持整数版本 1 或 2')
    if data['schemaVersion'] != manifest.get('schemaVersion'):
        raise ValueError('/schemaVersion: 场景和清单版本必须一致')
    mapping = CircuitMap(manifest) if data['schemaVersion'] == 2 else None
    if mapping and not mapping.profile:
        raise ValueError('/mcu: GPIO 场景需要 MCU')
    if not isinstance(data["name"], str) or not data["name"].strip():
        raise ValueError("/name: 必须是非空字符串")
    groups(data, manifest)
    if not isinstance(data["expect"], list) or not data["expect"]:
        raise ValueError("/expect: 必须是非空断言数组")
    for i, item in enumerate(data["expect"]):
        if mapping and isinstance(item, dict) and 'peripheral' in item:
            peripherals.validate_rule(mapping, item, f'/expect/{i}', data['durationMs'])
        else:
            _expect(item, f"/expect/{i}", data["actions"], data["durationMs"], mapping)
    if electrical is not None:
        doc = snapshots.load(electrical, 'electrical', manifest)
        if mapping:
            mapping.verify(doc)
        else:
            _check_electrical(doc)
    return data
