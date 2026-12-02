"""planning.json 读取。"""

from __future__ import annotations

import json
from pathlib import Path

from .model import Planning, SpecError


def load(path: str | Path) -> Planning:
    p = Path(path)
    if not p.exists():
        raise SpecError(f"找不到规划文件：{p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SpecError(f"{p} 不是合法 JSON：第 {e.lineno} 行第 {e.colno} 列，{e.msg}") from e
    return Planning.parse(data)


def loads(text: str) -> Planning:
    return Planning.parse(json.loads(text))
