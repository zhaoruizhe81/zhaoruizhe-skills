import unittest
from itertools import combinations

from er.geometry import Obstacle, node_obstacles, path_collision_counts, path_conflicts, relationship_obstacles
from er.model import ERSpec, Edge, Layout, Node, dominant_side, euclidean_path_length
from er.port_solver import route_score
from er.ports import assign_ports
from er.router import edge_key, optimize_relationship_routes, route_all_edges, shortcut_astar_path
from er.score import detour_distance
from er.visibility import Occupied


def diagram(entities, relationships, attributes, links):
    layout = Layout(ERSpec(None, {}, []))
    for name, (x, y) in entities.items():
        layout.nodes[name] = Node(name, name, 'entity', x, y, 104, 48)
    for name, (x, y) in relationships.items():
        layout.nodes[name] = Node(name, name, 'relationship', x, y, 90, 64)
    for name, (owner, x, y) in attributes.items():
        layout.nodes[name] = Node(name, name, 'attribute', x, y, 84, 42, owner=owner)
        layout.edges.append(Edge(owner, name, '', 'attribute-edge'))
    for source, target, label in links:
        a, b = layout.nodes[source], layout.nodes[target]
        layout.edges.append(Edge(source, target, label, 'relationship-edge',
                                 dominant_side(a, b), dominant_side(b, a)))
    return layout


class JointRoutingTests(unittest.TestCase):
    def assert_clear(self, layout):
        obstacles = node_obstacles(layout)
        for edge in layout.edges:
            path = layout.paths[edge_key(edge)]
            self.assertGreaterEqual(len(path), 2)
            self.assertEqual(path_collision_counts(path, obstacles).nodes, 0, path)
            node = layout.nodes[edge.target]
            dx = abs(path[-1][0] - node.x) / (node.width / 2)
            dy = abs(path[-1][1] - node.y) / (node.height / 2)
            if node.kind == 'relationship':
                self.assertAlmostEqual(dx + dy, 1)
            else:
                self.assertAlmostEqual(dx * dx + dy * dy, 1)
        for left, right in combinations(layout.paths.values(), 2):
            self.assertEqual(path_conflicts(left, right), (False, False), (left, right))

    def test_two_roles_never_share_a_stroke(self):
        layout = diagram({'a': (0, 0)}, {'r': (300, 0)}, {}, [('a', 'r', 'manager 1'), ('a', 'r', 'report N')])
        for edge in layout.edges:
            edge.display_label = edge.label.split()[-1]
        route_all_edges(layout)
        self.assert_clear(layout)
        self.assertEqual({label for label, _, _ in layout.edge_labels}, {'1', 'N'})
        self.assertEqual(len({p[0] for p in layout.paths.values()}), 2)
        self.assertEqual(len({p[-1] for p in layout.paths.values()}), 2)
        original = layout.paths.copy()
        layout.edges.reverse()
        route_all_edges(layout)
        self.assertEqual(layout.paths, original)

    def test_crossing_outside_shared_entity_is_repaired(self):
        layout = diagram({'a': (0, 0)}, {'lo': (300, 70), 'hi': (300, -70)}, {},
                         [('a', 'lo', '1'), ('a', 'hi', '1')])
        assign_ports(layout)
        layout.paths = {('a', 'lo', '1'): [(52, -8), (255, 70)],
                        ('a', 'hi', '1'): [(52, 8), (255, -70)]}
        obstacles = {edge_key(e): relationship_obstacles(layout, e) for e in layout.edges}
        optimize_relationship_routes(layout, layout.edges, obstacles)
        self.assert_clear(layout)

    def test_joint_pass_frees_the_channel_for_the_longer_edge(self):
        layout = diagram({'a': (0, 0), 'b': (200, -60)}, {'r': (400, 0), 's': (200, 440)}, {},
                         [('a', 'r', '1'), ('b', 's', '1')])
        route_all_edges(layout)
        self.assert_clear(layout)
        self.assertEqual(len(layout.paths['b', 's', '1']), 2)
        self.assertLess(max(map(detour_distance, layout.paths.values())), 100)

    def test_overlap_has_priority_over_multiple_crossings(self):
        path = [(0, 0), (100, 0)]
        overlap = route_score(path, [], [((0, 0), (50, 0))])
        crossings = route_score(path, [], [((x, -10), (x, 10)) for x in (20, 60)])
        self.assertLess(crossings, overlap)

    def test_relationship_avoids_an_attribute_connector(self):
        layout = diagram({'a': (0, 0), 'b': (160, -100)}, {'r': (320, 0)},
                         {'attr': ('b', 160, 100)}, [('a', 'r', '1')])
        route_all_edges(layout)
        self.assert_clear(layout)
        self.assertEqual(len(layout.paths['b', 'attr', '']), 2)

    def test_crossed_attribute_connectors(self):
        layout = diagram({'a': (0, 0), 'b': (200, 0)}, {},
                         {'x': ('a', 200, 160), 'y': ('b', 0, 160)}, [])
        route_all_edges(layout)
        self.assert_clear(layout)

    def test_aligned_attributes_do_not_hide_the_far_connector(self):
        layout = diagram({'a': (0, 0)}, {}, {'near': ('a', 140, 0), 'far': ('a', 280, 0)}, [])
        route_all_edges(layout)
        self.assert_clear(layout)

    def test_unobstructed_diagonal_keeps_the_cardinal_tip(self):
        layout = diagram({'a': (0, 0)}, {'r': (250, 100)}, {}, [('a', 'r', '1')])
        route_all_edges(layout)
        self.assert_clear(layout)
        path = layout.paths['a', 'r', '1']
        self.assertEqual(len(path), 2)
        self.assertEqual(path[-1], (205, 100))


class GridShortcutTests(unittest.TestCase):
    def setUp(self):
        layout = diagram({'a': (0, 0)}, {'r': (300, 0)}, {}, [('a', 'r', '1')])
        assign_ports(layout)
        self.source = layout.ports['a', 'r', '1', 'a']
        self.target = layout.ports['a', 'r', '1', 'r']
        self.obstacles = node_obstacles(layout)
        self.grid = [self.source.anchor, self.source.outside, (80, 0), (80, 80),
                     (240, 80), (240, 0), self.target.outside, self.target.anchor]

    def test_shortcut_removes_grid_reversals_and_respects_occupied_channel(self):
        self.obstacles.append(Obstacle('territory', (120, -15, 180, 15)))
        blocker = [(135, -45), (135, -16), (165, -16)]
        result = shortcut_astar_path(self.grid, self.source, self.target, self.obstacles, Occupied([blocker]))
        self.assertEqual((result[0], result[-1]), (self.source.anchor, self.target.anchor))
        self.assertLess(euclidean_path_length(result), euclidean_path_length(self.grid))
        self.assertNotIn(self.source.outside, result)
        self.assertNotIn(self.target.outside, result)
        self.assertFalse(any(path_collision_counts(result, self.obstacles)))
        self.assertEqual(path_conflicts(result, blocker), (False, False))

    def test_existing_crossing_cannot_turn_into_overlap(self):
        blocker = [(100, 100), (100, 0), (200, 0)]
        self.assertEqual(path_conflicts(self.grid, blocker), (True, False))
        result = shortcut_astar_path(self.grid, self.source, self.target, self.obstacles, Occupied([blocker]))
        self.assertFalse(path_conflicts(result, blocker)[1])
