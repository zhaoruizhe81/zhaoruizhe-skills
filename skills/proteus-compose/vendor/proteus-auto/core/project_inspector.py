# -*- coding: utf-8 -*-
"""Proteus `.pdsprj` 工程结构解析器、仿真画布读值校验器与智能查错诊断引擎 (Circuit Doctor)。

核心能力：
1. 直接读取任意 `.pdsprj` 工程内部的 `ROOT.DSN` 与 `ROOT.CDB` 二进制结构，
   反解析出全部元件 (`COMPONENT`)、电源/地终端 (`TERMINAL`)、时钟激励源 (`GENERATOR`)、
   导线折线 (`WIRE`) 与结点 (`JUNCTION`) 的精确网格坐标及底层引脚导线指针 (`wire_ptr`)；
2. 无需启动 GUI 即可在 0.02 秒内重建工程的完整物理拓扑，同时支持联动 Proteus 编译 `.SDF` 与导出画布截图；
3. 自动排查 5 大类 Proteus 常见错误：
   - `FAKE_CONNECTION`      : 视觉假连线 / 虚接（导线端点紧贴或穿过引脚，但底层 `wire_ptr == 0` 未啮合）
   - `FLOATING_PIN`         : 关键控制端或输入引脚悬空（如 `74LS160` 的 `MR/LOAD/ENP/ENT/CLK` 悬空）
   - `POLARITY_BIT_ERROR`   : 极性反接或高低位颠倒（如 `LED` 阳极接地、`7SEG-BCD` 的 `D0..D3` 与 `Q0..Q3` 颠倒）
   - `ELECTRICAL_CONTENTION`: 电源地直接短路（`VCC-GND`）或多个强输出引脚短接冲突
   - `TOPOLOGY_MISMATCH`    : 与目标参考电路比对存在漏连或错连引脚
4. 在原理图画布图像（300 DPI 原生画布截图或离线渲染图）上自动用红色高亮框标注每一处错误坐标 (`[E1]`, `[E2]`...)，
   供多模态 AI Agent 与用户直观定位。
"""

from __future__ import annotations

import math
import re
import struct
import zipfile
import zlib
from collections import defaultdict
from dataclasses import dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

from core.dsn_builder import (
    WIRE_STYLE_HEADER, _STORED_ACTIVE_VALUE, _component_ref, _dclock_labels,
    _dclock_properties, _has_component_record, _read_dsn_table,
)
from core.lib_scanner import DEFAULT_PACKAGES, GRID_UNIT, DeviceFootprint, ProteusLibScanner, static_device_records
from core.models import ComponentInstance, Point2D
from core.schematic import Schematic


# 8.17 旧工程未按 DIL16 重排的完整 L293D DEVICE，含原始槽位及两张 *PINOUT。
_LEGACY_L293D_DEVICE = "1198bf3184e145122382bf0c2cba6396200ca638df200b282d53097a5a271baf"


class IncompleteInspection(RuntimeError):
    """根图格式或本地引脚信息不足，不能给出完整的回读结果。"""


class EmbeddedScanner(ProteusLibScanner):
    """仅从 ROOT.DSN 的 SYMBOL / DEVICE 表取定义，不回退到本地库或默认脚长。"""

    def __init__(self, dsn: bytes) -> None:
        marker = dsn.find(b"\xfe\xff")
        if marker < 0:
            raise ValueError("ROOT.DSN 缺少符号表")
        symbols, end = _read_dsn_table(dsn, marker + 2)
        if not dsn.startswith(b"\xfe\xff", end + 1):
            raise ValueError("ROOT.DSN 缺少器件表")
        pos = end + 3
        devices, end = _read_dsn_table(dsn, pos)
        if not dsn.startswith(b"ISIS CIRCUIT FILE", end + 5):
            raise IncompleteInspection(f"ROOT.DSN 器件表之后的根图边界异常 @ {end + 5}")
        self.root_offset = end + 5
        self._symbol_cache = {name: (blob, 0) for name, (_, blob) in symbols.items()}
        self._footprint_cache = {}
        self._dsn = dsn
        self._offsets = {}
        for name, (_, blob) in devices.items():
            pos += 1 + len(name) + 4  # 名称和时间戳之后是带长度的定义，含关联的 [PINOUT]。
            self._offsets[name] = pos
            pos += len(blob)

    def get_pin_length(self, pin_symbol: str) -> float:
        markers, _ = self._parse_symbol_primitives(pin_symbol)
        node = markers.get("$MKRBUSNODE" if pin_symbol == "$PINBUS" else "$MKRNODE")
        if not node or node[0] >= 0 or node[1] or markers.get("$MKRORIGIN") != (0, 0):
            raise ValueError(f"缺少或未支持的嵌入引脚符号 {pin_symbol}")
        return -node[0]

    @staticmethod
    def _parse_pinout_text(po_txt):
        match = re.search(r"^ELEMENTS=(\d+)", po_txt, re.M)
        if match and not 1 <= int(match[1]) <= 26:
            raise ValueError("仅支持 A-Z 单元")
        return ProteusLibScanner._parse_pinout_text(po_txt)

    def scan_device(self, device_name: str, package: Optional[str] = None) -> DeviceFootprint:
        key = (device_name, package)
        if key in self._footprint_cache:
            return self._footprint_cache[key]
        if device_name in ("POWER", "GROUND"):
            symbol = "$TER" + device_name
            if "$MKRNODE" not in self._parse_symbol_primitives(symbol)[0]:
                raise ValueError(f"缺少终端节点 {symbol}")
            return super().scan_device(device_name)
        if device_name == "DCLOCK" and "$DCLOCK0" in self._symbol_cache:
            return super().scan_device(device_name)
        if device_name not in self._offsets:
            raise ValueError(f"缺少嵌入 DEVICE {device_name}")
        off = self._offsets[device_name]
        fp = self._parse_device_entry(device_name, "ROOT.DSN", self._dsn, off, self._offsets, package)
        bus = [p for p in fp.pins if p.pin_symbol == "$PINBUS"]
        if bus or device_name == "$ILOGIC ANALYSER":
            # Only the four disconnected 8-bit slots on the analyser have a known representation.
            if (device_name != "$ILOGIC ANALYSER" or len(fp.pins) != 20 or
                    [p.name for p in bus] != [f"B{i}[0..7]" for i in range(4)] or
                    any(p.hidden or p.pin_type != 0 or p.length != 2 for p in bus) or
                    any(p.name != f"A{i}" or p.hidden or p.pin_type != 1 or p.pin_symbol != "$PINDEFAULT"
                        for i, p in enumerate(fp.pins[:16]))):
                raise ValueError(f"{device_name} 未支持的总线引脚表")
        size, props, count, frames, first = struct.unpack_from("<IIHH4xI", self._dsn, off)
        if (len(fp.pins) != count or len({p.name for p in fp.pins}) != count or first < 12 or
                not 16 + first <= props <= size - 4 or self._dsn[off + size - 1] != 0 or
                struct.unpack_from("<I", self._dsn, off + props)[0] != size - props - 4 or
                not self._dsn.startswith(b"{*DEVICE}", off + props + 4)):
            raise ValueError(f"{device_name} 嵌入引脚表或属性区边界异常 @ {off}")
        # 动态器件在 PIN 表之后、属性区之前还可带多帧图形，不能把帧内的文本当作引脚。
        cursor = off + 16 + first
        for pin in fp.pins:
            if not self._dsn.startswith((pin.pin_symbol + "\0" + pin.name + "\0").encode("latin1"), cursor + 16):
                raise ValueError(f"{device_name} 引脚 {pin.name} 边界异常 @ {cursor}")
            cursor = self._dsn.index(b"\0", cursor + 18 + len(pin.pin_symbol) + len(pin.name), off + props) + 1
        for _ in range(frames):
            cursor = self._dsn.index(b"\0", cursor, off + props) + 1
            cursor += struct.unpack_from("<I", self._dsn, cursor)[0]
        if cursor != off + props:
            raise ValueError(f"{device_name} 图形帧边界异常 @ {cursor}")
        if fp.pinout_name and f"[{fp.pinout_name}]" not in self._offsets:
            raise ValueError(f"缺少嵌入 PINOUT {fp.pinout_name}")
        self._footprint_cache[key] = fp
        return fp


def _to_grid(val_nm: int) -> float:
    return round(val_nm / float(GRID_UNIT), 3)


def _to_half(pt: Point2D) -> Tuple[int, int]:
    return (int(round(pt[0] * 2)), int(round(pt[1] * 2)))


@dataclass
class ExtractedPinState:
    """从 `.pdsprj` 反向提取出的单个引脚物理连接状态。"""

    ref: str
    pin_name: str
    pin_number: str
    direction: str
    pin_type: str
    root_xy: Point2D
    tip_xy: Point2D
    wire_ptr: int  # 0 表示底层未绑定任何 WIRE！


@dataclass
class ExtractedComponent:
    """从 `.pdsprj` 反向提取出的画布对象（芯片/终端/激励源）。"""

    ref: str
    device: str
    kind: str  # "component" | "terminal" | "generator"
    part: str
    pos: Point2D
    rotation: int
    properties: Dict[str, str] = field(default_factory=dict)
    pins: List[ExtractedPinState] = field(default_factory=list)
    multi_unit: bool = False
    uid: Optional[int] = None
    file_offset: Optional[int] = None
    has_active_value: bool = False
    legacy_cdb_pins: Optional[List[Tuple[str, str]]] = None


@dataclass
class ExtractedWire:
    """从 `.pdsprj` 反向提取出的单条导线。"""

    file_offset: int
    points: List[Point2D]


@dataclass
class ExtractedJunction:
    """从 `.pdsprj` 反向提取出的结点。"""

    pos: Point2D
    wire_ptrs: List[int]


@dataclass
class EmbeddedSheet:
    """已有工程的根图读取进度。未知对象之后的字节不作猜测。"""

    components: List[ExtractedComponent] = field(default_factory=list)
    wires: List[ExtractedWire] = field(default_factory=list)
    junctions: List[ExtractedJunction] = field(default_factory=list)
    offset: Optional[int] = None
    object_offsets: List[int] = field(default_factory=list)
    annotations: List[dict] = field(default_factory=list)


@dataclass
class DiagnosticIssue:
    """单项电路错误或隐患诊断结果。"""

    code: str  # e.g. "FAKE_CONNECTION", "FLOATING_PIN", "POLARITY_BIT_ERROR", "ELECTRICAL_CONTENTION"
    severity: str  # "ERROR" | "WARNING"
    title: str
    detail: str
    suggestion: str
    grid_xy: Optional[Point2D] = None
    refs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "suggestion": self.suggestion,
            "grid_xy": list(self.grid_xy) if self.grid_xy is not None else None,
            "refs": self.refs,
        }


@dataclass
class ProjectInspectionReport:
    """`.pdsprj` 反向解析与智能查错完整报告。"""

    pdsprj_path: str
    components: List[ExtractedComponent]
    wires: List[ExtractedWire]
    junctions: List[ExtractedJunction]
    reconstructed_nets: List[Dict[str, Any]]
    issues: List[DiagnosticIssue]
    annotated_image_path: Optional[str] = None

    @property
    def has_errors(self) -> bool:
        return any(i.severity == "ERROR" for i in self.issues)

    def summary_text(self) -> str:
        err_cnt = sum(1 for i in self.issues if i.severity == "ERROR")
        warn_cnt = sum(1 for i in self.issues if i.severity == "WARNING")
        lines = [
            f"=== Proteus 工程反向诊断报告: {Path(self.pdsprj_path).name} ===",
            f"识别对象: 元件/终端/激励共 {len(self.components)} 个 | 导线 {len(self.wires)} 条 | 结点 {len(self.junctions)} 个 | 连通网络 {len(self.reconstructed_nets)} 个",
            f"诊断结论: 发现 {err_cnt} 个错误 (ERROR), {warn_cnt} 个警告 (WARNING)",
        ]
        for idx, issue in enumerate(self.issues, start=1):
            loc = f" @ 坐标({issue.grid_xy[0]}, {issue.grid_xy[1]})" if issue.grid_xy else ""
            lines.append(f"  [E{idx}] [{issue.severity}] {issue.title}{loc}")
            lines.append(f"       原因: {issue.detail}")
            lines.append(f"       建议: {issue.suggestion}")
        if not self.issues:
            lines.append("  [OK] 未发现任何虚接、悬空控制端、极性反接或电气冲突错误。")
        if self.annotated_image_path:
            lines.append(f"可视化标注图: {self.annotated_image_path}")
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pdsprj_path": self.pdsprj_path,
            "has_errors": self.has_errors,
            "error_count": sum(1 for i in self.issues if i.severity == "ERROR"),
            "warning_count": sum(1 for i in self.issues if i.severity == "WARNING"),
            "component_count": len(self.components),
            "wire_count": len(self.wires),
            "junction_count": len(self.junctions),
            "components": [
                {
                    "ref": c.ref,
                    "device": c.device,
                    "kind": c.kind,
                    "part": c.part,
                    "pos": list(c.pos),
                    "rotation": c.rotation,
                    "properties": c.properties,
                    "pins": [
                        {
                            "pin_name": p.pin_name,
                            "pin_number": p.pin_number,
                            "direction": p.direction,
                            "tip_xy": list(p.tip_xy),
                            "connected_in_dsn": p.wire_ptr != 0,
                            "wire_ptr": p.wire_ptr,
                        }
                        for p in c.pins
                    ],
                }
                for c in self.components
            ],
            "reconstructed_nets": self.reconstructed_nets,
            "issues": [i.to_dict() for i in self.issues],
            "annotated_image_path": self.annotated_image_path,
            "summary": self.summary_text(),
        }


class ProteusProjectInspector:
    """Proteus `.pdsprj` 反向工程读取器与智能病因诊断器。"""

    def __init__(self, scanner: Optional[ProteusLibScanner] = None) -> None:
        self.scanner = scanner or ProteusLibScanner()

    @staticmethod
    def _consume_label(data: bytes, pos: int, *, strict: bool = False) -> Tuple[str, int]:
        """解析 `_pack_label` 生成的标签块，返回 `(text, next_pos)`。"""
        if pos >= len(data) or data[pos] != 0xFF:
            if strict:
                raise IncompleteInspection(f"标签起始字节异常 @ {pos}")
            raise ValueError(f"标签起始字节异常 @ {pos}: {hex(data[pos]) if pos < len(data) else 'EOF'}")
        if strict and pos + 1 >= len(data):
            raise IncompleteInspection(f"标签被截断 @ {pos}")
        tlen = data[pos + 1]
        txt = data[pos + 2 : pos + 2 + tlen].decode("latin1", errors="ignore")
        p_meta = pos + 2 + tlen
        _x, _y, _ang, _just, _flags, style_rec_len = struct.unpack_from("<iiHHHI", data, p_meta)
        next_pos = p_meta + 18 + (style_rec_len - 4)
        if strict and (style_rec_len < 4 or next_pos > len(data)):
            raise IncompleteInspection(f"标签样式长度异常 @ {pos}")
        return txt, next_pos

    @staticmethod
    def _parse_props_dict(props_str: str, *, strict: bool = False) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for ln in props_str.splitlines():
            s = ln.strip()
            if s.startswith("{") and s.endswith("}") and "=" in s:
                k, v = s[1:-1].split("=", 1)
                key = k.strip().upper()
                if strict and (not key or key in out):
                    raise IncompleteInspection(f"属性名为空或重复: {key!r}")
                out[key] = v.strip()
            elif strict and s:
                raise IncompleteInspection(f"未识别的属性行: {s!r}")
        return out

    def _check_package_symbol(self, dsn: bytes, sheet: int, fp: DeviceFootprint) -> Optional[List[Tuple[str, str]]]:
        # 原生画布显示的是嵌入 DEVICE 的 PIN 字符串，CDB 与库扫描结果一致仍可能画错。
        marker = dsn.find(b"\xfe\xff", 0, sheet)
        if marker < 0:
            raise ValueError("缺少 DSN 符号表")
        _, end = _read_dsn_table(dsn, marker + 2)
        if not dsn.startswith(b"\xfe\xff", end + 1):
            raise ValueError("缺少 DSN 器件表")
        devices, end = _read_dsn_table(dsn, end + 3)
        if end + 5 != sheet or fp.name not in devices:
            raise ValueError(f"嵌入 DEVICE {fp.name} 缺失或表边界异常")
        blob = devices[fp.name][1]
        _, slots, _ = static_device_records(blob)
        if len(slots) != len(fp.pins):
            raise ValueError("嵌入 DEVICE 引脚数不符")
        legacy = (isinstance(self.scanner, EmbeddedScanner) and fp.name == "L293D" and fp.package == "DIL16"
                  and sha256(blob).hexdigest() == _LEGACY_L293D_DEVICE)
        expected_pins = []
        for index, ((prefix, name, number), pin) in enumerate(zip(slots, fp.pins)):
            if name != pin.name or (not legacy and number != pin.number):
                raise ValueError(f"嵌入 DEVICE 槽位 {index} 预期 {pin.name}={pin.number!r}，实际 {name}={number!r}")
            if fp.is_f401_placeholder(name):
                pin = replace(pin, pin_type=0, pin_type_name="PASSIVE")
            # 在二次解析应用 *PINOUT 前检查原始类型字节，含未引出槽与隐藏电源。
            if prefix[0] != pin.pin_type:
                raise ValueError(f"嵌入 DEVICE 槽位 {index} {name} 引脚类型预期 {pin.pin_type}，实际 {prefix[0]}")
            expected_pins.append(pin)
        # 显示编号只含首个焊盘。单独解码工程里的所选 *PINOUT，检查其余供电脚及 NC。
        embedded = self.scanner._parse_device_entry(fp.name, fp.library, blob, 0, {}, fp.package)
        if (embedded.package_pins != fp.package_pins or embedded.unavailable_pins != fp.unavailable_pins
                or embedded.nc_pads != fp.nc_pads):
            raise ValueError(f"嵌入 DEVICE 的 *PINOUT {fp.package} 与器件库不符")
        if embedded.pins != expected_pins:
            raise ValueError(f"嵌入 DEVICE {fp.name} 引脚类型、可见性或几何与器件库不符")
        # 仅旧件的 CDB 应与原始符号逐槽相同。连线、查询仍使用封装表。
        return [(name, number) for _, name, number in slots] if legacy else None

    @staticmethod
    def _read_archive(path: Path, strict: bool) -> Tuple[bytes, bytes]:
        with zipfile.ZipFile(path, "r") as zf:
            cdb = b""
            if strict:
                names = zf.namelist()
                if len(set(names)) != len(names):
                    raise ValueError("ZIP 中含重复成员")
                for name in ("ROOT.DSN", "ROOT.CDB"):
                    if name not in names or not zf.getinfo(name).file_size:
                        raise ValueError(f"ZIP 缺少 {name} 或内容为空")
                bad = zf.testzip()
                if bad is not None:
                    raise ValueError(f"ZIP 校验失败: {bad}")
                cdb = zf.read("ROOT.CDB")
            elif "ROOT.DSN" not in zf.namelist():
                raise ValueError(f"非法的 .pdsprj 工程（缺少 ROOT.DSN）: {path}")
            return zf.read("ROOT.DSN"), cdb

    def inspect_pdsprj(
        self,
        pdsprj_path: str | Path,
        expected_schematic: Optional[Schematic] = None,
        source_png_path: Optional[str | Path] = None,
        out_annotated_png: Optional[str | Path] = None,
        *,
        strict: bool = False,
    ) -> ProjectInspectionReport:
        """严格模式只读本生成器的单根图工程，遇到解析缺口即中止，禁用诊断图。"""
        path = Path(pdsprj_path)
        if not path.is_file():
            raise FileNotFoundError(f"工程文件不存在: {path}")
        try:
            dsn, cdb = self._read_archive(path, strict)
        except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
            if strict:
                raise ValueError(f"ZIP 工程读取失败: {exc}") from exc
            raise
        try:
            components, wires, junctions = self._parse_sheet(dsn, strict)
        except struct.error as exc:
            if strict:
                raise IncompleteInspection(f"ROOT.DSN 对象截断: {exc}") from exc
            raise
        if strict:
            self._check_cdb(cdb, components)
            self._check_wire_links(components, wires, junctions)

        reconstructed_nets, issues = self._analyze_connectivity_and_diagnose(
            components, wires, junctions, expected_schematic
        )
        report = ProjectInspectionReport(
            str(path), components, wires, junctions, reconstructed_nets, issues
        )
        if strict:
            return report

        if source_png_path is None:
            source_png_path = path.with_suffix(".png")
        if source_png_path and Path(source_png_path).is_file() and (out_annotated_png or issues):
            target_out = (
                Path(out_annotated_png)
                if out_annotated_png
                else path.with_name(f"{path.stem}_diagnosis.png")
            )
            self._render_annotated_png(Path(source_png_path), target_out, components, wires, issues)
            report.annotated_image_path = str(target_out)
        return report

    def _parse_sheet(
        self, dsn: bytes, strict: bool, *, embedded: Optional[EmbeddedSheet] = None
    ) -> Tuple[List[ExtractedComponent], List[ExtractedWire], List[ExtractedJunction]]:
        # 定位 Root Sheet 的 OBJECT DATA 区间
        c1 = self.scanner.root_offset if embedded is not None else dsn.find(b"ISIS CIRCUIT FILE")
        c2 = dsn.find(b"ISIS CIRCUIT FILE", c1 + 20)
        if strict:
            # 属性文本中也可能出现图纸标识。生成器将空 Master Sheet 紧贴目录写入。
            if c1 < 4:
                raise IncompleteInspection(f"ROOT.DSN 根图起点异常 @ {c1}")
            directory = struct.unpack_from("<I", dsn, c1 - 4)[0]
            c2 = dsn.rfind(b"ISIS CIRCUIT FILE", c1 + 20, directory)
            master = dsn.find(b"OBJECT DATA\x00", c2, directory)
            if (c2 < 0 or directory >= len(dsn) or master < 0 or
                    dsn[master + 12 : directory] != b"\xff"):
                raise IncompleteInspection(f"ROOT.DSN 主图边界异常 @ {c2}, 目录 @ {directory}")
            if embedded is not None:
                if struct.unpack_from('<H', dsn, directory)[0] != 2:
                    raise IncompleteInspection(f"ROOT.DSN 仅支持单张根图和空主图 @ {directory}")
                entry = directory + 2
                for offset in (c1, c2):
                    name_len = struct.unpack_from('<B', dsn, entry + 4)[0]
                    entry += 7 + name_len
                    if struct.unpack_from('<I', dsn, entry)[0] != offset:
                        raise IncompleteInspection(f"ROOT.DSN 图纸目录偏移不符 @ {entry}")
                    entry += 4
            for offset in (c1, c2):
                if struct.pack("<I", offset) not in dsn[directory : directory + 80]:
                    raise IncompleteInspection(f"ROOT.DSN 图纸目录 @ {directory} 缺少偏移 {offset}")
            dsn = dsn[:c2]
        od1 = dsn.find(b"OBJECT DATA\x00", c1)
        if c1 == -1 or od1 == -1:
            if strict:
                raise IncompleteInspection(f"ROOT.DSN 缺少 OBJECT DATA @ {c1}")
            raise ValueError("无法在 ROOT.DSN 中定位 Root Sheet OBJECT DATA")

        pos = od1 + 12
        end_limit = c2 if c2 != -1 else len(dsn)

        components = embedded.components if embedded is not None else []
        wires = embedded.wires if embedded is not None else []
        junctions = embedded.junctions if embedded is not None else []
        component_ids = set()
        pwr_seq = 0
        gnd_seq = 0
        gen_seq = 0

        # 逐对象流式反解析 Root Sheet OBJECT DATA
        while pos < end_limit:
            if embedded is not None:
                embedded.offset = pos
                embedded.object_offsets.append(pos)
            tag = dsn[pos]
            if tag == 0xFF:
                # Sheet OBJECT DATA 结束标志
                if strict and pos != end_limit - 1:
                    raise IncompleteInspection(f"根图提前结束 @ {pos}，预期 @ {end_limit - 1}")
                break

            # 8.17 的水平 2D 文字没有电气槽位。其他 0x20 图元继续按未知记录处理。
            if tag == 0x20 and embedded is not None and dsn[pos + 21:pos + 23] == b'\x04\x02':
                x, y, angle, size, inner = struct.unpack_from('<iiIII', dsn, pos + 1)
                end = pos + 13 + size
                text = dsn[pos + 108:end - 1]
                if (angle or inner != size + 1 or end >= end_limit or not text or dsn[end - 1]
                        or dsn[pos + 72:pos + 108] != b'Default Font'.ljust(36, b'\0')
                        or not all(32 <= ch < 127 for ch in text)):
                    raise IncompleteInspection(f'ROOT.DSN 2D 文字格式异常 @ {pos}')
                embedded.annotations.append(dict(position=[_to_grid(x), _to_grid(y)],
                                                 text=text.decode('ascii'), dsnOffset=pos))
                pos = end
                continue

            # 1. WIRE 对象: 0x00 + 4B style_len(0x1d) + 27B style (末尾为 "WIRE\0\0\0")
            if (
                tag == 0x00
                and pos + 32 <= end_limit
                and dsn[pos + 1 : pos + 5] == b"\x1d\x00\x00\x00"
                and dsn[pos + 25 : pos + 32] == b"WIRE\x00\x00\x00"
            ):
                w_off = pos
                p_cnt_off = pos + 32
                style = dsn[pos + 1 : p_cnt_off]
                if strict and style != WIRE_STYLE_HEADER:
                    # 8.17 桌面另存后的导线颜色与生成器模板不同。自产回读仍只允许模板样式。
                    desktop = WIRE_STYLE_HEADER[:9] + b"\x00\x40\x00" + WIRE_STYLE_HEADER[12:]
                    if embedded is None or style != desktop:
                        raise IncompleteInspection(f"未知 WIRE 样式 @ {pos}")
                n_pts = struct.unpack_from("<H", dsn, p_cnt_off)[0]
                pts: List[Point2D] = []
                cur = p_cnt_off + 2
                for _ in range(n_pts):
                    wx_nm, wy_nm = struct.unpack_from("<ii", dsn, cur)
                    pts.append((_to_grid(wx_nm), _to_grid(wy_nm)))
                    cur += 8
                wires.append(ExtractedWire(file_offset=w_off, points=pts))
                pos = cur
                continue

            # 2. COMPONENT 对象: (0x00 或 0x08) + 0xFF (Label 1)
            if tag in (0x00, 0x08) and pos + 1 < end_limit and dsn[pos + 1] == 0xFF:
                p = pos + 1
                ref_raw, p = self._consume_label(dsn, p, strict=strict)
                val_lbl, p = self._consume_label(dsn, p, strict=strict)
                sub_lbl, p = self._consume_label(dsn, p, strict=strict)
                prop_lbl, p = self._consume_label(dsn, p, strict=strict)
                prop_len = struct.unpack_from("<I", dsn, p)[0]
                p += 4
                if strict and len(prop_lbl) != (prop_len if prop_len <= 50 else 0):
                    raise IncompleteInspection(f"{ref_raw} 属性标签长度异常 @ {p - 4}")
                if prop_lbl:
                    props_str = prop_lbl
                else:
                    props_str = dsn[p : p + prop_len].decode("latin1", errors="ignore")
                    p += prop_len

                n_pins, dev_nlen = struct.unpack_from("<HB", dsn, p)
                p += 3
                dev_name = dsn[p : p + dev_nlen].decode("latin1", errors="ignore")
                p += dev_nlen

                ox_nm, oy_nm, ang_tenth, _mir, _uid, _fl, _act, _ext = struct.unpack_from(
                    "<iiHHIIBI", dsn, p
                )
                p += 25
                instrument = embedded is not None and not ref_raw and dev_name.startswith("$I")
                if instrument:
                    # 桌面仪表的 DSN/CDB 位号为空，SDF 用器件名与十六进制实例 ID 标识。
                    ref_raw = f"{dev_name}#{_uid:04X}"
                    if (_fl, _act, _ext) != (0, 16, 0):
                        raise IncompleteInspection(f"{ref_raw} 未知仪表标记 @ {pos}")
                if strict:
                    passive = dev_name.upper() in ("RES", "CAP", "CRYSTAL")
                    if tag == 8 and dev_name == "BUZZER":
                        # 8.17 另存时可将原本为空的动态器件主值写成型号。
                        valid_label = val_lbl in ("", dev_name)
                    elif instrument or (tag == 8 and dev_name not in _STORED_ACTIVE_VALUE):
                        valid_label = not val_lbl
                    else:
                        valid_label = bool(val_lbl) if passive else val_lbl == dev_name
                    if sub_lbl != dev_name or not valid_label:
                        raise ValueError(f"{ref_raw} 型号标签与 {dev_name} 不一致 @ {pos}")
                    if _mir or ang_tenth not in (0, 900, 1800, 2700):
                        raise IncompleteInspection(f"{ref_raw} 未支持的器件变换 @ {pos}")
                    # Existing projects can retain gaps after deletion. Generated sheets are sequential.
                    if not _uid or _uid in component_ids or (embedded is None and _uid != len(components) + 1):
                        raise ValueError(f"{ref_raw} 器件 ID 异常 @ {pos}")
                    component_ids.add(_uid)

                pin_ptrs: List[int] = []
                for _ in range(n_pins):
                    pin_ptrs.append(struct.unpack_from("<I", dsn, p)[0])
                    p += 4

                # 关联本地 .LIB 几何模型计算出每个引脚在图纸上的精确坐标
                ref_base = ref_raw.split(":", 1)[0].strip()
                part = ref_raw.split(":", 1)[1].strip().upper() if ":" in ref_raw else "A"
                gx, gy = _to_grid(ox_nm), _to_grid(oy_nm)
                rot = int(round(ang_tenth / 10.0)) % 360

                pin_states: List[ExtractedPinState] = []
                legacy_cdb_pins = None
                try:
                    if dev_name.upper() in DEFAULT_PACKAGES:
                        package = self._parse_props_dict(props_str, strict=strict).get('PACKAGE')
                        if strict and not package:
                            raise ValueError(f'{dev_name} 缺少封装')
                        fp = self.scanner.scan_device(dev_name, package=package)
                        if strict:
                            if fp.package != package:
                                raise ValueError(f'{dev_name} PACKAGE={package} 与库选定的封装 {fp.package} 不符')
                            legacy_cdb_pins = self._check_package_symbol(dsn, c1, fp)
                    else:
                        fp = self.scanner.scan_device(dev_name)
                    temp_inst = ComponentInstance(
                        ref=ref_base,
                        device=fp.name,
                        footprint=fp,
                        part=part,
                        pos=(gx, gy),
                        rotation=rot,
                    )
                    part_map = fp.subpart_pins.get(part, {})
                    vis_pins = fp.visible_pins()
                    if strict:
                        if fp.kind != "component" or fp.name != dev_name or n_pins != len(fp.pins):
                            raise ValueError(f"器件或引脚表不符，DSN {n_pins} 脚，库 {len(fp.pins)} 脚")
                        if ref_raw != _component_ref(temp_inst):
                            raise ValueError("位号或子件后缀与库不符")
                        if not vis_pins or len({p.name for p in vis_pins}) != len(vis_pins):
                            raise ValueError("可见引脚为空或重名")
                    pin_iter = (
                        list(enumerate(vis_pins))
                        if n_pins == len(vis_pins)
                        else [(i, pd) for i, pd in enumerate(fp.pins) if not pd.hidden]
                    )
                    for idx_p, pin_def in pin_iter:
                        ptr_val = pin_ptrs[idx_p] if idx_p < len(pin_ptrs) else 0
                        _, root_w, tip_w, dir_w = temp_inst.pin_world_info(pin_def.name)
                        pnum = part_map.get(pin_def.name, pin_def.number or "")
                        pin_states.append(
                            ExtractedPinState(
                                ref=ref_base,
                                pin_name=pin_def.name,
                                pin_number=pnum,
                                direction=dir_w,
                                pin_type=pin_def.pin_type_name,
                                root_xy=root_w,
                                tip_xy=tip_w,
                                wire_ptr=ptr_val,
                            )
                        )
                except Exception as exc:
                    if strict:
                        raise IncompleteInspection(f"{ref_raw} ({dev_name}) 引脚扫描失败 @ {pos}: {exc}") from exc

                if strict and any(pin.hidden and ptr for pin, ptr in zip(fp.pins, pin_ptrs)):
                    raise ValueError(f"{ref_raw} 隐藏引脚存在导线指针 @ {pos}")
                if strict and dev_name == "$ILOGIC ANALYSER" and any(pin_ptrs[16:]):
                    raise IncompleteInspection(f"{ref_raw} 尚未支持原生总线接线 @ {pos}")
                try:
                    properties = self._parse_props_dict(props_str, strict=strict)
                    if strict and "SUBPART" in properties:
                        raise IncompleteInspection("未支持的 SUBPART 属性")
                    if dev_name.upper() in ("RES", "CAP", "CRYSTAL") and val_lbl and val_lbl != dev_name:
                        if strict and properties.get("VALUE", val_lbl) != val_lbl:
                            raise ValueError(f"{ref_raw} 主值与附加 VALUE 冲突")
                        properties["VALUE"] = val_lbl
                except IncompleteInspection as exc:
                    raise IncompleteInspection(f"{ref_raw} @ {pos}: {exc}") from exc

                components.append(
                    ExtractedComponent(
                        ref=ref_base,
                        device=dev_name,
                        kind="instrument" if instrument else "component",
                        part=part,
                        pos=(gx, gy),
                        rotation=rot,
                        properties=properties,
                        pins=pin_states,
                        multi_unit=":" in ref_raw,
                        uid=_uid,
                        file_offset=pos,
                        has_active_value=tag == 8 and bool(val_lbl),
                        legacy_cdb_pins=legacy_cdb_pins,
                    )
                )
                pos = p
                continue

            # 3. TERMINAL 对象: 0x10
            if tag == 0x10:
                p = pos + 1
                ox_nm, oy_nm, ang_tenth, _mir, slen = struct.unpack_from("<iiHHB", dsn, p)
                p += 13
                sym_name = dsn[p : p + slen].decode("latin1", errors="ignore")
                if strict and (sym_name not in ("$TERPOWER", "$TERGROUND") or _mir or ang_tenth or
                               dsn[p + slen : p + slen + 6] != b"\x0d\x00\x00\x00\x00\x00"):
                    raise IncompleteInspection(f"未知终端 {sym_name!r} @ {pos}")
                p += slen + 6  # skip \x0d\x00\x00\x00\x00\x00
                lbl_txt, p = self._consume_label(dsn, p, strict=strict)
                if strict and lbl_txt not in (("+5V", "VCC", "VDD") if sym_name == "$TERPOWER" else ("",)):
                    raise ValueError(f"终端 {sym_name} 标签异常 {lbl_txt!r} @ {pos}")
                w_ptr = struct.unpack_from("<I", dsn, p)[0]
                p += 4
                is_pwr = "POWER" in sym_name.upper() or lbl_txt.strip() in ("+5V", "VCC", "VDD")
                if is_pwr:
                    pwr_seq += 1
                    tref = f"PWR{pwr_seq}"
                    dev_t = "POWER"
                else:
                    gnd_seq += 1
                    tref = f"GND{gnd_seq}"
                    dev_t = "GROUND"

                gx, gy = _to_grid(ox_nm), _to_grid(oy_nm)
                try:
                    fp = self.scanner.scan_device(dev_t)
                    if strict and (fp.kind != "terminal" or fp.name != dev_t or len(fp.visible_pins()) != 1):
                        raise ValueError("终端类型或引脚数异常")
                    temp_inst = ComponentInstance(ref=tref, device=dev_t, footprint=fp, pos=(gx, gy))
                    p0 = fp.visible_pins()[0]
                    _, rw, tw, dw = temp_inst.pin_world_info(p0.name)
                except Exception as exc:
                    if strict:
                        raise IncompleteInspection(f"{tref} ({sym_name}) 引脚扫描失败 @ {pos}: {exc}") from exc
                    raise
                components.append(
                    ExtractedComponent(
                        ref=tref,
                        device=dev_t,
                        kind="terminal",
                        part="A",
                        pos=(gx, gy),
                        rotation=0,
                        properties={"LABEL": lbl_txt},
                        file_offset=pos,
                        pins=[
                            ExtractedPinState(
                                ref=tref,
                                pin_name=p0.name,
                                pin_number=p0.number,
                                direction=dw,
                                pin_type="POWER",
                                root_xy=rw,
                                tip_xy=tw,
                                wire_ptr=w_ptr,
                            )
                        ],
                    )
                )
                pos = p
                continue

            # 4. GENERATOR 对象 (DCLOCK): 0xBB
            if tag == 0xBB:
                start = pos
                try:
                    generator, pos = self._read_generator(dsn, pos, gen_seq, strict)
                except struct.error as exc:
                    if strict:
                        raise IncompleteInspection(f"DCLOCK 记录截断或坐标越界 @ {pos}: {exc}") from exc
                    raise
                generator.file_offset = start
                components.append(generator)
                gen_seq += 1
                continue

            # 5. JUNCTION 对象: 0x01 (25 bytes)
            if tag == 0x01:
                jx_nm, jy_nm, w1, w2, w3, w4 = struct.unpack_from("<iiIIII", dsn, pos + 1)
                junctions.append(
                    ExtractedJunction(
                        pos=(_to_grid(jx_nm), _to_grid(jy_nm)),
                        wire_ptrs=[w for w in (w1, w2, w3, w4) if w != 0],
                    )
                )
                pos += 25
                continue

            # 若遇到未知图元字节，安全跳出避免死循环
            if strict:
                raise IncompleteInspection(f"ROOT.DSN 未知图元 0x{tag:02X} @ {pos}")
            break
        else:
            if strict:
                raise IncompleteInspection(f"ROOT.DSN 根图缺少结束标志 0xFF @ {pos}")
        if strict:
            refs = set()
            for comp in components:
                if comp.ref.upper() in refs:
                    raise ValueError(f"重复位号 {comp.ref}，同封装仅支持一个单元")
                refs.add(comp.ref.upper())
        return components, wires, junctions

    def _read_generator(self, dsn: bytes, pos: int, index: int, strict: bool) -> Tuple[ExtractedComponent, int]:
        ox, oy, angle, mirror, flags, ulen = struct.unpack_from("<iiHHHB", dsn, pos + 1)
        p = pos + 16
        uid = dsn[p : p + ulen]
        p += ulen
        slen = struct.unpack_from("<B", dsn, p)[0]
        symbol = dsn[p + 1 : p + 1 + slen]
        p += 1 + slen
        if strict and ((angle, mirror, flags) != (0, 0, 0x30) or index > 0xFF
                       or uid != f"M37B349{index:02X}".encode("ascii") or symbol != b"$DCLOCK0"):
            raise IncompleteInspection(f"DCLOCK 变换、ID 或符号异常 @ {pos}")

        label_start = p
        label, p = self._consume_label(dsn, p, strict=strict)
        prop_label, p = self._consume_label(dsn, p, strict=strict)
        size = struct.unpack_from("<I", dsn, p)[0]
        if strict and p + 4 + size + 15 > len(dsn):
            raise IncompleteInspection(f"DCLOCK 属性或尾部越界 @ {p}")
        raw = dsn[p + 4 : p + 4 + size]
        if strict:
            match = re.fullmatch(r"([A-Z][A-Z0-9_]*) \(([^()]+)\)", label)
            if not match:
                raise IncompleteInspection(f"DCLOCK 位号或频率标签异常 @ {label_start}")
            ref, freq = match.groups()
            try:
                labels = _dclock_labels(ref, freq, ox, oy)
                expected = _dclock_properties(freq)
            except ValueError as exc:
                raise IncompleteInspection(f"{ref} @ {pos}: {exc}") from exc
            if dsn[label_start:p] != labels:
                raise IncompleteInspection(f"{ref} DCLOCK 标签格式异常 @ {label_start}")
            if size != len(expected) or raw != expected:
                raise IncompleteInspection(f"{ref} DCLOCK 属性长度、格式或 WIDTH 与 FREQ 不符 @ {p}")
            properties = self._parse_props_dict(raw.decode("ascii"), strict=True)
            properties["FREQ"] = freq
        else:
            ref = label.split("(", 1)[0].strip() or "CLK1"
            properties = self._parse_props_dict(prop_label or raw.decode("latin1"))
        p += 4 + (0 if prop_label else size)

        # 生成器固定尾部为 00 01、一个 WIRE 指针、五个零字节和空记录（长度含自身）。
        ptr = struct.unpack_from("<I", dsn, p + 2)[0]
        tail_size = struct.unpack_from("<I", dsn, p + 11)[0]
        if strict and (dsn[p:p + 2] != b"\x00\x01" or dsn[p + 6:p + 11] != bytes(5) or tail_size != 4):
            raise IncompleteInspection(f"{ref} DCLOCK 尾部异常 @ {p}")
        xy = _to_grid(ox), _to_grid(oy)
        try:
            fp = self.scanner.scan_device("DCLOCK")
            if strict and (fp.kind != "generator" or fp.name != "DCLOCK" or len(fp.pins) != 1
                           or fp.pins[0].hidden or fp.pins[0].name != "OUT"):
                raise ValueError("激励源须有唯一可见 OUT 引脚")
            inst = ComponentInstance(ref=ref, device="DCLOCK", footprint=fp, pos=xy)
            pin, root, tip, direction = inst.pin_world_info(fp.visible_pins()[0].name)
        except Exception as exc:
            if strict:
                raise IncompleteInspection(f"{ref} (DCLOCK) 引脚扫描失败 @ {pos}: {exc}") from exc
            raise
        state = ExtractedPinState(ref, pin.name, pin.number, direction, pin.pin_type_name, root, tip, ptr)
        return ExtractedComponent(ref, "DCLOCK", "generator", "A", xy, 0, properties, [state]), p + 11 + tail_size

    @staticmethod
    def read_cdb(data: bytes):
        """独立读取实例与组件记录，即使 DSN 遇到未知图元也可报告这部分证据。"""
        header, marker, _ = data.partition(b"Master Sheet")
        if not marker:
            raise ValueError("ROOT.CDB 缺少 Master Sheet")
        pos = len(header) + len(marker) + 8

        def take(size: int) -> bytes:
            nonlocal pos
            if size < 0 or pos + size > len(data):
                raise ValueError(f"ROOT.CDB 记录截断 @ {pos}")
            pos += size
            return data[pos - size : pos]

        def number() -> int:
            return int.from_bytes(take(4), "little")

        def text() -> str:
            return take(take(1)[0]).decode("latin1")

        instances = []
        seen = set()
        for _ in range(number()):
            offset = pos
            uid = number()
            if not uid or uid in seen or take(12) != struct.pack("<III", 1, 0, uid):
                raise ValueError(f"ROOT.CDB 器件 ID 异常 @ {pos - 16}")
            seen.add(uid)
            ref = text()
            pins = [(text(), text()) for _ in range(number())]
            if number():
                raise ValueError(f"ROOT.CDB 封装索引异常: {ref} @ {pos - 4}")
            instances.append(dict(uid=uid, offset=offset, ref=ref, pins=pins, packageId=number(),
                                  partIndex=int.from_bytes(take(4), "little", signed=True)))

        if take(14) != struct.pack("<IIHI", 1, 1, 0, 1):
            raise ValueError(f"ROOT.CDB 封装表异常 @ {pos - 14}")
        records = []
        for idx in range(1, number() + 1):
            offset = pos
            if take(16) != struct.pack("<IIII", idx, 1, 0, 0):
                raise ValueError(f"ROOT.CDB 封装 ID 异常 @ {pos - 16}")
            flags = number()
            ref, value, device, package = text(), text(), text(), text()
            raw = take(number() - 4)
            if not raw.endswith(b"\0"):
                raise ValueError(f"ROOT.CDB 属性尾部异常: {ref} @ {pos}")
            fields = ProteusProjectInspector._parse_props_dict(raw[:-1].decode("latin1"), strict=True)
            if device.upper() in ("RES", "CAP", "CRYSTAL") and value != device:
                fields.setdefault("VALUE", value)
            records.append(dict(id=idx, offset=offset, ref=ref, value=value, device=device, package=package,
                                properties=fields, flags=flags))
        if take(4) != bytes(4) or pos != len(data):
            raise ValueError(f"ROOT.CDB 尾部异常 @ {pos}")
        return instances, records

    @staticmethod
    def _check_cdb(data: bytes, components: List[ExtractedComponent]) -> None:
        """核对生成器写入的实例表、可见脚顺序及带封装器件的属性副本。"""
        instances, records = ProteusProjectInspector.read_cdb(data)
        ProteusProjectInspector.check_cdb_records(instances, records, components)

    @staticmethod
    def check_cdb_records(instances, records, components, *, embedded: Optional[EmbeddedScanner] = None):
        parts = [c for c in components if c.kind in ("component", "instrument")]
        if len(instances) != len(parts):
            raise ValueError("ROOT.CDB 与 ROOT.DSN 器件数不符")
        packages = {}
        for item, comp in zip(instances, parts):
            if item['uid'] != comp.uid:
                raise ValueError(f"ROOT.CDB 与 ROOT.DSN 器件 ID 不符: {comp.ref} @ {item['offset']}")
            pins = [(p.pin_name, p.pin_number) for p in comp.pins]
            if embedded is not None and comp.kind == "instrument":
                if item['ref'] or item['packageId'] or item['partIndex'] != -1:
                    raise ValueError(f"ROOT.CDB 仪表实例不符: {comp.ref} @ {item['offset']}")
                # 8.17 另存时可为已有仪表补齐引脚，新仪表仍可为空表。
                if item['pins'] and item['pins'] != pins:
                    raise ValueError(f"ROOT.CDB 仪表引脚不符: {comp.ref} @ {item['offset']}")
                continue
            package = comp.properties.get("PACKAGE", "")
            packaged = _has_component_record(comp.device, package)
            ref = f"{comp.ref}:{comp.part}" if packaged and comp.multi_unit else comp.ref
            if item['ref'] != ref:
                raise ValueError(f"ROOT.CDB 与 ROOT.DSN 位号或 ID 不符: {comp.ref}")
            if embedded is not None and comp.legacy_cdb_pins is not None:
                pins = comp.legacy_cdb_pins
            elif embedded is not None and item['pins'] != pins:
                # 8.17 另存后的 CDB 包含隐藏及未引出槽位，手改电阻还可能补入焊盘号。
                fp = embedded.scan_device(comp.device, package if comp.device in DEFAULT_PACKAGES else None)
                numbers = fp.subpart_pins.get(comp.part, {})
                pins = [(p.name, numbers.get(p.name) or p.number or comp.properties.get(f'PIN "{p.name}"', ''))
                        for p in fp.pins]
            if len(item['pins']) != len(pins):
                raise IncompleteInspection(f"{comp.ref} ROOT.CDB 与扫描所得可见引脚数不符 @ {item['offset']}")
            for pair, pin in zip(item['pins'], pins):
                if pair != pin:
                    raise ValueError(f"ROOT.CDB 引脚不符: {comp.ref}.{pin[0]} @ {item['offset']}")
            idx = item['packageId']
            # BUZZER 的显式主值需要 CDB 记录，但无封装时 partIndex 仍为 -1。
            has_value = packaged or comp.has_active_value
            expected_part = ord(comp.part) - ord("A") if packaged else -1
            # 原生单件的无封装附属记录可使用首子件索引 0。
            native_single_part = (embedded is not None and idx > 0 and not package and not has_value
                                  and not comp.multi_unit and comp.part == "A" and item['partIndex'] == 0)
            if ((item['partIndex'] != expected_part and not native_single_part)
                    or (embedded is None and idx != (len(packages) + 1 if has_value else 0))
                    or (has_value and not idx) or idx > len(records) or idx in packages):
                raise ValueError(f"ROOT.CDB 封装索引不符: {comp.ref}")
            if idx:
                packages[idx] = (comp, has_value)

        if len(records) != len(packages):
            raise ValueError("ROOT.CDB 封装表异常")
        for row in records:
            comp, has_value = packages[row['id']]
            if row['flags'] != (0 if has_value else 1):
                raise ValueError(f"ROOT.CDB 封装 ID 不符: {comp.ref}")
            passive = comp.device.upper() in ("RES", "CAP", "CRYSTAL")
            expected_value = comp.properties.get("VALUE", comp.device) if passive else (comp.device if has_value else "")
            if (row['ref'], row['device'], row['package'], row['value']) != (
                    comp.ref, comp.device, comp.properties.get("PACKAGE", ""), expected_value):
                raise ValueError(f"ROOT.CDB 封装型号不符: {comp.ref}")
            if row['properties'] != comp.properties:
                raise ValueError(f"ROOT.CDB 与 ROOT.DSN 属性不符: {comp.ref}")

    @staticmethod
    def _check_wire_links(components, wires, junctions, *, exact=False) -> None:
        # 生成器在引脚位置分叉时，同一端点由引脚和结点共同引用。
        cell_of = tuple if exact else _to_half
        endpoints = {
            w.file_offset: {cell_of(w.points[0]), cell_of(w.points[-1])}
            for w in wires if len(w.points) >= 2
        }
        attached = defaultdict(list)

        def attach(ptr, xy, source, kind):
            cell = cell_of(xy)
            if ptr not in endpoints or cell not in endpoints[ptr]:
                raise ValueError(f"{source} 导线指针或端点无效 @ {ptr}")
            attached[ptr].append((xy, kind))

        for comp in components:
            for pin in comp.pins:
                if pin.wire_ptr:
                    attach(pin.wire_ptr, pin.tip_xy, f"{comp.ref}.{pin.pin_name}", "pin")
                elif comp.kind == "terminal":
                    raise ValueError(f"{comp.ref} ({comp.device}) 终端悬空")
                elif comp.kind == "generator":
                    raise ValueError(f"{comp.ref}.{pin.pin_name} 激励源导线指针为零")
        for node in junctions:
            if len(set(node.wire_ptrs)) < 2 or len(set(node.wire_ptrs)) != len(node.wire_ptrs):
                raise ValueError(f"结点 {node.pos} 导线指针异常")
            for ptr in node.wire_ptrs:
                attach(ptr, node.pos, f"结点 {node.pos}", "junction")
        for wire in wires:
            bindings = attached[wire.file_offset]
            # 8.17 另存时可用两点重合的 WIRE 连接引脚和结点。此处必须核对原坐标，
            # 避免把半格取整后重合的短线或折返线当成有效连接。
            if len(wire.points) == 2 and wire.points[0] == wire.points[1]:
                point = wire.points[0]
                valid = len(bindings) == 2 and set(bindings) == {(point, "pin"), (point, "junction")}
            else:
                valid = len({cell_of(xy) for xy, _ in bindings}) == 2
            if not valid:
                raise ValueError(f"导线端点未完整绑定 @ {wire.file_offset}")

    @staticmethod
    def wire_roots(wires, junctions):
        """按结点合并 WIRE 文件偏移，导线相交本身不建立连接。"""
        parent = {w.file_offset: w.file_offset for w in wires}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for node in junctions:
            for ptr in node.wire_ptrs[1:]:
                parent[find(ptr)] = find(node.wire_ptrs[0])
        return {ptr: find(ptr) for ptr in parent}

    def _analyze_connectivity_and_diagnose(
        self,
        components: List[ExtractedComponent],
        wires: List[ExtractedWire],
        junctions: List[ExtractedJunction],
        expected_schematic: Optional[Schematic] = None,
    ) -> Tuple[List[Dict[str, Any]], List[DiagnosticIssue]]:
        """基于底层指针与几何坐标重建网络，并运行 5 大类错误检测规则。"""
        issues: List[DiagnosticIssue] = []
        roots = self.wire_roots(wires, junctions)
        pin_lookup: Dict[str, Tuple[ExtractedComponent, ExtractedPinState]] = {}
        for comp in components:
            for p in comp.pins:
                pkey = f"{comp.ref}.{p.pin_name}"
                pin_lookup[pkey] = (comp, p)

        # 汇总所有连通网络（至少包含 1 个引脚且 wire_ptr != 0）
        groups: Dict[int, List[str]] = defaultdict(list)
        for pkey, (_comp, p) in pin_lookup.items():
            if p.wire_ptr != 0:
                groups[roots.get(p.wire_ptr, p.wire_ptr)].append(pkey)

        reconstructed_nets: List[Dict[str, Any]] = []
        pin_to_net_members: Dict[str, List[str]] = {}
        for idx, (_root, members) in enumerate(sorted(groups.items(), key=lambda kv: sorted(kv[1])), start=1):
            is_vcc = any(pin_lookup[m][0].device == "POWER" for m in members)
            is_gnd = any(pin_lookup[m][0].device == "GROUND" for m in members)
            labels = {pin_lookup[m][0].properties['LABEL'] for m in members if pin_lookup[m][0].device == 'POWER'}
            if len(labels) > 1:
                raise ValueError(f'不同供电电压短接 {sorted(labels)}')
            net_type = f"POWER ({next(iter(labels))})" if is_vcc else ("GROUND (GND)" if is_gnd else "SIGNAL")
            reconstructed_nets.append(
                {
                    "net_id": f"NET_{idx:02d}",
                    "type": net_type,
                    "pins": sorted(members),
                }
            )
            for m in members:
                pin_to_net_members[m] = sorted(members)

        # =====================================================================
        # 规则 1：检测「视觉假连线 / 虚接」(FAKE_CONNECTION)
        # 判定：引脚 wire_ptr == 0（底层未连接），但图上存在「悬空导线端点」（未绑定到任何已连引脚或结点）
        #       落在距离该引脚 tip_xy 或 root_xy <= 1.5 格范围内！
        # =====================================================================
        attached_endpoints: Set[Tuple[int, int]] = set()
        for _pk, (_c, p_st) in pin_lookup.items():
            if p_st.wire_ptr != 0:
                attached_endpoints.add(_to_half(p_st.tip_xy))
        for junc in junctions:
            attached_endpoints.add(_to_half(junc.pos))

        dangling_wire_endpoints: List[Point2D] = []
        for w in wires:
            if w.points:
                for ep in (w.points[0], w.points[-1]):
                    if _to_half(ep) not in attached_endpoints:
                        dangling_wire_endpoints.append(ep)

        for pkey, (comp, p) in pin_lookup.items():
            if p.wire_ptr != 0:
                continue
            tx, ty = p.tip_xy
            rx, ry = p.root_xy
            near_dist: Optional[float] = None
            for wx, wy in dangling_wire_endpoints:
                d_tip = math.hypot(wx - tx, wy - ty)
                d_root = math.hypot(wx - rx, wy - ry)
                d = min(d_tip, d_root)
                if d <= 1.5 and (near_dist is None or d < near_dist):
                    near_dist = round(d, 2)

            if near_dist is not None:
                issues.append(
                    DiagnosticIssue(
                        code="FAKE_CONNECTION",
                        severity="ERROR",
                        title=f"视觉假连线/虚接: {comp.ref}.{p.pin_name} (Pin {p.pin_number})",
                        detail=(
                            f"{comp.ref} ({comp.device}) 的引脚 {p.pin_name} (啮合点 {p.tip_xy}) 底层导线指针为 0（断路），"
                            f"但距其 {near_dist} 格处存在导线端点。画线时未准确点击在引脚外端尖端上。"
                        ),
                        suggestion=f"删除 {comp.ref}.{p.pin_name} 附近的虚接导线，重新对准引脚外端啮合点 {p.tip_xy} 连接。",
                        grid_xy=p.tip_xy,
                        refs=[comp.ref],
                    )
                )

        # =====================================================================
        # 规则 2：检测「电气短路与多驱动输出冲突」(ELECTRICAL_CONTENTION)
        # =====================================================================
        for rnet in reconstructed_nets:
            members = rnet["pins"]
            has_pwr = any(pin_lookup[m][0].device == "POWER" for m in members)
            has_gnd = any(pin_lookup[m][0].device == "GROUND" for m in members)
            if has_pwr and has_gnd:
                p_xy = pin_lookup[members[0]][1].tip_xy
                issues.append(
                    DiagnosticIssue(
                        code="POWER_GROUND_SHORT",
                        severity="ERROR",
                        title=f"电源与地直接短路 ({rnet['net_id']})",
                        detail=f"网络 {members} 同时连接了 +5V (POWER) 与 GND (GROUND)，将导致电源死短路。",
                        suggestion="检查该网络的电源与地终端，断开错误短接的支路。",
                        grid_xy=p_xy,
                        refs=[pin_lookup[m][0].ref for m in members],
                    )
                )

            # 检查是否有 >= 2 个强输出源（OUTPUT 引脚、DCLOCK.OUT、LOGICSTATE.Q0）短接在一起
            output_pins: List[str] = []
            for m in members:
                c_obj, p_obj = pin_lookup[m]
                if c_obj.device in ("DCLOCK", "LOGICSTATE") or p_obj.pin_type == "OUTPUT":
                    output_pins.append(m)
            if len(output_pins) >= 2:
                p_xy = pin_lookup[output_pins[0]][1].tip_xy
                issues.append(
                    DiagnosticIssue(
                        code="OUTPUT_CONTENTION",
                        severity="ERROR",
                        title=f"多输出引脚驱动冲突: {', '.join(output_pins)}",
                        detail=f"同一网络中同时存在多个输出驱动源 {output_pins}，高低电平时将产生逻辑冲突 (Contention)。",
                        suggestion="确保每个信号网络仅由 1 个输出引脚或激励源驱动。",
                        grid_xy=p_xy,
                        refs=[pin_lookup[m][0].ref for m in output_pins],
                    )
                )
            elif len(output_pins) == 1 and (has_pwr or has_gnd):
                out_m = output_pins[0]
                rail = "+5V" if has_pwr else "GND"
                p_xy = pin_lookup[out_m][1].tip_xy
                issues.append(
                    DiagnosticIssue(
                        code="OUTPUT_SHORT_TO_RAIL",
                        severity="ERROR",
                        title=f"输出引脚直接短接至电源轨: {out_m} <-> {rail}",
                        detail=f"输出引脚 {out_m} 被直接连到了固定电源轨 {rail}，无法正常翻转电平。",
                        suggestion=f"断开 {out_m} 与 {rail} 的连接。",
                        grid_xy=p_xy,
                        refs=[pin_lookup[out_m][0].ref],
                    )
                )

        # =====================================================================
        # 规则 3：核心数字芯片关键控制脚/输入脚悬空诊断 (FLOATING_PIN)
        # =====================================================================
        fake_connected_pins = {
            f"{i.refs[0]}.{i.title.split(':')[1].strip().split(' ')[0].split('.')[1]}"
            for i in issues
            if i.code == "FAKE_CONNECTION" and i.refs
        }

        for comp in components:
            dev = comp.device.upper()
            if comp.kind != "component":
                continue

            pin_map = {p.pin_name.upper(): p for p in comp.pins}

            # 3A. 74LS160 / 74LS161 / 74LS162 / 74LS163 同步计数器专项诊断
            if dev in ("74LS160", "74LS161", "74LS162", "74LS163"):
                critical_ctrl = [
                    ("CLK", "时钟输入端 CLK(Pin 2) 悬空，计数器无法获得计数脉冲"),
                    ("MR", "异步清零端 MR(/CLR, Pin 1) 悬空，计数器可能随时被误清零（正常计数应接 +5V 或清零反馈门输出）"),
                    ("LOAD", "同步置数端 LOAD(/SPE, Pin 9) 悬空，可能触发误置数（不置数时应接 +5V）"),
                    ("ENP", "计数使能端 ENP(Pin 7) 悬空，计数器禁止计数（应接 +5V 或前级进位 RCO）"),
                    ("ENT", "计数及进位使能端 ENT(Pin 10) 悬空，计数器禁止计数且无进位（应接 +5V 或前级 RCO）"),
                ]
                for pname, reason in critical_ctrl:
                    p = pin_map.get(pname)
                    if p and p.wire_ptr == 0 and f"{comp.ref}.{p.pin_name}" not in fake_connected_pins:
                        issues.append(
                            DiagnosticIssue(
                                code="FLOATING_CONTROL_PIN",
                                severity="ERROR",
                                title=f"计数器关键控制端悬空: {comp.ref}.{pname} (Pin {p.pin_number})",
                                detail=f"{comp.ref} ({dev}) 的 {reason}。",
                                suggestion=f"将 {comp.ref}.{pname} 连接到正确的控制信号或 +5V (POWER)。",
                                grid_xy=p.tip_xy,
                                refs=[comp.ref],
                            )
                        )
                    elif p and p.wire_ptr != 0 and pname in ("MR", "LOAD", "ENP", "ENT"):
                        # 检查 MR / LOAD / ENP / ENT 是否被错误地死接到了 GND！
                        members = pin_to_net_members.get(f"{comp.ref}.{p.pin_name}", [])
                        if any(pin_lookup[m][0].device == "GROUND" for m in members):
                            issues.append(
                                DiagnosticIssue(
                                    code="CONTROL_PIN_LOCKED_LOW",
                                    severity="ERROR",
                                    title=f"计数器控制端被锁死在低电平 GND: {comp.ref}.{pname}",
                                    detail=(
                                        f"{comp.ref} ({dev}) 的 {pname} (Pin {p.pin_number}) 被直接接地 (GND)，"
                                        f"导致芯片长期处于{'清零锁死' if pname == 'MR' else ('置数锁死' if pname == 'LOAD' else '禁止计数')}状态，无法计数！"
                                    ),
                                    suggestion=f"将 {comp.ref}.{pname} 改接至 +5V (POWER) 或反馈门输出。",
                                    grid_xy=p.tip_xy,
                                    refs=[comp.ref],
                                )
                            )

            # 3B. 74LS74 / 74LS112 触发器专项诊断
            elif dev in ("74LS74", "74LS112"):
                req_pins = ["CLK", "S", "R"] + (["D"] if dev == "74LS74" else ["J", "K"])
                for pname in req_pins:
                    p = pin_map.get(pname)
                    if p and p.wire_ptr == 0 and f"{comp.ref}.{p.pin_name}" not in fake_connected_pins:
                        issues.append(
                            DiagnosticIssue(
                                code="FLOATING_FF_PIN",
                                severity="ERROR" if pname in ("CLK", "D", "J", "K") else "WARNING",
                                title=f"触发器输入/控制端悬空: {comp.ref}.{pname} (Pin {p.pin_number})",
                                detail=f"{comp.ref} ({dev}) 的 {pname} 引脚未连接（异步端 S/R 不使用时应接 +5V 高电平）。",
                                suggestion=f"将 {comp.ref}.{pname} 连接至激励源、反馈线或 +5V。",
                                grid_xy=p.tip_xy,
                                refs=[comp.ref],
                            )
                        )

            # 3C. 逻辑门 (74LS00 / 74LS10 / 74LS04 / 74LS08 / 74LS32) 输入或输出悬空
            elif any(dev.startswith(g) for g in ("74LS00", "74LS10", "74LS04", "74LS08", "74LS32")):
                for p in comp.pins:
                    if p.wire_ptr == 0 and f"{comp.ref}.{p.pin_name}" not in fake_connected_pins:
                        issues.append(
                            DiagnosticIssue(
                                code="FLOATING_GATE_PIN",
                                severity="ERROR",
                                title=f"逻辑门引脚悬空: {comp.ref}:{comp.part}.{p.pin_name} (Pin {p.pin_number})",
                                detail=f"逻辑门 {comp.ref}:{comp.part} ({dev}) 的引脚 {p.pin_name} 悬空，将导致组合逻辑反馈失效。",
                                suggestion=f"检查 {comp.ref}:{comp.part}.{p.pin_name} 的连接。",
                                grid_xy=p.tip_xy,
                                refs=[comp.ref],
                            )
                        )

            # =================================================================
            # 规则 4：LED 极性反接 & 7SEG-BCD 数码管高低位颠倒诊断
            # =================================================================
            elif dev.startswith("LED"):
                pa = pin_map.get("A")
                pk = pin_map.get("K")
                if pa and pk:
                    if pa.wire_ptr == 0 or pk.wire_ptr == 0:
                        missing_p = pa if pa.wire_ptr == 0 else pk
                        issues.append(
                            DiagnosticIssue(
                                code="LED_OPEN_CIRCUIT",
                                severity="ERROR",
                                title=f"LED 未构成完整电流回路: {comp.ref}.{missing_p.pin_name}",
                                detail=f"{comp.ref} ({dev}) 的引脚 {missing_p.pin_name} 未连接，LED 无法点亮。",
                                suggestion=f"将 {comp.ref}.A 接驱动输出，{comp.ref}.K 接 GROUND。",
                                grid_xy=missing_p.tip_xy,
                                refs=[comp.ref],
                            )
                        )
                    else:
                        a_members = pin_to_net_members.get(f"{comp.ref}.A", [])
                        k_members = pin_to_net_members.get(f"{comp.ref}.K", [])
                        a_is_gnd = any(pin_lookup[m][0].device == "GROUND" for m in a_members)
                        k_is_pwr = any(pin_lookup[m][0].device == "POWER" for m in k_members)
                        k_is_out = any(pin_lookup[m][1].pin_type == "OUTPUT" for m in k_members if m != f"{comp.ref}.K")
                        if a_is_gnd or k_is_pwr or (a_is_gnd and k_is_out):
                            issues.append(
                                DiagnosticIssue(
                                    code="LED_REVERSED_POLARITY",
                                    severity="ERROR",
                                    title=f"LED 正负极接反: {comp.ref}",
                                    detail=f"{comp.ref} 的阳极 A 被接地或阴极 K 被接到了驱动输出/高电平，反向偏置导致 LED 永远不亮。",
                                    suggestion=f"调换 {comp.ref} 的阳极 A 与阴极 K 连接（阳极 A 接信号输出，阴极 K 接 GND）。",
                                    grid_xy=pa.tip_xy,
                                    refs=[comp.ref],
                                )
                            )

            elif dev.startswith("7SEG"):
                # 检查 D0..D3 是否悬空，以及是否与计数器的 Q0..Q3 高低位颠倒（如 Q0 接到了 D3）
                for d_idx in range(4):
                    pname = f"D{d_idx}"
                    p = pin_map.get(pname)
                    if not p:
                        continue
                    if p.wire_ptr == 0 and f"{comp.ref}.{pname}" not in fake_connected_pins:
                        issues.append(
                            DiagnosticIssue(
                                code="FLOATING_7SEG_PIN",
                                severity="ERROR",
                                title=f"数码管 BCD 输入端悬空: {comp.ref}.{pname}",
                                detail=f"七段数码管 {comp.ref} 的 {pname} 脚未连接，将导致显示数字缺位或乱码。",
                                suggestion=f"将 {comp.ref}.{pname} 连接至计数器的 Q{d_idx} 输出端。",
                                grid_xy=p.tip_xy,
                                refs=[comp.ref],
                            )
                        )
                    elif p.wire_ptr != 0:
                        members = pin_to_net_members.get(f"{comp.ref}.{pname}", [])
                        for m in members:
                            if m.endswith(f".Q{3 - d_idx}") and d_idx in (0, 3):
                                issues.append(
                                    DiagnosticIssue(
                                        code="7SEG_BIT_ORDER_REVERSED",
                                        severity="WARNING",
                                        title=f"数码管 BCD 高低位顺序疑似颠倒: {comp.ref}.{pname} <-> {m}",
                                        detail=(
                                            f"{comp.ref}.{pname} ({'最低位 LSB' if d_idx == 0 else '最高位 MSB'}) "
                                            f"连到了计数器的 {m}，会导致数码管跳字顺序变成 0->8->4->C 乱码！"
                                        ),
                                        suggestion=f"请确认 {comp.ref} 的 D0..D3 依次对应计数器的 Q0(QA)..Q3(QD)。",
                                        grid_xy=p.tip_xy,
                                        refs=[comp.ref, m.split(".", 1)[0]],
                                    )
                                )

        # =====================================================================
        # 规则 5：若提供了期望参考电路 `expected_schematic`，执行拓扑 Diff 诊断
        # =====================================================================
        if expected_schematic is not None:
            self._diff_against_expected(
                components=components,
                reconstructed_nets=reconstructed_nets,
                pin_lookup=pin_lookup,
                expected_sch=expected_schematic,
                issues=issues,
            )

        return reconstructed_nets, issues

    @staticmethod
    def _diff_against_expected(
        components: List[ExtractedComponent],
        reconstructed_nets: List[Dict[str, Any]],
        pin_lookup: Dict[str, Tuple[ExtractedComponent, ExtractedPinState]],
        expected_sch: Schematic,
        issues: List[DiagnosticIssue],
    ) -> None:
        """对比工程实际连接与参考标准 `Schematic` 的差异，指出具体漏连或错连的引脚对。"""
        actual_sig_sets: Set[FrozenSet[str]] = set()
        actual_pwr_pins: Set[str] = set()
        actual_gnd_pins: Set[str] = set()

        for rnet in reconstructed_nets:
            non_terms = {
                m.upper()
                for m in rnet["pins"]
                if pin_lookup[m][0].kind != "terminal"
            }
            if rnet["type"].startswith("POWER"):
                actual_pwr_pins.update(non_terms)
            elif rnet["type"].startswith("GROUND"):
                actual_gnd_pins.update(non_terms)
            elif len(non_terms) >= 2:
                actual_sig_sets.add(frozenset(non_terms))

        exp_sig_sets: Set[FrozenSet[str]] = set()
        exp_pwr_pins: Set[str] = set()
        exp_gnd_pins: Set[str] = set()

        for net in expected_sch.nets:
            non_terms = {
                f"{p.ref.upper()}.{p.pin.upper()}"
                for p in net.pins
                if expected_sch.components[p.ref].footprint.kind != "terminal"
            }
            if net.is_power:
                exp_pwr_pins.update(non_terms)
            elif net.is_ground:
                exp_gnd_pins.update(non_terms)
            elif len(non_terms) >= 2:
                exp_sig_sets.add(frozenset(non_terms))

        for miss_pwr in sorted(exp_pwr_pins - actual_pwr_pins):
            xy = pin_lookup[miss_pwr][1].tip_xy if miss_pwr in pin_lookup else None
            issues.append(
                DiagnosticIssue(
                    code="TOPOLOGY_MISSING_POWER",
                    severity="ERROR",
                    title=f"未按要求接 +5V 电源: {miss_pwr}",
                    detail=f"对比目标电路规范，引脚 {miss_pwr} 应当接入 +5V (POWER)，但当前工程中未接。",
                    suggestion=f"将 {miss_pwr} 连接到 +5V (POWER) 终端。",
                    grid_xy=xy,
                    refs=[miss_pwr.split(".", 1)[0]],
                )
            )

        for miss_gnd in sorted(exp_gnd_pins - actual_gnd_pins):
            xy = pin_lookup[miss_gnd][1].tip_xy if miss_gnd in pin_lookup else None
            issues.append(
                DiagnosticIssue(
                    code="TOPOLOGY_MISSING_GROUND",
                    severity="ERROR",
                    title=f"未按要求接 GND 地: {miss_gnd}",
                    detail=f"对比目标电路规范，引脚 {miss_gnd} 应当接入 GND (GROUND)，但当前工程中未接。",
                    suggestion=f"将 {miss_gnd} 连接到 GROUND 终端。",
                    grid_xy=xy,
                    refs=[miss_gnd.split(".", 1)[0]],
                )
            )

        for miss_net in sorted(exp_sig_sets - actual_sig_sets, key=lambda s: sorted(s)):
            pins_list = sorted(miss_net)
            xy = None
            for pm in pins_list:
                if pm in pin_lookup:
                    xy = pin_lookup[pm][1].tip_xy
                    break
            issues.append(
                DiagnosticIssue(
                    code="TOPOLOGY_MISMATCH",
                    severity="ERROR",
                    title=f"信号连接与目标电路不符: {' <-> '.join(pins_list)}",
                    detail=f"目标电路要求 {pins_list} 互连，但当前工程中未正确建立该连接。",
                    suggestion=f"检查并连接 {' 与 '.join(pins_list)}。",
                    grid_xy=xy,
                    refs=[p.split(".", 1)[0] for p in pins_list],
                )
            )

        for kind, extras in (
            ("POWER", actual_pwr_pins - exp_pwr_pins),
            ("GROUND", actual_gnd_pins - exp_gnd_pins),
        ):
            for pin in sorted(extras):
                issues.append(DiagnosticIssue(
                    code=f"TOPOLOGY_EXTRA_{kind}", severity="ERROR",
                    title=f"额外接入 {kind}: {pin}", detail=f"目标电路未将 {pin} 接到 {kind}。",
                    suggestion="检查端口分配和电源终端。", refs=[pin.split('.', 1)[0]],
                    grid_xy=pin_lookup[pin][1].tip_xy if pin in pin_lookup else None,
                ))
        for extra in sorted(actual_sig_sets - exp_sig_sets, key=sorted):
            pins = sorted(extra)
            issues.append(DiagnosticIssue(
                code="TOPOLOGY_EXTRA_SIGNAL", severity="ERROR",
                title=f"额外信号连接: {' <-> '.join(pins)}", detail=f"目标电路中不存在该网络 {pins}。",
                suggestion="检查意外短接和端口分配。", refs=[p.split('.', 1)[0] for p in pins],
                grid_xy=pin_lookup[pins[0]][1].tip_xy if pins[0] in pin_lookup else None,
            ))

    @staticmethod
    def _render_annotated_png(
        source_png: Path,
        out_png: Path,
        components: List[ExtractedComponent],
        wires: List[ExtractedWire],
        issues: List[DiagnosticIssue],
    ) -> None:
        """在 300 DPI 原生画布截图上，根据错误网格坐标自动画上红色高亮定位框与错误编号标签。"""
        from PIL import Image, ImageDraw, ImageFont

        im = Image.open(source_png).convert("RGB")
        draw = ImageDraw.Draw(im)
        try:
            font_tag = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 20)
            font_leg = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
        except Exception:
            font_tag = ImageFont.load_default()
            font_leg = ImageFont.load_default()

        # 计算画布截图左上角对应的图纸网格偏移：
        # 在 300 DPI 全页图 (3331x2581) 中，图纸原点 (0,0) 在 (1665, 1260)，1 格 = 30px。
        # 若 source_png 是裁切后的画布图，我们通过所有已知对象/导线的网格包围盒与图像前景包围盒对齐反推精确原点！
        import numpy as np

        arr = np.array(im, dtype=np.uint8)
        # 背景色 (224,224,208) 与网格线色 (204,204,188) / (186,186,170)
        is_bg = (
            ((arr[:, :, 0] == 224) & (arr[:, :, 1] == 224) & (arr[:, :, 2] == 208))
            | ((arr[:, :, 0] == 204) & (arr[:, :, 1] == 204) & (arr[:, :, 2] == 188))
            | ((arr[:, :, 0] == 186) & (arr[:, :, 1] == 186) & (arr[:, :, 2] == 170))
        )
        fg_ys, fg_xs = np.where(~is_bg)

        all_gx: List[float] = []
        all_gy: List[float] = []
        for c in components:
            all_gx.append(c.pos[0])
            all_gy.append(c.pos[1])
            for p in c.pins:
                all_gx.extend([p.root_xy[0], p.tip_xy[0]])
                all_gy.extend([p.root_xy[1], p.tip_xy[1]])
        for w in wires:
            for wx, wy in w.points:
                all_gx.append(wx)
                all_gy.append(wy)

        pitch = 30.0
        if len(fg_xs) > 0 and all_gx:
            mid_px_x = (float(fg_xs.min()) + float(fg_xs.max())) / 2.0
            mid_px_y = (float(fg_ys.min()) + float(fg_ys.max())) / 2.0
            mid_gx = (min(all_gx) + max(all_gx)) / 2.0
            mid_gy = (min(all_gy) + max(all_gy)) / 2.0
            origin_x = mid_px_x - mid_gx * pitch
            origin_y = mid_px_y + mid_gy * pitch
        else:
            origin_x, origin_y = im.width / 2.0, im.height / 2.0

        def grid_to_px(gxy: Point2D) -> Tuple[int, int]:
            px = int(round(origin_x + gxy[0] * pitch))
            py = int(round(origin_y - gxy[1] * pitch))
            return (
                max(30, min(im.width - 30, px)),
                max(30, min(im.height - 30, py)),
            )

        for idx, issue in enumerate(issues, start=1):
            if issue.grid_xy is None:
                continue
            cx, cy = grid_to_px(issue.grid_xy)
            color = (220, 20, 20) if issue.severity == "ERROR" else (230, 120, 0)
            r = 26
            # 画醒目的双层高亮圆圈与十字靶心
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=color, width=4)
            draw.ellipse((cx - r - 4, cy - r - 4, cx + r + 4, cy + r + 4), outline=(255, 255, 255), width=2)
            tag_txt = f"E{idx}"
            draw.rectangle((cx + r - 2, cy - r - 18, cx + r + 38, cy - r + 8), fill=color, outline=(255, 255, 255))
            draw.text((cx + r + 4, cy - r - 17), tag_txt, fill=(255, 255, 255), font=font_tag)

        # 在图像底部附加诊断清单横幅，方便 Agent 视觉直接读取
        if issues:
            banner_h = 36 + len(issues) * 28 + 16
            new_im = Image.new("RGB", (im.width, im.height + banner_h), (30, 34, 42))
            new_im.paste(im, (0, 0))
            bdraw = ImageDraw.Draw(new_im)
            bdraw.text(
                (20, im.height + 10),
                f"Proteus 工程自动诊断报告（共发现 {len(issues)} 处问题）：",
                fill=(255, 215, 0),
                font=font_tag,
            )
            for idx, issue in enumerate(issues, start=1):
                c_txt = (255, 110, 110) if issue.severity == "ERROR" else (255, 190, 80)
                line = f"[E{idx}] [{issue.severity}] {issue.title} —— {issue.suggestion}"
                bdraw.text((28, im.height + 40 + (idx - 1) * 28), line, fill=c_txt, font=font_leg)
            im = new_im

        out_png.parent.mkdir(parents=True, exist_ok=True)
        im.save(out_png, dpi=(300, 300))


# 标准七段数码管 (a, b, c, d, e, f, g) -> 数字真值表
_SEG7_TO_DIGIT: Dict[Tuple[int, int, int, int, int, int, int], str] = {
    (1, 1, 1, 1, 1, 1, 0): "0",
    (0, 1, 1, 0, 0, 0, 0): "1",
    (1, 1, 0, 1, 1, 0, 1): "2",
    (1, 1, 1, 1, 0, 0, 1): "3",
    (0, 1, 1, 0, 0, 1, 1): "4",
    (1, 0, 1, 1, 0, 1, 1): "5",
    (1, 0, 1, 1, 1, 1, 1): "6",
    (1, 1, 1, 0, 0, 0, 0): "7",
    (1, 1, 1, 1, 1, 1, 1): "8",
    (1, 1, 1, 1, 0, 1, 1): "9",
    (1, 0, 1, 1, 1, 1, 0): "6",  # 不带顶横的 6 变体
    (1, 1, 1, 0, 0, 1, 1): "9",  # 不带底横的 9 变体
    (0, 0, 0, 0, 0, 0, 0): "blank",
}


def read_7seg_digits_from_png(png_path: str | Path) -> List[Dict[str, Any]]:
    """从 Proteus 导出的 300 DPI 仿真原理图 PNG 中程序化读取所有七段数码管的真实显示数字。

    原理：
    - Proteus 的七段数码管面板底色为深褐红 `RGB(64, 0, 0)`；
    - 熄灭的笔画 (OFF) 为暗红 `RGB(128, 0, 0)`；
    - 点亮的笔画 (ON) 为高亮鲜红 `RGB(255, 0, 0)`！
    - 自动定位图上每个 `RGB(64, 0, 0)` 数码管矩形面板（按从左到右排序），
      在面板内部采样 `(a, b, c, d, e, f, g)` 7 个标准笔画区域的 `RGB(255, 0, 0)` 像素，
      精确解码出当前点亮的数字（0~9）。
    """
    import numpy as np
    from PIL import Image

    im = Image.open(png_path).convert("RGB")
    arr = np.array(im, dtype=np.uint8)
    body_mask = (arr[:, :, 0] == 64) & (arr[:, :, 1] == 0) & (arr[:, :, 2] == 0)
    if not np.any(body_mask):
        return []

    # 沿 X 轴投影切分出每个独立的数码管面板
    col_has_body = np.where(body_mask.sum(axis=0) > 50)[0]
    if len(col_has_body) == 0:
        return []

    panels: List[Tuple[int, int, int, int]] = []
    start_x = int(col_has_body[0])
    prev_x = start_x
    for x in col_has_body[1:]:
        ix = int(x)
        if ix - prev_x > 15:
            ys = np.where(body_mask[:, start_x : prev_x + 1].any(axis=1))[0]
            panels.append((start_x, int(ys.min()), prev_x, int(ys.max())))
            start_x = ix
        prev_x = ix
    ys = np.where(body_mask[:, start_x : prev_x + 1].any(axis=1))[0]
    panels.append((start_x, int(ys.min()), prev_x, int(ys.max())))

    results: List[Dict[str, Any]] = []
    for idx, (x0, y0, x1, y1) in enumerate(panels):
        pw = x1 - x0
        ph = y1 - y0
        if pw < 60 or ph < 80:
            continue
        panel = arr[y0 : y1 + 1, x0 : x1 + 1]
        on_mask = (panel[:, :, 0] > 220) & (panel[:, :, 1] < 30) & (panel[:, :, 2] < 30)

        def seg_is_on(rx0: float, ry0: float, rx1: float, ry1: float) -> int:
            sx0, sx1 = int(pw * rx0), int(pw * rx1)
            sy0, sy1 = int(ph * ry0), int(ph * ry1)
            region = on_mask[sy0:sy1, sx0:sx1]
            return 1 if int(region.sum()) > 80 else 0

        # 7 个标准笔画在面板内的相对几何采样窗口:
        # a: 顶横, b: 右上竖, c: 右下竖, d: 底横, e: 左下竖, f: 左上竖, g: 中横
        a = seg_is_on(0.35, 0.08, 0.65, 0.20)
        b = seg_is_on(0.68, 0.22, 0.90, 0.45)
        c = seg_is_on(0.65, 0.55, 0.88, 0.78)
        d = seg_is_on(0.35, 0.80, 0.65, 0.94)
        e = seg_is_on(0.12, 0.55, 0.34, 0.78)
        f = seg_is_on(0.15, 0.22, 0.36, 0.45)
        g = seg_is_on(0.35, 0.44, 0.65, 0.56)

        pattern = (a, b, c, d, e, f, g)
        digit = _SEG7_TO_DIGIT.get(pattern, f"unknown{pattern}")
        lit_names = [name for name, val in zip(("a", "b", "c", "d", "e", "f", "g"), pattern) if val]
        results.append(
            {
                "panel_index": idx,
                "bbox": [x0, y0, x1, y1],
                "segments": {"a": a, "b": b, "c": c, "d": d, "e": e, "f": f, "g": g},
                "lit_segments": lit_names,
                "digit": digit,
            }
        )

    return results
