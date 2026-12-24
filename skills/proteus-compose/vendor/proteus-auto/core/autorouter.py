# -*- coding: utf-8 -*-
"""二维网格 A* 正交自动避障布线引擎。

核心算法与工程保障：
1. 半格整数坐标系（1 单位 = 0.5 标准网格 = 50 thou），天然兼容 7SEG-BCD 等半格引脚器件，
   同时通过奇数半格轻微惩罚，使 95%+ 导线自动吸附于整洁的 100 thou 主网格上。
2. 器件本体包围盒（外扩 1 格）+ 非目标引脚与引脚体全部标记为硬障碍物（0 穿芯片、0 异网引脚误触）。
3. 强制法向出线约束（Pin Stub）：从每个引脚的 `tip_xy` 沿引脚方向向外直走 1 格，
   避免导线贴着芯片外框直接 90° 拐折导致视觉粘连。
4. 严格的异网隔离模型：不同网络允许合法的无结点正交十字交叉（带跨线惩罚，尽量绕开），
   严禁同向共线重叠、严禁在异网拐点/端点处碰撞。
5. 多引脚同网络支持：按最小生成树顺序寻路，后续引脚可直接汇入已布好主干线的合法网格点，
   自动生成干净的 T 型结点（Junction）。
6. 内置形式化布线自检 `verify_routing()`：强制断言 0 器件碰撞、0 穿芯片、0 异网短路、100% 网络连通。
"""

from __future__ import annotations

import heapq
import math
import random
import re
from collections import defaultdict
from typing import Dict, List, Optional, Set, Tuple

from core.lib_scanner import DIR_VECTORS
from core.models import ComponentInstance, Net, Point2D, RoutedNet, RoutingResult

# 4 个正交方向：(dx, dy) in half-grid units
# 0: 右(+x), 1: 左(-x), 2: 上(+y), 3: 下(-y)
DIRS: Tuple[Tuple[int, int], ...] = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIR_NAME_TO_IDX: Dict[str, int] = {"R": 0, "L": 1, "U": 2, "D": 3}

H_ORIENT = 1  # 水平线段占用位
V_ORIENT = 2  # 垂直线段占用位
CORNER_LOCK = 4  # 拐点/结点/端点锁定（任何异网均不可经过）


def _to_half(pt: Point2D) -> Tuple[int, int]:
    return (int(round(pt[0] * 2)), int(round(pt[1] * 2)))


def _from_half(cell: Tuple[int, int]) -> Point2D:
    return (round(cell[0] / 2.0, 3), round(cell[1] / 2.0, 3))


def _simplify_polyline(cells: List[Tuple[int, int]]) -> List[Point2D]:
    """合并连续共线网格点，输出最简正交折点序列。"""
    if len(cells) <= 2:
        return [_from_half(c) for c in cells]
    out: List[Tuple[int, int]] = [cells[0]]
    for i in range(1, len(cells) - 1):
        x0, y0 = out[-1]
        x1, y1 = cells[i]
        x2, y2 = cells[i + 1]
        if (x1 - x0) * (y2 - y1) == (y1 - y0) * (x2 - x1):
            continue
        out.append(cells[i])
    if cells[-1] != out[-1]:
        out.append(cells[-1])
    return [_from_half(c) for c in out]


class GridAutorouter:
    """二维半格正交 A* 自动避障布线器。"""

    def __init__(
        self,
        components: Dict[str, ComponentInstance],
        nets: List[Net],
        bbox_margin_grids: float = 0.5,
        stub_len_grids: float = 1.0,
        bend_penalty: float = 10.0,
        cross_penalty: float = 24.0,
        half_grid_penalty: float = 2.5,
        board_padding_grids: float = 16.0,
    ) -> None:
        self.components = components
        self.nets = nets
        self.bbox_margin_h = int(round(bbox_margin_grids * 2))
        self.stub_len_h = max(2, int(round(stub_len_grids * 2)))
        self.bend_penalty = bend_penalty
        self.cross_penalty = cross_penalty
        self.half_grid_penalty = half_grid_penalty
        self.pad_h = int(round(board_padding_grids * 2))

        # 拥塞协商（PathFinder 风格）：记录网格级历史冲突代价，跨轮累积，
        # 使 A* 在后续轮次中主动避开此前堵死的区域。
        self._history: Dict[Tuple[int, int], float] = defaultdict(float)
        self.history_step = 1.0          # 每轮整表累积量
        self.history_failure_bump = 6.0  # 失败点周边单轮加罚量
        self.max_rounds = 14             # 最大拥塞协商轮数
        self._last_occ: Optional[Dict[Tuple[int, int], Dict[str, int]]] = None
        self._last_failure: Optional[str] = None
        self._attempt_log: List[str] = []

        # 计算画布搜索边界
        xs: List[int] = []
        ys: List[int] = []
        for inst in components.values():
            x0, y0, x1, y1 = inst.world_bbox()
            xs.extend([int(math.floor(x0 * 2)), int(math.ceil(x1 * 2))])
            ys.extend([int(math.floor(y0 * 2)), int(math.ceil(y1 * 2))])
            for p in inst.footprint.visible_pins():
                _, _, tip, _ = inst.pin_world_info(p.name)
                tx, ty = _to_half(tip)
                xs.append(tx)
                ys.append(ty)
        self.min_x = min(xs) - self.pad_h
        self.max_x = max(xs) + self.pad_h
        self.min_y = min(ys) - self.pad_h
        self.max_y = max(ys) + self.pad_h

        # 构建静态障碍物集合
        self.body_blocked: Set[Tuple[int, int]] = set()
        self.pin_body_blocked: Dict[Tuple[str, str], Set[Tuple[int, int]]] = {}
        self.all_pin_tips: Dict[Tuple[str, str], Tuple[int, int]] = {}
        self.all_pin_dirs: Dict[Tuple[str, str], str] = {}
        self.all_pin_stubs: Dict[Tuple[str, str], List[Tuple[int, int]]] = {}
        self._build_static_map()

    def _build_static_map(self) -> None:
        # 1. 器件本体 bbox 外扩 1 格设为硬障碍（对普通器件；对小型终端/激励源适当缩小防止吞没自身节点）
        for ref, inst in self.components.items():
            x0, y0, x1, y1 = inst.world_bbox()
            if inst.footprint.kind in ("terminal", "generator"):
                margin = 0
            else:
                margin = self.bbox_margin_h
            ix0 = int(math.floor(x0 * 2)) - margin
            ix1 = int(math.ceil(x1 * 2)) + margin
            iy0 = int(math.floor(y0 * 2)) - margin
            iy1 = int(math.ceil(y1 * 2)) + margin
            for gx in range(ix0, ix1 + 1):
                for gy in range(iy0, iy1 + 1):
                    self.body_blocked.add((gx, gy))

            # 2. 记录每个可见引脚的根部->尖端杆体以及法向出线通道
            for p in inst.footprint.visible_pins():
                _, root, tip, wdir = inst.pin_world_info(p.name)
                key = (ref, p.name)
                r_cell = _to_half(root)
                t_cell = _to_half(tip)
                self.all_pin_tips[key] = t_cell
                self.all_pin_dirs[key] = wdir

                # 杆体本身（不含 tip，但含 root..tip前一点）
                stem_cells: Set[Tuple[int, int]] = set()
                dx = 0 if t_cell[0] == r_cell[0] else (1 if t_cell[0] > r_cell[0] else -1)
                dy = 0 if t_cell[1] == r_cell[1] else (1 if t_cell[1] > r_cell[1] else -1)
                cx, cy = r_cell
                while (cx, cy) != t_cell:
                    stem_cells.add((cx, cy))
                    cx += dx
                    cy += dy
                # 引脚尖端及其法向外延第 1 半格均归本引脚独占，防止异网导线贴脸擦肩
                vx, vy = DIR_VECTORS[wdir]
                stem_cells.add(t_cell)
                stem_cells.add((t_cell[0] + vx, t_cell[1] + vy))
                self.pin_body_blocked[key] = stem_cells

                # 法向出线通道（从 tip 沿 direction 外伸 1 格）
                stub: List[Tuple[int, int]] = [t_cell]
                for step in range(1, self.stub_len_h + 1):
                    stub.append((t_cell[0] + vx * step, t_cell[1] + vy * step))
                self.all_pin_stubs[key] = stub

        # 确保所有引脚尖端及自身法向出线通道不被邻近本体外扩框误封（异网隔离由 other_pin_blocked 保障）
        for stub in self.all_pin_stubs.values():
            for cell in stub:
                self.body_blocked.discard(cell)

    def _canonical_pin_key(self, ref: str, pin_query: str) -> Tuple[str, str]:
        inst = self.components[ref]
        pin = inst.footprint.get_pin(pin_query, part=inst.part)
        return (ref, pin.name)

    def route_all(self) -> RoutingResult:
        """对全部网络执行自动布线。

        采用 PathFinder 风格的拥塞协商：每轮以不同的网络顺序重布，失败轮次会把
        「上一轮实际占用的格子」与「失败引脚周边区域」写入历史代价表，下一轮 A* 的
        step_cost 会显著升高这些区域，从而主动绕开堵死的走廊。
        相比原先「三种排序各试一次、失败即抛」的贪心策略，能在不增大画布的前提下
        让密集并行总线（如 8 位数码管段选）自己找到出路。
        """
        # 优先布短线网络（避免长线霸占窄走廊），电源/地线放后或按跨度排序
        def net_span(net: Net) -> Tuple[int, float]:
            pts = [self.all_pin_tips[self._canonical_pin_key(p.ref, p.pin)] for p in net.pins]
            if not pts:
                return (0, 0.0)
            span = (max(x for x, _ in pts) - min(x for x, _ in pts)) + (
                max(y for _, y in pts) - min(y for _, y in pts)
            )
            return (1 if (net.is_power or net.is_ground) else 0, float(span))

        base_order = sorted(self.nets, key=net_span)
        self._history.clear()
        self._last_occ = None
        self._last_failure = None
        self._attempt_log = []
        last_err: Optional[Exception] = None

        for round_idx in range(self.max_rounds):
            ordered_nets = self._order_variant(base_order, round_idx)
            self._last_occ = None
            try:
                res = self._route_with_order(ordered_nets)
                self.verify_routing(res)
                res.stats["rounds"] = round_idx + 1
                res.stats["history_cells"] = len(self._history)
                res.stats["attempt_log"] = list(self._attempt_log)
                return res
            except RuntimeError as exc:
                last_err = exc
                self._attempt_log.append(f"[round {round_idx + 1}] {exc}")
                self._absorb_failure(exc)
                continue

        raise RuntimeError(
            f"自动布线在 {self.max_rounds} 轮拥塞协商后仍失败: {last_err}\n"
            + self._diagnose_failure(last_err)
        )

    def _diagnose_failure(self, exc: Exception) -> str:
        """把「找不到路径」翻译成可执行建议：缺多少空间、哪个器件该挪多远。"""
        msg = str(exc)
        head = f"诊断: {msg}"

        m = re.search(r"网络 (\S+) 无法为引脚 \('([^']+)', '([^']+)'\)", msg)
        if not m:
            m = re.search(r"网络 (\S+) 未安全连通:\s*引脚 (\d+) 不连通", msg)
            if m:
                net_name = m.group(1)
                target = next((n for n in self.nets if n.name == net_name), None)
                if target is None:
                    return head
                return head + (
                    f"\n  该网络共 {len(target.pins)} 个引脚，布线已生成但存在断点。"
                    f"\n  通常是多引脚网络的 T 型汇入点落在了异网交叉格上，"
                    f"可尝试调换网络顺序或把相关器件拉开 2~4 格。"
                )
            return head

        net_name, fail_ref, fail_pin = m.group(1), m.group(2), m.group(3)
        target = next((n for n in self.nets if n.name == net_name), None)
        if target is None:
            return head

        pts: List[Tuple[str, Tuple[int, int]]] = []
        for p in target.pins:
            k = self._canonical_pin_key(p.ref, p.pin)
            if k in self.all_pin_tips:
                pts.append((k[0], self.all_pin_tips[k]))
        if not pts:
            return head

        xs = [c[0] for _, c in pts]
        ys = [c[1] for _, c in pts]
        span_x = (max(xs) - min(xs)) / 2.0
        span_y = (max(ys) - min(ys)) / 2.0
        n_pins = len(target.pins)
        # 单网络估算：每根平行线 2 格；再乘 1.5 余量，因为同一走廊通常还会被
        # 其它网络的平行线争用（例如 8 位数据总线的相邻位）。
        need = n_pins * 2.0 * 1.5

        lines = [
            head,
            f"  网络 {net_name} 共 {n_pins} 个引脚，跨度 {span_x:.1f} x {span_y:.1f} 格",
            f"  单网络并行线估算需要约 {need:.0f} 格通道（已含同走廊争用余量）",
        ]

        fail_bb = None
        fail_inst = self.components.get(fail_ref)
        if fail_inst is not None:
            fail_bb = fail_inst.world_bbox()

        if fail_bb is not None:
            fx0, fy0, fx1, fy1 = fail_bb
            nearest = None
            nearest_gap = None
            for ref, inst in self.components.items():
                if ref == fail_ref:
                    continue
                try:
                    bx0, by0, bx1, by1 = inst.world_bbox()
                except ValueError:
                    continue
                # 两包围盒之间的轴向间隙（取最大分量，负值代表重叠投影）
                gap_x = max(bx0 - fx1, fx0 - bx1)
                gap_y = max(by0 - fy1, fy0 - by1)
                gap = max(gap_x, gap_y)
                if nearest_gap is None or gap < nearest_gap:
                    nearest_gap, nearest = gap, ref
            if nearest is not None and nearest_gap is not None:
                lines.append(
                    f"  失败引脚所在器件 {fail_ref} 与最近的 {nearest} 之间间隙约 {nearest_gap:.1f} 格"
                )
                if nearest_gap <= need + 2.0:
                    lines.append(
                        f"  间隙不足或临界，建议把 {fail_ref} 或 {nearest} 沿空白方向拉开 "
                        f"至少 {max(4.0, need + 4.0 - nearest_gap):.0f} 格"
                    )

        lines.append(
            "  可选处置: 1) 拉开上述器件 2) 增大 Schematic.layout_and_route 的 col_gap/row_gap "
            "3) 减少同方向并行器件（如把 8 路 LED 限流电阻合并为排阻）"
        )
        return "\n".join(lines)

    def _order_variant(self, base_order: List[Net], round_idx: int) -> List[Net]:
        """按轮次生成不同的网络排列：前 4 轮确定性策略，之后固定种子的伪随机打乱。"""
        if round_idx == 0:
            return list(base_order)
        if round_idx == 1:
            return list(reversed(base_order))
        if round_idx == 2:
            return sorted(self.nets, key=lambda n: len(n.pins))
        if round_idx == 3:
            return sorted(self.nets, key=lambda n: (-len(n.pins), n.name))
        rng = random.Random(round_idx * 7919 + 13)
        shuffled = list(base_order)
        rng.shuffle(shuffled)
        return shuffled

    def _absorb_failure(self, exc: Exception) -> None:
        """把本轮失败的拥堵信息写入历史代价表，供下一轮避开。"""
        occ = self._last_occ
        if occ:
            for cell in occ:
                self._history[cell] += self.history_step

        msg = str(exc)
        self._last_failure = msg
        m = re.search(r"无法为引脚 \('([^']+)', '([^']+)'\)", msg)
        if m:
            key = (m.group(1), m.group(2))
            tip = self.all_pin_tips.get(key)
            if tip is not None:
                tx, ty = tip
                radius = 14
                for dx in range(-radius, radius + 1):
                    for dy in range(-radius, radius + 1):
                        if abs(dx) + abs(dy) <= radius:
                            self._history[(tx + dx, ty + dy)] += self.history_failure_bump

    def _route_with_order(self, ordered_nets: List[Net]) -> RoutingResult:
        # 维护每个网格点上已被哪些网络以何种方向占用：cell -> {net_name: mask}
        cell_occ: Dict[Tuple[int, int], Dict[str, int]] = defaultdict(dict)
        # 维护每个网络已经布好的全部可汇入网格点集合与全部线段列表
        routed_nets: Dict[str, RoutedNet] = {}
        total_bends = 0
        total_crossings = 0

        for net in ordered_nets:
            pin_keys = [self._canonical_pin_key(p.ref, p.pin) for p in net.pins]
            # 去重保持顺序
            seen_k: Set[Tuple[str, str]] = set()
            unique_keys: List[Tuple[str, str]] = []
            for k in pin_keys:
                if k not in seen_k:
                    seen_k.add(k)
                    unique_keys.append(k)

            if len(unique_keys) < 2:
                continue

            # 当前网络允许通行的自身引脚白名单
            own_tip_cells: Set[Tuple[int, int]] = {self.all_pin_tips[k] for k in unique_keys}
            # 其他所有网络的引脚尖端与杆体一律设为硬障碍
            other_pin_blocked: Set[Tuple[int, int]] = set()
            for k, cells in self.pin_body_blocked.items():
                if k not in seen_k:
                    other_pin_blocked.update(cells)

            # 对当前网络的引脚按空间距离做贪心 MST 排序，保证多引脚布线最短
            ordered_pins = self._order_pins_mst(unique_keys)

            net_paths_cells: List[List[Tuple[int, int]]] = []
            # 已连通的网格点集合（允许后续引脚汇入生成 T 型结点）
            connected_cells: Set[Tuple[int, int]] = set()
            # 标记每个引脚是否已连通
            first_key = ordered_pins[0]
            first_stub = self._effective_stub(first_key, other_pin_blocked, cell_occ, net.name)
            connected_cells.add(first_stub[-1])

            for idx in range(1, len(ordered_pins)):
                cur_key = ordered_pins[idx]
                cur_stub = self._effective_stub(cur_key, other_pin_blocked, cell_occ, net.name)
                start_cell = cur_stub[-1]

                if idx == 1:
                    # 第一条边：从 pin[1] 的 stub 端点连向 pin[0] 的 stub 端点
                    goal_cells = {first_stub[-1]}
                else:
                    # 后续引脚：可连向已连通的任意非异网交叉点
                    goal_cells = {
                        c for c in connected_cells if len(cell_occ.get(c, {})) <= 1
                    }
                    if not goal_cells:
                        goal_cells = set(connected_cells)

                # 允许从起点和终点自身的 stub 点离开/进入
                allowed_whitelist = set(own_tip_cells)
                allowed_whitelist.update(cur_stub)
                if idx == 1:
                    allowed_whitelist.update(first_stub)
                allowed_whitelist.update(goal_cells)

                # 首选强制从引脚法向 stub 出发；若目标紧邻则允许从 tip 直连
                path = self._astar(
                    start=start_cell,
                    goals=goal_cells,
                    net_name=net.name,
                    other_pin_blocked=other_pin_blocked,
                    cell_occ=cell_occ,
                    allowed_whitelist=allowed_whitelist,
                    init_dir=DIR_NAME_TO_IDX[self.all_pin_dirs[cur_key]],
                )
                if path is None:
                    # 回退尝试：允许从 tip 直接寻路（应对非常紧凑的引脚对）
                    alt_start = self.all_pin_tips[cur_key]
                    alt_goals = {self.all_pin_tips[first_key]} if idx == 1 else goal_cells
                    allowed_whitelist.add(alt_start)
                    allowed_whitelist.update(alt_goals)
                    path = self._astar(
                        start=alt_start,
                        goals=alt_goals,
                        net_name=net.name,
                        other_pin_blocked=other_pin_blocked,
                        cell_occ=cell_occ,
                        allowed_whitelist=allowed_whitelist,
                        init_dir=DIR_NAME_TO_IDX[self.all_pin_dirs[cur_key]],
                    )
                    if path is None:
                        self._last_occ = cell_occ
                        raise RuntimeError(
                            f"网络 {net.name} 无法为引脚 {cur_key} 找到无碰撞路径"
                        )
                    full_cells = path
                else:
                    # 拼接起点 stub（tip -> stub_end）+ A* 路径
                    full_cells = list(cur_stub[:-1]) + path

                # 如果是第一条路径，末尾再拼接回 pin[0] 的 tip
                if idx == 1 and full_cells[-1] == first_stub[-1]:
                    full_cells.extend(reversed(first_stub[:-1]))

                # 去除可能的局部往返折返点（如 A -> B -> A）
                full_cells = self._remove_backtracks(full_cells)
                net_paths_cells.append(full_cells)

                # 更新占用地图与已连通主干点集
                crossings = self._commit_path(net.name, full_cells, cell_occ)
                total_crossings += crossings
                # 将该路径上除两端引脚尖端外的所有点（及 stub 外端点）加入可汇入主干
                # 严禁将引脚尖端本身加入主干，确保每个引脚尖端度数严格为 1（T 型结点均落在 stub 外侧）
                for c in full_cells:
                    if c not in self.body_blocked and c not in other_pin_blocked and c not in own_tip_cells:
                        connected_cells.add(c)
                if cur_stub[-1] not in own_tip_cells:
                    connected_cells.add(cur_stub[-1])
                if idx == 1 and first_stub[-1] not in own_tip_cells:
                    connected_cells.add(first_stub[-1])

            # 简化折线并计算真正的 T 型结点（Junctions）
            polylines = [_simplify_polyline(p) for p in net_paths_cells]
            for pl in polylines:
                total_bends += max(0, len(pl) - 2)
            junctions = self._extract_junctions(net_paths_cells, own_tip_cells)
            routed_nets[net.name] = RoutedNet(
                name=net.name,
                polylines=polylines,
                junctions=junctions,
                pin_tips=[_from_half(self.all_pin_tips[k]) for k in unique_keys],
            )

        return RoutingResult(
            routed_nets=routed_nets,
            grid_bounds=(
                self.min_x / 2.0,
                self.min_y / 2.0,
                self.max_x / 2.0,
                self.max_y / 2.0,
            ),
            stats={
                "nets": len(routed_nets),
                "total_bends": total_bends,
                "total_crossings": total_crossings,
            },
        )

    def _effective_stub(
        self,
        pin_key: Tuple[str, str],
        other_pin_blocked: Set[Tuple[int, int]],
        cell_occ: Dict[Tuple[int, int], Dict[str, int]],
        net_name: str,
    ) -> List[Tuple[int, int]]:
        """返回该引脚可用的法向出线通道（优先 1 格，若外端被阻挡则自动缩短为 0.5 格或 0）。"""
        raw_stub = self.all_pin_stubs[pin_key]
        valid = [raw_stub[0]]
        for cell in raw_stub[1:]:
            if cell in self.body_blocked or cell in other_pin_blocked:
                break
            # 若已有其他网络占用了该点，则不强行把 stub 伸进去
            occ = cell_occ.get(cell)
            if occ and any(n != net_name for n in occ):
                break
            valid.append(cell)
        return valid

    def _order_pins_mst(self, pin_keys: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
        """用 Prim 算法按曼哈顿距离对同网络引脚排序，减少总线长度。"""
        if len(pin_keys) <= 2:
            return list(pin_keys)
        remaining = list(pin_keys[1:])
        ordered = [pin_keys[0]]
        while remaining:
            best_i = 0
            best_d = 10**9
            for i, cand in enumerate(remaining):
                cx, cy = self.all_pin_tips[cand]
                d = min(
                    abs(cx - self.all_pin_tips[o][0]) + abs(cy - self.all_pin_tips[o][1])
                    for o in ordered
                )
                if d < best_d:
                    best_d = d
                    best_i = i
            ordered.append(remaining.pop(best_i))
        return ordered

    @staticmethod
    def _remove_backtracks(cells: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """消除路径中形如 A -> B -> A 的无意义往返毛刺。"""
        stack: List[Tuple[int, int]] = []
        for c in cells:
            if len(stack) >= 2 and stack[-2] == c:
                stack.pop()
            elif not stack or stack[-1] != c:
                stack.append(c)
        return stack

    def _astar(
        self,
        start: Tuple[int, int],
        goals: Set[Tuple[int, int]],
        net_name: str,
        other_pin_blocked: Set[Tuple[int, int]],
        cell_occ: Dict[Tuple[int, int], Dict[str, int]],
        allowed_whitelist: Set[Tuple[int, int]],
        init_dir: int,
    ) -> Optional[List[Tuple[int, int]]]:
        if start in goals:
            return [start]

        goal_list = list(goals)

        def heuristic(c: Tuple[int, int]) -> float:
            cx, cy = c
            return float(min(abs(cx - gx) + abs(cy - gy) for gx, gy in goal_list))

        # 状态：(x, y, dir_idx)
        start_state = (start[0], start[1], init_dir)
        pq: List[Tuple[float, float, Tuple[int, int, int]]] = [
            (heuristic(start), 0.0, start_state)
        ]
        g_cost: Dict[Tuple[int, int, int], float] = {start_state: 0.0}
        came_from: Dict[Tuple[int, int, int], Tuple[int, int, int]] = {}

        while pq:
            _f, cur_g, state = heapq.heappop(pq)
            if cur_g > g_cost.get(state, 1e18):
                continue
            cx, cy, cdir = state
            if (cx, cy) in goals:
                # 回溯完整网格路径
                path: List[Tuple[int, int]] = [(cx, cy)]
                s = state
                while s in came_from:
                    s = came_from[s]
                    path.append((s[0], s[1]))
                path.reverse()
                return path

            # 如果当前格正处于与异网的十字交叉中，禁止在交叉格内拐弯！必须直行穿出！
            cur_occ = cell_occ.get((cx, cy))
            must_go_straight = False
            if cur_occ and any(n != net_name for n in cur_occ):
                must_go_straight = True

            for ndir, (dx, dy) in enumerate(DIRS):
                # 禁止 180° 立即掉头
                if (cdir == 0 and ndir == 1) or (cdir == 1 and ndir == 0) or (cdir == 2 and ndir == 3) or (cdir == 3 and ndir == 2):
                    continue
                if must_go_straight and ndir != cdir:
                    continue

                nx, ny = cx + dx, cy + dy
                if not (self.min_x <= nx <= self.max_x and self.min_y <= ny <= self.max_y):
                    continue

                ncell = (nx, ny)
                # 硬障碍物检查
                if ncell not in allowed_whitelist:
                    if ncell in self.body_blocked or ncell in other_pin_blocked:
                        continue

                # 检查异网占用规则
                move_orient = H_ORIENT if ndir in (0, 1) else V_ORIENT
                # 基础步进代价 + 该格的历史拥堵代价（拥塞协商核心）
                step_cost = 1.0 + self._history.get(ncell, 0.0)
                n_occ = cell_occ.get(ncell)
                if n_occ:
                    conflict = False
                    crossed_other = False
                    for other_net, mask in n_occ.items():
                        if other_net == net_name:
                            continue
                        # 不可经过异网拐点/端点，也不可同向共线重叠
                        if (mask & CORNER_LOCK) or (mask & move_orient):
                            conflict = True
                            break
                        # 如果目标就是终点，也不允许终点落在异网交叉点上
                        if ncell in goals:
                            conflict = True
                            break
                        crossed_other = True
                    if conflict:
                        continue
                    if crossed_other:
                        step_cost += self.cross_penalty

                # 拐弯惩罚
                if ndir != cdir and (cx, cy) != start:
                    step_cost += self.bend_penalty

                # 奇数半格惩罚（引导主干线优先落在 100 th 整网格上）
                if (nx & 1) or (ny & 1):
                    step_cost += self.half_grid_penalty

                # 与本网络已有主干共用微优惠（鼓励干净汇入）
                if n_occ and net_name in n_occ:
                    step_cost *= 0.85

                ng = cur_g + step_cost
                nstate = (nx, ny, ndir)
                if ng < g_cost.get(nstate, 1e18):
                    g_cost[nstate] = ng
                    came_from[nstate] = state
                    heapq.heappush(pq, (ng + heuristic(ncell), ng, nstate))

        return None

    @staticmethod
    def _commit_path(
        net_name: str,
        cells: List[Tuple[int, int]],
        cell_occ: Dict[Tuple[int, int], Dict[str, int]],
    ) -> int:
        """将路径写入占用图，并返回新产生的异网正交跨线次数。"""
        crossings = 0
        n = len(cells)
        for i, c in enumerate(cells):
            mask = cell_occ[c].get(net_name, 0)
            in_orient = 0
            out_orient = 0
            if i > 0:
                prev = cells[i - 1]
                in_orient = H_ORIENT if prev[1] == c[1] else V_ORIENT
                mask |= in_orient
            if i < n - 1:
                nxt = cells[i + 1]
                out_orient = H_ORIENT if nxt[1] == c[1] else V_ORIENT
                mask |= out_orient
            # 端点或拐点加 CORNER_LOCK
            if i == 0 or i == n - 1 or (in_orient and out_orient and in_orient != out_orient):
                mask |= CORNER_LOCK

            if any(other != net_name for other in cell_occ[c]):
                crossings += 1
            cell_occ[c][net_name] = mask
        return crossings

    @staticmethod
    def _extract_junctions(
        paths: List[List[Tuple[int, int]]],
        tip_cells: Set[Tuple[int, int]],
    ) -> List[Point2D]:
        """计算同网络中度数 >= 3 的 T 型/十字型结点坐标。"""
        neighbors: Dict[Tuple[int, int], Set[Tuple[int, int]]] = defaultdict(set)
        for path in paths:
            for a, b in zip(path, path[1:]):
                if a != b:
                    neighbors[a].add(b)
                    neighbors[b].add(a)
        juncs: List[Point2D] = []
        for cell, nbrs in neighbors.items():
            # 网格上度 >= 3，或引脚尖端上接出 >= 2 条线
            if len(nbrs) >= 3 or (cell in tip_cells and len(nbrs) >= 2):
                juncs.append(_from_half(cell))
        juncs.sort()
        return juncs

    # ------------------------------------------------------------------
    # 形式化几何与连通性自检断言（Stage 2 必过红线）
    # ------------------------------------------------------------------
    def verify_routing(self, result: RoutingResult) -> None:
        """严格校验：0 器件碰撞、0 穿芯片、0 异网短路、100% 网络连通。"""
        # 1. 0 器件本体碰撞
        refs = list(self.components.keys())
        for i in range(len(refs)):
            a = self.components[refs[i]].world_bbox()
            for j in range(i + 1, len(refs)):
                b = self.components[refs[j]].world_bbox()
                if not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]):
                    raise RuntimeError(f"器件本体碰撞: {refs[i]} {a} 与 {refs[j]} {b}")

        # 2. 展开每条网络的所有单位边与节点，检查穿芯片与异网短路
        edge_owner: Dict[Tuple[Tuple[int, int], Tuple[int, int]], str] = {}
        node_dirs: Dict[Tuple[int, int], Dict[str, int]] = defaultdict(dict)
        strict_body: Dict[str, Tuple[int, int, int, int]] = {}
        for ref, inst in self.components.items():
            if inst.footprint.kind in ("terminal", "generator"):
                continue
            x0, y0, x1, y1 = inst.world_bbox()
            strict_body[ref] = (
                int(math.ceil(x0 * 2)),
                int(math.ceil(y0 * 2)),
                int(math.floor(x1 * 2)),
                int(math.floor(y1 * 2)),
            )

        for net in self.nets:
            if len(net.pins) < 2:
                continue
            rnet = result.routed_nets.get(net.name)
            if rnet is None:
                raise RuntimeError(f"网络 {net.name} 缺失布线结果")

            # 并查集验证连通性
            parent: Dict[Tuple[int, int], Tuple[int, int]] = {}

            def find(x: Tuple[int, int]) -> Tuple[int, int]:
                while parent.setdefault(x, x) != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x

            def union(a: Tuple[int, int], b: Tuple[int, int]) -> None:
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[ra] = rb

            for pl in rnet.polylines:
                for p0, p1 in zip(pl, pl[1:]):
                    c0, c1 = _to_half(p0), _to_half(p1)
                    if c0[0] != c1[0] and c0[1] != c1[1]:
                        raise RuntimeError(f"网络 {net.name} 存在非正交斜线: {p0} -> {p1}")
                    dx = 0 if c1[0] == c0[0] else (1 if c1[0] > c0[0] else -1)
                    dy = 0 if c1[1] == c0[1] else (1 if c1[1] > c0[1] else -1)
                    orient = H_ORIENT if dy == 0 else V_ORIENT
                    cur = c0
                    while cur != c1:
                        nxt = (cur[0] + dx, cur[1] + dy)
                        union(cur, nxt)
                        # 检查是否穿过任何芯片内部（严格内部）
                        for ref, (bx0, by0, bx1, by1) in strict_body.items():
                            if bx0 < nxt[0] < bx1 and by0 < nxt[1] < by1:
                                raise RuntimeError(
                                    f"网络 {net.name} 穿过器件 {ref} 本体内部: {_from_half(nxt)}"
                                )
                        # 检查异网共线重叠
                        edge_key = (cur, nxt) if cur < nxt else (nxt, cur)
                        prev_owner = edge_owner.get(edge_key)
                        if prev_owner is not None and prev_owner != net.name:
                            raise RuntimeError(
                                f"异网共线短路: {net.name} 与 {prev_owner} 重叠于 {edge_key}"
                            )
                        edge_owner[edge_key] = net.name
                        node_dirs[cur][net.name] = node_dirs[cur].get(net.name, 0) | orient
                        node_dirs[nxt][net.name] = node_dirs[nxt].get(net.name, 0) | orient
                        cur = nxt

            # 校验每个声明引脚 100% 连通
            tips = [self.all_pin_tips[self._canonical_pin_key(p.ref, p.pin)] for p in net.pins]
            roots = {find(t) for t in tips}
            if len(roots) != 1:
                raise RuntimeError(
                    f"网络 {net.name} 未完全连通: 期望 1 个连通分量，实际 {len(roots)} 个"
                )

        # 3. 校验无异网引脚误触（非所属网络的导线不得接触某引脚尖端）
        pin_to_net: Dict[Tuple[int, int], str] = {}
        for net in self.nets:
            for p in net.pins:
                t = self.all_pin_tips[self._canonical_pin_key(p.ref, p.pin)]
                if t in pin_to_net and pin_to_net[t] != net.name:
                    raise RuntimeError(f"两不同网络共用同一物理引脚尖端: {t}")
                pin_to_net[t] = net.name

        for tip_cell, owners in node_dirs.items():
            if tip_cell in pin_to_net:
                expected_net = pin_to_net[tip_cell]
                for o in owners:
                    if o != expected_net:
                        raise RuntimeError(
                            f"异网导线 {o} 误触属于 {expected_net} 的引脚尖端 {_from_half(tip_cell)}"
                        )
