"""Constrained layout of the entity–relationship incidence graph.

The spring embedding supplies several orders around the high degree nodes.
The relaxation below keeps diamonds as vertices, with a separate spring per
participant. All coordinates, gaps and boundary offsets are in SVG units.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations, islice

from .geometry import Point, segment_conflict
from .model import ERSpec, entity_size, relationship_size
from .spring import spring_candidates
from .topology import bridge_chain, entity_adjacency


@dataclass(frozen=True)
class Link:
    source: int
    target: int
    side: str | None


@dataclass(frozen=True)
class Placement:
    entities: dict[str, Point]
    diamonds: dict[str, Point]


NORMALS = {"top": (0, -1), "bottom": (0, 1), "left": (-1, 0), "right": (1, 0)}


def port(dx: float, dy: float, size: Point, side: str | None = None) -> Point:
    if side is None:
        if abs(dx) >= abs(dy):
            side = "right" if dx >= 0 else "left"
        else:
            side = "bottom" if dy >= 0 else "top"
    nx, ny = NORMALS[side]
    return nx * size[0] / 2, ny * size[1] / 2


class IncidenceGraph:
    def __init__(self, spec: ERSpec, radii: dict[str, float]):
        self.entities = list(spec.entities)
        self.relations = [rel.id for rel in spec.relationships]
        self.count = len(self.entities)
        self.sizes = [entity_size(e.label) for e in spec.entities.values()]
        self.sizes.extend(relationship_size(r.label) for r in spec.relationships)
        self.radii = [radii[key] for key in self.entities]
        self.radii.extend(math.hypot(w, h) / 2 + 8 for w, h in self.sizes[self.count:])
        self.links = []
        self.groups = []
        self.offsets = []
        indices = {key: i for i, key in enumerate(self.entities)}
        for j, rel in enumerate(spec.relationships, self.count):
            group = tuple(sorted({indices[p.entity] for p in rel.participants}))
            self.groups.append(group)
            self.links.extend(Link(indices[p.entity], j, p.side) for p in rel.participants)
        totals = Counter(self.groups)
        used = Counter()
        for rel, group in zip(spec.relationships, self.groups):
            lane = used[group] - (totals[group] - 1) / 2
            used[group] += 1
            nx, ny = NORMALS.get(rel.layout.side, (0, 0))
            self.offsets.append((lane * 144, nx * 72, ny * 72))
        # Only a participant's own diamond may enter its reserved margin.
        self.separations = []
        for i, j in combinations(range(len(self.sizes)), 2):
            gap = self.radii[i] + self.radii[j] + 5
            if i < self.count <= j and i in self.groups[j - self.count]:
                gap = max(135, 0.66 * self.radii[i]) + self.radii[j]
            self.separations.append((i, j, gap))

    def center(self, points: list[Point], k: int) -> Point:
        group = self.groups[k]
        x = sum(points[i][0] for i in group) / len(group)
        y = sum(points[i][1] for i in group) / len(group)
        lane, ox, oy = self.offsets[k]
        if len(group) == 1:
            # A self-relationship has no second entity to define a normal.
            return x + lane + ox, y + (self.radii[group[0]] if oy > 0 else -self.radii[group[0]])
        a, b = (points[i] for i in group[:2])
        scale = lane / max(1, math.dist(a, b))
        return x + ox - scale * (b[1] - a[1]), y + oy + scale * (b[0] - a[0])

    def project(self, points: list[Point]) -> float:
        largest = 0.0
        for i, j, gap in self.separations:
            x, y = points[i]
            u, v = points[j]
            dx, dy = u - x, v - y
            if abs(dx) >= gap or abs(dy) >= gap:
                continue
            distance = math.hypot(dx, dy)
            if distance >= gap:
                continue
            largest = max(largest, gap - distance)
            if distance < 1e-8:
                dx, dy, distance = 1, 0, 1
            scale = (gap - distance) / distance
            # A diamond yields more than an entire entity with its attributes.
            share = 0.12 if i < self.count <= j else 0.5
            points[i] = x - dx * scale * share, y - dy * scale * share
            points[j] = u + dx * scale * (1 - share), v + dy * scale * (1 - share)
        return largest

    def relax(self, seed: dict[str, Point], steps: int) -> Placement:
        points = [seed[key] for key in self.entities]
        points.extend(self.center(points, k) for k in range(len(self.groups)))
        for _ in range(steps):
            forces = [[0., 0., 0] for _ in points]
            for link in self.links:
                i, j = link.source, link.target
                dx, dy = points[j][0] - points[i][0], points[j][1] - points[i][1]
                ax, ay = port(dx, dy, self.sizes[i], link.side)
                bx, by = port(-dx, -dy, self.sizes[j])
                # Stress is evaluated between virtual boundary ports. Penalise a
                # hinted port facing away, and softly snap near-axis segments.
                sx, sy = dx + bx - ax, dy + by - ay
                tension = 0.22 * (1 - max(105, self.radii[i] - 65) / max(1, math.hypot(sx, sy)))
                fx, fy = sx * tension, sy * tension
                if link.side and ax * dx + ay * dy < 0:
                    fx, fy = fx - ax, fy - ay
                fx += dx * 0.25 if abs(dx) < 42 else 0
                fy += dy * 0.25 if abs(dy) < 42 else 0
                for index, sign in ((i, 1), (j, -1)):
                    forces[index][0] += sign * fx
                    forces[index][1] += sign * fy
                    forces[index][2] += 1
            for i, (fx, fy, degree) in enumerate(forces):
                x, y = points[i]
                points[i] = x + fx / max(degree, 1), y + fy / max(degree, 1)
            for k, group in enumerate(self.groups):
                j = self.count + k
                x, y = points[j]
                u, v = self.center(points, k)
                pull = 0.48 if len(group) == 2 else 0.17
                points[j] = x + (u - x) * pull, y + (v - y) * pull
            self.project(points)
        for _ in range(36):
            if self.project(points) < 0.2:
                break
        return Placement(dict(zip(self.entities, points)), dict(zip(self.relations, points[self.count:])))

    def estimate(self, placement: Placement) -> tuple:
        points = [*placement.entities.values(), *placement.diamonds.values()]
        lines = [(points[e.source], points[e.target]) for e in self.links]
        conflicts = sum(bool(segment_conflict(a, b)) for a, b in combinations(lines, 2))
        lengths = [math.dist(a, b) for a, b in lines]
        return conflicts, sum(lengths) + 3 * max(lengths, default=0)


def block_seed(adjacency: dict[str, set[str]], radii: dict[str, float]) -> dict[str, Point]:
    """Put the rim of each cycle or wheel on a circle and expose its bridges."""
    points = {}
    cursor = 0.0
    for block, incoming, outgoing in bridge_chain(adjacency):
        terminals = {incoming, outgoing}
        hubs = [v for v in block - terminals if len(adjacency[v] & block) == len(block) - 1]
        hub = min(hubs, key=lambda v: (radii[v], v)) if hubs and len(block) > 3 else None
        rim = block - {hub}
        if any(len(adjacency[v] & rim) != 2 for v in rim):
            return {}
        order = [incoming or outgoing]
        while len(order) < len(rim):
            neighbours = (adjacency[order[-1]] & rim) - set(order)
            if not neighbours:
                return {}
            order.append(min(neighbours))
        angle = 2 * math.pi / len(rim)
        if incoming == outgoing:
            start = -math.pi / 2
        elif incoming and outgoing:
            start = 1.5 * math.pi - angle * order.index(outgoing) / 2
        else:
            start = math.pi if incoming else 0.0
        size = max(radii[v] for v in block)
        radius = size * max(2.65 if hub else 0, 1.15 / math.sin(angle / 2))
        center = cursor + radius + size * 1.25
        if hub:
            points[hub] = center, 0.0
        for i, key in enumerate(order):
            theta = start + i * angle
            points[key] = center + radius * math.cos(theta), radius * math.sin(theta)
        cursor = center + radius + size * 1.25
    return points


def joint_candidates(spec: ERSpec, radii: dict[str, float], initial: dict[str, Point]) -> Iterator[Placement]:
    if not spec.relationships:
        return
    size = len(spec.entities) + len(spec.relationships)
    trials = max(1, min(14, 60000 // (size * size)))
    graph = IncidenceGraph(spec, radii)
    adjacency = entity_adjacency(spec)
    blocks = block_seed(adjacency, radii)
    if blocks:
        yield graph.relax(blocks, 0)
        yield graph.relax(blocks, 4)
    seeds = spring_candidates(adjacency, radii, spec.layout.target_aspect)
    starts = [initial, *islice(seeds, trials - 1)]
    # Keep both the initial ordering and a more compact equilibrium. They
    # often disagree on whether a crowded hub has room for one more port.
    candidates = [graph.relax(seed, steps) for seed in starts for steps in (4, 38)]
    yield from sorted(candidates, key=graph.estimate)
