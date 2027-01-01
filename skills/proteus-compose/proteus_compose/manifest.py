"""Static validation of Proteus Compose manifests. No Proteus or HEX required."""

import json
from pathlib import Path

from .manifest_common import _MCU_FIELDS, _filename, _layout, _mcu_settings, _modules
from .manifest_common import (  # noqa: F401 - historical imports
    _COMMON, _CONTROL, _DEVICE, _RESISTANCE, _UNSAFE, _firmware, _positive,
)
from .validation import child as _child  # noqa: F401 - historical import
from .validation import choice as _choice
from .validation import fields as _fields
from .validation import unpack as _unpack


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
        from .manifest_v3 import validate_v3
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
