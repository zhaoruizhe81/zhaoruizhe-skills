import unittest

from er.geometry import crossing_count, path_collision_counts, relationship_obstacles
from er.model import Edge, ERSpec, Layout, Node, dominant_side, manhattan_path_length, path_segments, turn_count
from er.router import route_all_edges
from er.score import detour_distance, detour_penalty, detour_ratio
from er.stats import route_stats


def threshold_layout(pad_count):
    layout = Layout(ERSpec(None, {}, []))
    pairs = [
        ((800, 500), (200, 200)),
        ((400, 900), (400, 0)),
        ((0, 100), (800, 600)),
        ((600, 900), (300, 200)),
        ((100, 800), (700, 800)),
    ]
    pairs.extend(((2000 + 300 * index, 0), (2200 + 300 * index, 0)) for index in range(pad_count))
    for index, (source_position, target_position) in enumerate(pairs):
        source_id, target_id = f"s{index}", f"t{index}"
        source = Node(source_id, source_id, "entity", *source_position, 104, 48)
        target = Node(target_id, target_id, "relationship", *target_position, 90, 64)
        layout.nodes[source.id] = source
        layout.nodes[target.id] = target
        layout.edges.append(Edge(
            source.id, target.id, "1", "relationship-edge",
            dominant_side(source, target), dominant_side(target, source),
        ))
    return layout


class RoutingTests(unittest.TestCase):
    def test_relationship_avoids_its_participants_attribute(self):
        layout = Layout(ERSpec(None, {}, []))
        layout.nodes = {
            "order": Node("order", "Order", "entity", 0, 0, 104, 48),
            "rel:generates": Node("rel:generates", "Generates", "relationship", 300, 0, 90, 64),
            "attr:created_at": Node("attr:created_at", "Created at", "attribute", 120, 0, 84, 42, owner="order"),
        }
        edge = Edge("order", "rel:generates", "1", "relationship-edge", "right", "left")
        layout.edges.append(edge)
        key = (edge.source, edge.target, edge.label)
        blocked = [(52, 0), (255, 0)]
        layout.paths[key] = blocked
        self.assertEqual(route_stats(layout)["relationship_attribute_hits"], 1)

        route_all_edges(layout)
        obstacles = relationship_obstacles(layout, edge)
        self.assertEqual(path_collision_counts(layout.paths[key], obstacles).attributes, 0)
        self.assertEqual(route_stats(layout)["relationship_attribute_hits"], 0)

    def test_remote_edge_does_not_make_existing_route_longer(self):
        before, after = threshold_layout(27), threshold_layout(28)
        self.assertEqual((len(before.edges), len(after.edges)), (32, 33))
        route_all_edges(before)
        route_all_edges(after)
        key = ("s3", "t3", "1")
        original, updated = before.paths[key], after.paths[key]
        self.assertLessEqual(manhattan_path_length(updated), manhattan_path_length(original) + 1e-6)
        self.assertLessEqual(turn_count(updated), turn_count(original))
        for index, edge in enumerate(before.edges):
            key = (edge.source, edge.target, edge.label)
            old_hits = path_collision_counts(before.paths[key], relationship_obstacles(before, edge))
            new_hits = path_collision_counts(after.paths[key], relationship_obstacles(after, edge))
            self.assertLessEqual(new_hits.nodes, old_hits.nodes)
            self.assertLessEqual(new_hits.territories, old_hits.territories)
            for other in before.edges[index + 1:]:
                other_key = (other.source, other.target, other.label)
                self.assertLessEqual(
                    crossing_count(after.paths[key], path_segments(after.paths[other_key])),
                    crossing_count(before.paths[key], path_segments(before.paths[other_key])),
                )

    def test_detour_impact_considers_absolute_distance(self):
        short = [(0, 0), (0, 4), (1, 4), (1, 0)]
        long = [(0, 0), (0, 60), (100, 60), (100, 0)]
        self.assertEqual(detour_distance(long), 120)
        self.assertGreater(detour_ratio(short), detour_ratio(long))
        self.assertLess(detour_penalty(short), detour_penalty(long))
        self.assertEqual(detour_penalty([(0, 0), (3, 4)]), 0)
