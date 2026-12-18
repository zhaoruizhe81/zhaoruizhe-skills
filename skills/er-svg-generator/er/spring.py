"""Generate alternative entity arrangements for cyclic diagrams."""

import math
import random
from collections.abc import Iterator
from itertools import combinations

from .geometry import segments_intersect


def spring_candidates(
    adjacency: dict[str, set[str]], radii: dict[str, float], aspect: float,
) -> Iterator[dict[str, tuple[float, float]]]:
    ids = list(adjacency)
    # Disconnected components drift apart without a spring between them.
    reached = set()
    pending = ids[:1]
    while pending:
        key = pending.pop()
        if key not in reached:
            reached.add(key)
            pending.extend(adjacency[key] - reached)
    if len(reached) < 2 or len(reached) != len(ids):
        return
    # Bound the quadratic pair and link comparisons before allocating them.
    pair_count = len(ids) * (len(ids) - 1) // 2
    link_count = sum(map(len, adjacency.values())) // 2
    work = 100 * pair_count + link_count * (link_count - 1) // 2
    trials = min(48, 1_500_000 // work)
    if not trials:
        return
    pairs = list(combinations(range(len(ids)), 2))
    links = [(i, j) for i, j in pairs if ids[j] in adjacency[ids[i]]]
    comparisons = [(a, b, c, d) for (a, b), (c, d) in combinations(links, 2)
                   if a != c and a != d and b != c and b != d]
    rng = random.Random(0)
    ranked = []
    for _ in range(trials):
        points = [(rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in ids]
        for step in range(100):
            fx = [0.0] * len(ids)
            fy = [0.0] * len(ids)
            for i, j in pairs:
                dx = points[i][0] - points[j][0]
                dy = points[i][1] - points[j][1]
                force = 1 / max(1e-8, dx * dx + dy * dy)
                if ids[j] in adjacency[ids[i]]:
                    force -= math.hypot(dx, dy)
                fx[i] += dx * force
                fy[i] += dy * force
                fx[j] -= dx * force
                fy[j] -= dy * force
            temperature = 0.24 * (1 - step / 100)
            for i, (x, y) in enumerate(points):
                factor = min(0.1, temperature / max(1e-8, math.hypot(fx[i], fy[i])))
                points[i] = (x + fx[i] * factor, y + fy[i] * factor)

        crossings = sum(segments_intersect((points[a], points[b]), (points[c], points[d]))
                        for a, b, c, d in comparisons)
        # Use typical link spacing. Resolve close pairs locally instead of stretching the whole graph.
        scale = 1.1 * sum(radii[ids[i]] + radii[ids[j]] for i, j in links) / sum(
            math.dist(points[i], points[j]) for i, j in links)
        length = max(math.dist(points[i], points[j]) for i, j in links) * scale
        xs, ys = zip(*points)
        ratio = (max(xs) - min(xs)) / max(1e-8, max(ys) - min(ys))
        if (aspect > 1) != (ratio > 1):
            points = [(y, x) for x, y in points]
            ratio = 1 / max(1e-8, ratio)
        positions = {key: (x * scale, y * scale) for key, (x, y) in zip(ids, points)}
        ranked.append(((crossings, length * (1 + 0.1 * abs(aspect - ratio))), positions))
    for _, positions in sorted(ranked, key=lambda item: item[0]):
        yield positions
