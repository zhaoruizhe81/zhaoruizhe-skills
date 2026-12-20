from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from math import atan2, cos, inf, radians, sin

from .geometry import boundary_heading_box, ellipse_boundary_point, segment_intersects_ellipse
from .model import Diagram, Edge, LayoutMode, Node, NodeKind, Point, Rect, RouteMode
from .typography import display_label


@dataclass(frozen=True)
class RouteOptions:
    node_margin: float = 18.0
    duplicate_spacing: float = 10.0
    outer_padding: float = 56.0
    ellipse_margin: float = 6.0
    optimize: bool = False


@dataclass(frozen=True)
class Route:
    edge: Edge
    points: list[Point]


def route_edges(diagram: Diagram, options: RouteOptions | None = None) -> list[Route]:
    options = options or RouteOptions()
    optimize = diagram.layout.mode is LayoutMode.COMPLEX or options.optimize
    ports = _actor_ports(diagram) if optimize else {}
    groups: dict[frozenset[str], list[int]] = {}
    for index, edge in enumerate(diagram.edges):
        groups.setdefault(frozenset((edge.source, edge.target)), []).append(index)
    offsets = {
        index: (rank - (len(group) - 1) / 2) * options.duplicate_spacing
        for group in groups.values() for rank, index in enumerate(group)
    }
    # Reserve unobstructed straight connections before choosing detour ports.
    # The order consumers see must still match diagram.edges, including repeats.
    routes: dict[int, Route] = {}
    previous: list[Route] = []
    pending = []
    for index, edge in enumerate(diagram.edges):
        points = _straight_route(
            edge, diagram.nodes, offsets[index], options,
            auto_route=optimize, optimize_ports=optimize,
            ports=ports.get(index, {}), previous=previous,
        )
        if points is None:
            pending.append(index)
            continue
        routes[index] = Route(edge, points)
        previous.append(routes[index])
    for index in pending:
        edge = diagram.edges[index]
        source, target = diagram.nodes[edge.source], diagram.nodes[edge.target]
        points = _orthogonal_route(source, target, diagram.nodes, offsets[index], options,
                                   ports.get(index, {}), previous)
        routes[index] = Route(edge, points)
        previous.append(routes[index])
    return [routes[i] for i in range(len(diagram.edges))]


def _actor_ports(diagram: Diagram) -> dict[int, dict[str, Point]]:
    # Incoming and outgoing edges share the same ordered fan on each side.
    fans: dict[tuple[str, str], list[tuple[float, float, int]]] = {}
    for index, edge in enumerate(diagram.edges):
        if edge.source == edge.target:
            continue
        for key, other in ((edge.source, edge.target), (edge.target, edge.source)):
            node = diagram.nodes[key]
            if node.kind is not NodeKind.ACTOR:
                continue
            center = diagram.nodes[other].bbox().center
            dx = center.x - node.bbox().center.x
            side = "left" if dx < 0 else "right"
            fans.setdefault((key, side), []).append((center.y, -abs(dx), index))

    ports: dict[int, dict[str, Point]] = {}
    for (key, side), fan in fans.items():
        node = diagram.nodes[key]
        box = node.bbox()
        lines = display_label(node).splitlines() or [""]
        label_space = 28.0 + 16.0 * (len(lines) - 1)
        top = box.top + min(8.0, box.height * 0.1)
        bottom = max(top + min(1.0, box.height * 0.1), box.bottom - label_space)
        step = min(18.0, (bottom - top) / max(1, len(fan) - 1))
        for rank, (_, _, index) in enumerate(sorted(fan)):
            y = (top + bottom) / 2 + (rank - (len(fan) - 1) / 2) * step
            ports.setdefault(index, {})[key] = Point(box.left if side == "left" else box.right, y)
    return ports


def route_edge(
    edge: Edge,
    nodes: dict[str, Node],
    duplicate_index: int = 0,
    duplicate_total: int = 1,
    options: RouteOptions | None = None,
    *,
    auto_route: bool = False,
    optimize_ports: bool = False,
) -> list[Point]:
    options = options or RouteOptions()
    offset = (duplicate_index - (duplicate_total - 1) / 2) * options.duplicate_spacing
    straight = _straight_route(edge, nodes, offset, options, auto_route=auto_route,
                               optimize_ports=optimize_ports, ports={}, previous=[])
    if straight is not None:
        return straight
    return _orthogonal_route(nodes[edge.source], nodes[edge.target], nodes, offset, options, {}, [])


def _straight_route(
    edge: Edge, nodes: dict[str, Node], offset: float, options: RouteOptions,
    *, auto_route: bool, optimize_ports: bool, ports: dict[str, Point], previous: list[Route],
) -> list[Point] | None:
    source, target = nodes[edge.source], nodes[edge.target]
    if edge.resolved_route() is RouteMode.ORTHOGONAL or source is target:
        return None
    start, goal = _connection_points(
        source, target, nodes, *_choose_sides(source, target), offset, options,
        optimize_straight=optimize_ports, ports=ports, previous=previous,
    )
    if start == goal:
        return None
    if auto_route and edge.route is None and not _straight_clear(source, target, start, goal, nodes, options):
        return None
    return [start, goal]


def _occupied(node: Node, previous: list[Route]) -> list[Point]:
    if node.kind is not NodeKind.USECASE:
        return []
    return [p for r in previous for key, p in ((r.edge.source, r.points[0]), (r.edge.target, r.points[-1]))
            if key == node.id]


def _port_cost(point: Point, occupied: list[Point]) -> float:
    # Leave room for an arrowhead on either end of a shared use case.
    distances = (((point.x - p.x) ** 2 + (point.y - p.y) ** 2) ** 0.5 for p in occupied)
    return 100 * max(0.0, 10.0 - min(distances, default=inf))


def _choose_sides(source: Node, target: Node) -> tuple[str, str]:
    source_center = source.bbox().center
    target_center = target.bbox().center
    dx = target_center.x - source_center.x
    dy = target_center.y - source_center.y

    if abs(dx) > 8:
        return ("right", "left") if dx >= 0 else ("left", "right")
    return ("bottom", "top") if dy >= 0 else ("top", "bottom")


def _straight_clear(source: Node, target: Node, start: Point, goal: Point,
                    nodes: dict[str, Node], options: RouteOptions) -> bool:
    for node in nodes.values():
        if node.kind is NodeKind.BOUNDARY:
            if node is not source and node is not target:
                if boundary_heading_box(node).inflate(options.ellipse_margin).intersects_segment(start, goal):
                    return False
            continue
        box = node.bbox()
        if node is source or node is target:
            # An oblique candidate on the far side would run through its own node.
            if node.kind is NodeKind.USECASE:
                if segment_intersects_ellipse(start, goal, box, padding=-0.001):
                    return False
            elif box.inflate(-0.001).intersects_segment(start, goal):
                return False
        elif node.kind is NodeKind.USECASE:
            if segment_intersects_ellipse(start, goal, box, padding=options.ellipse_margin):
                return False
        elif box.inflate(options.node_margin).intersects_segment(start, goal):
            return False
    return True


def _connection_points(
    source: Node,
    target: Node,
    nodes: dict[str, Node],
    source_side: str,
    target_side: str,
    duplicate_offset: float,
    options: RouteOptions,
    *,
    optimize_straight: bool,
    ports: dict[str, Point],
    previous: list[Route],
) -> tuple[Point, Point]:
    source_center = ports.get(source.id, source.bbox().center)
    target_center = ports.get(target.id, target.bbox().center)
    natural_start = ports.get(source.id) or _connection_point(source, target_center, source_side, duplicate_offset)
    natural_goal = ports.get(target.id) or _connection_point(target, source_center, target_side, duplicate_offset)
    if not optimize_straight:
        return natural_start, natural_goal
    used_starts, used_goals = _occupied(source, previous), _occupied(target, previous)
    if (not _port_cost(natural_start, used_starts) and not _port_cost(natural_goal, used_goals)
            and _straight_clear(source, target, natural_start, natural_goal, nodes, options)):
        return natural_start, natural_goal

    best_shift = inf
    best_points = (natural_start, natural_goal)
    starts = _candidate_points(source, target_center, natural_start, duplicate_offset)
    goals = _candidate_points(target, source_center, natural_goal, duplicate_offset)
    for start in starts:
        for goal in goals:
            port_shift = _manhattan(start, natural_start) + _manhattan(goal, natural_goal)
            port_shift += _port_cost(start, used_starts) + _port_cost(goal, used_goals)
            if port_shift < best_shift and _straight_clear(source, target, start, goal, nodes, options):
                best_shift = port_shift
                best_points = (start, goal)
    return best_points


def _connection_point(node: Node, other_center: Point, side: str, offset: float) -> Point:
    if node.kind is NodeKind.USECASE:
        return _offset_usecase_point(node, other_center, offset, angle_offset=0.0)
    return node.port(side, offset)


def _candidate_points(
    node: Node,
    other_center: Point,
    natural: Point,
    duplicate_offset: float,
) -> list[Point]:
    if node.kind is NodeKind.USECASE:
        return _unique_points(
            [
                _offset_usecase_point(node, other_center, duplicate_offset, angle_offset=angle)
                for angle in (0, -12, 12, -24, 24, -36, 36, -54, 54)
            ]
        )

    return [natural]


def _offset_usecase_point(
    node: Node,
    other_center: Point,
    duplicate_offset: float,
    *,
    angle_offset: float,
) -> Point:
    box = node.bbox()
    if angle_offset == 0:
        point = ellipse_boundary_point(box, other_center)
    else:
        center = box.center
        angle = atan2(other_center.y - center.y, other_center.x - center.x)
        toward = Point(
            center.x + cos(angle + radians(angle_offset)),
            center.y + sin(angle + radians(angle_offset)),
        )
        point = ellipse_boundary_point(box, toward)

    if duplicate_offset == 0:
        return point
    center = box.center
    dx = point.x - center.x
    dy = point.y - center.y
    length = (dx * dx + dy * dy) ** 0.5
    if length == 0:
        return point
    # Use the same perpendicular at both ends, then project back onto the oval.
    if (dx if abs(dx) >= abs(dy) else -dy) < 0:
        duplicate_offset = -duplicate_offset
    return ellipse_boundary_point(box, point.shifted(-dy / length * duplicate_offset,
                                                    dx / length * duplicate_offset))


def route_usecase_collisions(
    edge: Edge,
    points: list[Point],
    nodes: dict[str, Node],
    *,
    padding: float = 6.0,
) -> list[str]:
    collisions: list[str] = []
    for node in nodes.values():
        if node.kind is not NodeKind.USECASE or node.id in {edge.source, edge.target}:
            continue
        if any(
            segment_intersects_ellipse(start, end, node.bbox(), padding=padding)
            for start, end in zip(points, points[1:])
        ):
            collisions.append(node.id)
    return collisions


def _unique_points(points: list[Point]) -> list[Point]:
    result: list[Point] = []
    seen: set[tuple[float, float]] = set()
    for point in points:
        key = (round(point.x, 3), round(point.y, 3))
        if key not in seen:
            result.append(point)
            seen.add(key)
    return result


def _axis_port(node: Node, side: str, offset: float, fixed: Point | None, lead: float) -> tuple[Point, Point]:
    box = node.bbox()
    if fixed is not None:
        side = "left" if fixed.x == box.left else "right"
    point = fixed or node.port(side, offset)
    if node.kind is NodeKind.USECASE:
        # Keep the offset along the port side exact, including on parallel lines.
        rx, ry = box.width / 2, box.height / 2
        cx, cy = box.center.x, box.center.y
        if side in ("left", "right"):
            dx = rx * max(0, 1 - ((point.y - cy) / ry) ** 2) ** 0.5
            point = Point(cx - dx if side == "left" else cx + dx, point.y)
        else:
            dy = ry * max(0, 1 - ((point.x - cx) / rx) ** 2) ** 0.5
            point = Point(point.x, cy - dy if side == "top" else cy + dy)
    if side in ("left", "right"):
        return point, Point(box.left - lead if side == "left" else box.right + lead, point.y)
    return point, Point(point.x, box.top - lead if side == "top" else box.bottom + lead)


def _orthogonal_route(
    source: Node, target: Node, nodes: dict[str, Node],
    offset: float, options: RouteOptions, ports: dict[str, Point], previous: list[Route],
) -> list[Point]:
    boxes = [
        boundary_heading_box(node) if node.kind is NodeKind.BOUNDARY else node.bbox()
        for node in nodes.values() if node is not source and node is not target
    ]
    first, last = offset, offset
    sides = _choose_sides(source, target)
    used_starts, used_goals = _occupied(source, previous), _occupied(target, previous)
    if source is target:
        first, last = offset - 10, offset + 10
        pairs = [(s, s) for s in ("right", "left", "top")]
    else:
        lateral = ("top", "bottom") if sides[0] in ("left", "right") else ("left", "right")
        pairs = [sides, *((s, s) for s in lateral)]

    # Short normal leads keep bends and arrowheads outside the terminal nodes.
    # Shrink soft margins before giving up a narrow passage between real boxes.
    best: list[Point] = []
    best_cost = inf
    for margin, lead in ((options.node_margin, 12.0), (options.ellipse_margin, 9.0), (0.0, 0.0)):
        if best and lead == 0:
            return best
        obstacles = [box.inflate(margin) for box in boxes]
        terminals = [n.bbox().inflate(lead - 0.001) for n in (source, target)]
        blocked = obstacles + terminals
        for a, b in pairs:
            start, entry = _axis_port(source, a, first, ports.get(source.id), lead)
            goal, exit_point = _axis_port(target, b, last, ports.get(target.id), lead)
            if start == goal or _point_blocked(entry, blocked) or _point_blocked(exit_point, blocked):
                continue
            if not _segment_is_clear(start, entry, obstacles) or not _segment_is_clear(goal, exit_point, obstacles):
                continue
            port_cost = _port_cost(start, used_starts) + _port_cost(goal, used_goals)
            if port_cost + _manhattan(start, goal) >= best_cost:
                continue
            lane = 0.5
            # Nested bends let the outermost actor connections turn first.
            for node, port, other in ((source, start, goal), (target, goal, start)):
                if node.id in ports:
                    box = node.bbox()
                    fraction = (port.y - box.top) / box.height
                    lane = fraction if port.y > other.y else 1 - fraction
                    if node is target:
                        lane = 1 - lane
                    break
            middle = _simple_route(entry, exit_point, blocked, previous, start, goal, lane)
            if middle is None:
                middle = _astar_route(entry, exit_point, blocked, nodes.values(), options)
            if middle:
                path = _compress([start, *middle, goal])
                cost = _path_cost(path, previous) + max(0.0, options.node_margin - margin) + port_cost
                if cost < best_cost:
                    best, best_cost = path, cost
                if len(path) <= 4 and cost <= _manhattan(start, goal) + 36:
                    return best
                if not port_cost and (a, b) == sides and not used_starts and not used_goals:
                    break
    if best:
        return best

    # Overlapping input can make every exit inaccessible. Score all four
    # exterior detours instead of blindly sending a line through the top.
    candidates = []
    for side in ("left", "right", "top", "bottom"):
        start, entry = _axis_port(source, side, first, None, options.outer_padding)
        goal, exit_point = _axis_port(target, side, last, None, options.outer_padding)
        if start == goal:
            continue
        if side in ("left", "right"):
            x = (min if side == "left" else max)(entry.x, exit_point.x)
            path = [start, Point(x, start.y), Point(x, goal.y), goal]
        else:
            y = (min if side == "top" else max)(entry.y, exit_point.y)
            path = [start, Point(start.x, y), Point(goal.x, y), goal]
        compact = _compress(path)
        if len(compact) > 2:
            candidates.append(compact)
    if not candidates:
        start, entry = _axis_port(source, "right", -10, None, 12)
        goal, exit_point = _axis_port(target, "right", 10, None, 12)
        x = max(entry.x, exit_point.x)
        return [start, Point(x, start.y), Point(x, goal.y), goal]
    return min(candidates, key=lambda path: (
        sum(not _path_is_clear(path, [box]) for box in boxes),
        sum(_manhattan(a, b) for a, b in zip(path, path[1:])),
    ))


def _path_cost(points: list[Point], previous: list[Route]) -> float:
    cost = 18.0 * (len(points) - 2)
    for a, b in zip(points, points[1:]):
        cost += _manhattan(a, b)
        for route in previous:
            for c, d in zip(route.points, route.points[1:]):
                if a.x == b.x == c.x == d.x or a.y == b.y == c.y == d.y:
                    u, v = sorted((a.y, b.y) if a.x == b.x else (a.x, b.x))
                    w, z = sorted((c.y, d.y) if a.x == b.x else (c.x, d.x))
                    cost += 4 * max(0, min(v, z) - max(u, w))
                elif a != c and a != d and b != c and b != d:
                    box = Rect(min(a.x, b.x), min(a.y, b.y), abs(a.x - b.x), abs(a.y - b.y))
                    if box.intersects_segment(c, d):
                        cost += 40.0
    return cost


def _simple_route(
    start: Point, goal: Point, obstacles: list[Rect], previous: list[Route],
    source_port: Point, target_port: Point, lane: float,
) -> list[Point] | None:
    candidates: list[list[Point]] = []
    if start.x == goal.x or start.y == goal.y:
        candidates.append([start, goal])

    for t in dict.fromkeys((lane, 0.5, 0.25, 0.75)):
        x = start.x + t * (goal.x - start.x)
        y = start.y + t * (goal.y - start.y)
        candidates.append([start, Point(x, start.y), Point(x, goal.y), goal])
        candidates.append([start, Point(start.x, y), Point(goal.x, y), goal])
    candidates.append([start, Point(start.x, goal.y), goal])
    candidates.append([start, Point(goal.x, start.y), goal])
    valid = (_compress(path) for path in candidates if _path_is_clear(path, obstacles))
    return min(valid, key=lambda path: _path_cost(_compress([source_port, *path, target_port]), previous),
               default=None)


def _astar_route(
    start: Point,
    goal: Point,
    obstacles: list[Rect],
    nodes: object,
    options: RouteOptions,
) -> list[Point]:
    x_values, y_values = _build_grid(start, goal, obstacles, nodes, options)
    # Arrivals from different axes have different costs for the next bend.
    start_key = (start, None)
    x_index = {value: index for index, value in enumerate(x_values)}
    y_index = {value: index for index, value in enumerate(y_values)}

    open_set: list[tuple[float, int, float, tuple[Point, bool | None]]] = []
    counter = 0
    heappush(open_set, (_manhattan(start, goal), counter, 0.0, start_key))
    came_from: dict[tuple[Point, bool], tuple[Point, bool | None]] = {}
    g_score: dict[tuple[Point, bool | None], float] = {start_key: 0.0}

    while open_set:
        _, _, current_cost, current = heappop(open_set)
        if current_cost > g_score.get(current, inf):
            continue
        current_point, horizontal = current
        if current_point == goal:
            path = [goal]
            while current in came_from:
                current = came_from[current]
                path.append(current[0])
            return path[::-1]
        for neighbor in _neighbors(current_point, x_values, y_values, x_index, y_index):
            if not _segment_is_clear(current_point, neighbor, obstacles):
                continue

            next_horizontal = current_point.y == neighbor.y
            neighbor_key = (neighbor, next_horizontal)
            tentative = current_cost + _manhattan(current_point, neighbor)
            if horizontal is not None and horizontal != next_horizontal:
                tentative += 18.0
            if tentative >= g_score.get(neighbor_key, inf):
                continue

            came_from[neighbor_key] = current
            g_score[neighbor_key] = tentative
            counter += 1
            priority = tentative + _manhattan(neighbor, goal)
            heappush(open_set, (priority, counter, tentative, neighbor_key))

    return []


def _build_grid(
    start: Point,
    goal: Point,
    obstacles: list[Rect],
    nodes: object,
    options: RouteOptions,
) -> tuple[list[float], list[float]]:
    boxes = [node.bbox() for node in nodes if isinstance(node, Node)]
    left = min([start.x, goal.x, *(box.left for box in boxes)] or [0]) - options.outer_padding
    right = max([start.x, goal.x, *(box.right for box in boxes)] or [640]) + options.outer_padding
    top = min([start.y, goal.y, *(box.top for box in boxes)] or [0]) - options.outer_padding
    bottom = max([start.y, goal.y, *(box.bottom for box in boxes)] or [360]) + options.outer_padding

    x_values = {left, right, start.x, goal.x}
    y_values = {top, bottom, start.y, goal.y}
    clearance = 1.0
    for rect in obstacles:
        x_values.update({rect.left - clearance, rect.right + clearance})
        y_values.update({rect.top - clearance, rect.bottom + clearance})

    return sorted(x_values), sorted(y_values)


def _neighbors(
    point: Point,
    x_values: list[float],
    y_values: list[float],
    x_index: dict[float, int],
    y_index: dict[float, int],
) -> list[Point]:
    xi = x_index[point.x]
    yi = y_index[point.y]
    result: list[Point] = []
    if xi > 0:
        result.append(Point(x_values[xi - 1], point.y))
    if xi < len(x_values) - 1:
        result.append(Point(x_values[xi + 1], point.y))
    if yi > 0:
        result.append(Point(point.x, y_values[yi - 1]))
    if yi < len(y_values) - 1:
        result.append(Point(point.x, y_values[yi + 1]))
    return result


def _path_is_clear(points: list[Point], obstacles: list[Rect]) -> bool:
    return all(_segment_is_clear(start, end, obstacles) for start, end in zip(points, points[1:]))


def _segment_is_clear(start: Point, end: Point, obstacles: list[Rect]) -> bool:
    if start == end:
        return True
    return not any(rect.intersects_segment(start, end) for rect in obstacles)


def _point_blocked(point: Point, obstacles: list[Rect]) -> bool:
    return any(rect.contains_point(point) for rect in obstacles)


def _compress(points: list[Point]) -> list[Point]:
    unique: list[Point] = []
    for point in points:
        if not unique or unique[-1] != point:
            unique.append(point)

    changed = True
    while changed:
        changed = False
        compact: list[Point] = []
        for point in unique:
            compact.append(point)
            while len(compact) >= 3 and _collinear(compact[-3], compact[-2], compact[-1]):
                compact.pop(-2)
                changed = True
        unique = compact
    return unique


def _collinear(a: Point, b: Point, c: Point) -> bool:
    return (a.x == b.x == c.x) or (a.y == b.y == c.y)


def _manhattan(a: Point, b: Point) -> float:
    return abs(a.x - b.x) + abs(a.y - b.y)
