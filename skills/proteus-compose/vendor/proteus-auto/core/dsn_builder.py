# -*- coding: utf-8 -*-
"""Proteus 8.17 原生 .pdsprj / ROOT.DSN 确定性二进制合成器。

设计说明：
- 基于干净的 A4 横向模板工程 (`74LS74_test.pdsprj`) 作为容器骨架；
- 动态只读提取本机 `.LIB` 中当前原理图所需的符号与器件二进制块并嵌入 `ROOT.DSN`；
- 将 Sugiyama 自动布局与 A* 自动布线的结果居中映射到 A4 图纸中央，并采用两遍序列化
  (Two-Pass Serialization) 精确计算每一条 `WIRE`、`JUNCTION`、`COMPONENT`、
  `TERMINAL` 与 `GENERATOR` 的绝对文件偏移指针；
- 最终打包为标准 `.pdsprj` ZIP 文件，交由本机 Proteus 8.17 打开执行原生 `.SDF` 编译、
  VSM 仿真与 300 DPI 位图导出验证。
"""

from __future__ import annotations

import os
import re
import struct
import time
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from core.lib_scanner import (
    DEFAULT_LIB_DIR, DEFAULT_PACKAGES, GRID_UNIT, DeviceFootprint, ProteusLibScanner,
    discover_proteus_home, static_device_records,
)
from core.models import ComponentInstance, Point2D, RoutingResult
from core.schematic import Schematic

DEFAULT_TEMPLATE_PDSPRJ: Optional[str] = os.environ.get("PROTEUS_TEMPLATE_PDSPRJ")

_BLANK_CDB_HEADER = (
    b"\x07\x00\x00\x00\x01\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00\x04ROOT\x00\x00\x00\x00\x00"
    b"\x01\x00\x00\x00\x01\x00\x00\x00\x02\x00\x00\x00\x01\x00\x00\x00\x02\x00\x00\x00\x01\x00\x00\x00\x00"
    b"\n\x00\x00\x00\x00\x00\x00\x00\x02\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00\x0cMaster Sheet"
    b"\n\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x01\x00\x00\x00\x01\x00\x00\x00\x00\x00\x01\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00"
)
_BLANK_GRAPHS_DAT = b"ISIS SCHEMATIC FILE\x1a\x00\x00\x00\x00\x00"
_BLANK_PWRRAILS_DAT = b"*RAILS\n*BINDINGS\n"
_BLANK_PROJECT_XML = (
    "<?xml version='1.0' encoding='UTF-8' standalone='yes'?>\n"
    '<PROJECT ENCODING_MIB="113" ENCODING="Windows-936">\n'
    ' <TIMESTAMP RELEASE="817" FILEVER="847" MODIFIED="1795254196" CUSTID="0" CREATED="1795254196"/>\n'
    " <VARIANTS/>\n"
    " <SCRIPTS>\n"
    "  <STRING>PWRRAILS.DAT</STRING>\n"
    " </SCRIPTS>\n"
    "</PROJECT>\n"
).encode("utf-8")


def _synthesize_blank_template_from_dtf(proteus_home: Path) -> Dict[str, bytes]:
    """直接从本机安装的 Proteus `DATA/TEMPLATES/DEFAULT.DTF` 动态构建空白双层 `.pdsprj` 内存骨架，
    彻底解除对任何外部个人 `.pdsprj` 模板文件的路径依赖。
    """
    dtf_path = proteus_home / "DATA" / "TEMPLATES" / "DEFAULT.DTF"
    if not dtf_path.is_file():
        raise FileNotFoundError(f"未找到 Proteus 默认模板文件: {dtf_path}")
    dtf = dtf_path.read_bytes()
    c1 = dtf.find(b"ISIS CIRCUIT FILE")
    pre4 = struct.unpack_from("<I", dtf, c1 - 4)[0]
    sheet_48 = dtf[c1:pre4]  # 48B 空白 ISIS CIRCUIT FILE
    c2 = c1 + len(sheet_48)
    pre4_new = c2 + len(sheet_48)
    dtf_tail = dtf[pre4:]
    # 将 DTF 的单页目录头 (24B) 升级为标准 `.pdsprj` 双页目录头 (CCT000 + __DEFAULT__, 41B)
    two_sheet_dir = (
        b"\x02\x00\x02\x00\x00\x00\x06CCT000\x02\x00"
        + struct.pack("<I", c1)
        + b"\x01\x00\x00\x00\x0b__DEFAULT__\x00\x00"
        + struct.pack("<I", c2)
    )
    dsn_bytes = (
        dtf[: c1 - 4]
        + struct.pack("<I", pre4_new)
        + sheet_48
        + sheet_48
        + two_sheet_dir
        + dtf_tail[24:]
    )
    return {
        "SCRIPTS/PWRRAILS.DAT": _BLANK_PWRRAILS_DAT,
        "ROOT.CDB": _BLANK_CDB_HEADER,
        "ROOT.DSN": dsn_bytes,
        "GRAPHS.DAT": _BLANK_GRAPHS_DAT,
        "PROJECT.XML": _BLANK_PROJECT_XML,
    }

# Proteus ISIS 标准 WIRE 样式头 (33 字节: 4B len=29 + 29B style body)
WIRE_STYLE_HEADER = (
    b"\x1d\x00\x00\x00"
    b"\x00\xc0\x9e\x00\x00\xa0\xa0\xa0\x00\x01\xff\xff\xff\x00\xff\xff\xff\x00\x02\x7fWIRE\x00\x00\x00"
)


def _nm(grid_val: float) -> int:
    """网格坐标 -> Proteus 内部 32 位整数单位（1 格 = 254000）。"""
    return int(round(grid_val * GRID_UNIT))


def _to_half(pt: Point2D) -> Tuple[int, int]:
    return (int(round(pt[0] * 2)), int(round(pt[1] * 2)))


def _from_half(cell: Tuple[int, int]) -> Point2D:
    return (round(cell[0] / 2.0, 3), round(cell[1] / 2.0, 3))


def _pack_label(
    text: str,
    x_nm: int,
    y_nm: int,
    style_name: str,
    font_h: int = 0x0003E030,
    font_w: int = 0x000319C0,
    color: int = 0x0000C0C0,
    flags_extra: int = 0x00000001,
    justify: int = 0x0000,
    style_flags: int = 0x01,
    vis_byte: int = 0x01,
) -> bytes:
    """序列化 Proteus ISIS 文本标签块（COMPONENT ID / VALUE / PROPERTIES / TERMINAL / GENERATOR）。"""
    raw_txt = text.encode("latin1", errors="replace")
    if len(raw_txt) > 250:
        raw_txt = raw_txt[:250]
    style_b = style_name.encode("latin1") + b"\x00"
    # 样式子块：font_h(4) + font_w(4) + color(4) + style_flags(1) + 0x20 + 0xff + vis_byte(1) + "Default Font\0" + style_name\0 + 5x00?
    # 严格对照 Seq04 / TTLClock 实测字节布局：
    #   \xff + 1B len + raw_txt
    #   x(4) + y(4) + ang(2=0) + justify(2) + pad(2) + style_rec_len(4)
    #   style_rec: font_h(4) + font_w(4) + color(4) + style_flags(1) + 0x20 + 0xff + vis_byte(1) + "Default Font\0" + style_name\0 + 4x00
    style_body = (
        struct.pack("<IIIBBBB", font_h, font_w, color, style_flags, 0x20, 0xFF, vis_byte)
        + b"Default Font\x00"
        + style_b
        + b"\x00\x00\x00\x00"
    )
    return (
        b"\xff"
        + struct.pack("<B", len(raw_txt))
        + raw_txt
        + struct.pack("<iiHHHI", x_nm, y_nm, 0, justify, flags_extra, len(style_body) + 4)
        + style_body
    )


def _extract_raw_symbol_from_syslib(
    lib_dir: Path, sym_name: str
) -> Optional[Tuple[int, bytes]]:
    """从本地 SYSTEM.LIB 只读提取指定符号的 (timestamp, raw_blob)。"""
    sys_path = lib_dir / "SYSTEM.LIB"
    if not sys_path.is_file():
        return None
    data = sys_path.read_bytes()
    target = sym_name.encode("latin1") + b"\x00"
    max_slots = min(len(data) // 80, 1000)
    for i in range(1, max_slots):
        rec = data[i * 80 : (i + 1) * 80]
        if rec.startswith(target):
            f_off, ts = struct.unpack_from("<II", rec, 64)
            blen = struct.unpack_from("<I", data, f_off)[0]
            return ts, data[f_off : f_off + blen]
    return None


def _extract_raw_device_from_lib(
    scanner: ProteusLibScanner, device_name: str
) -> Tuple[str, int, bytes, Optional[Tuple[str, int, bytes]], str, int]:
    """从本地 DEVICE LIBRARY 只读提取器件条目及关联的 [PINOUT] 条目。

    返回：(real_name, ts, dev_blob, pinout_tuple_or_None, default_props_str, n_frames)
    """
    key = device_name.upper()
    lib_name = scanner._name_to_lib[key]
    data = scanner._get_lib_bytes(lib_name)
    _ver, cap, _cnt, _unk = struct.unpack_from("<IIII", data, 16)

    entries_meta: Dict[str, Tuple[int, int]] = {}
    real_name = device_name
    for i in range(cap):
        rec = data[32 + i * 80 : 32 + (i + 1) * 80]
        if len(rec) < 80 or rec[0] == 0:
            continue
        nm = rec[:64].split(b"\x00", 1)[0].decode("latin1", errors="ignore")
        f_off, ts = struct.unpack_from("<II", rec, 64)
        entries_meta[nm] = (f_off, ts)
        if nm.upper() == key:
            real_name = nm

    f_off, ts = entries_meta[real_name]
    tlen = struct.unpack_from("<I", data, f_off)[0]
    dev_blob = data[f_off : f_off + tlen]
    n_frames = struct.unpack_from("<H", dev_blob, 10)[0]

    # 提取 {*DEVICE} 中的 PINOUT 与 {*COMPONENT} 中的默认属性行
    pinout_tuple = None
    default_props = ""
    txt_pos = dev_blob.find(b"{*DEVICE}")
    if txt_pos != -1:
        txt = dev_blob[txt_pos:].split(b"\x00", 1)[0].decode("latin1", errors="ignore")
        m_po = re.search(r"^PINOUT=(.+)$", txt, re.M)
        if m_po:
            po_name = f"[{m_po.group(1).strip()}]"
            if po_name in entries_meta:
                po_off, po_ts = entries_meta[po_name]
                po_len = struct.unpack_from("<I", data, po_off)[0]
                po_blob = data[po_off : po_off + po_len]
                pinout_tuple = (po_name, po_ts, po_blob)

        m_comp = re.search(r"\{\*COMPONENT\}\s*(.*?)(?:\{\*|^\*PINOUT|\Z)", txt, re.S | re.M)
        if m_comp:
            lines = [ln.strip() for ln in m_comp.group(1).splitlines() if ln.strip().startswith("{")]
            if lines:
                default_props = "\n".join(lines) + "\n"

    return real_name, ts, dev_blob, pinout_tuple, default_props, n_frames


def _package_symbol(blob: bytes, fp: DeviceFootprint) -> bytes:
    """按封装重建静态 DEVICE 的编号与占位槽，保留图形帧、槽序、几何和模型属性。"""
    head, records, props = static_device_records(blob)
    if [name for _, name, _ in records] != [pin.name for pin in fp.pins]:
        raise ValueError(f"{fp.name} DEVICE PIN 槽位与器件库不符")
    pins = bytearray()
    for prefix, name, _ in records:
        number = "" if name in fp.unavailable_pins else fp.package_pins[name][0]
        # 通用 DIE 的供电、输入等类型仅适用于引出的焊盘。保留空槽供模型按原序索引。
        if fp.is_f401_placeholder(name):
            prefix = b"\0" + prefix[1:]  # PASSIVE，保留可见性标志、坐标与 PIN 符号
        pins += prefix + name.encode("latin1") + b"\0" + number.encode("ascii") + b"\0"
    # frame_len 只覆盖本体图元。可变长 PIN 表影响 DEVICE 总长和属性区起点。
    offset = len(head) + len(pins)
    return struct.pack("<II", offset + len(props), offset) + head[8:] + pins + props


def _read_dsn_table(dsn: bytes, start: int) -> tuple[dict[str, tuple[int, bytes]], int]:
    """按条目长度读取 DSN 符号表或器件表，保留时间戳和原始定义。"""
    entries = {}
    pos = start
    while pos < len(dsn):
        size = dsn[pos]
        if not size:
            return entries, pos
        stamp = pos + 1 + size
        name = dsn[pos + 1:stamp].decode("latin1")
        if stamp + 8 > len(dsn) or name in entries:
            raise ValueError(f"DSN 定义截断或重名 {name!r} @ {pos}")
        ts, length = struct.unpack_from("<II", dsn, stamp)
        end = stamp + 4 + length
        if length < 4 or end > len(dsn):
            raise ValueError(f"DSN 定义长度异常 {name!r} @ {pos}")
        entries[name] = (ts, dsn[stamp + 4:end])
        pos = end
    raise ValueError("DSN 符号或器件表未正常结束")


def _merge_properties(default_props: str, overrides: Dict[str, str]) -> str:
    """将默认器件属性块与用户覆盖属性合并为 Proteus `{KEY=VALUE}\n` 格式。"""
    kv: Dict[str, str] = {}
    order: List[str] = []
    for line in default_props.splitlines():
        line = line.strip()
        if line.startswith("{") and line.endswith("}") and "=" in line:
            k, v = line[1:-1].split("=", 1)
            k = k.strip()
            kv[k] = v.strip()
            if k not in order:
                order.append(k)
    for k, v in overrides.items():
        ku = k.strip().upper()
        kv[ku] = str(v).strip()
        if ku not in order:
            order.append(ku)
    if not order:
        return ""
    return "".join(f"{{{k}={kv[k]}}}\n" for k in order)


# The active OLED stores its device name as the value label and retains a CDB record without a PCB package.
_STORED_ACTIVE_VALUE = {"OLED12864I2C"}


def _has_component_record(device, package):
    return device in _STORED_ACTIVE_VALUE or bool(package and package.upper() != "NULL")


def _component_fields(device, defaults, overrides):
    if any(key.strip().upper() == "SUBPART" for key in overrides):
        raise ValueError(f"{device} 不支持 SUBPART 属性，请用 part 选择单元")
    props = _merge_properties(defaults, overrides)
    if device.upper() not in ('RES', 'CAP', 'CRYSTAL'):
        return device, props
    # Proteus 编辑 Resistance 时只更新原生主值。附加的 VALUE 会在重开时覆盖它。
    value = re.search(r'^\{VALUE=([^}]*)\}\n', props, re.MULTILINE)
    if not value:
        return device, props
    return value[1], props[:value.start()] + props[value.end():]


def _component_ref(inst: ComponentInstance) -> str:
    fp, part = inst.footprint, inst.part
    if not inst.ref or ":" in inst.ref or not re.fullmatch(r"[A-Z]", part) or ord(part) - ord("A") >= fp.elements:
        raise ValueError(f"{inst.ref}:{part} 位号或子件无效，每个位号仅支持一个单元")
    if fp.elements == 1:
        return inst.ref
    numbers = fp.subpart_pins.get(part, {})
    if any(not numbers.get(pin.name) for pin in fp.visible_pins()):
        raise ValueError(f"{inst.ref}:{part} 子件引脚号映射不完整")
    return f"{inst.ref}:{part}"


def _dclock_properties(freq: str) -> bytes:
    # 现有原生记录将半周期按秒保存到小数点后三位。避免截断单位或静默舍入。
    match = re.fullmatch(r"([0-9]+)(?:\.([0-9]+))?Hz", freq) if isinstance(freq, str) else None
    if not match or len(freq) > 250:
        raise ValueError(f"DCLOCK FREQ 须为正数加 Hz，如 2Hz，收到 {freq!r}")
    fraction = match[2] or ""
    numerator = int(match[1] + fraction)
    if not numerator:
        raise ValueError("DCLOCK FREQ 必须大于零")
    ms, remainder = divmod(500 * 10 ** len(fraction), numerator)
    if remainder:
        raise ValueError(f"DCLOCK FREQ={freq} 的半周期不能用整毫秒精确表示")
    return (
        "{INIT=LOW}\n{START=0.00}\n{COUNT=-1}\n"
        f"{{WIDTH={ms // 1000}.{ms % 1000:03d}}}\n"
        "{MANUALEDITS=FALSE}\n{HIDDENPROPS=TRUE}\n"
    ).encode("ascii")


def _dclock_labels(ref: str, freq: str, x: int, y: int) -> bytes:
    label = f"{ref} ({freq})"
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", ref) or len(label) > 250:
        raise ValueError(f"DCLOCK 位号无效或标签超出 250 字节: {ref!r}")
    return (
        _pack_label(label, x - _nm(1.5), y + _nm(1.8), "GENERATOR LABEL",
                    color=0x0000FFFF, flags_extra=8, justify=1)
        + _pack_label("", x - _nm(1.5), y - _nm(1.2), "PROPERTIES",
                      color=0x00C0C000, flags_extra=4, justify=1, vis_byte=0)
    )


def _decompose_routed_nets_to_wires_and_junctions(
    routing: RoutingResult,
    pin_tip_cells: Set[Tuple[int, int]],
) -> Tuple[List[List[Point2D]], List[Point2D]]:
    """将 A* 布线结果无歧义拆分为独立 WIRE 折线段与 JUNCTION 结点。

    保证：
    - 每条 WIRE 的两端均落在引脚尖端或 JUNCTION 上，中间不穿过任何 JUNCTION；
    - 每个引脚尖端处仅连接 1 条 WIRE（若有多条则在该处自动建立 JUNCTION 并由引脚指向其中 1 条）；
    - 每个 JUNCTION 的度数 <= 4，与 ISIS JUNCTION 结构的 4 个指针槽完全匹配。
    """
    all_wires: List[List[Point2D]] = []
    all_junctions: List[Point2D] = []

    for net_name, rnet in routing.routed_nets.items():
        # 1. 重建当前网络的半格无向边图
        adj: Dict[Tuple[int, int], Set[Tuple[int, int]]] = defaultdict(set)
        for pl in rnet.polylines:
            for p0, p1 in zip(pl, pl[1:]):
                c0, c1 = _to_half(p0), _to_half(p1)
                if c0 == c1:
                    continue
                dx = 0 if c1[0] == c0[0] else (1 if c1[0] > c0[0] else -1)
                dy = 0 if c1[1] == c0[1] else (1 if c1[1] > c0[1] else -1)
                cur = c0
                while cur != c1:
                    nxt = (cur[0] + dx, cur[1] + dy)
                    adj[cur].add(nxt)
                    adj[nxt].add(cur)
                    cur = nxt

        if not adj:
            continue

        net_tips = {_to_half(t) for t in rnet.pin_tips}
        # 2. 找出全部拓扑关键节点（端点 deg==1、分支结点 deg>=3、或任何引脚尖端）
        key_nodes: Set[Tuple[int, int]] = set()
        for node, nbrs in adj.items():
            if len(nbrs) != 2 or node in net_tips:
                key_nodes.add(node)
            if len(nbrs) >= 3 or (node in net_tips and len(nbrs) >= 2):
                all_junctions.append(_from_half(node))

        # 3. 沿关键节点之间追踪所有极大无分支路径 -> 每条路径就是一条标准 ISIS WIRE！
        visited_edges: Set[Tuple[Tuple[int, int], Tuple[int, int]]] = set()

        def edge_key(a: Tuple[int, int], b: Tuple[int, int]) -> Tuple[Tuple[int, int], Tuple[int, int]]:
            return (a, b) if a < b else (b, a)

        for start in sorted(key_nodes):
            for nxt in sorted(adj[start]):
                ek = edge_key(start, nxt)
                if ek in visited_edges:
                    continue
                chain = [start, nxt]
                visited_edges.add(ek)
                prev, cur = start, nxt
                while cur not in key_nodes:
                    cands = [n for n in adj[cur] if n != prev]
                    if not cands:
                        break
                    nn = cands[0]
                    visited_edges.add(edge_key(cur, nn))
                    chain.append(nn)
                    prev, cur = cur, nn

                # 合并链中的连续共线点
                simp: List[Tuple[int, int]] = [chain[0]]
                for i in range(1, len(chain) - 1):
                    x0, y0 = simp[-1]
                    x1, y1 = chain[i]
                    x2, y2 = chain[i + 1]
                    if (x1 - x0) * (y2 - y1) == (y1 - y0) * (x2 - x1):
                        continue
                    simp.append(chain[i])
                if chain[-1] != simp[-1]:
                    simp.append(chain[-1])
                all_wires.append([_from_half(c) for c in simp])

    # 结点去重
    unique_juncs = sorted(set(all_junctions))
    return all_wires, unique_juncs


class DsnBuilder:
    """将已布局并布线的 `Schematic` 编译为真机 Proteus 8.17 可直接打开仿真的 `.pdsprj`。"""

    def __init__(
        self,
        template_pdsprj: Optional[str | Path] = DEFAULT_TEMPLATE_PDSPRJ,
        lib_dir: str | Path = DEFAULT_LIB_DIR,
    ) -> None:
        self.template_pdsprj = Path(template_pdsprj) if template_pdsprj else None
        self.lib_dir = Path(lib_dir)

    def build_pdsprj(self, sch: Schematic, out_pdsprj: str | Path) -> Path:
        """合成目标 `.pdsprj` 文件。"""
        if sch.routing is None:
            sch.layout_and_route()
        assert sch.routing is not None

        # 1. 读取干净模板工程的全部成员（优先使用传入模板，否则从本机 Proteus DEFAULT.DTF 动态生成）
        if self.template_pdsprj and self.template_pdsprj.is_file():
            with zipfile.ZipFile(self.template_pdsprj, "r") as zin:
                tpl_files = {name: zin.read(name) for name in zin.namelist()}
        else:
            tpl_files = _synthesize_blank_template_from_dtf(discover_proteus_home())

        dsn_tpl = tpl_files["ROOT.DSN"]

        # 2. 解析模板 ROOT.DSN 的精确节区边界
        sym_start = dsn_tpl.find(b"\xfe\xff") + 2
        existing_syms, sym_end_null = _read_dsn_table(dsn_tpl, sym_start)
        dev_marker = sym_end_null + 1
        assert dsn_tpl[dev_marker : dev_marker + 2] == b"\xfe\xff", "模板 DSN 器件表标志异常"
        dev_start = dev_marker + 2
        devices, dev_end_null = _read_dsn_table(dsn_tpl, dev_start)

        c1_tpl = dsn_tpl.find(b"ISIS CIRCUIT FILE", dev_end_null)
        c2_tpl = dsn_tpl.find(b"ISIS CIRCUIT FILE", c1_tpl + 20)
        pre4_tpl = struct.unpack_from("<I", dsn_tpl, c1_tpl - 4)[0]

        od1_tpl = dsn_tpl.find(b"OBJECT DATA\x00", c1_tpl)
        od2_tpl = dsn_tpl.find(b"OBJECT DATA\x00", c2_tpl)
        sheet1_header = dsn_tpl[c1_tpl : od1_tpl + 12]  # 含 "OBJECT DATA\x00"
        # 默认清空 Master Sheet 中的蓝色 A4 坐标外框与右下角 @AUTHOR 标题栏，保持画布纯粹干净
        if od2_tpl != -1:
            master_sheet_bytes = dsn_tpl[c2_tpl : od2_tpl + 12] + b"\xff"
        else:
            master_sheet_bytes = dsn_tpl[c2_tpl:pre4_tpl]
        tail_bytes_tpl = dsn_tpl[pre4_tpl:]

        # 3. 收集并从本地 .LIB 提取缺失的符号与器件定义块
        needed_syms: Set[str] = set()
        needed_devs: Dict[str, Tuple[str, int, bytes, Optional[Tuple[str, int, bytes]], str, int]] = {}
        packaged: dict[str, DeviceFootprint] = {}

        for inst in sch.components.values():
            if inst.footprint.kind == "generator":
                needed_syms.update(["$DCLOCK0", "$DCLOCK1"])
            elif inst.footprint.kind == "terminal":
                for p in inst.footprint.pins:
                    needed_syms.add(p.pin_symbol)
            else:
                for p in inst.footprint.pins:
                    needed_syms.add(p.pin_symbol)
                key = inst.device.upper()
                if key in DEFAULT_PACKAGES:
                    fp = packaged.setdefault(key, inst.footprint)
                    if fp.package != inst.footprint.package:
                        raise ValueError(f"同一张图的 {key} 共用 DEVICE 定义，封装须一致")
                    if not fp.package or any(k.strip().upper() == "PACKAGE" and v != fp.package
                                             for k, v in inst.properties.items()):
                        raise ValueError(f"{inst.ref} PACKAGE 与接线时选定的封装 {fp.package} 不符")
                if key not in needed_devs:
                    name, ts, blob, po, defaults, frames = _extract_raw_device_from_lib(sch.scanner, inst.device)
                    if key in packaged:
                        blob = _package_symbol(blob, packaged[key])
                        defaults = _merge_properties(defaults, {"PACKAGE": packaged[key].package})
                        devices[name] = (ts, blob)
                    needed_devs[key] = name, ts, blob, po, defaults, frames

        extra_sym_chunks = bytearray()
        for sym in sorted(needed_syms):
            if sym in existing_syms:
                continue
            extracted = _extract_raw_symbol_from_syslib(self.lib_dir, sym)
            if extracted is not None:
                ts, blob = extracted
                sb = sym.encode("latin1")
                extra_sym_chunks += struct.pack("<B", len(sb)) + sb + struct.pack("<I", ts) + blob

        for real_name, ts, dev_blob, po_tuple, _dprops, _nframes in needed_devs.values():
            devices.setdefault(real_name, (ts, dev_blob))
            if po_tuple is not None:
                po_name, po_ts, po_blob = po_tuple
                devices.setdefault(po_name, (po_ts, po_blob))
        device_chunks = bytearray()
        for name, (ts, blob) in devices.items():
            nb = name.encode("latin1")
            device_chunks += struct.pack("<B", len(nb)) + nb + struct.pack("<I", ts) + blob

        # 4. 计算居中平移量，使整个原理图落在 A4 纸张视觉中央 (0, 0) 附近
        shift_x, shift_y = self._compute_centering_shift(sch)

        # 5. 将布线拆分为标准独立 WIRE 段与 JUNCTION 结点（应用居中平移）
        raw_tip_cells: Set[Tuple[int, int]] = set()
        for inst in sch.components.values():
            for p in inst.footprint.visible_pins():
                _, _, tip, _ = inst.pin_world_info(p.name)
                raw_tip_cells.add(_to_half(tip))

        wires_raw, juncs_raw = _decompose_routed_nets_to_wires_and_junctions(
            sch.routing, raw_tip_cells
        )
        wires: List[List[Point2D]] = [
            [(round(x + shift_x, 3), round(y + shift_y, 3)) for x, y in pl] for pl in wires_raw
        ]
        juncs: List[Point2D] = [
            (round(x + shift_x, 3), round(y + shift_y, 3)) for x, y in juncs_raw
        ]

        # 6. 拼装前缀段，确定 Root Sheet OBJECT DATA 的精确文件起始绝对偏移！
        prefix_before_pre4 = (
            dsn_tpl[:sym_end_null]
            + bytes(extra_sym_chunks)
            + dsn_tpl[sym_end_null:dev_start]
            + bytes(device_chunks)
            + b"\x00"
        )
        c1_new = len(prefix_before_pre4) + 4
        obj_base_off = c1_new + len(sheet1_header)

        # 7. 两遍序列化 Root Sheet 全部对象（精确填充每一处文件绝对偏移指针！）
        obj_bytes = self._serialize_sheet_objects_two_pass(
            sch=sch,
            needed_devs=needed_devs,
            wires=wires,
            juncs=juncs,
            shift_x=shift_x,
            shift_y=shift_y,
            obj_base_off=obj_base_off,
        )

        root_sheet_bytes = sheet1_header + obj_bytes + b"\xff"
        c2_new = c1_new + len(root_sheet_bytes)
        pre4_new = c2_new + len(master_sheet_bytes)

        # 8. 更新尾部图纸索引表中的 c1 和 c2 绝对偏移量！
        tail_new = self._patch_tail_sheet_offsets(tail_bytes_tpl, c1_tpl, c2_tpl, c1_new, c2_new)

        final_dsn = (
            prefix_before_pre4
            + struct.pack("<I", pre4_new)
            + root_sheet_bytes
            + master_sheet_bytes
            + tail_new
        )

        # 9. 生成与 ROOT.DSN 严格匹配的 Proteus 8.17 ROOT.CDB 元件数据库
        cdb_new = self._build_cdb(
            cdb_tpl=tpl_files["ROOT.CDB"],
            sch=sch,
            needed_devs=needed_devs,
        )

        # 10. 写出 .pdsprj ZIP 包
        out = Path(out_pdsprj)
        out.parent.mkdir(parents=True, exist_ok=True)
        tpl_files["ROOT.DSN"] = final_dsn
        if getattr(sch, 'power_script', None):
            tpl_files['SCRIPTS/PWRRAILS.DAT'] = sch.power_script
        tpl_files["ROOT.CDB"] = cdb_new

        # 更新 PROJECT.XML 时间戳避免缓存冲突
        now_ts = str(int(time.time()))
        if "PROJECT.XML" in tpl_files:
            xml_txt = tpl_files["PROJECT.XML"].decode("utf-8", errors="ignore")
            xml_txt = re.sub(r'MODIFIED="\d+"', f'MODIFIED="{now_ts}"', xml_txt)
            tpl_files["PROJECT.XML"] = xml_txt.encode("utf-8")

        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for fname, fdata in tpl_files.items():
                zout.writestr(fname, fdata)

        return out

    @staticmethod
    def _build_cdb(
        cdb_tpl: bytes,
        sch: Schematic,
        needed_devs: Dict[str, Tuple[str, int, bytes, Optional[Tuple[str, int, bytes]], str, int]],
    ) -> bytes:
        """按 Proteus 8.17 格式精确生成 ROOT.CDB，使每个 COMPONENT 的 uid 100% 对应。"""
        p_ms = cdb_tpl.find(b"Master Sheet") + len(b"Master Sheet")
        hdr = bytearray(cdb_tpl[: p_ms + 8])  # 含 Master Sheet + 0a 00 00 00 00 00 00 00

        comps = [inst for inst in sch.components.values() if inst.footprint.kind == "component"]

        def pstr(s: str) -> bytes:
            b = s.encode("latin1", errors="replace")[:250]
            return struct.pack("<B", len(b)) + b

        # 收集封装以及无 PCB 封装但有原生组件记录的模型。
        pkg_map: Dict[str, int] = {}
        pkg_records: List[Tuple[int, str, str, str, str, bytes]] = []

        inst_buf = bytearray()
        inst_buf += struct.pack("<I", len(comps))

        for idx, inst in enumerate(comps, start=1):
            real_name, _ts, _blob, _po, def_props, _nframes = needed_devs[inst.device.upper()]
            val_disp, props_str = _component_fields(real_name, def_props, inst.properties)
            m_pkg = re.search(r"\{PACKAGE=([^}]+)\}", props_str)
            pcb_pkg = m_pkg.group(1).strip() if m_pkg else ""
            if _has_component_record(real_name, pcb_pkg):
                if inst.ref not in pkg_map:
                    pkg_id = len(pkg_records) + 1
                    pkg_map[inst.ref] = pkg_id
                    pkg_records.append(
                        (
                            pkg_id,
                            inst.ref,
                            real_name,
                            val_disp,
                            pcb_pkg,
                            props_str.encode("latin1", errors="replace") + b"\x00",
                        )
                    )
                pkg_id = pkg_map[inst.ref]
                part_idx = max(0, ord(inst.part.upper()) - ord("A")) if inst.footprint.elements > 1 else 0
                ref_disp = _component_ref(inst)
            else:
                pkg_id = 0
                part_idx = -1
                ref_disp = inst.ref

            # uid(4), 1(4), 0(4), uid(4)
            inst_buf += struct.pack("<IIII", idx, 1, 0, idx)
            inst_buf += pstr(ref_disp)

            vis_pins = inst.footprint.visible_pins()
            part_pin_map = inst.footprint.subpart_pins.get(inst.part.upper(), {})
            inst_buf += struct.pack("<I", len(vis_pins))
            for pin in vis_pins:
                pnum = part_pin_map.get(pin.name, pin.number or "")
                inst_buf += pstr(pin.name) + pstr(pnum)

            inst_buf += struct.pack("<IIi", 0, pkg_id, part_idx)

        # 保持模板 hdr 原样（偏移 42 与 63 为 CCT000 / Master Sheet 的图纸 ID，必须与 ROOT.DSN 图纸目录严格一致！）
        pkg_buf = bytearray()
        pkg_buf += b"\x01\x00\x00\x00\x01\x00\x00\x00\x00\x00\x01\x00\x00\x00"
        pkg_buf += struct.pack("<I", len(pkg_records))
        for pkg_id, ref_base, dev_name, val_name, pcb_pkg, props_z in pkg_records:
            pkg_buf += struct.pack("<IIIII", pkg_id, 1, 0, 0, 0)
            pkg_buf += pstr(ref_base) + pstr(val_name) + pstr(dev_name) + pstr(pcb_pkg)
            pkg_buf += struct.pack("<I", len(props_z) + 4) + props_z
        pkg_buf += b"\x00\x00\x00\x00"

        return bytes(hdr) + bytes(inst_buf) + bytes(pkg_buf)

    @staticmethod
    def _compute_centering_shift(sch: Schematic) -> Tuple[float, float]:
        xs: List[float] = []
        ys: List[float] = []
        for inst in sch.components.values():
            x0, y0, x1, y1 = inst.world_bbox()
            xs.extend([x0, x1])
            ys.extend([y0, y1])
        mid_x = (min(xs) + max(xs)) / 2.0
        mid_y = (min(ys) + max(ys)) / 2.0
        # 平移为整数格，使电路居中于 A4 原点 (0, 0) 偏微上（避开右下角标题栏）
        return (float(round(-mid_x)), float(round(-mid_y + 2.0)))

    @staticmethod
    def _patch_tail_sheet_offsets(
        tail_tpl: bytes, c1_old: int, c2_old: int, c1_new: int, c2_new: int
    ) -> bytes:
        buf = bytearray(tail_tpl)
        old1 = struct.pack("<I", c1_old)
        old2 = struct.pack("<I", c2_old)
        # 图纸索引表就在 tail 最开头 64 字节内
        p1 = buf.find(old1, 0, 80)
        p2 = buf.find(old2, 0, 80)
        if p1 == -1 or p2 == -1:
            raise RuntimeError(f"未在模板尾部图纸目录中找到旧偏移 ({c1_old}, {c2_old})")
        buf[p1 : p1 + 4] = struct.pack("<I", c1_new)
        buf[p2 : p2 + 4] = struct.pack("<I", c2_new)
        return bytes(buf)

    def _serialize_sheet_objects_two_pass(
        self,
        sch: Schematic,
        needed_devs: Dict[str, Tuple[str, int, bytes, Optional[Tuple[str, int, bytes]], str, int]],
        wires: List[List[Point2D]],
        juncs: List[Point2D],
        shift_x: float,
        shift_y: float,
        obj_base_off: int,
    ) -> bytes:
        """两遍序列化全部画布对象，精确回填每个引脚/终端/激励源/结点的 WIRE 绝对偏移指针。"""
        # 顺序固定：COMPONENTs -> TERMINALs -> GENERATORs -> JUNCTIONs -> WIREs
        comps = [inst for inst in sch.components.values() if inst.footprint.kind == "component"]
        terms = [inst for inst in sch.components.values() if inst.footprint.kind == "terminal"]
        gens = [inst for inst in sch.components.values() if inst.footprint.kind == "generator"]

        # 为每个半格端点建立它关联的 wire 索引列表
        endpoint_to_wire_idxs: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        for w_idx, pl in enumerate(wires):
            if len(pl) >= 2:
                c_start = _to_half(pl[0])
                c_end = _to_half(pl[-1])
                endpoint_to_wire_idxs[c_start].append(w_idx)
                if c_end != c_start:
                    endpoint_to_wire_idxs[c_end].append(w_idx)

        # ---- Pass 1 & 2: 遵循 Proteus ISIS 的“双端点触发即时流式输出 WIRE”铁律 ----
        # 每条 WIRE 恰好被 2 个端点引用；第 2 个引用该 WIRE 的对象序列化完毕后，
        # 必须紧随该对象（按引脚/槽位先后顺序）立即输出对应的 WIRE 字节块！
        def build_all(wire_offsets: List[int]) -> Tuple[bytes, List[int]]:
            buf = bytearray()
            comp_uid = 0  # 严格从 1 起步，与 ROOT.CDB 实例 ID (1..N) 一一对应
            seen_wire_first_ep: Dict[int, Tuple[int, int]] = {}
            emitted_wires: Set[int] = set()
            measured_wire_offs: List[int] = [0] * len(wires)

            def emit_ready_wires(referenced_items: List[Tuple[int, Tuple[int, int]]]) -> None:
                ready: List[int] = []
                for wi, ep_cell in referenced_items:
                    if wi in seen_wire_first_ep:
                        if wi not in emitted_wires:
                            ready.append(wi)
                            emitted_wires.add(wi)
                    else:
                        seen_wire_first_ep[wi] = ep_cell
                for wi in ready:
                    measured_wire_offs[wi] = obj_base_off + len(buf)
                    pl = wires[wi]
                    # 铁律：WIRE 折线点序必须从「第 1 个引用它的端点」走向「第 2 个引用它的端点」，
                    # 否则 Proteus 渲染器会在两头补画斜折回线！
                    if _to_half(pl[0]) != seen_wire_first_ep[wi] and _to_half(pl[-1]) == seen_wire_first_ep[wi]:
                        pl = list(reversed(pl))
                    buf.append(0x00)
                    buf.extend(WIRE_STYLE_HEADER)
                    buf.extend(struct.pack("<H", len(pl)))
                    for wx, wy in pl:
                        buf.extend(struct.pack("<ii", _nm(wx), _nm(wy)))

            # 1. COMPONENT 对象
            for inst in comps:
                comp_uid += 1
                real_name, _ts, _blob, _po, def_props, n_frames = needed_devs[inst.device.upper()]
                is_active = n_frames > 0
                assert inst.pos is not None
                ox = inst.pos[0] + shift_x
                oy = inst.pos[1] + shift_y
                ox_nm, oy_nm = _nm(ox), _nm(oy)
                x0, y0, x1, y1 = inst.world_bbox()
                bx0_nm, by0_nm = _nm(x0 + shift_x), _nm(y0 + shift_y)
                bx1_nm, by1_nm = _nm(x1 + shift_x), _nm(y1 + shift_y)

                # 显示位号（多子件如 74LS74 / 74LS00 / 74LS10 使用 U1:A 形式）
                ref_disp = _component_ref(inst)
                val_disp, props_str = _component_fields(real_name, def_props, inst.properties)
                props_bytes = props_str.encode("latin1", errors="replace")

                # 对象头字节：0x00=静态器件, 0x08=动态 Active 器件
                buf.append(0x08 if is_active else 0x00)
                # Label 1: COMPONENT ID（LED 放在右侧避开上下引线，顶部有引脚则右移避开顶脚编号，其余放左上角）
                has_top_pin = any(p.direction == "U" for p in inst.footprint.visible_pins())
                if real_name.upper().startswith("LED"):
                    id_x_nm, id_y_nm = bx1_nm + _nm(0.6), (by0_nm + by1_nm) // 2
                elif real_name.upper() == "CAP":
                    id_x_nm, id_y_nm = bx0_nm, by1_nm + _nm(1.5)
                elif real_name.upper() in ("RES", "CRYSTAL"):
                    id_x_nm, id_y_nm = bx0_nm, by1_nm + _nm(0.2)
                elif real_name.upper().startswith("74LS"):
                    id_x_nm = bx0_nm + (_nm(3.6) if has_top_pin else 0)
                    id_y_nm = by1_nm + _nm(0.6)
                else:
                    id_x_nm, id_y_nm = bx0_nm, by1_nm + _nm(0.8)
                buf += _pack_label(
                    ref_disp,
                    id_x_nm,
                    id_y_nm,
                    "COMPONENT ID",
                    font_h=0x0005D048,
                    font_w=0x000319C0,
                    color=0x0000E0E0,
                    flags_extra=0x0000,
                    justify=0x0000,
                    style_flags=0x03,
                    vis_byte=0x01,
                )
                # Label 2: COMPONENT VALUE (主值，若器件底部有向下引出的引脚则右移避让，防止压线)
                has_bottom_pin = any(p.direction == "D" for p in inst.footprint.visible_pins())
                val_x_nm = bx0_nm + (_nm(3.6) if has_bottom_pin else 0)
                val_y_nm = by0_nm - _nm(1.1)
                if real_name.upper() in ("CAP", "CRYSTAL"):
                    val_y_nm = by0_nm - _nm(0.5)
                if real_name.upper() == "CAP":
                    val_x_nm = bx0_nm - _nm(0.5)
                    val_y_nm = by0_nm + _nm(0.1)
                buf += _pack_label(
                    val_disp if not is_active or real_name in _STORED_ACTIVE_VALUE else "",
                    val_x_nm,
                    val_y_nm,
                    "COMPONENT VALUE",
                    font_h=0x0003E030,
                    font_w=0x000319C0,
                    color=0x0000C0C0,
                    flags_extra=0x0004,
                    justify=0x0000,
                    style_flags=0x01,
                    vis_byte=0x01 if not is_active else 0x00,
                )
                # Label 3: SUBCKT NAME (Proteus 8.17 标准样式名)
                buf += _pack_label(
                    real_name,
                    val_x_nm,
                    val_y_nm,
                    "SUBCKT NAME",
                    font_h=0x0003E030,
                    font_w=0x000319C0,
                    color=0x0000C0C0,
                    flags_extra=0x0004,
                    justify=0x0000,
                    style_flags=0x00,
                    vis_byte=0x00,
                )
                # Label 4: PROPERTIES（Proteus ISIS 原生 50 字节阈值规则）
                if len(props_bytes) <= 50:
                    buf += _pack_label(
                        props_str,
                        bx0_nm,
                        by0_nm - _nm(2.2),
                        "PROPERTIES",
                        font_h=0x0003E030,
                        font_w=0x000319C0,
                        color=0x00C0C000,
                        flags_extra=0x0004,
                        justify=0x0000,
                        style_flags=0x01,
                        vis_byte=0x01,
                    )
                    buf += struct.pack("<I", len(props_bytes))
                else:
                    buf += _pack_label(
                        "",
                        bx0_nm,
                        by0_nm - _nm(2.2),
                        "PROPERTIES",
                        font_h=0x0003E030,
                        font_w=0x000319C0,
                        color=0x00C0C000,
                        flags_extra=0x0004,
                        justify=0x0000,
                        style_flags=0x01,
                        vis_byte=0x01,
                    )
                    buf += struct.pack("<I", len(props_bytes)) + props_bytes

                # 引脚数 (含隐藏电源脚，严格与 .LIB 中记录数量一致!)
                all_pins = inst.footprint.pins
                nb = real_name.encode("latin1")
                buf += struct.pack("<HB", len(all_pins), len(nb)) + nb
                # 坐标 + 旋转(0.1度) + 镜像 + comp_uid + flags(4B) + active_flag(1B) + ext814(4B)
                ang_tenth = int((inst.rotation % 360) * 10)
                buf += struct.pack(
                    "<iiHHIIBI",
                    ox_nm,
                    oy_nm,
                    ang_tenth,
                    0,
                    comp_uid,
                    0,
                    0x10 if is_active else 0x00,
                    0,
                )
                # 逐引脚写入相连 WIRE 的绝对文件偏移，并收集本组件引用的 (wire_idx, ep_cell)
                comp_widxs: List[Tuple[int, Tuple[int, int]]] = []
                for pin in all_pins:
                    if pin.hidden:
                        buf += struct.pack("<I", 0)
                        continue
                    _, _, tip, _ = inst.pin_world_info(pin.name)
                    t_cell = _to_half((round(tip[0] + shift_x, 3), round(tip[1] + shift_y, 3)))
                    w_list = endpoint_to_wire_idxs.get(t_cell, [])
                    if w_list:
                        wi = w_list[0]
                        comp_widxs.append((wi, t_cell))
                        ptr = wire_offsets[wi] if wire_offsets else 0
                    else:
                        ptr = 0
                    buf += struct.pack("<I", ptr)

                emit_ready_wires(comp_widxs)

            # 2. TERMINAL 对象 ($TERPOWER / $TERGROUND)
            for inst in terms:
                assert inst.pos is not None
                ox = inst.pos[0] + shift_x
                oy = inst.pos[1] + shift_y
                ox_nm, oy_nm = _nm(ox), _nm(oy)
                is_pwr = inst.device.upper() == "POWER"
                sym = "$TERPOWER" if is_pwr else "$TERGROUND"
                sb = sym.encode("latin1")
                lbl_txt = inst.properties.get('LABEL', '+5V') if is_pwr else ''

                buf.append(0x10)
                buf += struct.pack("<iiHHB", ox_nm, oy_nm, 0, 0, len(sb)) + sb
                buf += b"\x0d\x00\x00\x00\x00\x00"
                buf += _pack_label(
                    lbl_txt,
                    ox_nm,
                    oy_nm + (_nm(1.2) if is_pwr else _nm(-1.5)),
                    "TERMINAL LABEL",
                    font_h=0x0003E030,
                    font_w=0x000319C0,
                    color=0x00C0C000,
                    flags_extra=0x0009 if is_pwr else 0x0008,
                    justify=0x0000,
                    style_flags=0x01,
                    vis_byte=0x01,
                )
                _, _, tip, _ = inst.pin_world_info(inst.footprint.visible_pins()[0].name)
                t_cell = _to_half((round(tip[0] + shift_x, 3), round(tip[1] + shift_y, 3)))
                w_list = endpoint_to_wire_idxs.get(t_cell, [])
                term_widxs: List[Tuple[int, Tuple[int, int]]] = []
                if w_list:
                    wi = w_list[0]
                    term_widxs.append((wi, t_cell))
                    ptr = wire_offsets[wi] if wire_offsets else 0
                else:
                    ptr = 0
                buf += struct.pack("<I", ptr)
                emit_ready_wires(term_widxs)

            # 3. GENERATOR 对象 (DCLOCK)
            for g_idx, inst in enumerate(gens):
                assert inst.pos is not None
                ox = inst.pos[0] + shift_x
                oy = inst.pos[1] + shift_y
                ox_nm, oy_nm = _nm(ox), _nm(oy)
                if inst.device != "DCLOCK" or inst.part != "A" or inst.rotation:
                    raise ValueError(f"{inst.ref} 仅支持未旋转、无子件的 DCLOCK 激励源")
                if g_idx > 0xFF:
                    raise ValueError("DCLOCK 的两位十六进制 ID 已用尽")
                if inst.properties and (len(inst.properties) != 1 or next(iter(inst.properties)).upper() != "FREQ"):
                    raise ValueError(f"{inst.ref} DCLOCK 仅支持 FREQ 属性")
                freq = next(iter(inst.properties.values()), "1Hz")
                gen_uid = f"M37B349{g_idx:02X}".encode("latin1")
                sym_b = b"$DCLOCK0"
                gprops = _dclock_properties(freq)

                buf.append(0xBB)
                buf += struct.pack("<iiHHH", ox_nm, oy_nm, 0, 0, 0x0030)
                buf += struct.pack("<B", len(gen_uid)) + gen_uid
                buf += struct.pack("<B", len(sym_b)) + sym_b
                buf += _dclock_labels(inst.ref, freq, ox_nm, oy_nm)
                buf += struct.pack("<I", len(gprops)) + gprops
                _, _, tip, _ = inst.pin_world_info("OUT")
                t_cell = _to_half((round(tip[0] + shift_x, 3), round(tip[1] + shift_y, 3)))
                w_list = endpoint_to_wire_idxs.get(t_cell, [])
                gen_widxs: List[Tuple[int, Tuple[int, int]]] = []
                if w_list:
                    wi = w_list[0]
                    gen_widxs.append((wi, t_cell))
                    ptr = wire_offsets[wi] if wire_offsets else 0
                else:
                    ptr = 0
                buf += b"\x00\x01" + struct.pack("<I", ptr) + b"\x00\x00\x00\x00\x00\x04\x00\x00\x00"
                emit_ready_wires(gen_widxs)

            # 4. JUNCTION 对象 (0x01)
            for jpt in juncs:
                jc = _to_half(jpt)
                w_list = endpoint_to_wire_idxs.get(jc, [])[:4]
                ptrs = [
                    wire_offsets[w_list[k]] if (k < len(w_list) and wire_offsets) else 0
                    for k in range(4)
                ]
                buf.append(0x01)
                buf += struct.pack("<iiIIII", _nm(jpt[0]), _nm(jpt[1]), *ptrs)
                emit_ready_wires([(wi, jc) for wi in w_list])

            return bytes(buf), measured_wire_offs

        # Pass 1: 测量所有 WIRE 的绝对偏移
        _, measured_offs = build_all([])
        # Pass 2: 回填真实绝对偏移并验证长度 100% 不变
        final_bytes, verify_offs = build_all(measured_offs)
        assert verify_offs == measured_offs, "两遍序列化偏移发生漂移"
        return final_bytes
