"""从已生成的 .topo 里读出设备名、机型、console 端口。

下发阶段唯一的输入就是 .topo —— 它既是交付物，也是设备清单的真源。
不从 planning.json 读，是为了保证"灌配置的那台设备"和"工程里那台设备"
永远是同一个。
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

# eNSP 在 XML 声明里写 encoding="UNICODE"，这不是合法编码名。
# 标准解析器读到会直接抛 LookupError —— 必须先改成实际编码再解析。
_ENC_DECL = re.compile(r'encoding="[^"]*"')


@dataclass(frozen=True)
class TopoEntry:
    name: str
    model: str
    com_port: int
    dev_id: str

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
        ))
    return out


def reachable_devices(path: str) -> list[TopoEntry]:
    return [d for d in read_topo(path) if d.reachable]
