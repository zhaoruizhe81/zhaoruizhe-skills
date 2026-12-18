"""Local visibility graph for blocked connectors, including diagonal sight lines."""

from __future__ import annotations

import heapq
import math
from collections.abc import Iterable, Iterator

from .geometry import (
    Box, Obstacle, Point, Segment, enters_obstacle, path_conflicts, segment_conflict,
    segment_obstacles, simplify_path,
)


MAX_CORNERS = 64
CLEARANCE = 6.0


def bounds(path: list[Point]) -> Box:
    if len(path) == 2:
        (x, y), (a, b) = path
        return min(x, a), min(y, b), max(x, a), max(y, b)
    xs, ys = zip(*path)
    return min(xs), min(ys), max(xs), max(ys)


class Occupied:
    """Keep complete paths so an interior bend is never mistaken for a terminal."""

    def __init__(self, paths: Iterable[list[Point]] = ()) -> None:
        self.items = [(bounds(path), path) for path in paths if len(path) > 1]

    def add(self, path: list[Point]) -> None:
        if len(path) > 1:
            self.items.append((bounds(path), path))

    def without(self, path: list[Point]) -> Occupied:
        rest = Occupied()
        rest.items = [item for item in self.items if item[1] is not path]
        return rest

    def conflicts(self, path: list[Point]) -> Iterator[tuple[list[Point], bool, bool]]:
        if len(path) < 2 or not self.items:
            return
        left, top, right, bottom = bounds(path)
        for (x0, y0, x1, y1), other in self.items:
            if x1 < left or right < x0 or y1 < top or bottom < y0:
                continue
            if len(path) == len(other) == 2:
                hit = segment_conflict((path[0], path[1]), (other[0], other[1]))
                if hit:
                    yield other, hit == "crossing", hit == "overlap"
                continue
            crossing, overlap = path_conflicts(path, other)
            if crossing or overlap:
                yield other, crossing, overlap


def occupied_routes(used: Occupied | list[Segment]) -> Occupied:
    return used if isinstance(used, Occupied) else Occupied([a, b] for a, b in used)


def _corners(
    direct: list[Point], obstacles: list[Obstacle], occupied: Occupied, limit: int = MAX_CORNERS,
) -> list[Point]:
    start, end = direct
    # Visit blocking objects first, then neighbouring objects by added distance.
    # Nearby corners let a route turn again when the first detour is blocked.
    ranked = []
    for obstacle in obstacles:
        x0, y0, x1, y1 = obstacle.box
        center = (x0 + x1) / 2, (y0 + y1) / 2
        rank = 0 if enters_obstacle((start, end), obstacle) else 1
        ranked.append((rank, math.dist(start, center) + math.dist(center, end), obstacle.box))
    for blocker, _, _ in occupied.conflicts(direct):
        for x, y in blocker:
            ranked.append((0, math.dist(start, (x, y)) + math.dist((x, y), end), (x, y, x, y)))

    corners = {}
    for _, _, box in sorted(ranked):
        x0, y0, x1, y1 = box
        # Centre tracks in narrow gaps instead of expanding into the next box.
        left = right = top = bottom = CLEARANCE
        for obstacle in obstacles:
            a, b, c, d = obstacle.box
            if b < y1 + CLEARANCE and d > y0 - CLEARANCE:
                if c < x0:
                    left = min(left, (x0 - c) / 2)
                if a > x1:
                    right = min(right, (a - x1) / 2)
            if a < x1 + CLEARANCE and c > x0 - CLEARANCE:
                if d < y0:
                    top = min(top, (y0 - d) / 2)
                if b > y1:
                    bottom = min(bottom, (b - y1) / 2)
        for x in (x0 - left, x1 + right):
            for y in (y0 - top, y1 + bottom):
                corners[x, y] = None
        if len(corners) >= limit:
            break
    return list(corners)


def visible_path(
    starts: dict[Point, float], ends: dict[Point, float], obstacles: list[Obstacle], occupied: Occupied,
    *, direct_checked: bool = False, crossing_cost: float = math.inf,
    waypoints: tuple[Point, ...] = (),
) -> list[Point] | None:
    """Search all allowed ports together. Each link must be visible end to end."""
    direct = [min(starts, key=starts.get), min(ends, key=ends.get)]
    terminals = set(starts) | set(ends)
    for _, path in occupied.items:
        terminals.update((path[0], path[-1]))
    limit = 2 * MAX_CORNERS if waypoints else MAX_CORNERS
    corners = [p for p in _corners(direct, obstacles, occupied, limit) if p not in terminals]
    if waypoints:
        corners = list(dict.fromkeys([*corners, *(p for p in waypoints if p not in terminals)]))
    goals = list(ends)
    vertices = goals + corners
    # Every candidate segment lies inside this window. Discard distant objects
    # once, before the quadratic part of the search.
    x0, y0, x1, y1 = bounds([*starts, *vertices])
    obstacles = [o for o in obstacles if o.box[0] < x1 and o.box[2] > x0 and o.box[1] < y1 and o.box[3] > y0]
    remaining = {p: min(math.dist(p, q) + ends[q] for q in goals) for p in [*starts, *corners]}
    remaining.update(ends)
    queue = [(cost + remaining[p], cost, p) for p, cost in starts.items()]
    heapq.heapify(queue)
    best = starts.copy()
    parent: dict[Point, Point] = {}
    settled = set()
    while queue:
        _, cost, point = heapq.heappop(queue)
        if point in settled:
            continue
        settled.add(point)
        if point in ends:
            path = [point]
            while point in parent:
                point = parent[point]
                path.append(point)
            path.reverse()
            return simplify_path(path)
        neighbours = corners if direct_checked and point in starts else vertices
        for other in neighbours:
            if other in settled:
                continue
            # A small bend charge favours a long visible diagonal over many
            # tiny segments tangential to an obstacle.
            new = cost + math.dist(point, other) + (0 if other in ends else 5)
            if new >= best.get(other, math.inf):
                continue
            if next(segment_obstacles((point, other), obstacles), None) is not None:
                continue
            for _, _, overlap in occupied.conflicts([point, other]):
                if overlap:
                    new = math.inf
                    break
                new += crossing_cost
            if new >= best.get(other, math.inf):
                continue
            best[other] = new
            parent[other] = point
            heapq.heappush(queue, (new + remaining[other], new, other))
    return None
