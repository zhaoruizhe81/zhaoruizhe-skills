"""同一组绘图指令输出可检索的 SVG 或抗锯齿 PNG。"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
import math
import os
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

from .layout import Rect, group, role, text_width


INK, MUTED, RULE = "#142d46", "#526a80", "#d6e1e9"
WHITE, CABLE, SERIAL = "#ffffff", "#486b88", "#ae4c20"
ROLES = {
    "router": ("路由器", "#087c78"), "switch": ("交换机", "#2764ab"),
    "wireless": ("无线路由器", "#0e758c"), "server": ("服务器", "#7452a0"),
    "pc": ("电脑", "#3b526c"), "laptop": ("笔记本", "#536295"), "other": ("其他设备", "#566a76"),
}
MEDIA = {"straight": "直通线", "cross": "交叉线", "serial": "串口线", "other-link": "其他线型"}
STYLES = {"layered": "分层布局", "star": "星形布局", "sites": "多站点布局", "vlan": "VLAN 分区"}
FAMILIES = "Arial, PingFang SC, Microsoft YaHei, Noto Sans CJK SC, Heiti SC, sans-serif"


@lru_cache(maxsize=64)
def _font(size, bold, cjk, custom):
    paths = []
    if custom:
        paths.append((custom, 0))
    if not cjk:
        latin = "Arial Bold.ttf" if bold else "Arial.ttf"
        paths += [(f"/System/Library/Fonts/Supplemental/{latin}", 0),
                  ("arialbd.ttf" if bold else "arial.ttf", 0),
                  ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", 0)]
    weight = "Medium" if bold else "Light"
    paths += [(f"/System/Library/Fonts/STHeiti {weight}.ttc", 1),
              ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
              ("msyhbd.ttc" if bold else "msyh.ttc", 0), ("msyh.ttc", 0),
              ("NotoSansCJK-Regular.ttc", 2), ("NotoSansSC-Regular.otf", 0),
              ("NotoSansCJKsc-Regular.otf", 0), ("SourceHanSansSC-Regular.otf", 0),
              ("wqy-zenhei.ttc", 0), ("simsun.ttc", 0), ("simhei.ttf", 0)]
    for path, index in paths:
        try:
            font = ImageFont.truetype(path, size, index=index)
            if not cjk or bytes(font.getmask("中")) != bytes(font.getmask("\uffff")):
                return font
        except OSError:
            continue
    raise ValueError("render.font: 未找到可用字体，请用 PKT_COMPOSE_FONT 指定含中文字形的字体文件")


class _Paper:
    def __init__(self, svg, x0, y0, width, height, title):
        self.x0, self.y0 = x0, y0
        self.width, self.height = width, height
        self.svg = svg
        if svg:
            self.root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(width),
                                   height=str(height), viewBox=f"{x0} {y0} {width} {height}",
                                   attrib={"font-family": FAMILIES, "role": "img"})
            ET.SubElement(self.root, "title").text = title
            self.rect(x0, y0, width, height, WHITE)
        else:
            if width*height > 10_000_000 or max(width, height) > 16384:
                raise ValueError("render.png: 坐标跨度过大，请检查越界设备和注释，或导出 SVG")
            self.image = Image.new("RGB", (2*width, 2*height), WHITE)
            self.ctx = ImageDraw.Draw(self.image)

    def _xy(self, x, y):
        return round(2*(x-self.x0)), round(2*(y-self.y0))

    def rect(self, x, y, w, h, fill, r=0, border=None):
        if self.svg:
            ET.SubElement(self.root, "rect", x=str(x), y=str(y), width=str(w), height=str(h),
                          rx=str(r), fill=fill, stroke=border or "none")
        else:
            self.ctx.rounded_rectangle((self._xy(x, y), self._xy(x+w, y+h)), 2*r,
                                       fill=fill, outline=border, width=2)

    def ellipse(self, x, y, rx, ry, color):
        if self.svg:
            ET.SubElement(self.root, "ellipse", cx=str(x), cy=str(y), rx=str(rx), ry=str(ry), fill=color)
        else:
            self.ctx.ellipse((self._xy(x-rx, y-ry), self._xy(x+rx, y+ry)), fill=color)

    def line(self, points, color, width=2, dash=None):
        if self.svg:
            el = ET.SubElement(self.root, "polyline", points=" ".join(f"{x},{y}" for x, y in points),
                               stroke=color, fill="none", attrib={"stroke-width": str(width),
                               "stroke-linejoin": "round", "stroke-linecap": "round"})
            if dash:
                el.set("stroke-dasharray", f"{dash} 6")
        elif dash:
            a, b = points
            length = math.dist(a, b)
            dx, dy = (b[0]-a[0])/length, (b[1]-a[1])/length
            for start in range(0, math.ceil(length), dash+6):
                self.line([(a[0]+dx*i, a[1]+dy*i) for i in (start, min(start+dash, length))], color, width)
        else:
            self.ctx.line([self._xy(*p) for p in points], color, round(2*width), joint="curve")

    def text(self, x, y, value, size=14, color=INK, bold=False, align="middle"):
        if not value:
            return
        if self.svg:
            # 使用字母基线，兼容忽略 dominant-baseline 的 SVG 查看器。
            ET.SubElement(self.root, "text", x=str(x), y=str(y+size*.35), fill=color,
                          attrib={"text-anchor": align, "font-size": str(size),
                                  "font-weight": "700" if bold else "400"}).text = value
        else:
            font = _font(2*size, bold, any(ord(c) > 255 for c in value), os.getenv("PKT_COMPOSE_FONT"))
            left, top, right, bottom = font.getbbox(value)
            off = {"start": left, "middle": (left+right)/2, "end": right}[align]
            px, py = self._xy(x, y)
            self.ctx.text((px-off, py-(top+bottom)/2), value, color, font=font)

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        if self.svg:
            ET.ElementTree(self.root).write(path, encoding="utf-8", xml_declaration=True)
        else:
            self.image.resize((self.width, self.height), Image.Resampling.LANCZOS).save(path, format="PNG")


def _device(c, x, y, kind):
    color = ROLES[kind][1]
    if kind == "router":
        c.ellipse(x, y+9, 29, 11, "#075954")
        c.rect(x-29, y-7, 58, 16, "#075954")
        c.ellipse(x, y-6, 29, 14, "#9cdbd4")
        c.ellipse(x, y-7, 29, 14, color)
        for s in (-1, 1):
            c.line([(x-15*s, y-7), (x+15*s, y-7)], WHITE, 2.5)
            c.line([(x+11*s, y-10), (x+16*s, y-7), (x+11*s, y-4)], WHITE)
            c.line([(x, y-7), (x, y-7+8*s)], WHITE)
            c.line([(x-4, y-7+5*s), (x, y-7+8*s), (x+4, y-7+5*s)], WHITE)
    elif kind == "wireless":
        for off in (-21, 21):
            c.line([(x+off, y-20), (x+off, y+2)], color, 4)
        for radius in (8, 14):
            c.line([(x+radius*math.sin(i/10), y-1-radius*math.cos(i/10)) for i in range(-9, 10)], color, 2.5)
        c.ellipse(x, y-1, 2, 2, color)
        c.rect(x-28, y+3, 56, 16, color, 4)
        for off in (-18, -10, -2):
            c.ellipse(x+off, y+11, 2, 2, WHITE)
    elif kind == "switch":
        c.rect(x-31, y-13, 62, 30, "#183f73", 5)
        c.rect(x-31, y-16, 62, 20, color, 5)
        for i in range(6):
            c.rect(x-25+9*i, y+8, 6, 4, "#c8ebfa", 1)
        for s in (-1, 1):
            top = y-6-4*s
            c.line([(x-14*s, top), (x+14*s, top)], WHITE)
            c.line([(x+10*s, top-3), (x+14*s, top), (x+10*s, top+3)], WHITE)
    elif kind in ("pc", "laptop"):
        if kind == "pc":
            c.rect(x-4, y+8, 8, 10, color)
            c.rect(x-15, y+17, 30, 4, color, 2)
        else:
            c.rect(x-30, y+13, 60, 5, color, 2)
        c.rect(x-25, y-20, 50, 32, color, 4)
        c.rect(x-21, y-16, 42, 23, "#e0f1fa", 1)
        c.line([(x+4, y+3), (x+13, y-9)], WHITE, 3)
        c.line([(x-3, y+3), (x+6, y-9)], WHITE, 2)
    elif kind == "server":
        for off in (-20, -6, 8):
            c.rect(x-21, y+off, 42, 12, color, 3)
            c.rect(x-15, y+off+5, 13, 2, "#e6daf8", 1)
            c.ellipse(x+14, y+off+6, 2, 2, WHITE)
    else:
        c.rect(x-23, y-18, 46, 36, color, 6)
        for off in (-10, 0, 10):
            c.ellipse(x+off, y, 2, 2, WHITE)


def _wire(c, p, q, medium):
    length = math.dist(p, q)
    if length == 0:
        return
    dx, dy = (q[0]-p[0])/length, (q[1]-p[1])/length
    def point(dist, normal=0):
        return p[0]+dist*dx-normal*dy, p[1]+dist*dy+normal*dx
    if medium == "serial":
        half = length/2
        c.line([p, point(half-12), point(half+3, -7), point(half-3, 7), point(half+12), q], SERIAL, 2.5)
    elif medium == "cross":
        c.line([p, q], CABLE, 2.5, dash=9)
    elif medium == "other-link":
        c.line([p, q], MUTED, 2.5, dash=3)
    else:
        c.line([p, q], CABLE, 2.5)


def _extent(rects):
    if not rects:
        return Rect(0, 0, 320, 160)
    x, y = min(b.x for b in rects), min(b.y for b in rects)
    return Rect(x, y, max(b.x+b.w for b in rects)-x, max(b.y+b.h for b in rects)-y)


def _zones(style, devices, boxes):
    if style not in ("sites", "vlan"):
        return []
    areas = defaultdict(list)
    for box in boxes:
        if box.kind in ("icon", "name", "detail"):
            areas[group(devices[box.owner], style)].append(box.rect)
    zones = []
    areas = {key: _extent(rs) for key, rs in areas.items() if key or len(areas) > 1}
    for key, r in areas.items():
        name = key or "共享设备"
        column = [v for v in areas.values() if abs(r.center[0]-v.center[0]) < 1]
        if any(r.pad(39).overlaps(other.pad(39)) for other in column if other != r):
            # 紧凑分区将标题放在侧边，分区间留出窄缝。
            span = _extent(column)
            x = span.x+span.w+21
            zone = Rect(span.x-16, r.y-3, span.w+text_width(name, 15)+56, r.h+6)
            zones.append((name, zone, x, r.center[1]))
        else:
            if len(areas) == 2 and len(column) == 1:
                pair = _extent(list(areas.values()))
                r = Rect(r.x, pair.y, r.w, pair.h)
            frame = r.pad(24)
            w = max(frame.w, text_width(name, 15)+38)
            zone = Rect(frame.center[0]-w/2, frame.y-27, w, frame.h+27)
            zones.append((name, zone, zone.x+17, zone.y+20))
    return zones


def _legend(kinds, media):
    items = [(k, label, text_width(label, 14)+40) for k, (label, _) in ROLES.items() if k in kinds]
    items += [(k, label, text_width(label, 14)+74) for k, label in MEDIA.items() if k in media]
    return items


def draw(plan, path, devices, segments, boxes, issues):
    path = Path(path)
    fmt = path.suffix.lower().lstrip(".")
    if fmt not in {"svg", "png"}:
        raise ValueError("render.path: 文件后缀须为 .svg 或 .png")
    title = plan.get("id", "逻辑拓扑")
    style = plan.get("layout", "layered")
    media = {}
    for link in plan.get("links", []):
        medium = link.get("type", "serial" if "dce" in link else "straight")
        media[link["id"]] = medium if medium in MEDIA else "other-link"
    zones = _zones(style, devices, boxes)
    bounds = _extent([b.rect for b in boxes] + [z[1] for z in zones])
    legend = _legend({role(d) for d in devices.values()}, set(media.values()))
    legend_width = sum(item[2] for item in legend)
    width = math.ceil(max(800, text_width(title, 26)+370, bounds.w+128, legend_width+294))
    height = math.ceil(max(265, bounds.h+86) + 143)
    x0, y0 = math.floor(bounds.center[0]-width/2), math.floor(bounds.center[1]-height/2-15)
    left, right, bottom = x0+36, x0+width-36, y0+height
    c = _Paper(fmt == "svg", x0, y0, width, height, title)
    if c.svg:
        ET.SubElement(c.root, "desc").text = "\n".join(
            f"{l['id']}  {l['a']} — {l['b']}" for l in plan.get("links", []))

    # 标题区和图例只存在于预览中，不占用 PT 的逻辑坐标。
    caption = "拓扑预览    /    " + STYLES.get(style, "逻辑视图")
    if plan.get("target"):
        caption += "    /    PT " + plan["target"]
    c.text(left, y0+25, caption, 14, MUTED, align="start")
    c.text(left, y0+56, title, 26, bold=True, align="start")
    c.text(right, y0+54, f"{len(devices)} 台设备     ·     {len(segments)} 条链路", 16, align="end")
    c.line([(left, y0+86), (right, y0+86)], RULE, 1)
    c.line([(left, y0+86), (left+57, y0+86)], ROLES["router"][1], 3)
    colors = [("#f1f9f7", "#c6e6df", "#116d67"), ("#f3f7fd", "#cfdef2", "#275591"),
              ("#f8f6fc", "#ded6ed", "#6a4b95"), ("#fcf7f2", "#edddcd", "#90461e")]
    for i, (name, r, label_x, label_y) in enumerate(zones):
        bg, border, ink = colors[i % len(colors)]
        c.rect(*r, bg, 13, border)
        c.text(label_x, label_y, name, 15, ink, True, "start")
    for key, (p, q) in segments.items():
        _wire(c, p, q, media[key])
    for b in boxes:
        x, y = b.rect.center
        if b.kind == "icon":
            _device(c, x, y, role(devices[b.owner]))
        elif b.kind == "name":
            c.text(x, y, b.text, 18, bold=True)
        elif b.kind == "detail":
            c.text(x, y, b.text, 14, MUTED)
        elif b.kind == "port":
            c.text(x, y, b.text, 14, SERIAL if media[b.owner] == "serial" else CABLE)
        elif b.kind == "note":
            c.rect(*b.rect, "#fff5d9", 5)
            c.rect(b.rect.x, b.rect.y, 3, b.rect.h, "#da9f35", 1)
            for i, line in enumerate(b.text.splitlines()):
                c.text(b.rect.x+15, b.rect.y+18+21*i, line, 15, "#724911", align="start")
    c.line([(left, bottom-57), (right, bottom-57)], RULE, 1)
    x, y = left, bottom-29
    for kind, label, advance in legend:
        if kind in ROLES:
            c.rect(x, y-5, 11, 11, ROLES[kind][1], 3)
            offset = 18
        else:
            _wire(c, (x, y), (x+39, y), kind)
            offset = 49
        c.text(x+offset, y, label, 14, align="start")
        x += advance
    c.text(right, y, "链路通断以实测为准", 14, MUTED, align="end")
    c.save(path)
    return {"path": str(path), "format": fmt, "width": width, "height": height, "diagnostics": issues}
