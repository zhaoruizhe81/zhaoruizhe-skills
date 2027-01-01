"""Static validation of Proteus Compose manifests. No Proteus or HEX required."""

import json
import re
from pathlib import Path


_RESISTANCE = {"keys": "pullOhm", "led_bar": "resistanceOhm"}
_COMMON = ("id", "type", "target", "port", "start", "count", "active")
_MCU_FIELDS = ("ref", "device", "clockHz", "minimalSystem", "firmware")
_CONTROL = re.compile(r'[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]')
_UNSAFE = re.compile(r'[<>:"/\\|?*{}]')
_DEVICE = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]")


def _child(path, key):
    return path + "/" + key.replace("~", "~0").replace("/", "~1")


def _unpack(value, path=""):
    # object_pairs_hook keeps objects distinct from arrays until their paths are known.
    if isinstance(value, tuple):
        result = {}
        for key, item in value:
            field = _child(path, key)
            if key in result:
                raise ValueError(f"{field}: 重复 JSON 键")
            result[key] = _unpack(item, field)
        return result
    if isinstance(value, list):
        return [_unpack(item, f"{path}/{i}") for i, item in enumerate(value)]
    return value


def _fields(obj, path, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError(f"{path or '/'}: 必须是对象")
    for key in obj:
        if key not in required and key not in optional:
            raise ValueError(f"{_child(path, key)}: 未知字段")
    for key in required:
        if key not in obj:
            raise ValueError(f"{path}/{key}: 缺少必填字段")


def _choice(value, path, options):
    if not isinstance(value, str) or value not in options:
        raise ValueError(f"{path}: 仅支持 {', '.join(options)}")


def _positive(value, path):
    if type(value) is not int or value <= 0:
        raise ValueError(f"{path}: 必须是正整数")


def _layout(data):
    layout = data.get("layout", {})
    _fields(layout, "/layout", (), ("stubLengthGrids",))
    if "stubLengthGrids" in layout:
        length = layout["stubLengthGrids"]
        if type(length) not in (int, float) or not 1 <= length <= 16 or length * 2 % 1:
            raise ValueError("/layout/stubLengthGrids: 须为 1 至 16 格，以半格为步长")


def _filename(value, path):
    if (not isinstance(value, str) or not value or value != value.strip()
            or value.endswith(".") or _CONTROL.search(value) or _UNSAFE.search(value)
            or _DEVICE.fullmatch(value.split(".", 1)[0].rstrip(" ").upper())):
        raise ValueError(f"{path}: 文件名为空、含非法字符或使用了保留名")


def _firmware(value, directory, extensions=(".hex",)):
    field = "/mcu/firmware"
    if not isinstance(value, str):
        raise ValueError(f"{field}: 必须是相对路径字符串")
    parts = value.split("/")
    for part in parts:
        _filename(part, field)
    filename = parts[-1].lower()
    if not any(len(filename) > len(ext) and filename.endswith(ext) for ext in extensions):
        raise ValueError(f"{field}: 必须指定 {'、'.join(extensions)} 文件")
    # Follow existing links, but allow the firmware or its directory to be absent.
    try:
        root = directory.resolve()
        target = root.joinpath(*parts).resolve()
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"{field}: 路径解析失败 ({exc})") from exc
    if not target.is_relative_to(root):
        raise ValueError(f"{field}: 路径超出清单目录")


def _mcu_settings(mcu, directory):
    _choice(mcu["device"], "/mcu/device", ("AT89C51",))
    _positive(mcu["clockHz"], "/mcu/clockHz")
    if mcu["minimalSystem"] is not True:
        raise ValueError("/mcu/minimalSystem: 必须为 true")
    _firmware(mcu["firmware"], directory)


def _modules(modules, *, target="U1", ports=("P0", "P1", "P2", "P3")):
    if not isinstance(modules, list) or not 1 <= len(modules) <= 2:
        raise ValueError("/modules: 必须是包含一至两组模块的数组")
    ids, kinds, pins = {}, {}, {}
    for i, module in enumerate(modules):
        path = f"/modules/{i}"
        if not isinstance(module, dict):
            raise ValueError(f"{path}: 必须是对象")
        kind = module.get("type")
        _choice(kind, f"{path}/type", _RESISTANCE)
        resistance = _RESISTANCE[kind]
        _fields(module, path, (*_COMMON, resistance))
        ident = module["id"]
        if not isinstance(ident, str) or not ident.strip() or _CONTROL.search(ident):
            raise ValueError(f"{path}/id: 必须是无控制字符的非空字符串")
        if ident in ids:
            raise ValueError(f"{path}/id: 模块 ID {ident!r} 与 {ids[ident]}/id 重复")
        if kind in kinds:
            raise ValueError(f"{path}/type: {kind} 仅允许一组，已在 {kinds[kind]}/type 声明")
        ids[ident] = kinds[kind] = path
        _choice(module["target"], f"{path}/target", (target,))
        _choice(module["active"], f"{path}/active", ("low", "high"))
        _positive(module[resistance], f"{path}/{resistance}")
        port, start, count = module["port"], module["start"], module["count"]
        _choice(port, f"{path}/port", ports)
        if type(start) is not int or not 0 <= start <= 7:
            raise ValueError(f"{path}/start: 必须是 0 到 7 的整数")
        _positive(count, f"{path}/count")
        if start + count > 8:
            raise ValueError(f"{path}/count: {port}.8 越界，起始位 {start} 最多可用 {8 - start} 位")
        for bit in range(start, start + count):
            pin = f"{target}.{port}.{bit}"
            if pin in pins:
                raise ValueError(f"{path}/port: {ident!r} 与 {pins[pin]} 重复占用 {pin}")
            pins[pin] = f"{path}/port ({ident!r})"
    return pins


def load_manifest(path: Path) -> dict:
    """Read a UTF-8 manifest, validate it and return its original field values."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=tuple)
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f"/: 读取 JSON 清单失败 ({exc})") from exc
    try:
        data = _unpack(raw)
    except RecursionError as exc:
        raise ValueError("/: JSON 嵌套过深") from exc
    if not isinstance(data, dict):
        raise ValueError("/: 必须是对象")
    version = data.get("schemaVersion")
    if type(version) is int and version == 3:
        from .multi import validate_v3
        validate_v3(data, path.parent)
        return data
    if type(version) is not int or version not in (1, 2):
        raise ValueError("/schemaVersion: 仅支持整数版本 1、2 或 3")
    if version == 2:
        from .manifest_v2 import validate_v2
        validate_v2(data, path.parent)
        return data

    _fields(data, "", ("schemaVersion", "name", "mcu", "modules"), ("layout",))
    _layout(data)
    _filename(data["name"], "/name")
    mcu = data["mcu"]
    _fields(mcu, "/mcu", _MCU_FIELDS)
    _choice(mcu["ref"], "/mcu/ref", ("U1",))
    _mcu_settings(mcu, path.parent)
    _modules(data["modules"])
    return data
