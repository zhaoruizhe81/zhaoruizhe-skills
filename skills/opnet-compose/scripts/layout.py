"""Deterministic graph layout in subnet coordinates, with fixed anchors."""

import math


def crowded(name, a, other, b):
    return (
        abs(a[0] - b[0]) < max(4, (len(name) + len(other)) * 0.19 + 1)
        and abs(a[1] - b[1]) < 3
    )


def place_free(points, anchors):
    placed = dict(anchors)
    for k, (x, y) in points.items():
        if k in anchors:
            continue
        # Leave pinned nodes in place. Try the nearest free row on either side.
        for step in range(2 * len(points) + 1):
            pos = [x, y + 4 * ((step + 1) // 2) * (-1 if step % 2 else 1)]
            if not any(crowded(k, pos, j, b) for j, b in placed.items()):
                placed[k] = points[k] = pos
                break


def score(points, edges):
    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    pairs = list(points.items())
    overlap = cross = through = 0
    length = 0
    lines = []
    for i, (name, a) in enumerate(pairs):
        for other, b in pairs[:i]:
            if crowded(name, a, other, b):
                overlap += 1
    for u, v in edges:
        a, b = points[u], points[v]
        d = math.hypot(a[0] - b[0], a[1] - b[1])
        length += d
        for name, c in pairs:
            if name in (u, v):
                continue
            dot = (c[0] - a[0]) * (b[0] - a[0]) + (c[1] - a[1]) * (b[1] - a[1])
            if 0 < dot < d * d and abs(side(a, b, c)) < 1.35 * d:
                through += 1
        for c, e in lines:
            if (
                side(a, b, c) * side(a, b, e) < -1e-8
                and side(c, e, a) * side(c, e, b) < -1e-8
            ):
                cross += 1
        lines.append((a, b))
    return {
        "overlaps": overlap,
        "crossings": cross,
        "obstructions": through,
        "length": round(length, 3),
        "score": round(overlap * 1e7 + through * 1e5 + cross * 1e3 + length, 3),
    }


def arrange(nodes, edges, mode="auto"):
    ids = [x["id"] for x in nodes]
    anchors = {x["id"]: x["at"] for x in nodes if "at" in x}
    adj = {k: [] for k in ids}
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    root = max(ids, key=lambda k: len(adj[k]))
    levels = []
    seen = set()
    for start in [root, *ids]:
        queue = [start] if start not in seen else []
        while queue:
            levels.append(queue)
            seen.update(queue)
            queue = list(
                dict.fromkeys(w for k in queue for w in adj[k] if w not in seen)
            )
    order = [v for level in levels for v in level]

    def layers(groups):
        return {
            k: [(i - (len(groups) - 1) / 2) * 11, (j - (len(g) - 1) / 2) * 8]
            for i, g in enumerate(groups)
            for j, k in enumerate(g)
        }

    def ring(names):
        r = max(9, 2 * len(names))
        return {
            k: [
                round(r * fn(2 * math.pi * i / len(names)), 5)
                for fn in (math.cos, math.sin)
            ]
            for i, k in enumerate(names)
        }

    w = math.ceil(math.sqrt(len(order)))
    candidates = {
        "layered": layers(levels),
        "ring": ring(ids),
        "radial": {root: [0, 0], **ring([k for k in ids if k != root])},
        "grid": layers([order[i : i + w] for i in range(0, len(order), w)]),
    }
    best = None
    for method, pts in candidates.items():
        if mode not in ("auto", method):
            continue
        pts.update(anchors)
        place_free(pts, anchors)
        metric = score(pts, edges)
        if best is None or metric["score"] < best[1]["score"]:
            best = pts, dict(metric, method=method)
    pts, metric = best
    if mode == "auto" and metric["score"] >= 1000:
        free = [v for v in ids if v not in anchors]
        for i, a in enumerate(free[:12]):
            for b in free[i + 1 : i + 10]:
                pts[a], pts[b] = pts[b], pts[a]
                trial = score(pts, edges)
                if trial["score"] < metric["score"]:
                    metric = dict(trial, method=metric["method"])
                else:
                    pts[a], pts[b] = pts[b], pts[a]
    return pts, metric
