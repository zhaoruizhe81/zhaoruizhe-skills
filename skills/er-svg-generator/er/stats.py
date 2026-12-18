from __future__ import annotations

import math

from .geometry import node_obstacles, path_collision_counts, path_conflicts, relationship_obstacles
from .model import (
    Layout,
    compute_territory_circle_radius,
    euclidean_path_length,
    path_segments,
    turn_count,
)
from .score import aspect_ratio_penalty, detour_distance, detour_penalty, detour_ratio, layout_bounds, score_from_stats


def conflict_pairs(paths):
    """Sweep on x before testing the segments of nearby paths."""
    boxes = []
    for i, path in enumerate(paths):
        if len(path) >= 2:
            xs, ys = zip(*path)
            boxes.append((min(xs), max(xs), min(ys), max(ys), i))
    active = []
    for left, right, top, bottom, i in sorted(boxes):
        active = [item for item in active if item[0] >= left]
        for _, y0, y1, j in active:
            if bottom < y0 or y1 < top:
                continue
            crossing, overlap = path_conflicts(paths[i], paths[j])
            if crossing or overlap:
                yield i, j, crossing, overlap
        active.append((right, top, bottom, i))


def route_stats(layout: Layout) -> dict[str, float | int]:
    relationship_edges = [edge for edge in layout.edges if edge.class_name == "relationship-edge"]
    attribute_edges = [edge for edge in layout.edges if edge.class_name == "attribute-edge"]
    relationship_paths = [layout.paths[(edge.source, edge.target, edge.label)] for edge in relationship_edges]
    collisions = [
        path_collision_counts(path, relationship_obstacles(layout, edge))
        for edge, path in zip(relationship_edges, relationship_paths)
    ]
    attr_paths = [layout.paths[(edge.source, edge.target, edge.label)] for edge in attribute_edges]
    crossings = attr_crossings = overlaps = 0
    for i, j, crossing, overlap in conflict_pairs(relationship_paths + attr_paths):
        if max(i, j) < len(relationship_paths):
            crossings += crossing
        else:
            attr_crossings += crossing
        overlaps += overlap
    obstacles = node_obstacles(layout)
    bounds = layout_bounds(layout)
    relationship_lengths = [euclidean_path_length(path) for path in relationship_paths]
    relationship_bends = sum(turn_count(path) for path in relationship_paths)
    attr_lengths = [euclidean_path_length(path) for path in attr_paths]
    result = {
        "nodes": len(layout.nodes),
        "edges": len(layout.edges),
        "relationship_edges": len(relationship_edges),
        "attribute_edges": len(attribute_edges),
        "segments": sum(len(path_segments(path)) for path in layout.paths.values()),
        "relationship_crossings": crossings,
        "attribute_edge_crossings": attr_crossings,
        "edge_overlaps": overlaps,
        "attribute_edge_obstacle_hits": sum(path_collision_counts(path, obstacles).nodes for path in attr_paths),
        "relationship_obstacle_hits": sum(count.nodes for count in collisions),
        "relationship_attribute_hits": sum(count.attributes for count in collisions),
        "territory_overlaps": territory_overlap_count(layout),
        "attribute_out_of_territory": attribute_out_of_territory_count(layout),
        "relationship_crosses_territory": sum(count.territories for count in collisions),
        "node_overlaps": node_overlap_count(layout),
        "total_relationship_length": round(sum(relationship_lengths), 2),
        "max_relationship_length": round(max(relationship_lengths, default=0), 2),
        "max_relationship_detour": round(max(map(detour_distance, relationship_paths), default=0), 2),
        "max_relationship_detour_ratio": round(max(map(detour_ratio, relationship_paths), default=0), 4),
        "max_relationship_detour_penalty": round(max(map(detour_penalty, relationship_paths), default=0), 2),
        "relationship_bends": relationship_bends,
        "layout_area": round(bounds.width * bounds.height, 2),
        "aspect_ratio_penalty": round(aspect_ratio_penalty(layout, layout.spec.layout.target_aspect), 4),
        "max_attribute_length": round(max(attr_lengths, default=0), 2),
        "avg_attribute_length": round(sum(attr_lengths) / len(attr_lengths), 2) if attr_lengths else 0,
        "astar_edges": sum(1 for kind in layout.route_kinds.values() if kind == "astar"),
    }
    result["layout_score"] = round(score_from_stats(result), 2)
    return result


def print_stats(layout: Layout) -> None:
    for key, value in route_stats(layout).items():
        print(f"{key}: {value}")


def node_overlap_count(layout: Layout) -> int:
    count = 0
    items = list(layout.nodes.items())
    for index, (_, left) in enumerate(items):
        for _, right in items[index + 1 :]:
            if left.rect.inflate(2).intersects(right.rect.inflate(2)):
                count += 1
    return count


def territory_overlap_count(layout: Layout) -> int:
    count = 0
    items = list(layout.territories.items())
    for index, (_, left) in enumerate(items):
        for _, right in items[index + 1 :]:
            left_radius = compute_territory_circle_radius(len(layout.spec.entities), left.outer_rect.width, left.outer_rect.height)
            right_radius = compute_territory_circle_radius(len(layout.spec.entities), right.outer_rect.width, right.outer_rect.height)
            if math.dist(left.outer_rect.center, right.outer_rect.center) < left_radius + right_radius - 1e-6:
                count += 1
    return count


def attribute_out_of_territory_count(layout: Layout) -> int:
    count = 0
    for node in layout.nodes.values():
        if node.kind != "attribute" or node.owner not in layout.territories:
            continue
        territory = layout.territories[node.owner].outer_rect
        if not (
            territory.contains(node.rect.left, node.rect.top)
            and territory.contains(node.rect.right, node.rect.bottom)
        ):
            count += 1
    return count
