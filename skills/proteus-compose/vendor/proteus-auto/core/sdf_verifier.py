# -*- coding: utf-8 -*-
"""Proteus 原生 `.SDF` 纯文本网表解析器与 100% 形式化集合校验器。

功能：
1. 校验 `.SDF` 文件头必须为合法 Proteus 原生网表 (`ISIS SCHEMATIC DESCRIPTION FORMAT`)；
2. 完整解析 `*PARTLIST` 与 `*NETLIST`（支持逻辑模式 `U1:A,IP,D` 与物理模式 `U1,IP,2`）；
3. 将实际连通的引脚集合与 Python `Schematic` 中声明的期望连接集合做
   **100% 集合相等比对（Exact Set Equality，含隐藏电源脚 `VCC`/`GND` 归一化与多子件规范化）**；
4. 若存在任何缺失或多余连接，详细打印每一处差异并抛出 `NetlistMismatchError`；
5. 完全匹配时输出标准签收日志：`MATCH: 100% (0 missing, 0 extra)`。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional, Set, Tuple

from core.schematic import Schematic

PinPair = Tuple[str, str]  # (REF_BASE, CANONICAL_PIN_NAME)


class NetlistMismatchError(AssertionError):
    """当 Proteus 原生 SDF 网表与声明式电路拓扑不完全一致时抛出。"""


@dataclass
class SdfNetlist:
    """解析后的 Proteus 原生 `.SDF` 网表结构。"""

    header: str
    design: str
    parts: Dict[str, str] = field(default_factory=dict)  # ref -> device_type
    nets: Dict[str, List[Tuple[str, str, str]]] = field(default_factory=dict)  # net -> [(ref, ptype, pin)]
    properties: Dict[str, Dict[str, str]] = field(default_factory=dict)


@dataclass
class VerificationResult:
    """SDF 形式化集合比对结果。"""

    matched: bool
    expected_net_count: int
    actual_net_count: int
    missing_nets: List[Set[PinPair]] = field(default_factory=list)
    extra_nets: List[Set[PinPair]] = field(default_factory=list)
    missing_parts: List[str] = field(default_factory=list)
    extra_parts: List[str] = field(default_factory=list)
    summary_line: str = ""


def parse_sdf_file(sdf_path: str | Path) -> SdfNetlist:
    """解析 Proteus 8.17 原生导出的 `.SDF` 纯文本网表文件。"""
    path = Path(sdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"SDF 网表文件不存在: {path}")

    text = path.read_text(encoding="latin1", errors="ignore")
    lines = [ln.rstrip("\r\n") for ln in text.splitlines()]
    if not lines or not lines[0].strip().startswith("ISIS SCHEMATIC DESCRIPTION FORMAT"):
        raise ValueError(f"非法 SDF 文件头（非 Proteus 原生格式）: {lines[0] if lines else '<empty>'}")

    header = lines[0].strip()
    design = ""
    for ln in lines[:12]:
        if ln.startswith("Design:"):
            design = ln.split(":", 1)[1].strip()
            break

    parts: Dict[str, str] = {}
    properties = {}
    nets: Dict[str, List[Tuple[str, str, str]]] = {}

    section = ""
    cur_net: Optional[str] = None

    for raw in lines:
        s = raw.strip()
        if not s:
            if section == "NETLIST":
                cur_net = None
            continue
        if s.startswith("*PARTLIST"):
            section = "PARTLIST"
            cur_net = None
            continue
        if s.startswith("*NETLIST"):
            section = "NETLIST"
            cur_net = None
            continue
        if s.startswith("*"):
            section = s.split(",", 1)[0].lstrip("*").strip()
            cur_net = None
            continue

        if section == "PARTLIST":
            # 例: U1:A,74LS74,74LS74,EID=1,... 或 D1,LED-RED,,...
            cols = s.split(",")
            if len(cols) >= 2:
                ref = cols[0].strip().upper()
                dev = cols[1].strip().upper()
                parts[ref] = dev
                properties[ref] = {k.strip().upper(): v.strip() for c in cols[3:] if '=' in c
                                   for k, v in [c.split('=', 1)]}

        elif section == "NETLIST":
            cols = [c.strip() for c in s.split(",")]
            if cur_net is None:
                # 网络头：例如 `#00000,2` 或 `GND,4,CLASS=POWER` 或 `VCC/VDD,3,CLASS=POWER`
                cur_net = cols[0].upper()
                nets.setdefault(cur_net, [])
            else:
                # 节点行：
                # - 3 列: `U1:A,IP,D` 或 `D1,PS,A` 或 `U1,PP,14`
                # - 2 列: `GND,PR` 或 `VCC,PT` 或 `VCC/VDD,PR` (电源轨/电源终端标记)
                if len(cols) >= 3:
                    nets[cur_net].append((cols[0].upper(), cols[1].upper(), cols[2].upper()))
                elif len(cols) == 2:
                    nets[cur_net].append((cols[0].upper(), cols[1].upper(), ""))

    return SdfNetlist(header=header, design=design, parts=parts, nets=nets, properties=properties)


def _normalize_ref_base(ref: str) -> str:
    """将多子件位号 `U1:A` 规范化为基础位号 `U1`。"""
    return ref.split(":", 1)[0].strip().upper()


def _arm_expected(sch):
    rails = {k: set() for k in ('3V3', '5V', 'GND')}
    hidden = {'VDD': '3V3', 'VSS': 'GND', 'VCC': getattr(sch, 'vcc_rail', '5V'), 'GND': 'GND'}
    parts = {r for r, c in sch.components.items() if c.footprint.kind == 'component'}
    nets, seen = set(), set()
    for net in sch.nets:
        pins = {(p.ref, p.pin.upper()) for p in net.pins if p.ref in parts}
        seen.update(pins)
        rail = sch.rail(net)
        if rail:
            rails[rail].update(pins)
        elif pins:
            nets.add(frozenset(pins))
    for ref in parts:
        fp = sch.components[ref].footprint
        for name in fp.hidden_power_pins:
            rails[hidden[name.upper()]].add((ref, name.upper()))
        # ISIS emits one unconnected node for each unbonded slot on the shared die symbol.
        for name in [p.name for p in fp.visible_pins()] + list(fp.unavailable_pins):
            pair = (ref, name.upper())
            if pair not in seen:
                nets.add(frozenset([pair]))
    nets.update(frozenset(pins | {('@RAIL', name)}) for name, pins in rails.items() if pins)
    return parts, nets


def _arm_actual(sdf, vcc_rail='5V'):
    aliases = {'+3.3V': '3V3', 'VCC/VDD': '3V3', 'VDD': '3V3', '+5V': '5V',
               'VCC': vcc_rail, 'GND': 'GND', 'VSS': 'GND'}
    nets = set()
    for entries in sdf.nets.values():
        members = {(_normalize_ref_base(ref), pin) for ref, kind, pin in entries
                   if kind not in ('PR', 'PT', 'GT', 'IT', 'OT')}
        if not members:
            continue
        if vcc_rail == '3V3' and any(ref == 'VCC/VDD' and kind == 'PR' for ref, kind, _ in entries):
            labels = {ref for ref, kind, _ in entries if kind == 'PT'}
            if labels != {'VCC'}:
                raise NetlistMismatchError(f'VCC/VDD 应只含 VCC 端子，实测 {sorted(labels)}')
        members.update(('@RAIL', aliases.get(ref, ref)) for ref, kind, pin in entries if kind in ('PR', 'PT'))
        # Never merge separate SDF nets, even if both carry the same power label.
        nets.add(frozenset(members))
    return {_normalize_ref_base(ref) for ref in sdf.parts}, nets


def _build_expected_sets(sch: Schematic) -> Tuple[Set[str], Set[FrozenSet[PinPair]]]:
    """根据声明式 `Schematic` 构建期望的器件位号集与标准网络等价类集合。

    规则说明：
    - Proteus `Netlist Compiler` 只将 `component` 类型器件列入 `*PARTLIST` 与 `*NETLIST`
      （`POWER`/`GROUND` 终端归入 `VCC`/`GND` 供电网，`DCLOCK` 激励源为模拟激励不列入物理/逻辑元件表）；
    - 若某网络只连了 `DCLOCK` 与 1 个芯片引脚（如 `U1.CLK`），它在 SDF 中表现为仅含该芯片引脚的单引脚信号网络；
      若连了 `DCLOCK` 与 2 个芯片引脚（如图 6 `U1.CLK` & `U2.CLK`），在 SDF 中表现为含这 2 个引脚的同一网络！
    - 所有芯片的隐藏电源脚（如 `VCC`, `GND`）自动并入全局 `VCC` 与 `GND` 网络。
    """
    if getattr(sch, 'arm', False):
        return _arm_expected(sch)
    expected_parts: Set[str] = set()
    vcc_set: Set[PinPair] = set()
    gnd_set: Set[PinPair] = set()
    signal_sets: List[Set[PinPair]] = []

    for ref, inst in sch.components.items():
        if inst.footprint.kind != "component":
            continue
        expected_parts.add(ref.upper())
        for hp_name in inst.footprint.hidden_power_pins:
            up = hp_name.upper()
            if up in ("VCC", "VDD", "+5V"):
                vcc_set.add((ref.upper(), "VCC"))
            elif up in ("GND", "VSS", "0V"):
                gnd_set.add((ref.upper(), "GND"))

    # 记录已被显式连线的组件引脚，以便区分「接了 DCLOCK 的单引脚时钟网络」和「真正未接线的悬空引脚」
    connected_comp_pins: Set[PinPair] = set()

    for net in sch.nets:
        comp_pins: Set[PinPair] = set()
        has_generator = False
        for p in net.pins:
            inst = sch.components[p.ref]
            if inst.footprint.kind == "component":
                pair = (p.ref.upper(), p.pin.upper())
                comp_pins.add(pair)
                connected_comp_pins.add(pair)
            elif inst.footprint.kind == "generator":
                has_generator = True

        if net.is_power:
            vcc_set.update(comp_pins)
        elif net.is_ground:
            gnd_set.update(comp_pins)
        elif len(comp_pins) >= 2:
            signal_sets.append(comp_pins)
        elif len(comp_pins) == 1 and has_generator:
            # 时钟激励源驱动单个芯片引脚（如 CLK1 -> U1.CLK），在 SDF 中表现为该引脚的独立网络
            signal_sets.append(comp_pins)

    # 所有显式声明未接线的悬空可见引脚（如 74LS160 闲置的 RCO）在 SDF 中也会形成独立单脚网
    for ref, inst in sch.components.items():
        if inst.footprint.kind != "component":
            continue
        for vp in inst.footprint.visible_pins():
            pair = (ref.upper(), vp.name.upper())
            if pair not in connected_comp_pins:
                signal_sets.append({pair})

    all_expected: Set[FrozenSet[PinPair]] = set()
    if vcc_set:
        all_expected.add(frozenset(vcc_set))
    if gnd_set:
        all_expected.add(frozenset(gnd_set))
    for s in signal_sets:
        if s:
            all_expected.add(frozenset(s))

    return expected_parts, all_expected


def _build_actual_sets(sch: Schematic, sdf: SdfNetlist) -> Tuple[Set[str], Set[FrozenSet[PinPair]]]:
    """将解析后的原生 `.SDF` 网表归一化为标准 `(REF_BASE, CANONICAL_PIN_NAME)` 等价类集合。"""
    if getattr(sch, 'arm', False):
        return _arm_actual(sdf, getattr(sch, 'vcc_rail', '5V'))
    actual_parts = {_normalize_ref_base(r) for r in sdf.parts}
    vcc_set: Set[PinPair] = set()
    gnd_set: Set[PinPair] = set()
    actual_nets: Set[FrozenSet[PinPair]] = set()

    for net_name, entries in sdf.nets.items():
        is_vcc = net_name in ("VCC", "VCC/VDD", "VDD", "+5V") or any(
            pt in ("PR", "PT") and r in ("VCC", "VCC/VDD", "+5V") for r, pt, _ in entries
        )
        is_gnd = net_name in ("GND", "GROUND", "0V") or any(
            pt in ("PR", "PT") and r in ("GND", "GROUND") for r, pt, _ in entries
        )

        members: Set[PinPair] = set()
        for raw_ref, ptype, raw_pin in entries:
            if ptype in ("PR", "PT", "GT", "IT", "OT"):
                continue
            ref_base = _normalize_ref_base(raw_ref)
            part = raw_ref.split(":", 1)[1].upper() if ":" in raw_ref else "A"
            pin_canon = raw_pin.upper()

            # 通过 Schematic 中的器件元数据将物理引脚号（如 14/7/2）映射回规范引脚名（如 VCC/GND/D）
            inst = sch.components.get(ref_base)
            if inst is not None:
                # 先检查是否匹配隐藏供电脚
                matched_hp = None
                for hp_name, hp_num in inst.footprint.hidden_power_pins.items():
                    if pin_canon == hp_name.upper() or (hp_num and pin_canon == hp_num.upper()):
                        matched_hp = "VCC" if hp_name.upper() in ("VCC", "VDD", "+5V") else "GND"
                        break
                if matched_hp is not None:
                    pin_canon = matched_hp
                else:
                    try:
                        pin_obj = inst.footprint.get_pin(pin_canon, part=part)
                        pin_canon = pin_obj.name.upper()
                    except KeyError:
                        pass

            members.add((ref_base, pin_canon))

        if is_vcc:
            vcc_set.update(members)
        elif is_gnd:
            gnd_set.update(members)
        elif members:
            actual_nets.add(frozenset(members))

    if vcc_set:
        actual_nets.add(frozenset(vcc_set))
    if gnd_set:
        actual_nets.add(frozenset(gnd_set))

    return actual_parts, actual_nets


def verify_sdf_against_schematic(
    sch: Schematic,
    sdf_path: str | Path,
    strict: bool = True,
) -> VerificationResult:
    """对原生 `.SDF` 网表与 `Schematic` 声明拓扑执行 100% Exact Set Equality 形式化比对。"""
    sdf = parse_sdf_file(sdf_path)
    exp_parts, exp_nets = _build_expected_sets(sch)
    act_parts, act_nets = _build_actual_sets(sch, sdf)

    missing_parts = sorted(exp_parts - act_parts)
    extra_parts = sorted(act_parts - exp_parts)
    missing_nets = [set(s) for s in sorted(exp_nets - act_nets, key=lambda x: sorted(x))]
    extra_nets = [set(s) for s in sorted(act_nets - exp_nets, key=lambda x: sorted(x))]

    matched = not (missing_parts or extra_parts or missing_nets or extra_nets)
    if matched:
        summary = f"MATCH: 100% (0 missing, 0 extra) [parts={len(act_parts)}, nets={len(act_nets)}]"
    else:
        summary = (
            f"MISMATCH: missing_parts={missing_parts}, extra_parts={extra_parts}, "
            f"missing_nets={len(missing_nets)}, extra_nets={len(extra_nets)}"
        )

    res = VerificationResult(
        matched=matched,
        expected_net_count=len(exp_nets),
        actual_net_count=len(act_nets),
        missing_nets=missing_nets,
        extra_nets=extra_nets,
        missing_parts=missing_parts,
        extra_parts=extra_parts,
        summary_line=summary,
    )

    if strict and not matched:
        details = [summary]
        for mn in missing_nets:
            details.append(f"  - 缺失网络: {sorted(mn)}")
        for en in extra_nets:
            details.append(f"  + 多余网络: {sorted(en)}")
        raise NetlistMismatchError("\n".join(details))

    return res
