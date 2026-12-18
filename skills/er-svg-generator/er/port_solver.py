from __future__ import annotations

from collections.abc import Callable, Iterable
from itertools import islice

from .geometry import (
    CollisionCounts, Obstacle, Point, Segment, crossing_count, crossing_segments,
    path_collision_counts, simplify_path,
)
from .model import (
    Edge,
    Layout,
    Port,
    VALID_SIDES,
    dominant_side,
    euclidean_path_length,
    turn_count,
)
from .ports import DEFAULT_PORT_OFFSET, make_port
from .score import detour_penalty

RouteBuilder = Callable[[Port, Port], Iterable[tuple[list[Point], str]]]
RouteScore = tuple[int, int, int, float, float, int]


def solve_relationship_route(
    layout: Layout,
    edge: Edge,
    used_segments: list[Segment],
    obstacles: list[Obstacle],
    route_builder: RouteBuilder,
    *,
    exhaustive: bool = False,
) -> tuple[list[Point], str, Port, Port]:
    source_candidates = port_candidates(layout, edge, edge.source)
    target_candidates = port_candidates(layout, edge, edge.target)
    best: tuple[RouteScore, float, list[Point], str, Port, Port] | None = None
    pair_order: list[tuple[float, float, Port, Port]] = []

    for source_port, source_cost in source_candidates:
        for target_port, target_cost in target_candidates:
            pair_cost = source_cost + target_cost
            bound = pair_cost + manhattan_between(source_port.outside, target_port.outside) * 0.08
            pair_order.append((bound, pair_cost, source_port, target_port))
    pair_order.sort(key=lambda item: item[0])

    def consider(path: list[Point], kind: str, pair_cost: float, source_port: Port, target_port: Port) -> None:
        nonlocal best
        collisions = path_collision_counts(path, obstacles)
        if best is not None and (collisions.nodes, collisions.territories) > best[0][:2]:
            return
        score = route_score(path, obstacles, used_segments, collisions=collisions)
        if best is None or (score, pair_cost) < best[:2]:
            best = score, pair_cost, path, kind, source_port, target_port

    for _, pair_cost, source_port, target_port in pair_order:
        path = simplify_path([source_port.anchor, source_port.outside, target_port.outside, target_port.anchor])
        consider(path, "straight", pair_cost, source_port, target_port)
    if best is not None and best[0][:3] == (0, 0, 0) and not exhaustive:
        return best[2:]

    pair_limit = 40 if len(source_candidates) > 10 or len(target_candidates) > 10 else 32
    for _, pair_cost, source_port, target_port in pair_order[:pair_limit]:
        for path, kind in route_builder(source_port, target_port):
            if kind != "straight":
                consider(path, kind, pair_cost, source_port, target_port)

    if best is None:
        raise ValueError("No route candidates generated")

    if best[0][2]:
        blockers = list(islice(dict.fromkeys(crossing_segments(best[2], used_segments)), 8))
        for _, pair_cost, source_port, target_port in pair_order[:24]:
            for path in avoidance_candidates(source_port, target_port, blockers):
                consider(path, "avoid", pair_cost, source_port, target_port)

    return best[2:]


def port_candidates(layout: Layout, edge: Edge, node_id: str) -> list[tuple[Port, float]]:
    node = layout.nodes[node_id]
    sides = sorted(VALID_SIDES)
    candidates: list[tuple[Port, float]] = []
    for side in sides:
        for slot in expanded_slots(layout, node_id):
            port = make_port(node, side, slot, offset=DEFAULT_PORT_OFFSET)
            candidates.append((port, port_cost(layout, edge, node_id, port)))
    candidates.sort(key=lambda item: item[1])
    return prune_candidates(candidates, limit=12)


def prune_candidates(candidates: list[tuple[Port, float]], limit: int) -> list[tuple[Port, float]]:
    selected = candidates[:limit]
    selected_keys = {(port.side, port.slot) for port, _ in selected}
    selected_sides = {port.side for port, _ in selected}
    for side in sorted(VALID_SIDES - selected_sides):
        best_for_side = next((item for item in candidates if item[0].side == side), None)
        if best_for_side is not None and (best_for_side[0].side, best_for_side[0].slot) not in selected_keys:
            selected.append(best_for_side)
            selected_keys.add((best_for_side[0].side, best_for_side[0].slot))
    selected.sort(key=lambda item: item[1])
    return selected


def expanded_slots(layout: Layout, node_id: str) -> list[int]:
    density = sum(
        1
        for edge in layout.edges
        if edge.class_name == "relationship-edge" and node_id in {edge.source, edge.target}
    )
    limit = 3 if density >= 5 else 2
    return list(range(-limit, limit + 1))


def port_cost(layout: Layout, edge: Edge, node_id: str, port: Port) -> float:
    preferred = edge.source_side if node_id == edge.source else edge.target_side
    node = layout.nodes[node_id]
    other_node = layout.nodes[edge.target if node_id == edge.source else edge.source]
    natural = dominant_side(node, other_node)
    cost = abs(port.slot) * 4
    if preferred in VALID_SIDES and port.side != preferred:
        cost += 120
    if port.side != natural:
        cost += 36
    if preferred in VALID_SIDES and port.side == preferred:
        cost -= 18
    return cost


def remember_ports(layout: Layout, edge: Edge, source_port: Port, target_port: Port) -> None:
    layout.ports[(edge.source, edge.target, edge.label, edge.source)] = source_port
    layout.ports[(edge.source, edge.target, edge.label, edge.target)] = target_port


def route_score(
    path: list[Point],
    obstacles: list[Obstacle],
    used_segments: list[Segment],
    *,
    collisions: CollisionCounts | None = None,
) -> RouteScore:
    if collisions is None:
        collisions = path_collision_counts(path, obstacles)
    return (
        collisions.nodes,
        collisions.territories,
        crossing_count(path, used_segments),
        round(detour_penalty(path), 6),
        round(euclidean_path_length(path), 6),
        turn_count(path),
    )


def avoidance_candidates(
    source: Port,
    target: Port,
    used_segments: list[tuple[tuple[float, float], tuple[float, float]]],
) -> list[list[tuple[float, float]]]:
    s = source.anchor
    t = target.anchor
    so = source.outside
    to = target.outside
    candidates: list[list[tuple[float, float]]] = []
    for a, b in used_segments:
        if abs(a[1] - b[1]) < 1e-6:
            left, right = sorted((a[0], b[0]))
            for x in (left - 60, right + 60):
                candidates.append(simplify_path([s, so, (x, so[1]), (x, to[1]), to, t]))
        if abs(a[0] - b[0]) < 1e-6:
            top, bottom = sorted((a[1], b[1]))
            for y in (top - 60, bottom + 60):
                candidates.append(simplify_path([s, so, (so[0], y), (to[0], y), to, t]))
    return candidates


def manhattan_between(left: tuple[float, float], right: tuple[float, float]) -> float:
    return abs(left[0] - right[0]) + abs(left[1] - right[1])
