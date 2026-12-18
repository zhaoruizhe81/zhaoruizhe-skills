from __future__ import annotations

import heapq
import math
from typing import NamedTuple

from .geometry import (
    Obstacle, Point, Segment, node_obstacles, path_conflicts,
    relationship_obstacles, segment_obstacles, simplify_path,
)
from .model import GRID, Edge, Layout, Node, Port, Rect, dominant_side, euclidean_path_length, path_segments
from .port_solver import remember_ports, route_score, solve_relationship_route
from .ports import assign_ports
from .visibility import Occupied, visible_path


SINGLE_REROUTE_BUDGET = 8
PAIR_REROUTE_BUDGET = 3
ASTAR_STATE_BUDGET = 12000


class RouteCandidate(NamedTuple):
    path: list[Point]
    kind: str
    source_port: Port | None = None
    target_port: Port | None = None


def route_all_edges(layout: Layout) -> None:
    layout.paths.clear()
    layout.edge_labels.clear()
    assign_ports(layout)
    layout.route_kinds.clear()
    attribute_edges = sorted(
        (edge for edge in layout.edges if edge.class_name == "attribute-edge"),
        key=lambda edge: (euclidean_between(layout.nodes[edge.source], layout.nodes[edge.target]), edge_key(edge)),
    )
    used = Occupied()
    nodes = node_obstacles(layout)
    for edge in attribute_edges:
        path = route_attribute_edge(layout, edge, used, nodes)
        layout.paths[edge_key(edge)] = path
        layout.route_kinds[edge_key(edge)] = "attribute"
        used.add(path)
    relationship_edges = sorted(
        [edge for edge in layout.edges if edge.class_name == "relationship-edge"],
        key=lambda edge: (euclidean_between(layout.nodes[edge.source], layout.nodes[edge.target]), edge_key(edge)),
    )
    obstacles = {edge_key(edge): relationship_obstacles(layout, edge) for edge in relationship_edges}
    for edge in relationship_edges:
        candidate = route_relationship_edge(layout, edge, used, obstacles[edge_key(edge)])
        commit_route(layout, edge, candidate)
        used.add(candidate.path)
    optimize_relationship_routes(layout, relationship_edges, obstacles)
    for edge in relationship_edges:
        key = edge_key(edge)
        if layout.route_kinds[key] == "astar":
            occupied = Occupied(path for other, path in layout.paths.items() if other != key)
            layout.paths[key] = shortcut_astar_path(
                layout.paths[key], layout.ports[(*key, edge.source)], layout.ports[(*key, edge.target)],
                obstacles[key], occupied,
            )
        label = edge_display_label(edge)
        if label:
            layout.edge_labels.append(
                (label, *relationship_label_position(layout, edge, layout.paths[key]))
            )


def route_relationship_edge(
    layout: Layout,
    edge: Edge,
    used_segments: list[Segment] | Occupied,
    obstacles: list[Obstacle],
    *,
    exhaustive: bool = False,
) -> RouteCandidate:
    direct_path = direct_relationship_path(layout, edge)
    direct_score = route_score(direct_path, obstacles, used_segments)
    if not any(direct_score[:4]):
        return RouteCandidate(direct_path, "direct")
    path, kind, source_port, target_port = solve_relationship_route(
        layout,
        edge,
        used_segments,
        obstacles,
        relationship_candidates,
        exhaustive=exhaustive,
    )
    score = route_score(path, obstacles, used_segments)
    if min(score, direct_score)[:2] != (0, 0) and not exhaustive:
        astar_path = astar_route(source_port, target_port, obstacles, layout)
        if astar_path:
            astar_score = route_score(astar_path, obstacles, used_segments)
            if astar_score < score:
                path, kind, score = astar_path, "astar", astar_score
    if direct_score <= score:
        return RouteCandidate(direct_path, "direct")
    return RouteCandidate(path, kind, source_port, target_port)


def direct_relationship_path(layout: Layout, edge: Edge) -> list[tuple[float, float]]:
    source = layout.nodes[edge.source]
    target = layout.nodes[edge.target]
    source_port = layout.ports.get((*edge_key(edge), edge.source))
    target_port = layout.ports.get((*edge_key(edge), edge.target))
    target_anchor = (target_port.anchor if target_port and target_port.slot else
                     relationship_cardinal_anchor(target, edge.target_side or dominant_side(target, source)))
    source_anchor = (source_port.anchor if source_port and source_port.slot else
                     node_boundary(source, target_anchor[0] - source.x, target_anchor[1] - source.y))
    return [source_anchor, target_anchor]


def relationship_cardinal_anchor(node: Node, side: str) -> tuple[float, float]:
    rect = node.rect
    if side == "top":
        return node.x, rect.top
    if side == "bottom":
        return node.x, rect.bottom
    if side == "left":
        return rect.left, node.y
    return rect.right, node.y


def commit_route(layout: Layout, edge: Edge, candidate: RouteCandidate) -> None:
    key = edge_key(edge)
    layout.paths[key] = candidate.path
    layout.route_kinds[key] = candidate.kind
    if candidate.source_port is not None and candidate.target_port is not None:
        remember_ports(layout, edge, candidate.source_port, candidate.target_port)
    else:
        for node, anchor in ((edge.source, candidate.path[0]), (edge.target, candidate.path[-1])):
            port = layout.ports.get((*key, node))
            if port and port.anchor != anchor:
                del layout.ports[(*key, node)]


def segments_for_edge(layout: Layout, edge: Edge, other_edges: list[Edge]) -> list[Segment]:
    return [
        segment for other in other_edges if edge_key(edge) != edge_key(other)
        for segment in path_segments(layout.paths[edge_key(other)])
    ]


def optimize_relationship_routes(
    layout: Layout,
    relationship_edges: list[Edge],
    obstacles: dict[tuple[str, str, str], list[Obstacle]],
) -> None:
    ranked = []
    attributes = [e for e in layout.edges if e.class_name == "attribute-edge"]
    all_edges = attributes + relationship_edges

    def fixed_routes(edge: Edge) -> Occupied:
        return Occupied(layout.paths[edge_key(other)] for other in all_edges if other is not edge)

    initial = Occupied(layout.paths[edge_key(item)] for item in all_edges)
    for edge in relationship_edges:
        key = edge_key(edge)
        score = route_score(layout.paths[key], obstacles[key], initial.without(layout.paths[key]))
        if any(score[:5]):
            ranked.append((score, edge))
    ranked.sort(key=lambda item: (item[0][:5], edge_key(item[1])), reverse=True)

    for _, edge in ranked[:SINGLE_REROUTE_BUDGET]:
        key = edge_key(edge)
        used = fixed_routes(edge)
        candidate = route_relationship_edge(layout, edge, used, obstacles[key], exhaustive=True)
        if route_score(candidate.path, obstacles[key], used) < route_score(layout.paths[key], obstacles[key], used):
            commit_route(layout, edge, candidate)

    pair_budget = PAIR_REROUTE_BUDGET
    attempted = set()
    for _, edge in ranked[:SINGLE_REROUTE_BUDGET]:
        key = edge_key(edge)
        path = layout.paths[key]
        direct_path = direct_relationship_path(layout, edge)
        blockers = []
        for other in relationship_edges:
            other_key = edge_key(other)
            pair_key = frozenset((key, other_key))
            if pair_key in attempted or key == other_key:
                continue
            other_path = layout.paths[other_key]
            crossing, overlap = path_conflicts(path, other_path)
            hits = (overlap, crossing, any(path_conflicts(direct_path, other_path)))
            if any(hits):
                blockers.append((hits, other_key, other))
        for _, other_key, other in sorted(blockers, key=lambda item: item[:2], reverse=True):
            try_reroute_pair(layout, edge, other, all_edges, obstacles)
            attempted.add(frozenset((key, other_key)))
            pair_budget -= 1
            if not pair_budget:
                return


def try_reroute_pair(
    layout: Layout,
    edge: Edge,
    other: Edge,
    relationship_edges: list[Edge],
    obstacles: dict[tuple[str, str, str], list[Obstacle]],
) -> None:
    key, other_key = edge_key(edge), edge_key(other)
    fixed = [layout.paths[edge_key(item)] for item in relationship_edges if item is not edge and item is not other]
    used = Occupied(fixed)

    def pair_score(path: list[Point], other_path: list[Point]) -> tuple:
        left = route_score(path, obstacles[key], used)
        right = route_score(other_path, obstacles[other_key], used)
        crossing, overlap = path_conflicts(path, other_path)
        return (
            left.nodes + right.nodes, left.territories + right.territories,
            left.overlaps + right.overlaps + overlap, left.crossing_cost + right.crossing_cost + crossing,
            max(left.detour, right.detour), left.detour + right.detour,
            left.length + right.length, left.turns + right.turns,
        )

    # Rip up both edges before choosing a priority. Let either one take the
    # shortest channel, then compare the complete pair before committing.
    best = pair_score(layout.paths[key], layout.paths[other_key])
    winner = None
    first = route_relationship_edge(layout, edge, used, obstacles[key], exhaustive=True)
    second = route_relationship_edge(layout, other, used, obstacles[other_key], exhaustive=True)
    options = [(first, second)]
    if any(path_conflicts(first.path, second.path)):
        left = route_relationship_edge(layout, edge, Occupied([*fixed, second.path]), obstacles[key], exhaustive=True)
        right = route_relationship_edge(layout, other, Occupied([*fixed, first.path]), obstacles[other_key], exhaustive=True)
        options.extend(((first, right), (left, second), (left, right)))
    for left, right in options:
        score = pair_score(left.path, right.path)
        if score < best:
            best, winner = score, (left, right)
    if winner:
        commit_route(layout, edge, winner[0])
        commit_route(layout, other, winner[1])


def relationship_candidates(source: Port, target: Port) -> list[tuple[list[tuple[float, float]], str]]:
    s = source.anchor
    t = target.anchor
    so = source.outside
    to = target.outside
    candidates: list[tuple[list[tuple[float, float]], str]] = []
    candidates.append((simplify_path([s, so, to, t]), "straight"))
    candidates.append((simplify_path([s, so, (to[0], so[1]), to, t]), "l"))
    candidates.append((simplify_path([s, so, (so[0], to[1]), to, t]), "l"))
    mid_x = (so[0] + to[0]) / 2
    mid_y = (so[1] + to[1]) / 2
    candidates.append((simplify_path([s, so, (mid_x, so[1]), (mid_x, to[1]), to, t]), "z"))
    candidates.append((simplify_path([s, so, (so[0], mid_y), (to[0], mid_y), to, t]), "z"))
    for offset in (88, -88, 160, -160):
        x = so[0] + offset
        candidates.append((simplify_path([s, so, (x, so[1]), (x, to[1]), to, t]), "u"))
        y = so[1] + offset
        candidates.append((simplify_path([s, so, (so[0], y), (to[0], y), to, t]), "u"))
    min_x, max_x = sorted((so[0], to[0]))
    min_y, max_y = sorted((so[1], to[1]))
    for x in (min_x - 180, max_x + 180):
        candidates.append((simplify_path([s, so, (x, so[1]), (x, to[1]), to, t]), "u"))
    for y in (min_y - 180, max_y + 180):
        candidates.append((simplify_path([s, so, (so[0], y), (to[0], y), to, t]), "u"))
    return candidates


def route_attribute_edge(
    layout: Layout, edge: Edge, used: Occupied | None = None, obstacles: list[Obstacle] | None = None,
) -> list[Point]:
    source = layout.nodes[edge.source]
    target = layout.nodes[edge.target]
    dx = target.x - source.x
    dy = target.y - source.y
    direct = [node_boundary(source, dx, dy), node_boundary(target, -dx, -dy)]
    if used is None or obstacles is None or not any(route_score(direct, obstacles, used)[:4]):
        return direct

    def anchors(node: Node, preferred: Point) -> dict[Point, float]:
        points = {preferred: 0.0}
        for x, y in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            point = node_boundary(node, x * node.width, y * node.height)
            points[point] = math.dist(preferred, point) * 0.25
        return points

    path = visible_path(anchors(source, direct[0]), anchors(target, direct[-1]), obstacles, used)
    if path and len(path) >= 2 and route_score(path, obstacles, used) < route_score(direct, obstacles, used):
        return path
    return direct


def node_boundary(node: Node, dx: float, dy: float) -> tuple[float, float]:
    if node.kind == "relationship":
        return diamond_boundary(node, dx, dy)
    if node.kind == "attribute":
        return ellipse_boundary(node, dx, dy)
    return rect_boundary(node.rect, dx, dy)


def rect_boundary(rect, dx: float, dy: float) -> tuple[float, float]:
    if dx == 0 and dy == 0:
        return rect.center
    cx, cy = rect.center
    scale_x = (rect.width / 2) / abs(dx) if dx else float("inf")
    scale_y = (rect.height / 2) / abs(dy) if dy else float("inf")
    scale = min(scale_x, scale_y)
    return cx + dx * scale, cy + dy * scale


def ellipse_boundary(node: Node, dx: float, dy: float) -> tuple[float, float]:
    if dx == 0 and dy == 0:
        return node.x, node.y
    rx, ry = node.width / 2, node.height / 2
    scale = 1 / math.sqrt((dx * dx) / (rx * rx) + (dy * dy) / (ry * ry))
    return node.x + dx * scale, node.y + dy * scale


def diamond_boundary(node: Node, dx: float, dy: float) -> tuple[float, float]:
    if dx == 0 and dy == 0:
        return node.x, node.y
    rx, ry = node.width / 2, node.height / 2
    scale = 1 / ((abs(dx) / rx) + (abs(dy) / ry))
    return node.x + dx * scale, node.y + dy * scale


def shortcut_astar_path(
    path: list[Point], source: Port, target: Port, obstacles: list[Obstacle], occupied: Occupied,
) -> list[Point]:
    """Tighten a grid fallback with its original ports and no new conflict pairs."""
    if len(path) <= 2:
        return path
    # Keep the grid's escape route available even if the local visibility graph
    # missed a distant channel. Only paths already crossed may be crossed again.
    crossed = {id(other) for other, crossing, _ in occupied.conflicts(path) if crossing}
    fixed = Occupied(other for _, other in occupied.items if id(other) not in crossed)
    candidate = visible_path(
        {source.anchor: 0.0}, {target.anchor: 0.0}, obstacles, fixed, waypoints=tuple(path[1:-1][:64]),
    )
    if not candidate or len(candidate) < 2 or euclidean_path_length(candidate) >= euclidean_path_length(path):
        return path
    for port, point in ((source, candidate[1]), (target, candidate[-2])):
        dx, dy = point[0] - port.anchor[0], point[1] - port.anchor[1]
        if dx * port.direction[0] + dy * port.direction[1] <= 0:
            return path
    if any(overlap or id(other) not in crossed for other, _, overlap in occupied.conflicts(candidate)):
        return path
    return candidate


def astar_route(source: Port, target: Port, obstacles: list[Obstacle], layout: Layout) -> list[Point] | None:
    start = snap_point(source.outside)
    end = snap_point(target.outside)
    bounds = routing_bounds(layout, [start, end])
    if any(
        next(segment_obstacles(segment, obstacles), None) is not None
        for segment in [(source.anchor, source.outside), (source.outside, start),
                        (target.anchor, target.outside), (target.outside, end)]
    ):
        return None
    directions = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    start_state = (start[0], start[1], source.direction)
    heap = [(heuristic(start, end), 0, 0, start_state)]
    best = {start_state: 0}
    came: dict[tuple[int, int, tuple[int, int]], tuple[int, int, tuple[int, int]]] = {}
    blocked_steps: dict[Segment, bool] = {}
    counter = 0
    while heap and counter < ASTAR_STATE_BUDGET:
        _, _, cost, state = heapq.heappop(heap)
        if cost != best[state]:
            continue
        x, y, previous_direction = state
        if (x, y) == end:
            path = reconstruct(state, came)
            return simplify_path([source.anchor, source.outside, *path, target.outside, target.anchor])
        for direction in directions:
            nx, ny = x + direction[0] * GRID, y + direction[1] * GRID
            if not bounds.contains(nx, ny):
                continue
            next_state = (nx, ny, direction)
            turn_penalty = 0 if direction == previous_direction else 24
            new_cost = cost + GRID + turn_penalty
            if new_cost >= best.get(next_state, float("inf")):
                continue
            segment = ((x, y), (nx, ny)) if direction[0] + direction[1] > 0 else ((nx, ny), (x, y))
            blocked = blocked_steps.get(segment)
            if blocked is None:
                blocked = next(segment_obstacles(segment, obstacles), None) is not None
                blocked_steps[segment] = blocked
            if blocked:
                continue
            best[next_state] = new_cost
            came[next_state] = state
            counter += 1
            heapq.heappush(heap, (new_cost + heuristic((nx, ny), end), counter, new_cost, next_state))
    return None


def reconstruct(state, came) -> list[tuple[float, float]]:
    states = [state]
    while state in came:
        state = came[state]
        states.append(state)
    states.reverse()
    return [(x, y) for x, y, _ in states]


def snap_point(point: tuple[float, float]) -> tuple[int, int]:
    return round(point[0] / GRID) * GRID, round(point[1] / GRID) * GRID


def routing_bounds(layout: Layout, extra: list[tuple[float, float]]) -> Rect:
    rects = [node.rect for node in layout.nodes.values()]
    min_x = min([rect.left for rect in rects] + [p[0] for p in extra]) - 120
    max_x = max([rect.right for rect in rects] + [p[0] for p in extra]) + 120
    min_y = min([rect.top for rect in rects] + [p[1] for p in extra]) - 120
    max_y = max([rect.bottom for rect in rects] + [p[1] for p in extra]) + 120
    return Rect(min_x, min_y, max_x, max_y)


def heuristic(left: tuple[int, int], right: tuple[int, int]) -> float:
    return abs(left[0] - right[0]) + abs(left[1] - right[1])


def edge_display_label(edge: Edge) -> str:
    return edge.display_label if edge.display_label is not None else edge.label


def relationship_label_position(layout: Layout, edge: Edge, path: list[tuple[float, float]]) -> tuple[float, float]:
    if not path:
        node = layout.nodes[edge.target]
        return node.x, node.y

    relationship_node = layout.nodes[edge.target]
    anchor = path[-1]
    dx = anchor[0] - relationship_node.x
    dy = anchor[1] - relationship_node.y
    distance = math.hypot(dx, dy)
    if distance < 1e-6 and len(path) >= 2:
        dx = path[-2][0] - anchor[0]
        dy = path[-2][1] - anchor[1]
        distance = math.hypot(dx, dy)
    if distance < 1e-6:
        return anchor[0], anchor[1] - 16

    ux = dx / distance
    uy = dy / distance
    x = anchor[0] + ux * 20
    y = anchor[1] + uy * 20
    if abs(ux) >= abs(uy):
        y -= 13
    else:
        x += 13
    return x, y


def edge_key(edge: Edge) -> tuple[str, str, str]:
    return edge.source, edge.target, edge.label


def euclidean_between(left: Node, right: Node) -> float:
    return math.hypot(left.x - right.x, left.y - right.y)
