"""无器件库的 v2 检查。只登记声明和已知占用，保留输入的引脚拼写。"""

import re
from sys import float_info

from .validation import child as _child, choice as _choice, fields as _fields
from .manifest_common import _CONTROL, _MCU_FIELDS, _filename, _firmware, _layout, _mcu_settings, _modules
from .profiles import POWER, RAILS as _RAILS, canonical_pin, profile_for, system_for
from .stm32 import is_arm


_REF = re.compile(r"[A-Z][A-Z0-9_]*")
_TERMINAL = re.compile(r"(?:PWR|GND|VCC)(?:_?[0-9]+)?|POWER|GROUND")
_RESERVED = {
    "REF", "REFERENCE", "DEVICE", "PART", "SUBPART", "PACKAGE", "SUBCKT", "PRIMITIVE",
    "MODEL", "MODFILE", "MODDLL", "DLL", "PROGRAM", "CLOCK", "MANUALEDITS", "HIDDENPROPS",
    "EID", "ELEMENTS", "PINSWAP", "PRIMTYPE", "ITFMOD", "CODEGEN",
}


def _claim(owners, key, path, kind):
    if key in owners:
        raise ValueError(f"{path}: {kind} {key} 与 {owners[key]} 重复")
    owners[key] = path


def _ref(ref, path, refs, *, reserve_sys=False):
    # DSN 的 250 字节标签还需容纳多单元器件的 :A 后缀。
    if not isinstance(ref, str) or len(ref) > 248 or not _REF.fullmatch(ref):
        raise ValueError(f"{path}: 位号须以大写字母开头，仅含大写字母、数字和下划线")
    if _TERMINAL.fullmatch(ref):
        raise ValueError(f"{path}: {ref} 为电源或地保留位号")
    if reserve_sys and ref.startswith("SYS"):
        raise ValueError(f"{path}: {ref} 为 /mcu/minimalSystem 保留位号")
    _claim(refs, ref, path, "位号")


def _text(value, path):
    if (not isinstance(value, str) or not value or value != value.strip()
            or _CONTROL.search(value) or "{" in value or "}" in value):
        raise ValueError(f"{path}: 须为非空字符串，禁止首尾空白、控制字符和花括号")


def _dsn_text(value, path, *, label=False):
    _text(value, path)
    try:
        value.encode("latin1")
    except UnicodeEncodeError:
        raise ValueError(f"{path}: DSN 仅支持可无损编码的 Latin-1 字符") from None
    if label and len(value) > 250:
        raise ValueError(f"{path}: DSN 标签上限为 250 字节")


def _component(item, path, refs, *, reserve_sys=False):
    _fields(item, path, ("ref", "device"), ("value", "properties", "part", "at", "rotation", "layerHint"))
    _ref(item["ref"], f"{path}/ref", refs, reserve_sys=reserve_sys)
    _dsn_text(item["device"], f"{path}/device", label=True)
    device = item["device"].upper()
    if device in ("POWER", "GROUND", "+5V", *_RAILS):
        raise ValueError(f"{path}/device: 使用 3V3、5V、VCC、GND 或供电引脚列表声明电源和地")
    part = item.get("part", "A")
    if not isinstance(part, str) or not re.fullmatch(r"[A-Z]", part):
        raise ValueError(f"{path}/part: 必须是单个大写字母")
    if "at" in item:
        at = item["at"]
        if not isinstance(at, list) or len(at) != 2:
            raise ValueError(f"{path}/at: 必须为 [x, y] 数组")
        for i, coord in enumerate(at):
            if type(coord) not in (int, float) or not -float_info.max <= coord <= float_info.max:
                raise ValueError(f"{path}/at/{i}: 必须是有限数值")
    angle = item.get("rotation", 0)
    if type(angle) is not int or angle not in (0, 90, 180, 270):
        raise ValueError(f"{path}/rotation: 必须为整数 0、90、180 或 270")
    if device == "DCLOCK":
        if part != "A":
            raise ValueError(f"{path}/part: DCLOCK 仅支持单元 A")
        if angle != 0:
            raise ValueError(f"{path}/rotation: DCLOCK 仅支持 0 度")
    if type(item.get("layerHint", 0)) is not int:
        raise ValueError(f"{path}/layerHint: 必须为整数")

    props = item.get("properties", {})
    if not isinstance(props, dict):
        raise ValueError(f"{path}/properties: 必须是字符串字典")
    # DSN 写入时将键转为大写，且 value 是 VALUE 的简写。
    names = {}
    if "value" in item:
        _dsn_text(item["value"], f"{path}/value", label=True)
        names["VALUE"] = f"{path}/value"
    for key, value in props.items():
        field = _child(f"{path}/properties", key)
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", key):
            raise ValueError(f"{field}: DSN 属性名无效")
        name = key.upper()
        # ACTIVE.LIB 的 CLOCK 器件把输出频率也命名为 CLOCK。
        if name in _RESERVED and not (device == name == 'CLOCK'):
            raise ValueError(f"{field}: DSN 保留属性 {name}")
        _claim(names, name, field, "属性")
        _dsn_text(value, field, label=name == "VALUE")


def _stm32_system(data, directory, refs, used):
    mcu = data["mcu"]
    _fields(mcu, "/mcu", (*_MCU_FIELDS, "profile"), ("clockSource",))
    ref = mcu["ref"]
    _ref(ref, "/mcu/ref", refs, reserve_sys=True)
    profile = profile_for(data)
    source = mcu.get("clockSource", "HSI")
    _choice(source, "/mcu/clockSource", profile["clockSources"])
    hz = profile["clockSources"][source]
    if type(mcu["clockHz"]) is not int or mcu["clockHz"] != hz:
        if source == "HSE" and "hseRangeHz" in profile:
            low, high = profile["hseRangeHz"]
            raise ValueError(f"/mcu/clockHz: HSE 晶振频率须为 {low} 至 {high} Hz 的整数")
        raise ValueError(f"/mcu/clockHz: {source} 源频率须为整数 {hz} Hz")
    if mcu["minimalSystem"] is not True:
        raise ValueError("/mcu/minimalSystem: 必须为 true")
    _firmware(mcu["firmware"], directory, (".hex", ".elf", ".axf"))
    for field in ("modules", "peripherals"):
        if data.get(field):
            raise ValueError(f"/{field}: STM32 当前仅支持显式 components 和 nets")

    system = system_for(profile)
    reserved = set(profile["systemPins"]).union(system["swdPins"], system["bootPins"])
    if source == "HSE":
        reserved.update(system["hsePins"])
    for pin in reserved:
        used[f"{ref}.{pin}"] = "/mcu/minimalSystem"
    return profile


def _system(data, directory, refs, used):
    """按 circuit_kit 的编号规则登记最小系统和模块实际生成的器件。"""
    mcu = data["mcu"]
    if isinstance(mcu, dict) and is_arm(data):
        return _stm32_system(data, directory, refs, used)
    _fields(mcu, "/mcu", _MCU_FIELDS, ("profile",))
    ref = mcu["ref"]
    _ref(ref, "/mcu/ref", refs)
    _mcu_settings(mcu, directory)
    profile = profile_for(data)

    def generated(name, origin, pins=("1", "2")):
        _claim(refs, name, origin, "位号")
        for pin in pins:
            used[f"{name}.{pin}"] = origin

    system = system_for(profile)
    for name in system['crystalParts']:
        generated(name, "/mcu/minimalSystem")
    for pin in (*system['crystalPins'], *system['supply']):
        used[f"{ref}.{pin.replace('$', '')}"] = "/mcu/minimalSystem"
    modules = data.get("modules", [])
    if modules:
        used.update(_modules(modules, target=ref, ports=profile["ports"]))
    for i, module in enumerate(modules):
        origin = f"/modules/{i} ({module['id']!r})"
        for n in range(1, module["count"] + 1):
            if module["type"] == "keys":
                generated(f"K{n}", origin)
                generated(f"R{n + 8}", origin)
            else:
                generated(f"LED{n}", origin, ("A", "K"))
                generated(f"R{n}", origin)
    return profile


def _endpoint(ep, path, data, refs, profile):
    _text(ep, path)
    ref, _, pin = ep.partition(".")
    if (not _REF.fullmatch(ref) or not pin or pin.startswith(".") or pin.endswith(".")
            or any(c.isspace() for c in pin)):
        raise ValueError(f"{path}: 端点 {ep!r} 应使用 REF.PIN 格式")
    if ref not in refs:
        raise ValueError(f"{path}: 未知位号 {ref}")
    pin = pin.upper()
    if profile and ref == data["mcu"]["ref"]:
        if is_arm(data):
            try:
                return canonical_pin(data, ep, strict=True)
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from exc
        pin = pin.lstrip("/~").replace("$", "")
        for name, number in profile["systemPins"].items():
            if pin == str(number):
                pin = name.replace("$", "")
                break
        port, _, bit = pin.partition("/")[0].partition(".")
        if re.fullmatch(r"P[0-9]+", port) and bit:
            if port not in profile["ports"] or bit not in map(str, range(len(profile['ports'][port]['pins']))):
                raise ValueError(f"{path}: MCU 端口越界 {ep}")
            if canonical_pin(data, f"{ref}.{pin}") != f"{ref}.{port}.{bit}":
                raise ValueError(f"{path}: MCU 复用功能与物理脚不符 {ep}")
        return canonical_pin(data, f"{ref}.{pin}")
    return f"{ref}.{pin}"


def _networks(data, refs, used, profile):
    names = {}
    supplies = {}
    stm32 = is_arm(data)
    vcc = data.get('vccRail', POWER['defaultRail']) if stm32 else 'VCC'

    def connect(ep, path, rail):
        key = _endpoint(ep, path, data, refs, profile)
        if rail:
            if key in supplies and supplies[key] != rail:
                raise ValueError(f"{path}: {key} 的 {rail} 与 {supplies[key]} 短接，已在 {used[key]} 声明")
            supplies[key] = rail
        _claim(used, key, path, "端点")

    for i, net in enumerate(data.get("nets", [])):
        path = f"/nets/{i}"
        if isinstance(net, dict):
            _fields(net, path, ("name", "pins"))
            _text(net["name"], f"{path}/name")
            name = net["name"].upper()
            if name.startswith(("N$", "VCC_PWR", "GND_GND")) or (stm32 and name.startswith(("3V3_PWR", "5V_PWR"))):
                raise ValueError(f"{path}/name: 保留的自动网络名 {name}")
            _claim(names, name, f"{path}/name", "网络名")
            net = net["pins"]
            path += "/pins"
        if not isinstance(net, list) or len(net) < 2:
            raise ValueError(f"{path}: 网络至少需要两个端点")
        if not stm32:
            for j, ep in enumerate(net):
                if ep in tuple(POWER['vccTargets']):
                    raise ValueError(f"{path}/{j}: 显式多电压仅支持 STM32 清单，请使用 VCC 或 GND")
        rails = [vcc if ep == "VCC" else ep for ep in net if ep in _RAILS]
        if len(rails) > 1:
            reason = f"供电端点 {'、'.join(rails)} 短接" if len(set(rails)) > 1 else "重复电源端点"
            raise ValueError(f"{path}: {reason}")
        for j, ep in enumerate(net):
            if ep not in _RAILS:
                connect(ep, f"{path}/{j}", rails[0] if rails else None)
    for field, rail in (("power_pins", vcc), ("ground_pins", "GND")):
        for i, ep in enumerate(data.get(field, [])):
            connect(ep, f"/{field}/{i}", rail)


def validate_v2(data, directory):
    arrays = ("modules", "components", "nets", "power_pins", "ground_pins", "peripherals")
    _fields(data, "", ("schemaVersion", "name"), ("mcu", "layout", "vccRail", *arrays))
    _layout(data)
    _filename(data["name"], "/name")
    for field in arrays:
        if field in data and not isinstance(data[field], list):
            raise ValueError(f"/{field}: 必须是数组")

    refs, used = {}, {}
    profile = None
    if "mcu" in data:
        profile = _system(data, directory, refs, used)
    elif data.get("modules"):
        raise ValueError("/modules: 按键和灯组需要声明 /mcu")
    elif not data.get("components"):
        raise ValueError("/components: 未声明 /mcu 时至少需要一个器件")
    stm32 = is_arm(data)
    if 'vccRail' in data:
        if not stm32:
            raise ValueError('/vccRail: 仅支持 STM32 清单')
        _choice(data['vccRail'], '/vccRail', tuple(POWER['vccTargets']))
    for i, item in enumerate(data.get("components", [])):
        _component(item, f"/components/{i}", refs, reserve_sys=stm32)
    _networks(data, refs, used, profile)
    if data.get('peripherals'):
        from .signals import CircuitMap
        CircuitMap(data)
