# -*- coding: utf-8 -*-
"""离线原理图布局与 A* 布线几何预览渲染器（基于 Pillow）。

用于在进入真机 Proteus 驱动前，直观渲染器件本体、引脚、编号、正交导线与 T 型结点。
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFont

from core.models import ComponentInstance, RoutingResult

NET_PALETTE: List[Tuple[int, int, int]] = [
    (0, 128, 0),      # 深绿（经典 ISIS 导线色）
    (0, 90, 180),     # 宝蓝
    (180, 40, 40),    # 深红
    (140, 60, 160),   # 紫
    (0, 140, 140),    # 青
    (190, 100, 0),    # 橙褐
    (90, 120, 20),    # 橄榄
    (160, 30, 100),   # 品红
]


def render_preview_png(
    title: str,
    components: Dict[str, ComponentInstance],
    routing: RoutingResult,
    out_path: str | Path,
    px_per_grid: int = 24,
) -> Path:
    """将布局与 A* 布线结果渲染为高清 PNG 预览图。"""
    # 计算所有元素的世界范围
    xs: List[float] = []
    ys: List[float] = []
    for inst in components.values():
        x0, y0, x1, y1 = inst.world_bbox()
        xs.extend([x0, x1])
        ys.extend([y0, y1])
        for p in inst.footprint.visible_pins():
            _, _, (tx, ty), _ = inst.pin_world_info(p.name)
            xs.append(tx)
            ys.append(ty)
    for rn in routing.routed_nets.values():
        for pl in rn.polylines:
            for x, y in pl:
                xs.append(x)
                ys.append(y)

    pad = 5.0
    min_x, max_x = min(xs) - pad, max(xs) + pad
    min_y, max_y = min(ys) - pad, max(ys) + pad

    header_h = 44
    w = max(800, int((max_x - min_x) * px_per_grid))
    h = max(600, int((max_y - min_y) * px_per_grid) + header_h)

    img = Image.new("RGB", (w, h), (250, 250, 245))
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("msyh.ttc", 20)
        font_lbl = ImageFont.truetype("consola.ttf", 13)
        font_pin = ImageFont.truetype("consola.ttf", 11)
    except OSError:
        font_title = ImageFont.load_default()
        font_lbl = ImageFont.load_default()
        font_pin = ImageFont.load_default()

    def to_px(gx: float, gy: float) -> Tuple[int, int]:
        # Proteus 坐标系 Y 向上，屏幕像素 Y 向下
        px = int(round((gx - min_x) * px_per_grid))
        py = header_h + int(round((max_y - gy) * px_per_grid))
        return (px, py)

    # 1. 绘制 1 格背景参考网格点
    for gx in range(int(min_x), int(max_x) + 1):
        for gy in range(int(min_y), int(max_y) + 1):
            px, py = to_px(gx, gy)
            draw.point((px, py), fill=(210, 210, 200))

    # 2. 顶部标题栏
    draw.rectangle([0, 0, w, header_h], fill=(35, 48, 68))
    info_txt = (
        f"{title}  |  器件:{len(components)}  网络:{len(routing.routed_nets)}  "
        f"折点:{routing.stats.get('total_bends', 0)}  跨线:{routing.stats.get('total_crossings', 0)}"
    )
    draw.text((14, 10), info_txt, fill=(255, 255, 255), font=font_title)

    # 3. 绘制器件本体与引脚
    for ref, inst in components.items():
        x0, y0, x1, y1 = inst.world_bbox()
        p_tl = to_px(x0, y1)
        p_br = to_px(x1, y0)
        dev = inst.device.upper()

        if inst.footprint.kind == "terminal":
            fill_c = (255, 230, 230) if dev == "POWER" else (230, 235, 245)
            out_c = (180, 0, 0) if dev == "POWER" else (40, 40, 120)
            draw.rectangle([p_tl, p_br], fill=fill_c, outline=out_c, width=2)
        elif inst.footprint.kind == "generator":
            draw.rectangle([p_tl, p_br], fill=(225, 245, 255), outline=(0, 100, 180), width=2)
        elif dev.startswith("7SEG"):
            draw.rectangle([p_tl, p_br], fill=(40, 42, 48), outline=(20, 20, 20), width=2)
            # 简单画一个 8 字形示意
            cx = (p_tl[0] + p_br[0]) // 2
            cy = (p_tl[1] + p_br[1]) // 2
            draw.text((cx - 12, cy - 12), "8", fill=(255, 60, 60), font=font_title)
        elif dev.startswith("LED"):
            draw.ellipse([p_tl, p_br], fill=(255, 190, 190), outline=(200, 0, 0), width=2)
        else:
            # 标准芯片黄底蓝红框（经典 ISIS 风格）
            draw.rectangle([p_tl, p_br], fill=(255, 250, 205), outline=(140, 0, 0), width=2)

        # 位号与型号标注
        draw.text((p_tl[0] + 3, p_tl[1] - 16), f"{ref} ({inst.device})", fill=(20, 20, 120), font=font_lbl)

        # 绘制每个可见引脚
        for p in inst.footprint.visible_pins():
            _, root, tip, wdir = inst.pin_world_info(p.name)
            pr = to_px(*root)
            pt = to_px(*tip)
            draw.line([pr, pt], fill=(140, 0, 0), width=2)
            draw.ellipse([pt[0] - 3, pt[1] - 3, pt[0] + 3, pt[1] + 3], fill=(200, 0, 0))
            # 引脚名称
            if inst.footprint.kind == "component":
                lx, ly = pr
                if wdir == "L":
                    lx += 4
                    ly -= 6
                elif wdir == "R":
                    lx -= 24
                    ly -= 6
                elif wdir == "U":
                    lx -= 8
                    ly += 4
                elif wdir == "D":
                    lx -= 8
                    ly -= 14
                draw.text((lx, ly), p.name, fill=(60, 60, 60), font=font_pin)

    # 4. 绘制所有正交布线与 T 型结点
    for idx, (net_name, rn) in enumerate(routing.routed_nets.items()):
        color = NET_PALETTE[idx % len(NET_PALETTE)]
        if "VCC" in net_name.upper() or "5V" in net_name.upper() or "PWR" in net_name.upper():
            color = (200, 30, 30)
        elif "GND" in net_name.upper():
            color = (50, 50, 140)
        for pl in rn.polylines:
            pts = [to_px(x, y) for x, y in pl]
            if len(pts) >= 2:
                draw.line(pts, fill=color, width=3)
        for jx, jy in rn.junctions:
            pj = to_px(jx, jy)
            draw.ellipse([pj[0] - 5, pj[1] - 5, pj[0] + 5, pj[1] + 5], fill=color)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out
