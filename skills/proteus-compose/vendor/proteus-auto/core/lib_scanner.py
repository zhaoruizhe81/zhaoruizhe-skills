# -*- coding: utf-8 -*-
"""Proteus 本地 .LIB 元件库全自动几何与引脚动态提取器。

合规说明：
- 本模块仅在用户本机运行时以只读方式解析已合法安装的 Proteus `.LIB` 索引与几何块，
  绝不修改、复制或向代码仓库分发任何受版权保护的官方 `.LIB` 文件。
- 网格换算基准：254000 内部单位 = 100 thou = 0.1 inch = 1.0 标准网格。
"""

from __future__ import annotations

import json
import math
import os
import re
import struct
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

GRID_UNIT = 254000.0  # 100 thou = 1 标准网格

# F401 的 12 个器件共用 92 槽符号，槽内原始编号不能用于查脚。
F401_PACKAGES = {
    f"STM32F401{series}{density}": package
    for series, package in (("C", "QFN50P700X700X60-49"), ("R", "SQFP64-10X10"), ("V", "SQFP100-14X14"))
    for density in "BCDE"
}
# C8 的库默认属性为 QFN，工程使用的 STM32F103C8T6 则为 LQFP48。
# L293D 的原始符号混用了两个封装的编号，OUT2 和 VS 都写作 8。
DEFAULT_PACKAGES = {"STM32F103C8": "QFP50P900X900X160-48", "L293D": "DIL16", **F401_PACKAGES}
EXPLICIT_POWER_PINS = {
    "BLUEPILL": {"VBAT": 14},
    "OLED12864I2C": {"VCC": 14, "GND": 14},
    "MOTOR-PWMSERVO": {"VCC": 10, "GND": 10},
    "L293D": {"VS": 110, "VSS": 110, "GND": 6},
    **{device: {"VBAT": 14, "VDDA": 14} for device in F401_PACKAGES},
}


def static_device_records(blob: bytes) -> tuple[bytes, list[tuple[bytes, str, str]], bytes]:
    """解码 8.17 静态 DEVICE，返回头及图形帧、逐槽 PIN 记录和带长度的属性区。"""
    if len(blob) < 28:
        raise ValueError("DEVICE 头截断")
    total, props, count, extra_frames, frame_len = struct.unpack_from("<IIHH4xI", blob)
    start = 16 + frame_len
    if (total != len(blob) or extra_frames or frame_len < 12 or not start <= props <= total - 4
            or struct.unpack_from("<I", blob, props)[0] != total - props - 4
            or not blob.startswith(b"{*DEVICE}", props + 4) or not blob.endswith(b"\0")):
        raise ValueError("静态 DEVICE 帧或属性区边界异常")

    # 图形帧之后紧跟 count 条 PIN，每条含 16 字节几何头及三个零结尾字符串。
    records = []
    pos = start
    for slot in range(count):
        sym = pos + 16
        sym_end = blob.find(b"\0", sym, props)
        name_end = blob.find(b"\0", sym_end + 1, props)
        number_end = blob.find(b"\0", name_end + 1, props)
        if (not blob.startswith(b"$PIN", sym) or sym_end < 0
                or name_end <= sym_end + 1 or number_end <= name_end):
            raise ValueError(f"DEVICE PIN 槽位 {slot} 异常 @ {pos}")
        name = blob[sym_end + 1:name_end].decode("latin1")
        number = blob[name_end + 1:number_end].decode("latin1")
        records.append((blob[pos:sym_end + 1], name, number))
        pos = number_end + 1
    if pos != props:
        raise ValueError(f"DEVICE PIN 表结束于 {pos}，属性区位于 {props}")
    return blob[:start], records, blob[props:]


def discover_proteus_home() -> Path:
    """自动探测本机安装的 Proteus 8 根目录（支持环境变量 PROTEUS_HOME 或常见安装路径）。"""
    env_home = os.environ.get("PROTEUS_HOME")
    candidates: List[Path] = []
    if env_home:
        candidates.append(Path(env_home))
    for drive in ("C:", "D:", "E:", "F:"):
        candidates.extend(
            [
                Path(f"{drive}/Proteus 8 Professional"),
                Path(f"{drive}/Program Files (x86)/Labcenter Electronics/Proteus 8 Professional"),
                Path(f"{drive}/Program Files/Labcenter Electronics/Proteus 8 Professional"),
            ]
        )
    for c in candidates:
        if (c / "DATA" / "LIBRARY").is_dir():
            return c
    return candidates[0]


DEFAULT_LIB_DIR = str(discover_proteus_home() / "DATA" / "LIBRARY")

# 方向到单位向量的映射
DIR_VECTORS: Dict[str, Tuple[int, int]] = {
    "L": (-1, 0),
    "R": (1, 0),
    "U": (0, 1),
    "D": (0, -1),
}

PIN_TYPE_NAMES: Dict[int, str] = {
    0: "PASSIVE",
    1: "INPUT",
    2: "OUTPUT",
    3: "BIDIR",
    4: "TRISTATE",
    5: "OPEN_COLLECTOR",
    6: "OPEN_EMITTER",
    7: "POWER",
}


def _round_grid(val: float) -> float:
    """将网格坐标规整到小数点后 3 位，消除浮点尾差。"""
    r = round(val, 3)
    return 0.0 if abs(r) < 1e-6 else r


def transform_pin_direction(angle_tenth_deg: int, mirror: int) -> Tuple[str, Tuple[float, float]]:
    """根据 Proteus 引脚记录中的角度（0.1 度单位）和镜像位，计算引脚外伸方向。

    Proteus 默认引脚符号（如 $PINDEFAULT）从 (0, 0) 朝左延伸至 (-L, 0)，
    因此基础外伸方向向量为 (-1, 0)。
    变换顺序：先执行镜像（bit0=X 镜像，bit1=Y 镜像），再逆时针旋转 angle_tenth_deg / 10 度。
    """
    vx, vy = -1.0, 0.0
    if mirror & 1:
        vx = -vx
    if mirror & 2:
        vy = -vy
    rad = math.radians(angle_tenth_deg / 10.0)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    rx = vx * cos_a - vy * sin_a
    ry = vx * sin_a + vy * cos_a

    # 归一化到四个正交主方向
    if abs(rx) >= abs(ry):
        return ("R", (1.0, 0.0)) if rx > 0 else ("L", (-1.0, 0.0))
    return ("U", (0.0, 1.0)) if ry > 0 else ("D", (0.0, -1.0))


@dataclass
class PinInfo:
    """单个引脚的精确几何与电气属性。"""

    name: str
    number: str
    pin_type: int
    pin_type_name: str
    hidden: bool
    root_xy: Tuple[float, float]
    direction: str  # 'L' | 'R' | 'U' | 'D'
    pin_symbol: str
    length: float
    tip_xy: Tuple[float, float]


@dataclass
class DeviceFootprint:
    """单个器件/激励源/终端的完整网格几何与引脚信息。"""

    name: str
    library: str
    prefix: str
    kind: str  # 'component' | 'generator' | 'terminal'
    bbox: Tuple[float, float, float, float]  # (min_x, min_y, max_x, max_y)
    pins: List[PinInfo] = field(default_factory=list)
    hidden_power_pins: Dict[str, str] = field(default_factory=dict)
    elements: int = 1
    subpart_pins: Dict[str, Dict[str, str]] = field(default_factory=dict)
    description: str = ""
    pinout_name: str = ""
    package: Optional[str] = None
    package_pins: dict[str, tuple[str, ...]] = field(default_factory=dict)
    unavailable_pins: set[str] = field(default_factory=set)
    nc_pads: tuple[str, ...] = ()  # 封装中没有符号槽位的 NC 焊盘，如 F401C 的 49

    def visible_pins(self) -> List[PinInfo]:
        """排除隐藏供电和当前封装未引出的符号脚。"""
        return [p for p in self.pins if not p.hidden]

    def is_f401_placeholder(self, name: str) -> bool:
        """仅已核对的 F401 封装中 *PINOUT 明确为 * 的槽位可作无源占位。"""
        return (self.package is not None and self.package == F401_PACKAGES.get(self.name.upper())
                and name in self.unavailable_pins and name not in self.package_pins)

    def get_pin(self, key: str, part: str = "A") -> PinInfo:
        """按引脚名、引脚号或通用别名检索引脚。"""
        raw = str(key).strip()
        upper = raw.upper()
        pins = self.pins
        if self.unavailable_pins:
            pins = [p for p in pins if p.name not in self.unavailable_pins]

        # 1. 精确匹配引脚名（含 $Q$ 等低有效写法）
        for p in pins:
            if p.name.upper() == upper:
                return p

        # 2. 去掉低有效斜杠或美元符号后匹配（如 /Q -> $Q$, /CLR -> MR/R, /LOAD -> LOAD）
        norm = upper.lstrip("/~").replace("$", "")
        for p in pins:
            pnorm = p.name.upper().lstrip("/~").replace("$", "")
            if pnorm == norm:
                return p

        # 同一电源符号可对应多个焊盘，选包后只认封装表中的编号。
        if self.package is not None:
            for p in pins:
                if raw in self.package_pins[p.name]:
                    return p
            raise KeyError(f"器件 {self.name} 封装 {self.package} 未引出引脚 '{key}'")

        # 3. 匹配多子件编号或默认引脚号
        part_map = self.subpart_pins.get(part.upper(), {})
        for pname, pnum in part_map.items():
            if str(pnum) == raw:
                for p in self.pins:
                    if p.name.upper() == pname.upper():
                        return p
        for p in self.pins:
            if p.number and str(p.number) == raw:
                return p

        raise KeyError(f"器件 {self.name} 未找到引脚 '{key}'，可用引脚: {[p.name for p in self.pins]}")

    def to_dict(self) -> dict:
        """序列化为标准字典，便于缓存与审查。"""
        d = asdict(self)
        d["bbox"] = list(self.bbox)
        d["package_pins"] = {name: list(numbers) for name, numbers in self.package_pins.items()}
        d["unavailable_pins"] = sorted(self.unavailable_pins)
        d["nc_pads"] = list(self.nc_pads)
        for p in d["pins"]:
            p["root_xy"] = list(p["root_xy"])
            p["tip_xy"] = list(p["tip_xy"])
        return d


class ProteusLibScanner:
    """Proteus 本地 `.LIB` 元件库与符号库动态只读扫描器。"""

    def __init__(self, lib_dir: str = DEFAULT_LIB_DIR) -> None:
        self.lib_dir = Path(lib_dir)
        if not self.lib_dir.is_dir():
            raise FileNotFoundError(f"Proteus 元件库目录不存在: {self.lib_dir}")

        self._symbol_cache: Dict[str, Tuple[bytes, int]] = {}
        self._pin_lengths: Dict[str, float] = {}
        self._dev_lib_indexes: Dict[str, Dict[str, int]] = {}
        self._dev_lib_bytes: Dict[str, bytes] = {}
        self._name_to_lib: Dict[str, str] = {}
        self._footprint_cache: Dict[Tuple[str, Optional[str]], DeviceFootprint] = {}

        # 首先解析 SYSTEM.LIB，动态获取所有引脚符号的实际长度及内置终端/激励源几何
        self._load_system_symbols()
        # 快速索引全部 DEVICE LIBRARY 目录项（仅读头部索引表，耗时 < 20ms）
        self._index_all_device_libraries()

    # ------------------------------------------------------------------
    # SYMBOL LIBRARY (SYSTEM.LIB) 解析
    # ------------------------------------------------------------------
    def _load_system_symbols(self) -> None:
        sys_lib = self.lib_dir / "SYSTEM.LIB"
        if not sys_lib.is_file():
            return
        data = sys_lib.read_bytes()
        if not data.startswith(b"SYMBOL LIBRARY"):
            return

        # SYMBOL LIBRARY 索引条目每条 80 字节，从偏移 80 起排列
        max_slots = min(len(data) // 80, 1000)
        for i in range(1, max_slots):
            off = i * 80
            rec = data[off : off + 80]
            if rec[0] == 0:
                continue
            # 有效符号名以 $ 或 ASCII 字母数字开头
            if not (rec[0] == 0x24 or 48 <= rec[0] <= 122):
                continue
            raw_name = rec[:64].split(b"\x00", 1)[0]
            try:
                name = raw_name.decode("ascii")
            except UnicodeDecodeError:
                continue
            f_off = struct.unpack_from("<I", rec, 64)[0]
            if 0 < f_off < len(data) - 12:
                self._symbol_cache[name] = (data, f_off)

        # 动态提取所有 $PIN* 符号的引脚长度（从 $MKRNODE 相对 $MKRORIGIN 的距离获得）
        for sym_name in self._symbol_cache:
            if sym_name.startswith("$PIN"):
                markers, _ = self._parse_symbol_primitives(sym_name)
                if "$MKRNODE" in markers:
                    nx, ny = markers["$MKRNODE"]
                    length = _round_grid(math.hypot(nx, ny))
                    self._pin_lengths[sym_name] = length

    def _parse_symbol_primitives(
        self, sym_name: str
    ) -> Tuple[Dict[str, Tuple[float, float]], Optional[Tuple[float, float, float, float]]]:
        """解析 SYMBOL LIBRARY 中单个符号的标记点 ($MKR*) 与图形包围盒。"""
        if sym_name not in self._symbol_cache:
            return {}, None
        data, off = self._symbol_cache[sym_name]
        blen, nprims, _ = struct.unpack_from("<III", data, off)
        blob = data[off : off + blen]
        return self._extract_primitives_info(blob, start_off=12, nprims=nprims)

    @staticmethod
    def _extract_primitives_info(
        blob: bytes, start_off: int, nprims: int
    ) -> Tuple[Dict[str, Tuple[float, float]], Optional[Tuple[float, float, float, float]]]:
        """通用解析 Proteus 图形图元序列，返回所有 Marker 坐标与本体几何包围盒。"""
        pos = start_off
        markers: Dict[str, Tuple[float, float]] = {}
        xs: List[float] = []
        ys: List[float] = []

        for _ in range(nprims):
            if pos + 8 > len(blob):
                break
            plen, _inner = struct.unpack_from("<II", blob, pos)
            if plen < 10 or pos + plen > len(blob):
                break
            rec = blob[pos : pos + plen]
            ptype = rec[8]

            if ptype == 6:
                # Marker 记录：8:ptype(1) 9:flag(1) 10..15:pad 16:x(4) 20:y(4) 24:ang(2) 26:mir(2) 28:name\0
                if len(rec) >= 32:
                    mx, my = struct.unpack_from("<ii", rec, 16)
                    mname = rec[28:].split(b"\x00", 1)[0].decode("latin1", errors="ignore")
                    if mname.startswith("$MKR"):
                        markers[mname] = (_round_grid(mx / GRID_UNIT), _round_grid(my / GRID_UNIT))
            else:
                sn_end = rec.find(b"\x00", 34)
                if sn_end != -1:
                    payload = rec[sn_end + 1 :]
                    if ptype == 0 and len(payload) >= 16:
                        # LINE: x1, y1, x2, y2
                        x1, y1, x2, y2 = struct.unpack_from("<iiii", payload, 0)
                        xs.extend([x1 / GRID_UNIT, x2 / GRID_UNIT])
                        ys.extend([y1 / GRID_UNIT, y2 / GRID_UNIT])
                    elif ptype == 1 and len(payload) >= 20:
                        # BOX: x, y, unk, w, h
                        x, y, _u, w, h = struct.unpack_from("<iiiii", payload, 0)
                        xs.extend([x / GRID_UNIT, (x + w) / GRID_UNIT])
                        ys.extend([y / GRID_UNIT, (y + h) / GRID_UNIT])
                    elif ptype == 2 and len(payload) >= 12:
                        # CIRCLE: cx, cy, r
                        cx, cy, r = struct.unpack_from("<iii", payload, 0)
                        xs.extend([(cx - r) / GRID_UNIT, (cx + r) / GRID_UNIT])
                        ys.extend([(cy - r) / GRID_UNIT, (cy + r) / GRID_UNIT])
                    elif ptype == 3 and len(payload) >= 16:
                        # ARC: x1, y1, x2, y2
                        x1, y1, x2, y2 = struct.unpack_from("<iiii", payload, 0)
                        xs.extend([x1 / GRID_UNIT, x2 / GRID_UNIT])
                        ys.extend([y1 / GRID_UNIT, y2 / GRID_UNIT])
                    elif ptype == 7 and len(payload) >= 20:
                        # PATH: npts, min_x, min_y, max_x, max_y
                        _npts, x1, y1, x2, y2 = struct.unpack_from("<iiiii", payload, 0)
                        xs.extend([x1 / GRID_UNIT, x2 / GRID_UNIT])
                        ys.extend([y1 / GRID_UNIT, y2 / GRID_UNIT])

            pos += plen

        bbox = None
        if xs and ys:
            bbox = (
                _round_grid(min(xs)),
                _round_grid(min(ys)),
                _round_grid(max(xs)),
                _round_grid(max(ys)),
            )
        return markers, bbox

    # ------------------------------------------------------------------
    # DEVICE LIBRARY (*.LIB) 索引与解析
    # ------------------------------------------------------------------
    def _index_all_device_libraries(self) -> None:
        # 优先索引常用库，保证同名器件优先匹配标准数字/显示/交互库
        priority = ["74LS.LIB", "ACTIVE.LIB", "DISPLAY.LIB", "TTL.LIB", "CMOS.LIB", "DEVICE.LIB"]
        all_libs = sorted(p.name for p in self.lib_dir.glob("*.LIB"))
        ordered = [n for n in priority if n in all_libs] + [n for n in all_libs if n not in priority]

        for lib_name in ordered:
            path = self.lib_dir / lib_name
            try:
                with open(path, "rb") as f:
                    hdr = f.read(32)
                    if not hdr.startswith(b"DEVICE LIBRARY"):
                        continue
                    _ver, cap, _count, _unk = struct.unpack_from("<IIII", hdr, 16)
                    idx_buf = f.read(cap * 80)
            except OSError:
                continue

            entries: Dict[str, int] = {}
            for i in range(cap):
                rec = idx_buf[i * 80 : (i + 1) * 80]
                if len(rec) < 80 or rec[0] == 0:
                    continue
                name = rec[:64].split(b"\x00", 1)[0].decode("latin1", errors="ignore")
                f_off = struct.unpack_from("<I", rec, 64)[0]
                entries[name] = f_off
                up = name.upper()
                if up not in self._name_to_lib:
                    self._name_to_lib[up] = lib_name
            self._dev_lib_indexes[lib_name] = entries

    def _get_lib_bytes(self, lib_name: str) -> bytes:
        if lib_name not in self._dev_lib_bytes:
            self._dev_lib_bytes[lib_name] = (self.lib_dir / lib_name).read_bytes()
        return self._dev_lib_bytes[lib_name]

    def get_pin_length(self, pin_symbol: str) -> float:
        """获取指定引脚符号的网格长度（动态读取自 SYSTEM.LIB）。"""
        return self._pin_lengths.get(pin_symbol, 2.0)

    def scan_device(self, device_name: str, package: Optional[str] = None) -> DeviceFootprint:
        """按封装名选取内嵌 *PINOUT。省略时按型号查默认封装，其余沿用符号或多子件编号。"""
        key = device_name.strip().upper()
        package = DEFAULT_PACKAGES.get(key) if package is None else package.strip().upper()
        cache_key = (key, package)
        if cache_key in self._footprint_cache:
            return self._footprint_cache[cache_key]

        # 特殊内建终端与数字时钟激励源（来自 SYSTEM.LIB）
        if key in ("POWER", "VCC", "+5V"):
            fp = self._build_terminal_footprint("POWER", "$TERPOWER", "POWER", "D")
        elif key in ("GROUND", "GND"):
            fp = self._build_terminal_footprint("GROUND", "$TERGROUND", "GROUND", "U")
        elif key == "DCLOCK":
            fp = self._build_dclock_footprint()
        else:
            lib_name = self._name_to_lib.get(key)
            if not lib_name:
                raise KeyError(f"在 {self.lib_dir} 中未找到器件 '{device_name}'")
            entries = self._dev_lib_indexes[lib_name]
            real_name = next(k for k in entries if k.upper() == key)
            data = self._get_lib_bytes(lib_name)
            fp = self._parse_device_entry(real_name, lib_name, data, entries[real_name], entries, package)

        if package is not None and fp.package is None:
            raise ValueError(f"{key} 不支持封装 {package!r}")
        self._footprint_cache[cache_key] = fp
        return fp

    def _build_terminal_footprint(
        self, name: str, sym_name: str, prefix: str, default_dir: str
    ) -> DeviceFootprint:
        """从 SYSTEM.LIB 动态构建 POWER / GROUND 终端的几何信息。"""
        markers, bbox = self._parse_symbol_primitives(sym_name)
        node_xy = markers.get("$MKRNODE", (0.0, -1.0 if name == "POWER" else 1.0))
        if bbox is None:
            bbox = (-0.5, -1.0, 0.5, 1.0)
        pin = PinInfo(
            name=name,
            number="1",
            pin_type=7,
            pin_type_name="POWER",
            hidden=False,
            root_xy=(0.0, 0.0),
            direction=default_dir,
            pin_symbol=sym_name,
            length=_round_grid(math.hypot(node_xy[0], node_xy[1])),
            tip_xy=node_xy,
        )
        return DeviceFootprint(
            name=name,
            library="SYSTEM.LIB",
            prefix=prefix,
            kind="terminal",
            bbox=bbox,
            pins=[pin],
            description=f"Proteus 内建终端 ({sym_name})",
        )

    def _build_dclock_footprint(self) -> DeviceFootprint:
        """从 SYSTEM.LIB ($DCLOCK0) 动态构建数字时钟激励源几何信息。"""
        markers, bbox = self._parse_symbol_primitives("$DCLOCK0")
        if bbox is None:
            bbox = (-1.5, 0.0, 1.9, 1.5)
        # 在 Proteus ISIS 中，Generator 的引脚啮合点位于原点 (0, 0)（或水平放置时向右出线）
        pin = PinInfo(
            name="OUT",
            number="1",
            pin_type=2,
            pin_type_name="OUTPUT",
            hidden=False,
            root_xy=(0.0, 0.0),
            direction="R",
            pin_symbol="$DCLOCK0",
            length=0.0,
            tip_xy=(0.0, 0.0),
        )
        return DeviceFootprint(
            name="DCLOCK",
            library="SYSTEM.LIB",
            prefix="CLK",
            kind="generator",
            bbox=bbox,
            pins=[pin],
            description="Digital Clock Generator ($DCLOCK0)",
        )

    def _parse_device_entry(
        self,
        real_name: str,
        lib_name: str,
        data: bytes,
        off: int,
        entries: Dict[str, int],
        package: Optional[str] = None,
    ) -> DeviceFootprint:
        total_len = struct.unpack_from("<I", data, off)[0]
        blob = data[off : off + total_len]

        # 解析第一帧本体图形包围盒与 $MKRORIGIN
        f0_len, nprims, _ = struct.unpack_from("<III", blob, 16)
        markers, bbox = self._extract_primitives_info(blob, start_off=28, nprims=nprims)
        ox, oy = markers.get("$MKRORIGIN", (0.0, 0.0))

        # 解析所有引脚记录：定位每个 $PIN*\0 字符串及其前 16 字节二进制头
        pins: List[PinInfo] = []
        hidden_power: Dict[str, str] = {}
        explicit_power = EXPLICIT_POWER_PINS.get(real_name.upper(), {})
        for m in re.finditer(rb"\$PIN[A-Z0-9_]*\x00", blob):
            p = m.start()
            if p < 16:
                continue
            ptype, pflag, _pad, x_nm, y_nm, ang, mir = struct.unpack_from("<BBHii hH", blob, p - 16)
            parts = blob[p : p + 128].split(b"\x00")
            if len(parts) < 3:
                continue
            sym = parts[0].decode("latin1", errors="ignore")
            pname = parts[1].decode("latin1", errors="ignore")
            pnum = parts[2].decode("latin1", errors="ignore")

            gx = _round_grid(x_nm / GRID_UNIT - ox)
            gy = _round_grid(y_nm / GRID_UNIT - oy)
            direction, (dx, dy) = transform_pin_direction(ang, mir)
            plen = self.get_pin_length(sym)
            tip_xy = (_round_grid(gx + dx * plen), _round_grid(gy + dy * plen))
            # 8.17 的可接线 POWER 脚按已核对的型号、标志和脚名识别。
            is_hidden = pflag == 0 or (ptype == 7 and explicit_power.get(pname) != pflag)

            pin_info = PinInfo(
                name=pname,
                number=pnum,
                pin_type=ptype,
                pin_type_name=PIN_TYPE_NAMES.get(ptype, f"TYPE_{ptype}"),
                hidden=is_hidden,
                root_xy=(gx, gy),
                direction=direction,
                pin_symbol=sym,
                length=plen,
                tip_xy=tip_xy,
            )
            pins.append(pin_info)
            if is_hidden and pname:
                hidden_power[pname] = pnum

        # 若图形 bbox 未能解出，则退化为由引脚根部外包计算
        if bbox is None:
            if pins:
                pxs = [p.root_xy[0] for p in pins]
                pys = [p.root_xy[1] for p in pins]
                bbox = (min(pxs), min(pys), max(pxs), max(pys))
            else:
                bbox = (-1.0, -1.0, 1.0, 1.0)
        else:
            bbox = (
                _round_grid(bbox[0] - ox),
                _round_grid(bbox[1] - oy),
                _round_grid(bbox[2] - ox),
                _round_grid(bbox[3] - oy),
            )

        # 解析尾部 {*DEVICE} 文本元数据
        prefix = "U"
        pinout_name = ""
        description = ""
        txt = ""
        txt_pos = blob.find(b"{*DEVICE}")
        if txt_pos != -1:
            txt = blob[txt_pos:].split(b"\x00", 1)[0].decode("latin1", errors="ignore")
            m_pre = re.search(r"^PREFIX=(.+)$", txt, re.M)
            if m_pre:
                prefix = m_pre.group(1).strip()
            m_po = re.search(r"^PINOUT=(.+)$", txt, re.M)
            if m_po:
                pinout_name = m_po.group(1).strip()
            m_desc = re.search(r"\{DESC=([^}]+)\}", txt)
            if m_desc:
                description = m_desc.group(1).strip()

        # 解析多子件 *PINOUT 块（存储为索引条目 "[<PINOUT_NAME>]"）
        elements = 1
        subpart_pins: Dict[str, Dict[str, str]] = {}
        if pinout_name:
            po_key = f"[{pinout_name}]"
            po_off = entries.get(po_key)
            if po_off is not None:
                po_len = struct.unpack_from("<I", data, po_off)[0]
                po_txt = data[po_off + 4 : po_off + 4 + po_len].split(b"\x00", 1)[0].decode(
                    "latin1", errors="ignore"
                )
                elements, subpart_pins, po_power = self._parse_pinout_text(po_txt)
                visible_power = {p.name for p in pins if p.pin_type == 7 and not p.hidden}
                for k, v in po_power.items():
                    if k not in visible_power:
                        hidden_power.setdefault(k, v)

        fp = DeviceFootprint(
            name=real_name,
            library=lib_name,
            prefix=prefix,
            kind="component",
            bbox=bbox,
            pins=pins,
            hidden_power_pins=hidden_power,
            elements=elements,
            subpart_pins=subpart_pins,
            description=description,
            pinout_name=pinout_name,
        )
        if package is not None:
            self._apply_package_pinout(fp, txt, package)
        return fp

    @staticmethod
    def _apply_package_pinout(fp: DeviceFootprint, txt: str, package: str) -> None:
        """将所选单元件封装应用到新解析的符号，保持 DSN 引脚槽位和几何不变。"""
        choices = []
        selected = False
        used = set()
        for line in txt.splitlines():
            # 8.17 同时存在 {PIN ...} 和只有右花括号的 PIN ...}。
            line = line.strip().removeprefix("{").removesuffix("}").strip()
            if line.startswith("*"):
                header = re.fullmatch(r"\*PINOUT\s+(\S+)", line, re.I)
                selected = False
                if header:
                    if header[1].upper() == package and package in choices:
                        raise ValueError(f"{fp.name} 封装 {package} 重复定义 *PINOUT")
                    choices.append(header[1].upper())
                    selected = choices[-1] == package
                continue
            if not selected:
                continue
            nc = re.fullmatch(r"NC\s*=\s*(.*)", line)
            if nc:
                pads = tuple(n.strip() for n in nc[1].split(","))
                for pad in pads:
                    if not pad.isalnum() or pad in used:
                        raise ValueError(f"{fp.name} 封装 {package} NC 焊盘无效或重复 {pad!r}")
                    used.add(pad)
                fp.nc_pads += pads
                continue
            row = re.fullmatch(
                r'(?:PIN|IP|OP|IO|BI|PS|OC|OE|TS|PP)\s+(?:"([^"]+)"|\(([^)]+)\)|([^\s="]+))\s*=\s*(.+)', line
            )
            if not row:
                continue
            name, value = row[1] or row[2] or row[3], row[4]
            if name in fp.package_pins or name in fp.unavailable_pins:
                raise ValueError(f"{fp.name} 封装 {package} 重复定义引脚 {name}")
            if value == "*":
                fp.unavailable_pins.add(name)
                continue
            numbers = tuple(n.strip() for n in value.split("/"))
            for number in numbers:
                if not number.isalnum() or number in used:
                    raise ValueError(f"{fp.name} 封装 {package} 引脚 {name} 编号无效或重复 {number!r}")
                used.add(number)
            fp.package_pins[name] = numbers

        if package not in choices:
            raise ValueError(f"{fp.name} 未找到封装 {package!r}，可用封装 {choices}")
        mismatch = {p.name for p in fp.pins} ^ (fp.package_pins.keys() | fp.unavailable_pins)
        if (mismatch or len(fp.pins) != len(fp.package_pins) + len(fp.unavailable_pins)
                or not fp.package_pins or fp.elements != 1):
            raise ValueError(f"{fp.name} 封装 {package} 与单元件符号引脚不符 {sorted(mismatch)}")

        fp.package = package
        fp.hidden_power_pins.clear()
        for pin in fp.pins:
            if pin.name in fp.unavailable_pins:
                # DSN 仍需输出该槽位的空导线指针，不将其当成供电脚。
                pin.hidden = True
                pin.number = ""
            else:
                pin.number = fp.package_pins[pin.name][0]
                if pin.hidden:
                    fp.hidden_power_pins[pin.name] = pin.number

    @staticmethod
    def _parse_pinout_text(
        po_txt: str,
    ) -> Tuple[int, Dict[str, Dict[str, str]], Dict[str, str]]:
        """解析 *PINOUT 文本块，提取子件数量、各子件引脚映射与隐藏供电脚。"""
        elements = 1
        m_el = re.search(r"^ELEMENTS=(\d+)", po_txt, re.M)
        if m_el:
            elements = int(m_el.group(1))

        part_labels = [chr(ord("A") + i) for i in range(elements)]
        subpart_pins: Dict[str, Dict[str, str]] = {lbl: {} for lbl in part_labels}
        power_pins: Dict[str, str] = {}

        for line in po_txt.splitlines():
            line = line.strip()
            if not line or "=" not in line:
                continue
            # 例如: PP (VCC) = 14 或 PP (GND) = 7
            m_pp = re.match(r"^PP\s*\(([^)]+)\)\s*=\s*(\S+)", line)
            if m_pp:
                power_pins[m_pp.group(1).strip()] = m_pp.group(2).strip()
                continue
            # 例如: IP D = 2,12 或 OP $Q$ = 6,8
            m_pin = re.match(r"^(?:IP|OP|IO|BI|PS|NC|OC|OE|TS)\s+(\S+)\s*=\s*(.+)$", line)
            if m_pin:
                pname = m_pin.group(1).strip()
                nums = [x.strip() for x in m_pin.group(2).split(",") if x.strip()]
                for idx, num in enumerate(nums):
                    if idx < len(part_labels):
                        subpart_pins[part_labels[idx]][pname] = num

        return elements, subpart_pins, power_pins

    def scan_many(self, device_names: List[str]) -> Dict[str, DeviceFootprint]:
        """批量扫描多个器件并返回字典。"""
        return {name: self.scan_device(name) for name in device_names}

    def export_cache(self, device_names: List[str], out_path: str | Path) -> Path:
        """扫描指定器件列表并将提取结果以 JSON 形式持久化至本地缓存。"""
        results = self.scan_many(device_names)
        payload = {
            "grid_unit": GRID_UNIT,
            "pin_symbol_lengths": self._pin_lengths,
            "devices": {k: v.to_dict() for k, v in results.items()},
        }
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return out
