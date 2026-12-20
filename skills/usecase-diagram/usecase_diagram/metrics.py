"""Geometric checks on the final view, before rasterization."""
from __future__ import annotations

from itertools import combinations

from .geometry import boundary_heading_box, segment_intersects_ellipse
from .model import BoundaryShape, Diagram, Node, NodeKind, Rect, _segments_intersect
from .router import Route
from .scene import (Scene, boundary_shape, element_bounds, label_conflicts,
                    label_obstacles, node_text_box, overlaps)


WEIGHTS = {'node_overlaps': 20, 'text_overflows': 12, 'edge_node_collisions': 15,
           'label_overlaps': 8, 'edge_crossings': 3, 'clipped_elements': 25}


def penalty(report: dict[str, int]) -> int:
    return sum(weight * report[key] for key, weight in WEIGHTS.items())


def _contained(inner: Rect, outer: Rect) -> bool:
    return (inner.left >= outer.left and inner.right <= outer.right and
            inner.top >= outer.top and inner.bottom <= outer.bottom)


def _overflows(node: Node, diagram: Diagram) -> bool:
    box, text = node.bbox(), node_text_box(node, diagram)
    if not _contained(text, box):
        return True
    if node.kind is NodeKind.USECASE:
        return (text.width / box.width)**2 + (text.height / box.height)**2 > 1
    if node.kind is NodeKind.ACTOR:
        return not node.icon and text.top < box.top + 82
    if boundary_shape(node, diagram) is BoundaryShape.FRAME:
        tab = boundary_heading_box(node)
        return tab.bottom > box.bottom or text.right > tab.right - 12
    return False


def _crosses(first: Route, second: Route) -> bool:
    # Count each pair only once. A shared port alone is not a crossing.
    for a, b in zip(first.points, first.points[1:]):
        for c, d in zip(second.points, second.points[1:]):
            if not _segments_intersect(a, b, c, d):
                continue
            if a not in (c, d) and b not in (c, d):
                return True
            shared = a if a in (c, d) else b
            if shared not in (first.points[0], first.points[-1]) or shared not in (
                    second.points[0], second.points[-1]):
                return True
            u, v = (b if shared == a else a), (d if shared == c else c)
            x, y = u.x - shared.x, u.y - shared.y
            dx, dy = v.x - shared.x, v.y - shared.y
            if abs(x * dy - y * dx) < 1e-7 and x * dx + y * dy > 0:
                return True
    return False


def _hits(route: Route, node: Node, diagram: Diagram) -> bool:
    if node.id in (route.edge.source, route.edge.target):
        return False
    box = node.bbox()
    if node.kind is NodeKind.BOUNDARY:
        box = node_text_box(node, diagram)
    for a, b in zip(route.points, route.points[1:]):
        if node.kind is NodeKind.USECASE:
            if segment_intersects_ellipse(a, b, box):
                return True
        elif box.intersects_segment(a, b):
            return True
    return False


def evaluate(scene: Scene) -> dict[str, int]:
    diagram = scene.diagram
    nodes = diagram.visible_nodes()
    boundaries = [n for n in nodes if n.kind is NodeKind.BOUNDARY]
    ordinary = [n for n in nodes if n.kind is not NodeKind.BOUNDARY]
    collisions = sum(overlaps(a.bbox(), b.bbox()) for group in (ordinary, boundaries)
                     for a, b in combinations(group, 2))
    for boundary in boundaries:
        for node in ordinary:
            if node.boundary == boundary.id:
                collisions += (not _contained(node.bbox(), boundary.bbox()) or
                               overlaps(node.bbox(), node_text_box(boundary, diagram)))
            elif node.kind is NodeKind.ACTOR:
                collisions += overlaps(node.bbox(), boundary.bbox())
    obstacles = label_obstacles(diagram)
    label_hits = 0
    for i, label in enumerate(scene.labels):
        if label:
            label_hits += label_conflicts(label, obstacles, scene.routes, i)
            obstacles.append(label.bounds())
    canvas = Rect(0, 0, diagram.width, diagram.height)
    report = {
        'node_overlaps': collisions,
        'text_overflows': sum(_overflows(node, diagram) for node in nodes),
        'edge_node_collisions': sum(_hits(r, n, diagram) for r in scene.routes for n in nodes),
        'label_overlaps': label_hits,
        'edge_crossings': sum(_crosses(a, b) for a, b in combinations(scene.routes, 2)),
        'clipped_elements': sum(not _contained(box, canvas) for box in element_bounds(scene)),
    }
    report['layout_score'] = max(0, 100 - penalty(report))
    return report
