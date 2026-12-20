from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import ceil, isfinite, sqrt
from typing import Any, Iterator, Mapping

from .typography import display_label, text_width


class NodeKind(str, Enum):
    ACTOR = "actor"
    USECASE = "usecase"
    BOUNDARY = "boundary"


class LayoutMode(str, Enum):
    SIMPLE = "simple"
    COMPLEX = "complex"


class ActorSide(str, Enum):
    AUTO = "auto"
    LEFT = "left"
    RIGHT = "right"


class BoundaryShape(str, Enum):
    BOX = "box"
    FRAME = "frame"


class EdgeType(str, Enum):
    ASSOCIATION = "association"
    INCLUDE = "include"
    EXTEND = "extend"
    GENERALIZATION = "generalization"


class LineStyle(str, Enum):
    SOLID = "solid"
    DASHED = "dashed"


class ArrowHead(str, Enum):
    NONE = "none"
    OPEN = "open"
    TRIANGLE = "triangle"
    FILLED = "filled"


class RouteMode(str, Enum):
    STRAIGHT = "straight"
    ORTHOGONAL = "orthogonal"


@dataclass(frozen=True)
class LayoutConfig:
    mode: LayoutMode = LayoutMode.SIMPLE
    association_arrow: ArrowHead | None = None

    def resolved_association_arrow(self) -> ArrowHead:
        if self.association_arrow is not None:
            return self.association_arrow
        if self.mode is LayoutMode.COMPLEX:
            return ArrowHead.OPEN
        return ArrowHead.NONE


@dataclass(frozen=True)
class Point:
    x: float
    y: float

    def shifted(self, dx: float = 0.0, dy: float = 0.0) -> Point:
        return Point(self.x + dx, self.y + dy)


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @property
    def left(self) -> float:
        return self.x

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def top(self) -> float:
        return self.y

    @property
    def bottom(self) -> float:
        return self.y + self.height

    @property
    def center(self) -> Point:
        return Point(self.x + self.width / 2, self.y + self.height / 2)

    def inflate(self, amount: float) -> Rect:
        return Rect(
            self.x - amount,
            self.y - amount,
            self.width + amount * 2,
            self.height + amount * 2,
        )

    def contains_point(self, point: Point, *, include_boundary: bool = True) -> bool:
        if include_boundary:
            return (
                self.left <= point.x <= self.right
                and self.top <= point.y <= self.bottom
            )
        return (
            self.left < point.x < self.right and self.top < point.y < self.bottom
        )

    def intersects_segment(self, start: Point, end: Point) -> bool:
        if start.x == end.x:
            seg_top = min(start.y, end.y)
            seg_bottom = max(start.y, end.y)
            return self.left <= start.x <= self.right and max(seg_top, self.top) <= min(
                seg_bottom, self.bottom
            )
        if start.y == end.y:
            seg_left = min(start.x, end.x)
            seg_right = max(start.x, end.x)
            return self.top <= start.y <= self.bottom and max(seg_left, self.left) <= min(
                seg_right, self.right
            )

        return (
            self.contains_point(start)
            or self.contains_point(end)
            or _segments_intersect(start, end, Point(self.left, self.top), Point(self.right, self.top))
            or _segments_intersect(start, end, Point(self.right, self.top), Point(self.right, self.bottom))
            or _segments_intersect(start, end, Point(self.right, self.bottom), Point(self.left, self.bottom))
            or _segments_intersect(start, end, Point(self.left, self.bottom), Point(self.left, self.top))
        )


def _orientation(a: Point, b: Point, c: Point) -> float:
    return (b.y - a.y) * (c.x - b.x) - (b.x - a.x) * (c.y - b.y)


def _on_segment(a: Point, b: Point, c: Point) -> bool:
    return (
        min(a.x, c.x) <= b.x <= max(a.x, c.x)
        and min(a.y, c.y) <= b.y <= max(a.y, c.y)
    )


def _segments_intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    o1 = _orientation(a, b, c)
    o2 = _orientation(a, b, d)
    o3 = _orientation(c, d, a)
    o4 = _orientation(c, d, b)

    if o1 == 0 and _on_segment(a, c, b):
        return True
    if o2 == 0 and _on_segment(a, d, b):
        return True
    if o3 == 0 and _on_segment(c, a, d):
        return True
    if o4 == 0 and _on_segment(c, b, d):
        return True
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0)


@dataclass
class Node:
    id: str
    label: str
    x: float | None = None
    y: float | None = None
    width: float | None = None
    height: float | None = None
    boundary: str | None = None
    icon: str | None = None
    side: ActorSide = ActorSide.AUTO
    shape: BoundaryShape | None = None
    kind: NodeKind = NodeKind.USECASE

    def measure_size(self) -> tuple[float, float]:
        if self.width is not None and self.height is not None:
            return self.width, self.height

        lines = display_label(self).splitlines() or [""]
        label_width = max(text_width(line) for line in lines)
        label_height = len(lines) * 18.0
        if self.kind is NodeKind.ACTOR:
            default_width = max(72.0, ceil(label_width) + 16.0)
            default_height = 88.0 + label_height
        elif self.kind is NodeKind.BOUNDARY:
            default_width = max(360.0, ceil(label_width) + 60.0)
            default_height = max(260.0, label_height + 30.0)
        else:
            # Fit the padded text rectangle at the ellipse's narrowest chord
            # across the text block, not just at its horizontal diameter.
            padded_height = label_height + 6.0
            default_height = max(52.0, label_height + 30.0, padded_height * 1.5)
            chord = sqrt(1.0 - (padded_height / default_height) ** 2)
            default_width = max(120.0, ceil(label_width) + 36.0, ceil((label_width + 20.0) / chord))

        return (
            self.width if self.width is not None else default_width,
            self.height if self.height is not None else default_height,
        )

    def bbox(self) -> Rect:
        if self.x is None or self.y is None:
            raise ValueError(f"Node {self.id!r} has not been positioned")
        width, height = self.measure_size()
        return Rect(self.x, self.y, width, height)

    def port(self, side: str, offset: float = 0.0) -> Point:
        box = self.bbox()
        if side == "left":
            return Point(box.left, _clamp(box.center.y + offset, box.top + 8, box.bottom - 8))
        if side == "right":
            return Point(box.right, _clamp(box.center.y + offset, box.top + 8, box.bottom - 8))
        if side == "top":
            return Point(_clamp(box.center.x + offset, box.left + 8, box.right - 8), box.top)
        if side == "bottom":
            return Point(_clamp(box.center.x + offset, box.left + 8, box.right - 8), box.bottom)
        raise ValueError(f"Unknown port side: {side}")


@dataclass
class ActorNode(Node):
    kind: NodeKind = field(default=NodeKind.ACTOR, init=False)


@dataclass
class UseCaseNode(Node):
    kind: NodeKind = field(default=NodeKind.USECASE, init=False)


@dataclass
class BoundaryNode(Node):
    kind: NodeKind = field(default=NodeKind.BOUNDARY, init=False)


@dataclass
class Edge:
    source: str
    target: str
    type: EdgeType = EdgeType.ASSOCIATION
    id: str | None = None
    label: str | None = None
    style: LineStyle | None = None
    arrow: ArrowHead | None = None
    route: RouteMode | None = None

    def resolved_style(self) -> LineStyle:
        if self.style is not None:
            return self.style
        if self.type in {EdgeType.INCLUDE, EdgeType.EXTEND}:
            return LineStyle.DASHED
        return LineStyle.SOLID

    def resolved_arrow(
        self, default_association_arrow: ArrowHead | None = None
    ) -> ArrowHead:
        if self.arrow is not None:
            return self.arrow
        if self.type is EdgeType.ASSOCIATION and default_association_arrow is not None:
            return default_association_arrow
        if self.type in {EdgeType.INCLUDE, EdgeType.EXTEND}:
            return ArrowHead.OPEN
        if self.type is EdgeType.GENERALIZATION:
            return ArrowHead.TRIANGLE
        return ArrowHead.NONE

    def resolved_label(self) -> str | None:
        if self.label is not None:
            return self.label
        if self.type is EdgeType.INCLUDE:
            return "<<include>>"
        if self.type is EdgeType.EXTEND:
            return "<<extend>>"
        return None

    def resolved_route(self) -> RouteMode:
        return self.route or RouteMode.STRAIGHT


@dataclass
class Diagram:
    nodes: dict[str, Node]
    edges: list[Edge]
    title: str | None = None
    width: float | None = None
    height: float | None = None
    layout: LayoutConfig = field(default_factory=LayoutConfig)

    def node(self, node_id: str) -> Node:
        try:
            return self.nodes[node_id]
        except KeyError as exc:
            raise KeyError(f"Unknown node id: {node_id}") from exc

    def visible_nodes(self) -> list[Node]:
        return list(self.nodes.values())


def load_diagram(data: Mapping[str, Any]) -> Diagram:
    if not isinstance(data, Mapping):
        raise ValueError("diagram must be an object")
    nodes: dict[str, Node] = {}
    for key, cls in (("actors", ActorNode), ("usecases", UseCaseNode), ("boundaries", BoundaryNode)):
        for item in _objects(data, key):
            _add_node(nodes, cls(**_node_kwargs(item)))

    for node in nodes.values():
        if node.boundary is not None:
            boundary = nodes.get(node.boundary)
            if boundary is None or boundary.kind is not NodeKind.BOUNDARY or boundary is node:
                raise ValueError(f"Node {node.id!r} has invalid boundary {node.boundary!r}")

    ids = set(nodes)
    edges = []
    for index, item in enumerate(_objects(data, "edges"), start=1):
        edge = _load_edge(item, index)
        if edge.id in ids:
            raise ValueError(f"Duplicate edge id: {edge.id}")
        ids.add(edge.id)
        for name, ref in (("source", edge.source), ("target", edge.target)):
            if ref not in nodes:
                raise ValueError(f"Edge {edge.id!r} has unknown {name} node {ref!r}")
        edges.append(edge)

    return Diagram(
        nodes=nodes,
        edges=edges,
        title=_optional_str(data.get("title"), "title"),
        width=_number(data, "width"),
        height=_number(data, "height"),
        layout=_load_layout(data.get("layout")),
    )


def _objects(data: Mapping[str, Any], key: str) -> Iterator[Mapping[str, Any]]:
    items = data.get(key, [])
    if not isinstance(items, list):
        raise ValueError(f"{key} must be an array")
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ValueError(f"{key}[{index}] must be an object")
        yield item


def _add_node(nodes: dict[str, Node], node: Node) -> None:
    if node.id in nodes:
        raise ValueError(f"Duplicate node id: {node.id}")
    nodes[node.id] = node


def _node_kwargs(item: Mapping[str, Any]) -> dict[str, Any]:
    node_id = _identifier(item.get("id"), "node id")
    boundary = item.get("boundary")
    side = item.get("side")
    shape = item.get("shape")
    return {
        "id": node_id,
        "label": _string(item.get("label", node_id), "node label"),
        "x": _number(item, "x"),
        "y": _number(item, "y"),
        "width": _number(item, "width"),
        "height": _number(item, "height"),
        "boundary": _identifier(boundary, "boundary") if boundary is not None else None,
        "icon": _optional_str(item.get("icon"), "icon"),
        "side": ActorSide(side) if side is not None else ActorSide.AUTO,
        "shape": BoundaryShape(shape) if shape is not None else None,
    }


def _load_edge(item: Mapping[str, Any], index: int) -> Edge:
    edge_type = EdgeType(item.get("type", EdgeType.ASSOCIATION.value))
    style = item.get("style")
    arrow = item.get("arrow")
    route = item.get("route")
    return Edge(
        id=_identifier(item.get("id", f"edge_{index}"), "edge id"),
        source=_identifier(item.get("source"), "edge source"),
        target=_identifier(item.get("target"), "edge target"),
        type=edge_type,
        label=_optional_str(item.get("label"), "edge label"),
        style=LineStyle(style) if style is not None else None,
        arrow=ArrowHead(arrow) if arrow is not None else None,
        route=RouteMode(route) if route is not None else None,
    )


def _load_layout(value: Any) -> LayoutConfig:
    if value is None:
        return LayoutConfig()
    if not isinstance(value, Mapping):
        raise ValueError("layout must be an object")

    mode = LayoutMode(value.get("mode", LayoutMode.SIMPLE.value))
    association_arrow = value.get("associationArrow", value.get("association_arrow"))
    return LayoutConfig(
        mode=mode,
        association_arrow=(
            ArrowHead(association_arrow) if association_arrow is not None else None
        ),
    )


def _number(item: Mapping[str, Any], key: str) -> float | None:
    if key not in item:
        return None
    value = item[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be a number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{key} must be finite") from exc
    if not isfinite(number):
        raise ValueError(f"{key} must be finite")
    if key in {"width", "height"} and number <= 0:
        raise ValueError(f"{key} must be positive")
    return number


def _string(value: Any, name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    return value


def _optional_str(value: Any, name: str) -> str | None:
    return None if value is None else _string(value, name)


def _identifier(value: Any, name: str) -> str:
    identifier = _string(value, name).strip()
    if not identifier:
        raise ValueError(f"{name} must not be empty")
    return identifier


def _clamp(value: float, lower: float, upper: float) -> float:
    if lower > upper:
        return value
    return max(lower, min(upper, value))
