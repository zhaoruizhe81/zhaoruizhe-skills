"""Compare whole attribute groups before committing any of their spokes."""

from __future__ import annotations

import math
from collections.abc import Iterator

from .geometry import (
    Obstacle, Point, Segment, rectangle_box, segment_obstacles, segments_intersect, simplify_path,
)
from .model import Layout, Node, Rect, attribute_size, centered_slot, path_segments
from .ports import ordered_ports
from .router import node_boundary


HEIGHT = attribute_size("")[1]
COMPACT_STACK_GAP = 14


def clamp_to_attribute_rect(
    x: float, y: float, width: float, height: float, attribute_rect: Rect | None,
) -> Point:
    if attribute_rect is None:
        return x, y
    min_x, max_x = attribute_rect.left + width / 2, attribute_rect.right - width / 2
    min_y, max_y = attribute_rect.top + height / 2, attribute_rect.bottom - height / 2
    return (
        attribute_rect.center[0] if min_x > max_x else max(min_x, min(max_x, x)),
        attribute_rect.center[1] if min_y > max_y else max(min_y, min(max_y, y)),
    )


def _boundary(node: Node, point: Point) -> Point:
    return node_boundary(node, point[0] - node.x, point[1] - node.y)


def _on_boundary(node: Node, point: Point) -> bool:
    return point != (node.x, node.y) and math.dist(point, _boundary(node, point)) < 1e-6


def _relationship_lines(layout: Layout) -> Iterator[Segment]:
    # During local moves cached routes may still describe the old geometry.
    preview = ordered_ports(layout)
    for edge in layout.edges:
        if edge.class_name != "relationship-edge":
            continue
        key = (edge.source, edge.target, edge.label)
        source, target = layout.nodes[edge.source], layout.nodes[edge.target]
        path = layout.paths.get(key)
        if path and len(path) > 1 and _on_boundary(source, path[0]) and _on_boundary(target, path[-1]):
            yield from path_segments(path)
            continue
        ports = []
        for node in (source, target):
            port_key = (*key, node.id)
            port = layout.ports.get(port_key)
            if port is None or not _on_boundary(node, port.anchor):
                port = preview[port_key]
            ports.append(port)
        start, end = ports
        yield from path_segments(simplify_path([start.anchor, start.outside, end.outside, end.anchor]))


def _obstacle(node: Node, rect: Rect) -> Obstacle:
    return Obstacle(node.kind, rectangle_box(rect), node.x, node.y, 2 / node.width, 2 / node.height)


def _spoke(owner: Node, attr: Node) -> Segment:
    return _boundary(owner, (attr.x, attr.y)), _boundary(attr, (owner.x, owner.y))


def _band(owner: Node, widths: list[float], side: str, gap: float, shift: int) -> list[Point]:
    offset = shift / 2 if len(widths) % 2 else 0
    if side in ("left", "right"):
        sign = -1 if side == "left" else 1
        step = HEIGHT + COMPACT_STACK_GAP
        return [(owner.x + sign * (owner.width / 2 + gap + w / 2),
                 owner.y + (centered_slot(i, len(widths)) + offset) * step) for i, w in enumerate(widths)]
    y = owner.y + (-1 if side == "top" else 1) * (owner.height / 2 + gap + HEIGHT / 2)
    x = owner.x - (sum(widths) + COMPACT_STACK_GAP * (len(widths) - 1)) / 2
    if offset:
        x += offset * (widths[len(widths) // 2] + COMPACT_STACK_GAP)
    points = []
    for width in widths:
        points.append((x + width / 2, y))
        x += width + COMPACT_STACK_GAP
    return points


def _shapes(owner: Node, widths: list[float], gap: float, shift: int) -> Iterator[tuple[int, list[Point]]]:
    sides = ("top", "bottom", "left", "right")
    n = len(widths)
    for side in sides:
        yield 1, _band(owner, widths, side, gap, shift)
    if n < 2:
        return
    for cut in range(n // 2, (n + 1) // 2 + 1):
        for first, second in (("top", "bottom"), ("left", "right")):
            yield 2, (_band(owner, widths[:cut], first, gap, shift)
                      + _band(owner, widths[cut:], second, gap, -shift))

    # Reserve the central port on each face by putting even pairs around it.
    # A short top/bottom row keeps the side columns reachable from the owner.
    for horizontal in range(1, min(n - 1, 4) + 1):
        vertical = n - horizontal
        counts = ((horizontal + 1) // 2, horizontal // 2, (vertical + 1) // 2, vertical // 2)
        points = []
        for side, count in zip(sides, counts):
            start = len(points)
            points.extend(_band(owner, widths[start:start + count], side, gap, shift))
        bands = sum(bool(c) for c in counts)
        yield bands, points
        if horizontal % 2 or vertical % 2:
            yield bands, [(2 * owner.x - x, 2 * owner.y - y) for x, y in points]


class AttributeScene:
    """A placement pass shares the same port preview and accumulates visible spokes."""

    def __init__(self, layout: Layout | None):
        self.lines: list[tuple[str | None, Rect, Segment]] = []
        self.nodes: list[tuple[str, str | None, Rect, Obstacle]] = []
        self.extent: Rect | None = None
        if layout:
            for line in _relationship_lines(layout):
                self._add_line(None, line)
            for node in layout.nodes.values():
                self.add(node, layout.nodes.get(node.owner) if node.owner else None)

    def _add_line(self, owner: str | None, line: Segment) -> None:
        (x, y), (u, v) = line
        self.lines.append((owner, Rect(min(x, u), min(y, v), max(x, u), max(y, v)), line))

    def add(self, node: Node, owner: Node | None) -> None:
        rect = node.rect
        self.nodes.append((node.id, node.owner, rect, _obstacle(node, rect)))
        base = self.extent or rect
        self.extent = Rect(min(base.left, rect.left), min(base.top, rect.top),
                           max(base.right, rect.right), max(base.bottom, rect.bottom))
        if owner is not None:
            self._add_line(owner.id, _spoke(owner, node))

    def choose(self, owner: Node, widths: list[float], bounds: Rect | None,
               angles: list[float], gap: float, radial: list[Point] | None = None) -> list[Point]:
        if not widths:
            return []
        if bounds is None:
            # Even the longest shifted single row or column fits this window.
            reach_x = owner.width / 2 + gap + sum(widths) + len(widths) * COMPACT_STACK_GAP
            reach_y = owner.height / 2 + gap + len(widths) * (HEIGHT + COMPACT_STACK_GAP)
            region = Rect(owner.x - reach_x, owner.y - reach_y, owner.x + reach_x, owner.y + reach_y)
        else:
            region = bounds
        margin = region.inflate(12)
        nearby = [(rect, obs) for node_id, parent, rect, obs in self.nodes
                  if owner.id not in (node_id, parent) and margin.intersects(rect)]
        obstacles = [obs for _, obs in nearby]
        rects = [owner.rect, *(rect for rect, _ in nearby)]
        lines = [line for parent, box, line in self.lines if parent != owner.id and region.intersects(box)]
        base = self.extent or owner.rect

        def rank(bands: int, points: list[Point]) -> tuple[int, int, int, float]:
            attrs = [Node("", "", "attribute", x, y, w, HEIGHT) for (x, y), w in zip(points, widths)]
            boxes = [attr.rect for attr in attrs]
            overlaps = 0
            for i, box in enumerate(boxes):
                padded = box.inflate(4)
                overlaps += sum(padded.intersects(rect) for rect in rects)
                overlaps += sum(padded.intersects(other) for other in boxes[:i])
            if overlaps and best_rank[0] < overlaps:
                return overlaps, 0, 0, 0.0
            ellipses = [_obstacle(attr, box) for attr, box in zip(attrs, boxes)]
            spokes = [_spoke(owner, attr) for attr in attrs]
            # All spokes point outwards from one convex owner. Any shared ray
            # reaching a second attribute also enters the closer ellipse.
            all_obstacles = obstacles + ellipses
            hits = sum(1 for spoke in spokes for _ in segment_obstacles(spoke, all_obstacles))
            blocked = sum(1 for line in lines for _ in segment_obstacles(line, ellipses))
            blocked += sum(segments_intersect(spoke, line) for spoke in spokes for line in lines)
            lengths = [math.dist(*spoke) for spoke in spokes]
            cost = sum(lengths) / len(lengths) + max(lengths) * 0.3 + 16 * (bands - 1)
            growth = (max(0, base.left - min(b.left for b in boxes))
                      + max(0, base.top - min(b.top for b in boxes))
                      + max(0, max(b.right for b in boxes) - base.right)
                      + max(0, max(b.bottom for b in boxes) - base.bottom))
            cost += growth / 10
            if angles:
                # Compare each spoke to the actual diamond direction, including
                # diagonal connections whose port exits along a cardinal axis.
                cost += 20 * max(math.cos(math.atan2(y - owner.y, x - owner.x) - angle)
                                 for x, y in points for angle in angles)
            return overlaps, hits, blocked, cost

        best_rank = (math.inf, math.inf, math.inf, math.inf)
        best = radial or []
        if best:
            best_rank = rank(1, best)
        # Odd groups can leave a port open by sliding half a slot. Only try
        # these asymmetric alternatives when every centered group conflicts.
        for shift in (0, -1, 1):
            for bands, points in _shapes(owner, widths, gap, shift):
                if bounds:
                    points = [clamp_to_attribute_rect(x, y, w, HEIGHT, bounds) for (x, y), w in zip(points, widths)]
                score = rank(bands, points)
                if score < best_rank:
                    best_rank, best = score, points
            if shift == 0 and best_rank[:3] == (0, 0, 0):
                break
        return best
