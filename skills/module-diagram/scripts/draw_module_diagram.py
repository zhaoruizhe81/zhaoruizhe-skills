#!/usr/bin/env python3
"""Lay out a module tree and render the same geometry to SVG and PNG."""

import argparse
from dataclasses import dataclass, replace
import math
import sys
from xml.sax.saxutils import escape, quoteattr

if __package__:
    from .diagram_io import export_diagram, load_tree
    from .diagram_style import Style, parse_style, text_width, vertical_lines
else:
    from diagram_io import export_diagram, load_tree
    from diagram_style import Style, parse_style, text_width, vertical_lines


@dataclass
class Box:
    lines: list
    w: float
    h: float
    children: list
    x: float = 0
    y: float = 0
    # Footprint and anchor along the sibling axis, relative to the subtree origin.
    span: float = 0
    anchor: float = 0
    offset: float = 0

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2


@dataclass
class Diagram:
    boxes: list
    style: Style
    width: float
    height: float

    @property
    def sideways(self):
        return self.style.layout == 'left-right'

    def paper_mm(self):
        if self.style.page == 'natural':
            return None
        landscape = self.style.page == 'a4-landscape' or (
            self.style.page == 'a4-auto' and self.width > self.height)
        return (297, 210) if landscape else (210, 297)

    def fit_scale(self):
        # For natural size, estimate readability on the better A4 orientation.
        w, h = self.paper_mm() or ((297, 210) if self.width > self.height else (210, 297))
        return min(w / self.width, h / self.height) * 96 / 25.4


def _measure(tree, style):
    levels = []
    vertical = style.layout not in ('horizontal', 'left-right')
    size = style.font_size
    # The stroke extends half its width into each edge of the text area.
    extra = max(0, style.stroke_width - Style.stroke_width)

    def visit(node, depth):
        if len(levels) == depth:
            levels.append([])
        label = node if isinstance(node, str) else node['label']
        children = [] if isinstance(node, str) else node.get('children', [])
        if vertical and not children and depth:
            lines = vertical_lines(label)
            width = max(text_width(line, style) for line in lines) + 12
            height = len(lines) * (size + 4) + 12
        else:
            lines = [label]
            width = max(60, text_width(label, style) + 24)
            height = size + 14
        box = Box(lines, width + extra, height + extra, [])
        levels[depth].append(box)
        box.children = [visit(child, depth + 1) for child in children]
        return box

    visit(tree, 0)
    for level in levels:
        leaves = [b for b in level if not b.children]
        if leaves:
            height = max(b.h for b in leaves)
            for leaf in leaves:
                leaf.h = height
    return levels


def _pack(box, style, sideways):
    """Pack child footprints once. Never translate already positioned descendants."""
    own = box.h if sideways else box.w
    cursor = 0
    previous = None
    for child in box.children:
        if previous is not None:
            gap = style.group_gap if previous.children or child.children else style.sibling_gap
            cursor += max(gap, style.stroke_width + 2)
        child.offset = cursor
        cursor += child.span
        previous = child

    center = cursor / 2
    if box.children and style.layout == 'balanced':
        first, last = box.children[0], box.children[-1]
        center = (first.anchor + last.offset + last.anchor) / 2
    shift = max(0, own / 2 - center)
    box.anchor = center + shift
    box.span = max(cursor + shift, box.anchor + own / 2)
    for child in box.children:
        child.offset += shift


def _layout(tree, style):
    sideways = style.layout == 'left-right'
    levels = _measure(tree, style)
    for level in reversed(levels):
        for box in level:
            _pack(box, style, sideways)

    margin = max(style.margin, style.stroke_width / 2)
    # Retain two pixels of air on either side of the bus, even for heavy strokes.
    gap = max(style.level_gap, style.stroke_width * 2 + 4)
    root = levels[0][0]
    root.offset = margin
    start = margin
    boxes = []
    for level in levels:
        for box in level:
            center = box.offset + box.anchor
            if sideways:
                box.x, box.y = start, center - box.h / 2
            else:
                box.x, box.y = center - box.w / 2, start
            for child in box.children:
                child.offset += box.offset
            boxes.append(box)
        start += max(b.w if sideways else b.h for b in level) + gap
    across, along = root.span + 2 * margin, start - gap + margin
    if not all(math.isfinite(n) and n > 0 for n in (across, along)):
        raise ValueError('Layout dimensions overflowed. Reduce the font size or spacing.')
    return Diagram(boxes, style, along, across) if sideways else Diagram(boxes, style, across, along)


def layout_tree(tree, style):
    if style.layout != 'auto':
        return _layout(tree, _mode(style, style.layout))
    # Keep the first mode that fits at full size, otherwise minimize shrinkage.
    best, score = None, -1
    for mode in ('classic', 'balanced', 'compact', 'horizontal', 'left-right'):
        candidate = _layout(tree, _mode(style, mode))
        value = candidate.fit_scale()
        if value > score:
            best, score = candidate, value
        if score >= 1:
            break
    return best


def _mode(style, mode):
    if mode == 'compact':
        return replace(style, layout=mode, level_gap=style.level_gap * .65,
                       sibling_gap=style.sibling_gap * .6, group_gap=style.group_gap * .6)
    return replace(style, layout=mode)


def connectors(box, sideways):
    """Route in (sibling, depth) coordinates, transposing for left-to-right trees."""
    if not box.children:
        return

    def line(a, b, c, d):
        return (b, a, d, c) if sideways else (a, b, c, d)

    def anchor(b):
        return b.cy if sideways else b.cx

    first, last = box.children[0], box.children[-1]
    start = box.x + box.w if sideways else box.y + box.h
    end = first.x if sideways else first.y
    if len(box.children) == 1:
        yield line(anchor(box), start, anchor(box), end)
        return
    bus = (start + end) / 2
    yield line(anchor(box), start, anchor(box), bus)
    yield line(anchor(first), bus, anchor(last), bus)
    for child in box.children:
        yield line(anchor(child), bus, anchor(child), end)


def _num(value):
    return f'{value:.6f}'.rstrip('0').rstrip('.')


def build_svg(diagram):
    style = diagram.style
    w, h = diagram.width, diagram.height
    page = diagram.paper_mm()
    if page:
        ratio = page[0] / page[1]
        w, h = max(w, h * ratio), max(h, w / ratio)
        width, height = f'{page[0]}mm', f'{page[1]}mm'
    else:
        width, height = _num(w), _num(h)
    left, top = (diagram.width - w) / 2, (diagram.height - h) / 2
    bounds = ' '.join(map(_num, (left, top, w, h)))
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{bounds}">']
    if style.background != 'transparent':
        parts.append(f'  <rect class="background" x="{_num(left)}" y="{_num(top)}" width="{_num(w)}" height="{_num(h)}" fill="{style.background}"/>')
    parts.append(f'  <g stroke="black" stroke-width="{style.stroke_width}" fill="white" stroke-linecap="square">')
    for box in diagram.boxes:
        for segment in connectors(box, diagram.sideways):
            x1, y1, x2, y2 = map(_num, segment)
            parts.append(f'    <line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"/>')
    for box in diagram.boxes:
        x, y, bw, bh = map(_num, (box.x, box.y, box.w, box.h))
        parts.append(f'    <rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="{style.corner_radius}"/>')
    parts.append('  </g>')
    parts.append(f'  <g text-anchor="middle" font-size="{style.font_size}" font-family={quoteattr(style.font_family)}>')
    for box in diagram.boxes:
        baseline = box.cy - (len(box.lines) - 1) * (style.font_size + 4) / 2 + style.font_size * .35
        for index, text in enumerate(box.lines):
            y = baseline + index * (style.font_size + 4)
            parts.append(f'    <text x="{_num(box.cx)}" y="{_num(y)}">{escape(text)}</text>')
    parts.extend(['  </g>', '</svg>'])
    return '\n'.join(parts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, help='UTF-8 JSON tree file')
    parser.add_argument('--output', required=True, help='Output SVG path')
    parser.add_argument('--png', help='Optional PNG output path')
    parser.add_argument('--layout', choices=('classic', 'horizontal', 'compact', 'left-right', 'balanced', 'auto'))
    parser.add_argument('--page', choices=('natural', 'a4-portrait', 'a4-landscape', 'a4-auto'))
    parser.add_argument('--background', help='white, transparent or hex color')
    parser.add_argument('--png-scale', type=float, help='Raster scale, 1 to 4')
    args = parser.parse_args(argv)
    try:
        tree = load_tree(args.config)
        raw = dict(tree.get('style', {})) if isinstance(tree, dict) else {}
        for name in ('layout', 'page', 'background', 'png_scale'):
            if getattr(args, name) is not None:
                raw[name] = getattr(args, name)
        style = parse_style(raw)
        diagram = layout_tree(tree, style)
        export_diagram(build_svg(diagram), args.config, args.output, args.png,
                       style.png_scale, font_path=style.font_path)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if diagram.fit_scale() < 1 and (diagram.width > 3 * diagram.height or diagram.fit_scale() * style.font_size < 10):
        print('图幅过宽或适配 A4 后字号偏小，建议按子系统拆图。', file=sys.stderr)
    print(f'SVG saved to {args.output} ({diagram.style.layout})')
    if args.png:
        print(f'PNG saved to {args.png}')


if __name__ == '__main__':
    main()
