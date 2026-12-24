# -*- coding: utf-8 -*-
"""proteus_auto 核心数据结构定义（器件实例、引脚引用、网络、布线结果）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from core.lib_scanner import DeviceFootprint, PinInfo

Point2D = Tuple[float, float]
BBox2D = Tuple[float, float, float, float]


@dataclass
class ComponentInstance:
    """原理图中的一个器件/激励源/终端实例。"""

    ref: str  # 位号，例如 U1, U2, S1, D1, CLK1, PWR1, GND1
    device: str  # 库器件名，例如 74LS74, 74LS160, 7SEG-BCD, LOGICSTATE, DCLOCK, POWER, GROUND
    footprint: DeviceFootprint
    part: str = "A"  # 多子件后缀，例如 A / B / C / D
    pos: Optional[Point2D] = None  # 放置原点 ($MKRORIGIN) 网格坐标，None 表示由自动布局器计算
    rotation: int = 0  # 预留旋转角（度：0/90/180/270，逆时针）
    properties: Dict[str, str] = field(default_factory=dict)  # 附加属性，如 DCLOCK 频率
    layer_hint: Optional[int] = None  # 可选层级提示

    def world_bbox(self) -> BBox2D:
        """返回器件本体在画布上的世界网格包围盒 (min_x, min_y, max_x, max_y)。"""
        if self.pos is None:
            raise ValueError(f"器件 {self.ref} 尚未完成布局，无世界坐标")
        ox, oy = self.pos
        x0, y0, x1, y1 = self.footprint.bbox
        corners = [
            self._transform_local(x0, y0),
            self._transform_local(x0, y1),
            self._transform_local(x1, y0),
            self._transform_local(x1, y1),
        ]
        xs = [c[0] + ox for c in corners]
        ys = [c[1] + oy for c in corners]
        return (round(min(xs), 3), round(min(ys), 3), round(max(xs), 3), round(max(ys), 3))

    def _transform_local(self, lx: float, ly: float) -> Point2D:
        r = self.rotation % 360
        if r == 0:
            return (lx, ly)
        if r == 90:
            return (-ly, lx)
        if r == 180:
            return (-lx, -ly)
        if r == 270:
            return (ly, -lx)
        raise ValueError(f"不支持的旋转角度: {self.rotation}")

    def _transform_dir(self, d: str) -> str:
        order = ["R", "U", "L", "D"]
        if d not in order:
            return d
        steps = (self.rotation // 90) % 4
        return order[(order.index(d) + steps) % 4]

    def pin_world_info(self, pin_key: str) -> Tuple[PinInfo, Point2D, Point2D, str]:
        """返回引脚对象、根部世界坐标、外端啮合点 tip 世界坐标、世界朝向。"""
        if self.pos is None:
            raise ValueError(f"器件 {self.ref} 尚未完成布局")
        pin = self.footprint.get_pin(pin_key, part=self.part)
        ox, oy = self.pos
        rx, ry = self._transform_local(*pin.root_xy)
        tx, ty = self._transform_local(*pin.tip_xy)
        wdir = self._transform_dir(pin.direction)
        return (
            pin,
            (round(ox + rx, 3), round(oy + ry, 3)),
            (round(ox + tx, 3), round(oy + ty, 3)),
            wdir,
        )


@dataclass(frozen=True)
class PinRef:
    """指向原理图中某个具体器件的某个引脚。"""

    ref: str
    pin: str

    def __str__(self) -> str:
        return f"{self.ref}.{self.pin}"


@dataclass
class Net:
    """一条电气网络（包含 2 个及以上相连引脚）。"""

    name: str
    pins: List[PinRef] = field(default_factory=list)
    is_power: bool = False  # VCC / +5V 网络
    is_ground: bool = False  # GND 网络


@dataclass
class RoutedNet:
    """单个网络经 A* 自动布线后的正交折线段与 T 型结点。"""

    name: str
    polylines: List[List[Point2D]] = field(default_factory=list)
    junctions: List[Point2D] = field(default_factory=list)
    pin_tips: List[Point2D] = field(default_factory=list)


@dataclass
class RoutingResult:
    """整张原理图的自动布线结果。"""

    routed_nets: Dict[str, RoutedNet] = field(default_factory=dict)
    grid_bounds: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    stats: Dict[str, int] = field(default_factory=dict)
