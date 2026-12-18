from __future__ import annotations

import math

from .model import Layout, Rect, euclidean_path_length


HARD_METRICS = (
    "node_overlaps",
    "territory_overlaps",
    "attribute_out_of_territory",
    "relationship_obstacle_hits",
    "attribute_edge_obstacle_hits",
    "relationship_crosses_territory",
    "edge_overlaps",
    "relationship_crossings",
    "attribute_edge_crossings",
)


SCORE_WEIGHTS = {
    "territory_overlaps": 100000,
    "attribute_out_of_territory": 100000,
    "relationship_crosses_territory": 80000,
    "relationship_obstacle_hits": 60000,
    "attribute_edge_obstacle_hits": 60000,
    "edge_overlaps": 50000,
    "attribute_edge_crossings": 50000,
    "relationship_crossings": 50000,
    "node_overlaps": 40000,
    "max_relationship_length": 4,
    "total_relationship_length": 1,
    "relationship_bends": 30,
    "aspect_ratio_penalty": 200,
}


def score_from_stats(stats: dict[str, float | int]) -> float:
    return sum(float(stats.get(key, 0)) * weight for key, weight in SCORE_WEIGHTS.items())


def detour_distance(path: list[tuple[float, float]]) -> float:
    if len(path) < 2:
        return 0.0
    return max(0.0, euclidean_path_length(path) - math.dist(path[0], path[-1]))


def detour_ratio(path: list[tuple[float, float]]) -> float:
    if len(path) < 2:
        return 1.0
    direct_distance = math.dist(path[0], path[-1])
    return 1.0 + detour_distance(path) / direct_distance if direct_distance else 1.0


def detour_penalty(path: list[tuple[float, float]]) -> float:
    extra = detour_distance(path)
    if not extra:
        return 0.0
    return extra * (1.0 + extra / max(100.0, math.dist(path[0], path[-1])))


def layout_quality(stats: dict[str, float | int]) -> tuple[float | int, ...]:
    # Compare serious detours first. Below a few pixels, prefer a more compact
    # drawing over eliminating the last fraction of a pixel of deviation.
    extra = stats["max_relationship_detour_penalty"]
    return (
        *(stats[key] for key in HARD_METRICS),
        max(0, extra - 8),
        stats["total_relationship_length"] + 2 * stats["max_relationship_length"]
        + 32 * stats["relationship_bends"] + 2 * extra
        + math.sqrt(stats["layout_area"]) * (0.5 + 0.25 * stats["aspect_ratio_penalty"]),
    )


def aspect_ratio_penalty(layout: Layout, target_aspect: float) -> float:
    bounds = layout_bounds(layout)
    if bounds.height <= 0 or target_aspect <= 0:
        return 0
    aspect = bounds.width / bounds.height
    return abs(aspect - target_aspect)


def layout_bounds(layout: Layout) -> Rect:
    rects = [node.rect for node in layout.nodes.values()]
    rects.extend(territory.outer_rect for territory in layout.territories.values())
    points = [point for path in layout.paths.values() for point in path]
    if not rects and not points:
        return Rect(0, 0, 0, 0)
    all_left = [rect.left for rect in rects] + [point[0] for point in points]
    all_top = [rect.top for rect in rects] + [point[1] for point in points]
    all_right = [rect.right for rect in rects] + [point[0] for point in points]
    all_bottom = [rect.bottom for rect in rects] + [point[1] for point in points]
    return Rect(min(all_left), min(all_top), max(all_right), max(all_bottom))
