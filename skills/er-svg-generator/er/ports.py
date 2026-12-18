from __future__ import annotations

from .model import Edge, Layout, Node, Port, VALID_SIDES, centered_slot, clamp, dominant_side


DEFAULT_PORT_OFFSET = 34


def ordered_ports(layout: Layout) -> dict[tuple[str, str, str, str], Port]:
    grouped: dict[tuple[str, str], list[Edge]] = {}
    for edge in layout.edges:
        if edge.class_name != "relationship-edge":
            continue
        for node_id, side in ((edge.source, edge.source_side), (edge.target, edge.target_side)):
            if side not in VALID_SIDES:
                side = dominant_side(layout.nodes[node_id], other_node(layout, edge, node_id))
            grouped.setdefault((node_id, side), []).append(edge)

    ports = {}
    for (node_id, side), edges in grouped.items():
        node = layout.nodes[node_id]
        horizontal = side in {"top", "bottom"}

        def order(edge: Edge):
            other = other_node(layout, edge, node_id)
            dx, dy = other.x - node.x, other.y - node.y
            along, normal = (dx, dy) if horizontal else (dy, dx)
            # Identical rays (two roles in a recursive relationship) need the
            # same tie break at both ends, irrespective of input order.
            return along / max(abs(normal), 1e-9), edge.source, edge.target, edge.label

        edges.sort(key=order)
        # Scale the whole fan before clipping to avoid collapsed outer slots.
        extent = (len(edges) - 1) / 2
        step = slot_step(node, side)
        room = (node.width / 2 - 10) if horizontal else (node.height / 2 - 8)
        scale = min(1.0, room / (step * extent)) if extent else 1.0
        for index, edge in enumerate(edges):
            slot = centered_slot(index, len(edges)) * scale
            port = make_port(node, side, slot, offset=DEFAULT_PORT_OFFSET)
            ports[(edge.source, edge.target, edge.label, node_id)] = port
    return ports


def assign_ports(layout: Layout) -> None:
    layout.ports.clear()
    layout.ports.update(ordered_ports(layout))


def other_node(layout: Layout, edge, node_id: str) -> Node:
    return layout.nodes[edge.target if edge.source == node_id else edge.source]


def edge_port(layout: Layout, edge, node_id: str, offset: float = DEFAULT_PORT_OFFSET) -> Port:
    existing = layout.ports.get((edge.source, edge.target, edge.label, node_id))
    if existing is not None and offset == DEFAULT_PORT_OFFSET:
        return existing
    side = edge.source_side if node_id == edge.source else edge.target_side
    if side not in VALID_SIDES:
        node = layout.nodes[node_id]
        other = other_node(layout, edge, node_id)
        side = dominant_side(node, other)
    slot = existing.slot if existing is not None else 0
    return make_port(layout.nodes[node_id], side, slot, offset)


def slot_step(node: Node, side: str) -> float:
    horizontal = side in {"top", "bottom"}
    if node.kind == "relationship":
        return min(30, max(18, node.width / 5)) if horizontal else min(26, max(14, node.height / 4))
    return min(34, max(20, node.width / 4)) if horizontal else min(30, max(16, node.height / 3))


def make_port(node: Node, side: str, slot: float, offset: float) -> Port:
    if node.kind == "relationship":
        return make_diamond_port(node, side, slot, offset)
    rect = node.rect
    step = slot_step(node, side)
    if side == "top":
        x = clamp(node.x + slot * step, rect.left + 10, rect.right - 10)
        return Port(node.id, side, slot, (x, rect.top), (x, rect.top - offset), (0, -1))
    if side == "bottom":
        x = clamp(node.x + slot * step, rect.left + 10, rect.right - 10)
        return Port(node.id, side, slot, (x, rect.bottom), (x, rect.bottom + offset), (0, 1))
    if side == "left":
        y = clamp(node.y + slot * step, rect.top + 8, rect.bottom - 8)
        return Port(node.id, side, slot, (rect.left, y), (rect.left - offset, y), (-1, 0))
    y = clamp(node.y + slot * step, rect.top + 8, rect.bottom - 8)
    return Port(node.id, side, slot, (rect.right, y), (rect.right + offset, y), (1, 0))


def make_diamond_port(node: Node, side: str, slot: float, offset: float) -> Port:
    rect = node.rect
    rx = node.width / 2
    ry = node.height / 2
    step = slot_step(node, side)
    if side in {"top", "bottom"}:
        dx = clamp(slot * step, -rx + 8, rx - 8)
        y_offset = ry * (1 - abs(dx) / rx)
        y = node.y - y_offset if side == "top" else node.y + y_offset
        direction = (0, -1) if side == "top" else (0, 1)
        return Port(node.id, side, slot, (node.x + dx, y), (node.x + dx, y + direction[1] * offset), direction)
    dy = clamp(slot * step, -ry + 8, ry - 8)
    x_offset = rx * (1 - abs(dy) / ry)
    x = node.x - x_offset if side == "left" else node.x + x_offset
    direction = (-1, 0) if side == "left" else (1, 0)
    return Port(node.id, side, slot, (x, node.y + dy), (x + direction[0] * offset, node.y + dy), direction)
