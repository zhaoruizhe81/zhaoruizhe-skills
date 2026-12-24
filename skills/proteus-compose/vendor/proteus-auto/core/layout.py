# -*- coding: utf-8 -*-
"""Sugiyama 信号流分层自动布局器。

特性：
1. 自动识别激励源层（DCLOCK / LOGICSTATE）、核心逻辑层（74LSxx 等）、
   反馈逻辑子层（将输出反馈到前级控制端的门电路，如 74LS00 / 74LS10）
   以及输出显示层（7SEG-BCD / LED-RED）。
2. 自动将 POWER (+5V) 和 GROUND 终端就近贴合在目标引脚外侧 2~3 格空白处，
   并自动避让所有已放置器件，防止碰撞。
3. 兼容用户通过 `at=(col, row)` 显式指定任意器件坐标，其余未指定坐标的器件自动排版。
"""

from __future__ import annotations

import math
from collections import defaultdict, deque
from typing import Dict, List, Optional, Set, Tuple

from core.models import BBox2D, ComponentInstance, Net, Point2D


def _bboxes_overlap(a: BBox2D, b: BBox2D, margin: float = 2.0) -> bool:
    """判断两个包围盒在外扩 margin 格后是否重叠。"""
    return not (
        a[2] + margin <= b[0]
        or b[2] + margin <= a[0]
        or a[3] + margin <= b[1]
        or b[3] + margin <= a[1]
    )


def _device_outer_bbox(inst: ComponentInstance, pos: Point2D) -> BBox2D:
    """估算器件含引脚外伸后的完整占位包围盒（用于布局防碰撞）。"""
    old_pos = inst.pos
    inst.pos = pos
    try:
        x0, y0, x1, y1 = inst.world_bbox()
        for p in inst.footprint.visible_pins():
            _, _, (tx, ty), _ = inst.pin_world_info(p.name)
            x0 = min(x0, tx)
            y0 = min(y0, ty)
            x1 = max(x1, tx)
            y1 = max(y1, ty)
        return (x0, y0, x1, y1)
    finally:
        inst.pos = old_pos


def _classify_role(inst: ComponentInstance) -> str:
    """将器件归类为 source / logic / load / power / ground。"""
    dev = inst.device.upper()
    if inst.footprint.kind == "terminal":
        return "power" if dev in ("POWER", "VCC", "+5V") else "ground"
    if inst.footprint.kind == "generator" or dev in ("DCLOCK", "LOGICSTATE", "LOGICTOGGLE"):
        return "source"
    if dev.startswith("7SEG") or dev.startswith("LED") or dev in ("LOGICPROBE", "PROBE"):
        return "load"
    return "logic"


def auto_layout(
    components: Dict[str, ComponentInstance],
    nets: List[Net],
    col_gap: float = 14.0,
    row_gap: float = 6.0,
) -> Dict[str, Point2D]:
    """对尚未指定坐标的器件执行 Sugiyama 信号流自动分层布局。

    返回值：每个器件位号 ref 对应的世界网格原点坐标 (x, y)（均对齐到整数网格）。
    """
    # 1. 区分角色
    roles: Dict[str, str] = {ref: _classify_role(inst) for ref, inst in components.items()}

    # 2. 构建有向信号图（仅针对非终端器件）
    # 判定规则：OUTPUT -> INPUT / PASSIVE
    adj: Dict[str, Set[str]] = defaultdict(set)
    rev_adj: Dict[str, Set[str]] = defaultdict(set)
    # 记录每个器件与哪些逻辑器件相连，便于后续重心排序
    net_neighbors: Dict[str, List[Tuple[str, str, str]]] = defaultdict(list)

    for net in nets:
        drivers: List[Tuple[str, str]] = []
        receivers: List[Tuple[str, str]] = []
        for pref in net.pins:
            inst = components[pref.ref]
            if roles[pref.ref] in ("power", "ground"):
                continue
            pin = inst.footprint.get_pin(pref.pin, part=inst.part)
            if pin.pin_type_name == "OUTPUT" or roles[pref.ref] == "source":
                drivers.append((pref.ref, pref.pin))
            else:
                receivers.append((pref.ref, pref.pin))
        for d_ref, d_pin in drivers:
            for r_ref, r_pin in receivers:
                if d_ref != r_ref:
                    adj[d_ref].add(r_ref)
                    rev_adj[r_ref].add(d_ref)
                    net_neighbors[d_ref].append((r_ref, d_pin, r_pin))
                    net_neighbors[r_ref].append((d_ref, r_pin, d_pin))

    # 3. 识别逻辑器件的拓扑层级（同时检测反馈门电路，例如驱动 MR / LOAD / R / S 的与非门）
    logic_refs = [r for r, role in roles.items() if role == "logic"]
    feedback_refs: Set[str] = set()
    feedback_host: Dict[str, str] = {}

    # 判定反馈门：若某门电路（74LS00/74LS10等组合门）与某时序芯片存在双向边（回环）
    for ref in logic_refs:
        for nxt in list(adj[ref]):
            if nxt in rev_adj[ref] and nxt != ref:
                # 若 ref 是组合逻辑门（如 74LS00 / 74LS10）而 nxt 是计数器/触发器，则将 ref 归为反馈门
                dev_ref = components[ref].device.upper()
                dev_nxt = components[nxt].device.upper()
                if any(g in dev_ref for g in ("74LS00", "74LS10", "74LS04", "74LS08", "74LS32", "NAND", "AND", "OR", "NOT")):
                    feedback_refs.add(ref)
                    feedback_host[ref] = nxt
                elif not any(g in dev_nxt for g in ("74LS00", "74LS10", "74LS04", "74LS08", "74LS32")):
                    # 否则按位号靠后者作为反馈方
                    if ref > nxt:
                        feedback_refs.add(ref)
                        feedback_host[ref] = nxt

    main_logic_refs = [r for r in logic_refs if r not in feedback_refs]

    # 对主逻辑器件做最长路径拓扑分层（Sugiyama Layer Assignment）
    logic_layer: Dict[str, int] = {}
    indeg: Dict[str, int] = {r: 0 for r in main_logic_refs}
    dag_adj: Dict[str, Set[str]] = defaultdict(set)
    for u in main_logic_refs:
        for v in adj[u]:
            if v in indeg and u != v:
                # 防止非反馈门之间意外成环
                if u not in adj[v] or u < v:
                    dag_adj[u].add(v)
                    indeg[v] += 1

    q = deque([r for r, d in indeg.items() if d == 0])
    while q:
        u = q.popleft()
        cur = logic_layer.get(u, 1)
        logic_layer[u] = cur
        for v in dag_adj[u]:
            logic_layer[v] = max(logic_layer.get(v, 1), cur + 1)
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)

    for r in main_logic_refs:
        logic_layer.setdefault(r, 1)

    max_logic_layer = max(logic_layer.values(), default=1)

    # 汇总所有非终端、非反馈器件的层级
    layers: Dict[int, List[str]] = defaultdict(list)
    for ref, inst in components.items():
        role = roles[ref]
        if role in ("power", "ground") or ref in feedback_refs:
            continue
        if inst.layer_hint is not None:
            layers[inst.layer_hint].append(ref)
        elif role == "source":
            layers[0].append(ref)
        elif role == "logic":
            layers[logic_layer[ref]].append(ref)
        elif role == "load":
            # 若级联多级计数器，每个数码管尽量靠近它对应的计数器；否则放最右列
            layers[max_logic_layer + 1].append(ref)

    # 4. 为每一列计算 X 坐标并自顶向下排布主器件
    # 首先排布主逻辑层（Layer 1..max_logic_layer），再根据连接引脚 Y 坐标对齐左列激励源和右列负载！
    placed_boxes: List[Tuple[str, BBox2D]] = []
    for ref, inst in components.items():
        if inst.pos is not None:
            placed_boxes.append((ref, _device_outer_bbox(inst, inst.pos)))

    # 计算每一列的宽度和 X 锚点
    # Layer 0 (激励源) 从 x = 10 开始，每层之间保留充足布线通道
    layer_ids = sorted(layers.keys())
    layer_x: Dict[int, float] = {}
    cur_x = 12.0

    # 检测是否是多片 74LS160 级联 + 多位数码管场景（数码管放在各自计数器正上方/右侧）
    has_7seg = any(components[r].device.upper().startswith("7SEG") for r in components)
    num_main_logic = len(main_logic_refs)

    for lid in layer_ids:
        layer_x[lid] = cur_x
        # 计算本层最大宽度
        max_w = 0.0
        for ref in layers[lid]:
            bb = components[ref].footprint.bbox
            max_w = max(max_w, bb[2] - bb[0] + 4.0)
        gap = col_gap if lid > 0 else 12.0
        if has_7seg and lid == max_logic_layer:
            gap = max(gap, 14.0)
        cur_x += math.ceil(max_w + gap)

    # 4A. 先放置主逻辑层（Layer 1 .. max_logic_layer）
    for lid in layer_ids:
        if lid == 0 or lid == max_logic_layer + 1:
            continue
        refs = sorted(layers[lid])
        cur_y = -6.0
        for ref in refs:
            inst = components[ref]
            if inst.pos is not None:
                continue
            bb = inst.footprint.bbox
            # 让器件顶部对齐 cur_y
            px = float(round(layer_x[lid] - bb[0]))
            py = float(round(cur_y - bb[3]))
            inst.pos = (px, py)
            placed_boxes.append((ref, _device_outer_bbox(inst, inst.pos)))
            cur_y = py + bb[1] - max(row_gap, 8.0)

    # 4B. 放置反馈门电路（位于其宿主芯片的下方偏右/正下方，预留 8 格走线走廊）
    for ref in sorted(feedback_refs):
        inst = components[ref]
        if inst.pos is not None:
            continue
        host = components[feedback_host[ref]]
        assert host.pos is not None
        hbb = _device_outer_bbox(host, host.pos)
        bb = inst.footprint.bbox
        # 优先放在宿主芯片正下方偏右 2 格处，输入在左（方便从 Q 右侧绕下回到左侧输入），输出在右（再绕到左侧 MR/LOAD）
        # 或者放在宿主芯片正下方对齐，留出 6 格垂直走廊
        cand_x = float(round(host.pos[0] + 2.0))
        cand_y = float(round(hbb[1] - 6.0 - bb[3]))
        pos = _find_non_overlapping_pos(inst, (cand_x, cand_y), placed_boxes, step_y=-2.0)
        inst.pos = pos
        placed_boxes.append((ref, _device_outer_bbox(inst, pos)))

    # 4C. 放置 Layer 0（左侧激励源）：根据目标连接引脚的 Y 坐标重心排序并水平对齐！
    if 0 in layers:
        src_targets: List[Tuple[float, str]] = []
        for ref in layers[0]:
            ys: List[float] = []
            for nbr, _sp, npin in net_neighbors[ref]:
                n_inst = components[nbr]
                if n_inst.pos is not None:
                    _, _, (_, ty), _ = n_inst.pin_world_info(npin)
                    ys.append(ty)
            target_y = sum(ys) / len(ys) if ys else -10.0
            src_targets.append((target_y, ref))

        # 按 Y 从高到低排序（Proteus 坐标系 Y 向上为正）
        src_targets.sort(key=lambda t: (-t[0], t[1]))
        prev_bottom: Optional[float] = None
        for target_y, ref in src_targets:
            inst = components[ref]
            if inst.pos is not None:
                continue
            bb = inst.footprint.bbox
            px = float(round(layer_x[0]))
            # 期望让该源的输出 tip_xy.y 尽量贴近 target_y
            out_pin = inst.footprint.visible_pins()[0]
            desired_py = float(round(target_y - out_pin.tip_xy[1]))
            if prev_bottom is not None:
                # 保证垂直间距至少 3 格，不挤在一起
                max_top = prev_bottom - 3.0
                if desired_py + bb[3] > max_top:
                    desired_py = float(round(max_top - bb[3]))
            pos = _find_non_overlapping_pos(inst, (px, desired_py), placed_boxes, step_y=-2.0)
            inst.pos = pos
            obb = _device_outer_bbox(inst, pos)
            placed_boxes.append((ref, obb))
            prev_bottom = obb[1]

    # 4D. 放置右列显示/负载层（Layer max_logic_layer + 1）
    load_lid = max_logic_layer + 1
    if load_lid in layers:
        load_refs = layers[load_lid]
        # 特殊优化：若是 7SEG-BCD（引脚朝下），且多片级联（如 60 进制十位+个位），
        # 让两个数码管并排放在顶行（高位在左、低位在右，符合人类读数习惯！），或单个数码管放在计数器右侧偏上
        seg_refs = [r for r in load_refs if components[r].device.upper().startswith("7SEG")]
        other_loads = [r for r in load_refs if r not in seg_refs]

        if len(seg_refs) >= 2:
            # 多个数码管：按驱动它的计数器从右到左（高位十位在左、低位个位在右）水平排在顶行上方！
            # 先算出每个数码管对应的驱动芯片层级（层级越高的是高位十位！）
            seg_order: List[Tuple[int, str]] = []
            for r in seg_refs:
                drv_layers = [logic_layer.get(nbr, 1) for nbr, _, _ in net_neighbors[r]]
                seg_order.append((max(drv_layers, default=1), r))
            # 高位（layer 大）放左，低位（layer 小）放右
            seg_order.sort(key=lambda t: (-t[0], t[1]))

            # 找到所有已放置逻辑器件的最高 Y 和水平跨度
            all_top = max((b[3] for _, b in placed_boxes), default=0.0)
            seg_y_bottom = float(round(all_top + 10.0))  # 留出 10 格总线布线区
            # 居中对齐到逻辑芯片群上方
            min_lx = min((components[r].pos[0] for r in main_logic_refs if components[r].pos), default=24.0)
            seg_x = float(round(min_lx + 4.0))
            for _, r in seg_order:
                inst = components[r]
                if inst.pos is not None:
                    continue
                bb = inst.footprint.bbox
                py = float(round(seg_y_bottom - bb[1]))
                pos = _find_non_overlapping_pos(inst, (seg_x, py), placed_boxes, step_x=2.0)
                inst.pos = pos
                obb = _device_outer_bbox(inst, pos)
                placed_boxes.append((r, obb))
                seg_x = float(round(obb[2] + 8.0))
        else:
            # 单个 7SEG-BCD 放在计数器右侧稍上方，方便 Q0..Q3 向右引出后接入底部 D0..D3
            for r in seg_refs:
                inst = components[r]
                if inst.pos is not None:
                    continue
                ys: List[float] = []
                for nbr, _, npin in net_neighbors[r]:
                    n_inst = components[nbr]
                    if n_inst.pos is not None:
                        _, _, (_, ty), _ = n_inst.pin_world_info(npin)
                        ys.append(ty)
                ref_y = max(ys) if ys else -6.0
                bb = inst.footprint.bbox
                px = float(round(layer_x[load_lid]))
                # 让底部引脚比最高输出脚高 4 格，4 条 BCD 线呈整齐阶梯接入
                py = float(round(ref_y + 4.0 - bb[1]))
                pos = _find_non_overlapping_pos(inst, (px, py), placed_boxes, step_x=2.0)
                inst.pos = pos
                placed_boxes.append((r, _device_outer_bbox(inst, pos)))

        # 其余负载（如 LED-RED）：按驱动引脚的 Y 坐标对齐放在右侧，并预留底部 GND 空间
        load_targets: List[Tuple[float, str]] = []
        for r in other_loads:
            ys = []
            for nbr, _, npin in net_neighbors[r]:
                n_inst = components[nbr]
                if n_inst.pos is not None:
                    _, _, (_, ty), _ = n_inst.pin_world_info(npin)
                    ys.append(ty)
            load_targets.append((sum(ys) / len(ys) if ys else -8.0, r))
        load_targets.sort(key=lambda t: (-t[0], t[1]))

        prev_bottom = None
        for target_y, r in load_targets:
            inst = components[r]
            if inst.pos is not None:
                continue
            bb = inst.footprint.bbox
            px = float(round(layer_x[load_lid]))
            # LED 阳极 A 在 (0, +2)，让 A 略低于或平齐 target_y
            a_pin = inst.footprint.visible_pins()[0]
            desired_py = float(round(target_y - a_pin.tip_xy[1]))
            if prev_bottom is not None:
                # 预留底部 GND 终端与走线空间（至少间隔 6 格）
                max_top = prev_bottom - 6.0
                if desired_py + bb[3] > max_top:
                    desired_py = float(round(max_top - bb[3]))
            pos = _find_non_overlapping_pos(inst, (px, desired_py), placed_boxes, step_y=-2.0)
            inst.pos = pos
            obb = _device_outer_bbox(inst, pos)
            placed_boxes.append((r, obb))
            prev_bottom = obb[1]

    # 5. 就近放置所有 POWER (+5V) 和 GROUND 终端
    # 为每个终端查找与它同网络的非终端引脚，计算就近锚点（外侧 3 格空白处）
    term_refs = [r for r, role in roles.items() if role in ("power", "ground")]
    term_to_pins: Dict[str, List[Tuple[Point2D, str]]] = defaultdict(list)
    for net in nets:
        terms_in_net = [p.ref for p in net.pins if roles[p.ref] in ("power", "ground")]
        if not terms_in_net:
            continue
        non_term_tips: List[Tuple[Point2D, str]] = []
        for p in net.pins:
            if roles[p.ref] not in ("power", "ground"):
                _, _, tip, wdir = components[p.ref].pin_world_info(p.pin)
                non_term_tips.append((tip, wdir))
        for t_ref in terms_in_net:
            term_to_pins[t_ref].extend(non_term_tips)

    for t_ref in term_refs:
        inst = components[t_ref]
        if inst.pos is not None:
            continue
        is_pwr = roles[t_ref] == "power"
        targets = term_to_pins.get(t_ref, [])
        if not targets:
            pos = _find_non_overlapping_pos(inst, (10.0, 4.0 if is_pwr else -20.0), placed_boxes)
            inst.pos = pos
            placed_boxes.append((t_ref, _device_outer_bbox(inst, pos)))
            continue

        # 根据连接引脚的主要朝向决定就近贴合位置
        dirs = [d for _, d in targets]
        xs = [pt[0] for pt, _ in targets]
        ys = [pt[1] for pt, _ in targets]
        avg_x = sum(xs) / len(xs)
        avg_y = sum(ys) / len(ys)

        if len(targets) == 1 and dirs[0] == "D" and not is_pwr:
            # 例如 LED 阴极 K 朝下 -> GROUND 直接放在正下方 3 格！
            cand = (float(round(xs[0])), float(round(ys[0] - 3.0)))
        elif len(targets) == 1 and dirs[0] == "D" and is_pwr:
            # 例如 74LS74 R 清零脚朝下接 +5V -> 就近放在左下侧 3 格处，避免绕到芯片顶部
            cand = (float(round(xs[0] - 3.0)), float(round(ys[0])))
        elif len(targets) == 1 and dirs[0] == "U" and is_pwr:
            # 例如 74LS74 S 朝上 -> POWER 直接放在正上方 3 格！
            cand = (float(round(xs[0])), float(round(ys[0] + 3.0)))
        elif all(d == "L" for d in dirs):
            # 例如 74LS160 左侧 D0..D3 -> GND 或 ENP/ENT -> +5V，放在左侧外扩 4 格处
            if is_pwr:
                cand = (float(round(min(xs) - 4.0)), float(round(max(ys) + 2.0)))
            else:
                cand = (float(round(min(xs) - 4.0)), float(round(min(ys) - 2.0)))
        else:
            # 混合朝向（例如图 3 中 /CLR 朝下、/PRE 朝上同接 POWER）
            if is_pwr:
                cand = (float(round(avg_x - 6.0)), float(round(max(ys) + 3.0)))
            else:
                cand = (float(round(avg_x)), float(round(min(ys) - 4.0)))

        down_pwr = len(targets) == 1 and dirs[0] == "D" and is_pwr
        pos = _find_non_overlapping_pos(
            inst,
            cand,
            placed_boxes,
            step_x=-2.0 if (all(d == "L" for d in dirs) or down_pwr) else 2.0,
            step_y=-2.0 if (not is_pwr or down_pwr) else 2.0,
            margin=1.5,
        )
        inst.pos = pos
        placed_boxes.append((t_ref, _device_outer_bbox(inst, pos)))

    return {ref: inst.pos for ref, inst in components.items() if inst.pos is not None}


def _find_non_overlapping_pos(
    inst: ComponentInstance,
    initial: Point2D,
    placed_boxes: List[Tuple[str, BBox2D]],
    step_x: float = 0.0,
    step_y: float = -2.0,
    margin: float = 2.0,
) -> Point2D:
    """从候选点出发做螺旋/步进搜索，找到与已放置器件无碰撞的最近整数网格坐标。"""
    ix, iy = float(round(initial[0])), float(round(initial[1]))

    def is_free(cx: float, cy: float) -> bool:
        cand_bb = _device_outer_bbox(inst, (cx, cy))
        return all(not _bboxes_overlap(cand_bb, existing_bb, margin=margin) for _, existing_bb in placed_boxes)

    if is_free(ix, iy):
        return (ix, iy)

    # 先沿首选方向尝试 12 步
    if step_x != 0.0 or step_y != 0.0:
        for k in range(1, 13):
            cx, cy = ix + step_x * k, iy + step_y * k
            if is_free(cx, cy):
                return (cx, cy)

    # 再做扩展菱形螺旋搜索
    for radius in range(2, 30, 2):
        for dx in range(-radius, radius + 1, 2):
            for dy in (-radius, radius):
                if is_free(ix + dx, iy + dy):
                    return (ix + dx, iy + dy)
        for dy in range(-radius + 2, radius, 2):
            for dx in (-radius, radius):
                if is_free(ix + dx, iy + dy):
                    return (ix + dx, iy + dy)

    return (ix, iy)
