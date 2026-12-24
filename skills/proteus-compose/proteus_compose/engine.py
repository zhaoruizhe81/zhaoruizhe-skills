"""数字仿真的采集边界。场景、断言、复判均不依赖后端命令语法。"""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class Incomplete(Exception):
    """引擎或原始证据不足以作判断。"""


def require(condition, message):
    if not condition:
        raise Incomplete(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


@dataclass(frozen=True)
class RunPlan:
    binary: bytes
    image: dict[int, int]
    starts: set[int]
    ports: dict[str, str]
    duration_ms: int
    actions: list[dict]
    drives: list[dict]
    matrix: dict | None = None


class Engine(Protocol):
    capabilities: dict

    def identify(self, executable: Path | None) -> dict: ...

    def calibrate(self, out: Path) -> dict: ...

    def capture(self, plan: RunPlan, out: Path, detail: dict) -> dict:
        """返回 endUs、signals 整口波形、actions 实测输入、reads 和 readWindows。"""
        ...
