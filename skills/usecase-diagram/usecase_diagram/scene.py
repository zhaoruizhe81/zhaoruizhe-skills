"""Resolve layout, routes, text and canvas once for both output formats."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from math import atan2, cos, degrees, hypot, radians, sin

from .geometry import boundary_heading_box, boundary_heading_height
from .layout import LayoutOptions, layout_diagram
from .model import BoundaryShape, Diagram, LayoutMode, Node, NodeKind, Point, Rect
from .router import Route, RouteOptions, route_edges, route_usecase_collisions
from .typography import display_label, text_width


@dataclass(frozen=True)
class Label:
    text: str
    center: Point
    width: float
    height: float
    angle: float = 0.0

    def bounds(self) -> Rect:
        c, s = abs(cos(radians(self.angle))), abs(sin(radians(self.angle)))
        w, h = self.width * c + self.height * s, self.width * s + self.height * c
        return Rect(self.center.x - w / 2, self.center.y - h / 2, w, h)

    def intersects(self, a: Point, b: Point) -> bool:
        # Test in label coordinates so a diagonal mask's empty corners stay free.
        c, s = cos(radians(self.angle)), sin(radians(self.angle))
        def local(p: Point) -> Point:
            x, y = p.x - self.center.x, p.y - self.center.y
            return Point(c*x + s*y, c*y - s*x)
        return Rect(-self.width/2, -self.height/2, self.width, self.height).intersects_segment(
            local(a), local(b))


@dataclass
class Scene:
    diagram: Diagram
    routes: list[Route]
    labels: list[Label | None]
    title: Label | None
    theme: str
    report: dict[str, int]


def _text_size(text: str, size: int) -> tuple[float, float]:
    lines = text.splitlines() or [""]
    return max(text_width(line, size) for line in lines), (size + 3) * len(lines)


def actor_icon_box(node: Node) -> Rect:
    box = node.bbox()
    pad = min(10, box.width * .14)
    _, height = _text_size(display_label(node), 13)
    return Rect(box.x + pad, box.y + 6, box.width - pad * 2, max(1, box.height - height - 18))


def actor_label_center(node: Node) -> Point:
    box = node.bbox()
    _, height = _text_size(display_label(node), 13)
    return Point(box.center.x, box.bottom - height / 2 - 2)


def boundary_shape(node: Node, diagram: Diagram) -> BoundaryShape:
    if node.shape is not None:
        return node.shape
    return BoundaryShape.FRAME if diagram.layout.mode is LayoutMode.COMPLEX else BoundaryShape.BOX


def actor_strokes(node: Node) -> list[tuple[Point, Point]]:
    box = node.bbox()
    origin = Point(box.center.x, box.top)
    strokes = [(0, 28, 0, 58), (-20, 40, 20, 40), (0, 58, -16, 82), (0, 58, 16, 82)]
    return [(origin.shifted(x, y), origin.shifted(u, v)) for x, y, u, v in strokes]


def boundary_tab_points(node: Node) -> list[Point]:
    box = boundary_heading_box(node)
    width = box.width
    start = Point(box.x, box.y)
    return [start, start.shifted(width), start.shifted(width - min(18, width * .22), box.height),
            start.shifted(0, box.height)]


def boundary_label_start(node: Node, diagram: Diagram) -> Point:
    box = node.bbox()
    inset = 0 if boundary_shape(node, diagram) is BoundaryShape.FRAME else 5
    return Point(box.x + 12, box.y + boundary_heading_height(node) / 2 + inset)


def node_text_box(node: Node, diagram: Diagram) -> Rect:
    box = node.bbox()
    w, h = _text_size(display_label(node), 13)
    if node.kind is NodeKind.BOUNDARY:
        p = boundary_label_start(node, diagram)
        return Rect(p.x, p.y - h / 2, w, h)
    p = actor_label_center(node) if node.kind is NodeKind.ACTOR else box.center
    return Rect(p.x - w / 2, p.y - h / 2, w, h)


def overlaps(a: Rect, b: Rect) -> bool:
    return a.left < b.right and a.right > b.left and a.top < b.bottom and a.bottom > b.top


def _candidates(route: Route, text: str):
    w, h = _text_size(text, 12)
    w, h = w + 10, h + 4
    segments = sorted(zip(route.points, route.points[1:]),
                      key=lambda ab: -hypot(ab[1].x-ab[0].x, ab[1].y-ab[0].y))
    for offset in (0, h / 2 + 4, -h / 2 - 4, h + 14, -h - 14, w / 2 + 18, -w / 2 - 18):
        for a, b in segments:
            dx, dy = b.x - a.x, b.y - a.y
            angle = degrees(atan2(dy, dx))
            if angle > 90:
                angle -= 180
            elif angle <= -90:
                angle += 180
            # Short stems need a horizontal label beside the line.
            rotation = angle if hypot(dx, dy) >= w + 12 else 0.0
            for fraction in (.5, .45, .55, .4, .6, .35, .65, .3, .7, .2, .8):
                p = a.shifted(dx*fraction + offset*sin(radians(angle)),
                              dy*fraction - offset*cos(radians(angle)))
                yield Label(text, p, w, h, rotation)


def label_obstacles(diagram: Diagram) -> list[Rect]:
    boxes = []
    for node in diagram.visible_nodes():
        box = node.bbox()
        if node.kind is NodeKind.BOUNDARY:
            boxes.append(boundary_heading_box(node))
        else:
            boxes.append(box)
    return boxes


def label_conflicts(label: Label, obstacles: list[Rect], routes: list[Route], owner: int) -> int:
    box = label.bounds().inflate(2)
    hits = sum(overlaps(box, other) for other in obstacles)
    for i, route in enumerate(routes):
        if i == owner:
            continue
        if any(box.intersects_segment(a, b) and label.intersects(a, b)
               for a, b in zip(route.points, route.points[1:])):
            hits += 1
    return hits


def _place_labels(diagram: Diagram, routes: list[Route]) -> list[Label | None]:
    obstacles = label_obstacles(diagram)
    labels = []
    for i, route in enumerate(routes):
        text = route.edge.resolved_label()
        best, cost = None, float('inf')
        if text:
            for label in _candidates(route, text):
                hits = label_conflicts(label, obstacles, routes, i)
                if hits < cost:
                    best, cost = label, hits
                if not hits:
                    break
        if best:
            obstacles.append(best.bounds())
        labels.append(best)
    return labels


def element_bounds(scene: Scene):
    for node in scene.diagram.visible_nodes():
        yield node.bbox().inflate(1)
        yield node_text_box(node, scene.diagram)
        if node.kind is NodeKind.BOUNDARY and boundary_shape(node, scene.diagram) is BoundaryShape.FRAME:
            yield boundary_heading_box(node).inflate(1)
        if node.kind is NodeKind.ACTOR and not node.icon:
            box = node.bbox()
            yield Rect(box.center.x - 21, box.top + 7, 42, 76)
    for route in scene.routes:
        for p in route.points:
            yield Rect(p.x - 10, p.y - 10, 20, 20)
    for label in [*scene.labels, scene.title]:
        if label:
            yield label.bounds()


def _fit_canvas(scene: Scene) -> None:
    diagram = scene.diagram
    boxes = list(element_bounds(scene))
    tw, th = _text_size(diagram.title, 16) if diagram.title else (0, 0)
    left = min((b.left for b in boxes), default=0)
    top = min((b.top for b in boxes), default=0)
    right = max((b.right for b in boxes), default=0)
    bottom = max((b.bottom for b in boxes), default=0)
    dx = max(0, 10 - left)
    dy = max(0, (th + 28 if diagram.title else 10) - top)
    diagram.width = max(diagram.width, right + dx + 10, tw + 24)
    diagram.height = max(diagram.height, bottom + dy + 10)
    if diagram.title:
        scene.title = Label(diagram.title, Point(diagram.width / 2, 12 + th / 2), tw, th)
    if dx or dy:
        for node in diagram.visible_nodes():
            node.x += dx
            node.y += dy
        scene.routes = [Route(r.edge, [p.shifted(dx, dy) for p in r.points]) for r in scene.routes]
        scene.labels = [replace(lab, center=lab.center.shifted(dx, dy)) if lab else None
                        for lab in scene.labels]


def _refine_columns(candidate: Diagram, original: Diagram) -> None:
    # Include use case dependencies as well as actors in this second ordering pass.
    centers = {node.id: node.bbox().center for node in candidate.visible_nodes()}
    neighbors = {key: [] for key in centers}
    for edge in candidate.edges:
        neighbors[edge.source].append(centers[edge.target].y)
        neighbors[edge.target].append(centers[edge.source].y)

    # Only exchange equal-height slots in the same system and column. This keeps
    # the frame, fixed coordinates and inter-row clearance intact.
    columns = {}
    for node in candidate.visible_nodes():
        if (node.kind is NodeKind.USECASE and original.node(node.id).y is None
                and neighbors[node.id]):
            key = node.boundary, centers[node.id].x, node.height
            columns.setdefault(key, []).append(node)
    for column in columns.values():
        column.sort(key=lambda n: n.y)
        slots = [node.y for node in column]
        column.sort(key=lambda n: sum(neighbors[n.id]) / len(neighbors[n.id]))
        for node, y in zip(column, slots):
            node.y = y


def _layouts(diagram: Diagram, auto_optimize: bool):
    regular = LayoutOptions()
    yield layout_diagram(deepcopy(diagram), regular)
    if not auto_optimize:
        return
    spacious = LayoutOptions(vertical_gap=52, detail_vertical_gap=48, detail_usecase_x=704,
                             complex_column_gap=150, complex_usecase_gap=64, complex_actor_gap=108)
    for option in (replace(regular, minimize_crossings=True), spacious,
                   replace(spacious, minimize_crossings=True)):
        yield layout_diagram(deepcopy(diagram), option)
    if diagram.layout.mode is LayoutMode.COMPLEX:
        balanced = replace(spacious, complex_usecase_gap=52, minimize_crossings=True)
        candidate = layout_diagram(deepcopy(diagram), balanced)
        _refine_columns(candidate, diagram)
        yield candidate


def _build_scene(candidate: Diagram, theme: str, optimize: bool) -> Scene:
    from .metrics import evaluate
    routes = route_edges(candidate, RouteOptions(optimize=optimize))
    scene = Scene(candidate, routes, _place_labels(candidate, routes), None, theme, {})
    _fit_canvas(scene)
    scene.report = evaluate(scene)
    return scene


def _automatic_detour(route: Route) -> bool:
    return (route.edge.route is None and route.edge.source != route.edge.target
            and len(route.points) > 2)


def _rank(scene: Scene) -> tuple[int, int, int]:
    from .metrics import penalty
    bends = [len(r.points) - 2 for r in scene.routes if _automatic_detour(r)]
    return penalty(scene.report), len(bends), sum(bends)


def _blocker_moves(route: Route, diagram: Diagram, original: Diagram):
    a, b = route.points[0], route.points[-1]
    if abs(b.x - a.x) < 1e-6:
        return
    for key in route_usecase_collisions(route.edge, [a, b], diagram.nodes):
        if original.node(key).y is not None:
            continue
        box = diagram.node(key).bbox()
        line_y = a.y + (b.y - a.y) * (box.center.x - a.x) / (b.x - a.x)
        direction = 1 if box.center.y >= line_y else -1
        for fraction in (1/3, 1/2, 1):
            yield key, direction * box.height * fraction


def _straighten(scene: Scene, original: Diagram) -> Scene:
    from .metrics import WEIGHTS
    # Bound the number of full reroutes on dense diagrams.
    remaining = 6
    for index in range(len(scene.routes)):
        route = scene.routes[index]
        if not _automatic_detour(route):
            continue
        for key, dy in _blocker_moves(route, scene.diagram, original):
            if not remaining:
                return scene
            remaining -= 1
            trial = deepcopy(scene.diagram)
            trial.node(key).y += dy
            candidate = _build_scene(trial, scene.theme, True)
            if (not _automatic_detour(candidate.routes[index]) and _rank(candidate) < _rank(scene)
                    and all(candidate.report[k] <= scene.report[k] for k in WEIGHTS)):
                scene = candidate
                break
    return scene


def prepare_scene(diagram: Diagram, *, theme: str = 'default', auto_optimize: bool = False) -> Scene:
    """Evaluate independent layouts without reusing coordinates from a previous attempt."""
    if theme not in ('default', 'thesis'):
        raise ValueError(f'Unknown theme: {theme}')
    best = None
    for index, candidate in enumerate(_layouts(diagram, auto_optimize)):
        scene = _build_scene(candidate, theme, index > 0)
        if best is None or _rank(scene) < _rank(best):
            best = scene
        if _rank(best) == (0, 0, 0):
            break
    return _straighten(best, diagram) if auto_optimize else best
