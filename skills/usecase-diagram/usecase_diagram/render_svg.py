from __future__ import annotations

from html import escape
from pathlib import Path
from typing import TYPE_CHECKING

from .icons import icon_href
from .model import ArrowHead, BoundaryShape, Diagram, LineStyle, Node, NodeKind, Point
from .typography import display_label

if TYPE_CHECKING:
    from .router import Route
    from .scene import Label, Scene


def render_svg(
    diagram: Diagram, *, base_dir: Path | None = None, scene: Scene | None = None
) -> str:
    from .scene import prepare_scene

    if scene is None:
        scene = prepare_scene(diagram)
    diagram = scene.diagram
    routes = scene.routes
    nodes = diagram.visible_nodes()
    default_arrow = diagram.layout.resolved_association_arrow()
    family = (
        "Songti SC, SimSun, 宋体, STSong, Noto Serif CJK SC, serif"
        if scene.theme == "thesis"
        else "PingFang SC, Songti SC, Arial Unicode MS, Arial, Helvetica, sans-serif"
    )
    width, height = _num(diagram.width or 640), _num(diagram.height or 360)
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" font-family="{family}">'
        ),
        "<defs>",
        _marker("openArrow", "none"),
        _marker("triangleArrow", "#fff"),
        _marker("filledArrow", "#111"),
        "</defs>",
        '<rect x="0" y="0" width="100%" height="100%" fill="#fff"/>',
    ]
    for node in nodes:
        if node.kind is NodeKind.BOUNDARY:
            parts.append(_render_boundary(node, diagram))

    for route in routes:
        parts.append(_render_edge(route, default_arrow))
    for route, label in zip(routes, scene.labels):
        if label is not None:
            parts.append(_render_label(label, "edge-label", 12, route.edge.id))

    for node in nodes:
        if node.kind is NodeKind.ACTOR:
            parts.append(_render_actor(node, base_dir=base_dir))
        elif node.kind is NodeKind.USECASE:
            parts.append(_render_usecase(node))
    if scene.title is not None:
        parts.append(_render_label(scene.title, "diagram-title", 16))

    parts.append("</svg>")
    return "\n".join(parts)


def _marker(name: str, fill: str) -> str:
    close = "" if fill == "none" else " Z"
    return (
        f'<marker id="{name}" markerWidth="10" markerHeight="10" refX="10" refY="5" '
        'orient="auto" markerUnits="strokeWidth">'
        f'<path d="M 0 0 L 10 5 L 0 10{close}" fill="{fill}" stroke="#111" stroke-width="1.4"/>'
        "</marker>"
    )


def _render_boundary(node: Node, diagram: Diagram) -> str:
    from .scene import boundary_label_start, boundary_shape, boundary_tab_points

    box = node.bbox()
    frame = boundary_shape(node, diagram) is BoundaryShape.FRAME
    classes = "node boundary boundary-frame" if frame else "node boundary"
    parts = [
        f'<g class="{classes}" data-id="{escape(node.id)}">',
        (
            f'<rect x="{_num(box.x)}" y="{_num(box.y)}" width="{_num(box.width)}" '
            f'height="{_num(box.height)}" fill="none" stroke="#111" stroke-width="1.2"/>'
        ),
    ]
    if frame:
        path = " L ".join(f"{_num(p.x)} {_num(p.y)}" for p in boundary_tab_points(node))
        parts.append(
            f'<path class="boundary-frame-tab" d="M {path} Z" fill="#fff" stroke="#111" stroke-width="1.2"/>'
        )
    parts.append(_text(display_label(node), boundary_label_start(node, diagram), anchor="start"))
    parts.append("</g>")
    return "\n".join(parts)


def _render_actor(node: Node, *, base_dir: Path | None = None) -> str:
    from .scene import actor_icon_box, actor_label_center, actor_strokes

    classes = "node actor actor-icon" if node.icon else "node actor"
    parts = [f'<g class="{classes}" data-id="{escape(node.id)}">']
    if node.icon:
        box = actor_icon_box(node)
        href = icon_href(node.icon, base_dir)
        parts.append(
            f'<image href="{escape(href)}" x="{_num(box.x)}" y="{_num(box.y)}" '
            f'width="{_num(box.width)}" height="{_num(box.height)}" preserveAspectRatio="xMidYMid meet"/>'
        )
    else:
        box = node.bbox()
        cx, top = box.center.x, box.top
        parts.append(
            f'<circle cx="{_num(cx)}" cy="{_num(top + 18)}" r="10" fill="#fff" stroke="#111" stroke-width="1.4"/>'
        )
        for start, end in actor_strokes(node):
            parts.append(
                f'<line x1="{_num(start.x)}" y1="{_num(start.y)}" x2="{_num(end.x)}" '
                f'y2="{_num(end.y)}" stroke="#111" stroke-width="1.4"/>'
            )
    parts.append(_text(display_label(node), actor_label_center(node)))
    parts.append("</g>")
    return "\n".join(parts)


def _render_usecase(node: Node) -> str:
    box = node.bbox()
    return "\n".join(
        [
            f'<g class="node usecase" data-id="{escape(node.id)}">',
            (
                f'<ellipse cx="{_num(box.center.x)}" cy="{_num(box.center.y)}" '
                f'rx="{_num(box.width / 2)}" ry="{_num(box.height / 2)}" '
                'fill="#fff" stroke="#111" stroke-width="1.4"/>'
            ),
            _text(display_label(node), box.center),
            "</g>",
        ]
    )


def _render_edge(route: Route, default_arrow: ArrowHead) -> str:
    edge = route.edge
    points = " ".join(f"{_num(p.x)},{_num(p.y)}" for p in route.points)
    attrs = [f'points="{points}"', 'fill="none"', 'stroke="#111"', 'stroke-width="1.35"']
    if edge.resolved_style() is LineStyle.DASHED:
        attrs.append('stroke-dasharray="6 4"')
    arrow = edge.resolved_arrow(default_arrow)
    if arrow is not ArrowHead.NONE:
        attrs.append(f'marker-end="url(#{arrow.value}Arrow)"')
    return (
        f'<g class="edge {escape(edge.type.value)}" data-id="{escape(edge.id or "")}">\n'
        f"<polyline {' '.join(attrs)}/>\n</g>"
    )


def _render_label(label: Label, kind: str, size: int, edge_id: str | None = None) -> str:
    center = label.center
    angle = _num(label.angle)
    transform = f'rotate({angle} {_num(center.x)} {_num(center.y)})'
    owner = f' data-edge-id="{escape(edge_id)}"' if edge_id else ""
    return (
        f'<g class="{kind}" data-angle="{angle}" transform="{transform}"{owner}>\n'
        f'<rect class="{kind}-mask" x="{_num(center.x - label.width / 2)}" '
        f'y="{_num(center.y - label.height / 2)}" width="{_num(label.width)}" '
        f'height="{_num(label.height)}" fill="#fff" stroke="none"/>\n'
        f'{_text(label.text, center, size=size)}\n</g>'
    )


def _text(label: str, center: Point, *, anchor: str = "middle", size: int = 13) -> str:
    lines = label.splitlines() or [label]
    line_height = size + 3
    start_y = center.y - line_height * (len(lines) - 1) / 2
    x = _num(center.x)
    content = escape(lines[0]) if len(lines) == 1 else "".join(
        f'<tspan x="{x}" y="{_num(start_y + index * line_height)}">{escape(line)}</tspan>'
        for index, line in enumerate(lines)
    )
    return (
        f'<text x="{x}" y="{_num(start_y)}" text-anchor="{anchor}" dominant-baseline="middle" '
        f'font-size="{size}" fill="#111">{content}</text>'
    )


def _num(value: float) -> str:
    if abs(value - round(value)) < 0.001:
        return str(int(round(value)))
    return f"{value:.2f}".rstrip("0").rstrip(".")
