"""从已生成的 .topo 里读出设备名、机型、console 端口。

下发阶段唯一的输入就是 .topo —— 它既是交付物，也是设备清单的真源。
不从 planning.json 读，是为了保证"灌配置的那台设备"和"工程里那台设备"
永远是同一个。
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from ..lib.models import MODELS

# eNSP 在 XML 声明里写 encoding="UNICODE"，这不是合法编码名。
# 标准解析器读到会直接抛 LookupError —— 必须先改成实际编码再解析。
_ENC_DECL = re.compile(r'encoding="[^"]*"')


@dataclass(frozen=True)
class TopoEntry:
    name: str
    model: str
    com_port: int
    dev_id: str
    settings: str = field(default='', repr=False, compare=False)

    @property
    def reachable(self) -> bool:
        """com_port 为 0 的设备（PC/Server/Cloud）没有 console，跳过。"""
        return self.com_port > 0


def read_topo(path: str) -> list[TopoEntry]:
    text = Path(path).read_text(encoding="utf-8")
    text = _ENC_DECL.sub('encoding="utf-8"', text, count=1)
    root = ET.fromstring(text)
    out: list[TopoEntry] = []
    for dev in root.iter("dev"):
        out.append(TopoEntry(
            name=dev.get("name", ""),
            model=dev.get("model", ""),
            com_port=int(dev.get("com_port", "0") or 0),
            dev_id=dev.get("id", ""),
            settings=dev.get('settings', '') if dev.get('model') == 'STA' else '',
        ))
    return out


def reachable_devices(path: str) -> list[TopoEntry]:
    return [d for d in read_topo(path) if d.reachable]


def checked_devices(path: str) -> list[TopoEntry]:
    """下发前整批检查映射。验收则按用例记录缺失、重复的设备。"""
    entries = []
    names = set()
    ports = {}
    for d in read_topo(path):
        if not 0 <= d.com_port <= 65535:
            raise ValueError(f"{d.name} 控制台端口超出范围：{d.com_port}")
        if not d.reachable:
            spec = MODELS.get(d.model)
            if spec and spec.console and spec.category != 'ap':
                raise ValueError(f'{d.name} 缺少控制台端口 com_port')
            continue
        if not d.name.strip() or d.name.casefold() in names:
            raise ValueError(f"控制台设备名称为空或重复：{d.name!r}")
        if d.com_port in ports:
            raise ValueError(f"{ports[d.com_port]} 和 {d.name} 共用控制台端口 {d.com_port}")
        names.add(d.name.casefold())
        ports[d.com_port] = d.name
        entries.append(d)
    return entries
