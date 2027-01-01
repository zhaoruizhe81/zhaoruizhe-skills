"""Multi-node manifest entry points, including the historical v3 validation exports."""
from __future__ import annotations

import json
from pathlib import Path

from .manifest import load_manifest as _load_any
from .manifest_v3 import connections as connections, validate_v3 as validate_v3
from .manifest_v3 import (  # noqa: F401 - historical imports
    _ARRAYS, _MCU, _alias, _child, _fields, _filename, _layout, _node,
    arm_device, canonical_pin, is_f401, v2,
)


def is_v3(path):
    try:
        doc = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, RecursionError):
        return False  # Preserve legacy diagnostics on unreadable manifests.
    return isinstance(doc, dict) and type(doc.get('schemaVersion')) is int and doc['schemaVersion'] == 3


def load_manifest(path):
    data = _load_any(path)
    if data['schemaVersion'] != 3:
        raise ValueError('/schemaVersion: 需要多节点 v3 清单')
    return data
