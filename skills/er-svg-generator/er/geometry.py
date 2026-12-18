from __future__ import annotations

from collections.abc import Iterator
from typing import NamedTuple

from .model import Edge, Layout, Rect, path_segments


Point = tuple[float, float]
Segment = tuple[Point, Point]
Box = tuple[float, float, float, float]


class Obstacle(NamedTuple):
    kind: str
    box: Box
    x: float = 0
    y: float = 0
    inverse_rx: float = 0
    inverse_ry: float = 0


class CollisionCounts(NamedTuple):
    nodes: int
    territories: int
    attributes: int


def orientation(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    value = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return 0 if abs(value) < 1e-9 else value


def point_on_segment(point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]) -> bool:
    return (
        min(start[0], end[0]) - 1e-9 <= point[0] <= max(start[0], end[0]) + 1e-9
        and min(start[1], end[1]) - 1e-9 <= point[1] <= max(start[1], end[1]) + 1e-9
    )


def segments_intersect(
    first: tuple[tuple[float, float], tuple[float, float]],
    second: tuple[tuple[float, float], tuple[float, float]],
) -> bool:
    a, b = first
    c, d = second
    if (
        max(a[0], b[0]) < min(c[0], d[0]) - 1e-9
        or max(c[0], d[0]) < min(a[0], b[0]) - 1e-9
        or max(a[1], b[1]) < min(c[1], d[1]) - 1e-9
        or max(c[1], d[1]) < min(a[1], b[1]) - 1e-9
    ):
        return False
    o1 = orientation(a, b, c)
    o2 = orientation(a, b, d)
    o3 = orientation(c, d, a)
    o4 = orientation(c, d, b)
    if o1 == 0 and point_on_segment(c, a, b):
        return True
    if o2 == 0 and point_on_segment(d, a, b):
        return True
    if o3 == 0 and point_on_segment(a, c, d):
        return True
    if o4 == 0 and point_on_segment(b, c, d):
        return True
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0)


def segment_intersects_rect(
    segment: tuple[tuple[float, float], tuple[float, float]],
    rect: Rect,
) -> bool:
    a, b = segment
    if rect.contains(*a) or rect.contains(*b):
        return True
    corners = [
        (rect.left, rect.top),
        (rect.right, rect.top),
        (rect.right, rect.bottom),
        (rect.left, rect.bottom),
    ]
    edges = list(zip(corners, [*corners[1:], corners[0]]))
    return any(segments_intersect(segment, edge) for edge in edges)


def simplify_path(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    deduped: list[tuple[float, float]] = []
    for point in points:
        if not deduped or point != deduped[-1]:
            deduped.append(point)
    if len(deduped) <= 2:
        return deduped
    simplified = [deduped[0]]
    for index, point in enumerate(deduped[1:-1], start=1):
        previous = simplified[-1]
        next_point = deduped[index + 1]
        if (
            (previous[0] == point[0] == next_point[0] or previous[1] == point[1] == next_point[1])
            and point_on_segment(point, previous, next_point)
        ):
            continue
        simplified.append(point)
    simplified.append(deduped[-1])
    return simplified


def shares_endpoint(
    first: tuple[tuple[float, float], tuple[float, float]],
    second: tuple[tuple[float, float], tuple[float, float]],
) -> bool:
    return first[0] in second or first[1] in second


def relationship_edge_territories(layout: Layout, edge: Edge) -> set[str]:
    return {
        other.source for other in layout.edges
        if other.class_name == "relationship-edge" and other.target == edge.target
    } | {edge.source}


def rectangle_box(rect: Rect) -> Box:
    return rect.left, rect.top, rect.right, rect.bottom


def node_obstacles(layout: Layout) -> list[Obstacle]:
    result = []
    for node in layout.nodes.values():
        box = rectangle_box(node.rect)
        if node.kind in {"relationship", "attribute"}:
            result.append(Obstacle(node.kind, box, node.x, node.y, 2 / node.width, 2 / node.height))
        else:
            result.append(Obstacle(node.kind, box))
    return result


def relationship_obstacles(layout: Layout, edge: Edge) -> list[Obstacle]:
    allowed_territories = relationship_edge_territories(layout, edge)
    obstacles = [
        Obstacle("territory", rectangle_box(territory.outer_rect))
        for entity_id, territory in layout.territories.items()
        if entity_id not in allowed_territories
    ]
    return obstacles + node_obstacles(layout)


def enters_box(ax: float, ay: float, bx: float, by: float, box: Box) -> bool:
    left, top, right, bottom = box
    start, end = 0.0, 1.0
    for a, b, low, high in ((ax, bx, left, right), (ay, by, top, bottom)):
        delta = b - a
        if abs(delta) < 1e-9:
            if not low + 1e-9 < a < high - 1e-9:
                return False
            continue
        if delta > 0:
            start = max(start, (low + 1e-9 - a) / delta)
            end = min(end, (high - 1e-9 - a) / delta)
        else:
            start = max(start, (high - 1e-9 - a) / delta)
            end = min(end, (low + 1e-9 - a) / delta)
        if start >= end:
            return False
    return True


def enters_obstacle(segment: Segment, obstacle: Obstacle) -> bool:
    (ax, ay), (bx, by) = segment
    if obstacle.kind not in {"attribute", "relationship"}:
        return enters_box(ax, ay, bx, by, obstacle.box)
    ax = (ax - obstacle.x) * obstacle.inverse_rx
    ay = (ay - obstacle.y) * obstacle.inverse_ry
    bx = (bx - obstacle.x) * obstacle.inverse_rx
    by = (by - obstacle.y) * obstacle.inverse_ry
    if obstacle.kind == "relationship":
        return enters_box(ax + ay, ax - ay, bx + by, bx - by, (-1, -1, 1, 1))
    dx, dy = bx - ax, by - ay
    length_squared = dx * dx + dy * dy
    if length_squared:
        closest = max(0.0, min(1.0, -(ax * dx + ay * dy) / length_squared))
        ax += dx * closest
        ay += dy * closest
    return ax * ax + ay * ay < 1 - 1e-9


def segment_obstacles(segment: Segment, obstacles: list[Obstacle]) -> Iterator[str]:
    (ax, ay), (bx, by) = segment
    left, right = (ax, bx) if ax <= bx else (bx, ax)
    top, bottom = (ay, by) if ay <= by else (by, ay)
    for obstacle in obstacles:
        oleft, otop, oright, obottom = obstacle.box
        if right <= oleft or left >= oright or bottom <= otop or top >= obottom:
            continue
        if enters_obstacle(segment, obstacle):
            yield obstacle.kind


def path_collision_counts(path: list[Point], obstacles: list[Obstacle]) -> CollisionCounts:
    nodes = territories = attributes = 0
    for segment in path_segments(path):
        for kind in segment_obstacles(segment, obstacles):
            if kind == "territory":
                territories += 1
            else:
                nodes += 1
                attributes += kind == "attribute"
    return CollisionCounts(nodes, territories, attributes)


def edges_share_node(first: Edge, second: Edge) -> bool:
    return first.source in {second.source, second.target} or first.target in {second.source, second.target}


def segment_conflict(first: Segment, second: Segment) -> str | None:
    if not segments_intersect(first, second):
        return None
    a, b = first
    c, d = second
    if a == b or c == d:
        return None
    if orientation(a, b, c) == orientation(a, b, d) == 0:
        axis = int(abs(a[1] - b[1]) > abs(a[0] - b[0]))
        lo, hi = sorted((a[axis], b[axis]))
        left, right = sorted((c[axis], d[axis]))
        if min(right, hi) - max(left, lo) > 1e-8:
            return "overlap"
    return None if shares_endpoint(first, second) else "crossing"


def path_conflicts(first: list[Point], second: list[Point]) -> tuple[bool, bool]:
    """Count each conflicting edge pair once, even when they meet at a bend."""
    crossing = overlap = False
    endpoints = {first[0], first[-1]} & {second[0], second[-1]} if first and second else set()
    for one in path_segments(first):
        for two in path_segments(second):
            conflict = segment_conflict(one, two)
            overlap |= conflict == "overlap"
            crossing |= conflict == "crossing"
            if conflict is None and shares_endpoint(one, two):
                crossing |= any(p in two and p not in endpoints for p in one)
    return crossing, overlap


def crossing_segments(path: list[Point], used_segments: list[Segment]) -> Iterator[Segment]:
    for segment in path_segments(path):
        for used in used_segments:
            if segment_conflict(segment, used):
                yield used


def crossing_count(
    path: list[tuple[float, float]],
    used_segments: list[tuple[tuple[float, float], tuple[float, float]]],
) -> int:
    return sum(1 for _ in crossing_segments(path, used_segments))
