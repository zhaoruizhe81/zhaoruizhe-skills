"""SVG 图纸空间、导线和文字占位。所有坐标在入口处一次性转成向下的像素坐标。"""

from __future__ import annotations

import math
import unicodedata
from xml.etree import ElementTree as ET


GRID = 20
INK = "#172f46"
WIRE = "#09685e"
STROKE = 2.2
Point = tuple[float, float]
Box = tuple[float, float, float, float]


def point(xy, source: str) -> Point:
    try:
        x, y = xy
        if math.isfinite(x * GRID) and math.isfinite(y * GRID):
            return x * GRID, -y * GRID
    except (TypeError, ValueError, OverflowError):
        pass
    raise ValueError(f"{source} 坐标无效 {xy!r}")


def bounds(points, pad=0) -> Box:
    xs, ys = zip(*points)
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def overlaps(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:.6f}".rstrip('0').rstrip('.') if value else '0'
    return str(value)


def add(parent, tag, **attributes):
    return ET.SubElement(parent, tag, {
        key.rstrip('_').replace('_', '-'): fmt(value) for key, value in attributes.items()
    })


def line(group, a, b, **attrs):
    return add(group, 'line', x1=a[0], y1=a[1], x2=b[0], y2=b[1], **attrs)


def _advance(char, mono):
    # 标准库不带字体引擎。按常用无衬线字体的字面宽度分档，预留回退余量。
    if unicodedata.combining(char):
        return 0
    if unicodedata.east_asian_width(char) in ('W', 'F'):
        return 1.06
    if mono:
        return .62
    if char in ' .:,;ilI/':
        return .38
    if char in 'MWmw@':
        return .98
    if char.isupper():
        return .78
    return .64


def text_width(value, size, mono=False):
    return sum(_advance(c, mono) for c in value) * size


class Sheet:
    def __init__(self, report):
        self.report = report
        self.boxes = []
        self.labels = 0

    def reserve(self, box: Box, body=None):
        self.boxes.append((box, body))

    def free(self, box: Box, inside=None):
        return not any(overlaps(box, obstacle) for obstacle, owner in self.boxes
                       if inside is None or owner != inside)

    def text(self, group, value, size, positions, *, role, color=INK, inside=None,
             vertical=False, mono=False, bold=False):
        """依次试放候选位置。芯片内部脚名只豁免所属本体，仍检查相邻文字。"""
        w = text_width(value, size, mono)
        h = size * 1.08
        if vertical:
            w, h = h, w
        for i, (x, y) in enumerate(positions):
            box = (x - w / 2 - 1, y - h / 2 - .5, x + w / 2 + 1, y + h / 2 + .5)
            if not i:
                first = x, y, box
            if self.free(box, inside):
                break
        else:
            x, y, box = first
            self.report['warnings'].append(f"{group.get('data-ref')} 文字 {value} 缺少无重叠位置")
        self.reserve(box)
        self.labels += 1
        text = add(group, 'text', x=x, y=y + size * .34, font_size=size, fill=color,
                   stroke='none', text_anchor='middle', data_role=role)
        if mono:
            text.set('font-family', 'Menlo, Consolas, DejaVu Sans Mono, monospace')
        if vertical:
            text.set('transform', f'rotate(-90 {fmt(x)} {fmt(y)})')
        if bold:
            text.set('font-weight', 'bold')
        text.text = value
        return text

    def frame(self, svg):
        corners = [p for b, _ in self.boxes for p in (b[:2], b[2:])]
        x0, y0, x1, y1 = bounds(corners or [(0, 0)], pad=32)
        x, y = math.floor(x0), math.floor(y0)
        w, h = math.ceil(x1) - x, math.ceil(y1) - y
        self.report.update(viewBox=[x, y, w, h], labels=self.labels)
        svg.set('viewBox', f'{x} {y} {w} {h}')
        svg.set('width', str(w))
        svg.set('height', str(h))
        svg.insert(0, ET.Element('rect', x=str(x), y=str(y), width=str(w), height=str(h), fill='white'))


def _clean_path(raw, source, warnings):
    points = []
    for i, xy in enumerate(raw):
        p = point(xy, f'{source}/{i}')
        if points and p == points[-1]:
            warnings.append(f'{source}/{i} 已跳过零长度线段')
            continue
        if points and p[0] != points[-1][0] and p[1] != points[-1][1]:
            raise ValueError(f'{source}/{i} 导线出现非正交斜线')
        points.append(p)
    if len(points) < 2:
        warnings.append(f'{source} 没有可绘制的线段')
        return []
    return points


def _segments(path):
    # 跨线可能恰好落在导线中间的采样点。检查时合并共线段，SVG 保留所有拐点和采样点。
    start, end = path[:2]
    for p in path[2:]:
        if not any((end[k] - start[k]) * (p[k] - end[k]) > 0 for k in (0, 1)):
            yield start, end
            start = end
        end = p
    yield start, end


def _on_line(p, a, b):
    return all(min(a[k], b[k]) <= p[k] <= max(a[k], b[k]) for k in (0, 1))


def _check_paths(paths, dots, source, warnings):
    # 仅在同一条 route 内检查连续性。同一逻辑电源可对应多条相互独立的 route。
    groups = []
    for path in paths:
        nodes = {path[0], path[-1]}
        nodes.update(p for p in dots if any(_on_line(p, a, b) for a, b in zip(path, path[1:])))
        for group in list(groups):
            if group & nodes:
                nodes.update(group)
                groups.remove(group)
        groups.append(nodes)
    if len(groups) > 1:
        warnings.append(f'{source} 有 {len(groups)} 组断开的折线')
    for p in sorted(dots):
        if not any(p in group for group in groups):
            warnings.append(f'{source} 结点 {p} 未落在导线上')


def wires(svg, sheet, routes, tips):
    """原始折线与跨线标记分层。交点只作图形处理，电气连接以显式结点为准。"""
    traces = add(svg, 'g', id='wires', stroke=WIRE, stroke_width=STROKE, fill='none')
    bridges = add(svg, 'g', id='crossings', stroke=WIRE, stroke_width=STROKE, fill='none')
    nodes = add(svg, 'g', id='junctions', fill=WIRE)
    warnings = sheet.report['warnings']
    horizontal, vertical = [], []
    dots = set()
    segments = {}
    bodies = [(b, owner) for b, owner in sheet.boxes if owner is not None]
    count = 0
    for i, route in enumerate(routes):
        net = route['net']
        source = f'/routes/{i} ({net})'
        group = add(traces, 'g', data_net=net)
        paths = []
        for j, raw in enumerate(route['polylines']):
            path = _clean_path(raw, f'{source}/polylines/{j}', warnings)
            if not path:
                continue
            paths.append(path)
            count += 1
            add(group, 'polyline', points=' '.join(f'{fmt(x)},{fmt(y)}' for x, y in path))
            for a, b in _segments(path):
                segments.setdefault(net, []).append((a, b))
                box = bounds([a, b])
                for body, ref in bodies:
                    if overlaps(box, body):
                        warnings.append(f'{source}/polylines/{j} 穿过器件 {ref}')
                sheet.reserve(bounds([a, b], STROKE / 2))
                if a[1] == b[1]:
                    horizontal.append((a[1], min(a[0], b[0]), max(a[0], b[0])))
                else:
                    vertical.append((a[0], min(a[1], b[1]), max(a[1], b[1])))
        junctions = {point(p, f'{source}/junctions') for p in route['junctions']}
        _check_paths(paths, junctions, source, warnings)
        for x, y in sorted(junctions - dots):
            add(nodes, 'circle', cx=x, cy=y, r=4.6, data_net=net)
            sheet.reserve(bounds([(x, y)], 4.6))
        dots.update(junctions)

    for net, pins in tips.items():
        if net and (len(pins) > 1 or net in segments):
            for endpoint, tip in pins:
                if not any(_on_line(tip, a, b) for a, b in segments.get(net, [])):
                    warnings.append(f'{endpoint} 的端点未落在网络 {net} 的导线上')

    crossings = {}
    for y, left, right in horizontal:
        for x, top, bottom in vertical:
            if left < x < right and top < y < bottom and (x, y) not in dots:
                crossings[x, y] = min(5.5, .46 * min(x - left, right - x, y - top, bottom - y))
    for (x, y), r in sorted(crossings.items()):
        # 半格间距的相邻跨线要同时缩小。弧两端紧贴原线，留白仅在跨越竖线处。
        r = min([r] + [abs(u - x) * .36 for u, v in crossings if v == y and u != x])
        line(bridges, (x - r, y), (x + r, y), stroke='white', stroke_width=STROKE + 1,
             stroke_linecap='butt')
        line(bridges, (x, y - r), (x, y + r))
        add(bridges, 'circle', cx=x, cy=y - r, r=min(3.2, r), fill='white', stroke='none')
        add(bridges, 'path', d=f'M{fmt(x - r)} {fmt(y)} a{fmt(r)} {fmt(r)} 0 0 1 {fmt(2*r)} 0')
        sheet.reserve((x - r - 2, y - r - 2, x + r + 2, y + 2))
    sheet.report.update(routes=len(routes), polylines=count, junctions=len(dots), crossings=len(crossings))
