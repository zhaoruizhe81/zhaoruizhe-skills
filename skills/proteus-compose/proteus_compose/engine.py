"""数字仿真的采集边界。场景、断言、复判均不依赖后端命令语法。"""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar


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


Plan = TypeVar('Plan', contravariant=True)
Capture = TypeVar('Capture', covariant=True)


class Engine(Protocol[Plan, Capture]):
    capabilities: dict

    def identify(self, executable: Path | None) -> dict: ...

    def calibrate(self, out: Path) -> dict: ...

    def capture(self, plan: Plan, out: Path, detail: dict) -> Capture:
        """8051 返回整口波形与动作记录，Cortex-M3 返回按虚拟时间排序的事件。"""
        ...
