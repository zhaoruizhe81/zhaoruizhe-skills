import unittest

from usecase_diagram.geometry import boundary_heading_box
from usecase_diagram.model import (
    ActorNode, BoundaryNode, Diagram, Edge, EdgeType, LayoutConfig, LayoutMode, Point,
    RouteMode, UseCaseNode,
)
from usecase_diagram.router import RouteOptions, route_edge, route_edges, route_usecase_collisions
from usecase_diagram.typography import display_label


COMPLEX = LayoutConfig(mode=LayoutMode.COMPLEX)


class RouterTests(unittest.TestCase):
    def assertOrthogonal(self, points):
        self.assertGreaterEqual(len(points), 2)
        for a, b in zip(points, points[1:]):
            self.assertNotEqual(a, b)
            self.assertTrue(a.x == b.x or a.y == b.y, points)

    def test_tight_vertical_gap_at_either_end(self):
        nodes = {i: UseCaseNode(i, i, 50, y) for i, y in zip('abc', (30, 92, 220))}
        for source, target in [('a', 'c'), ('c', 'a')]:
            with self.subTest(source=source):
                edge = Edge(source, target, route=RouteMode.ORTHOGONAL)
                points = route_edges(Diagram(nodes, [edge]))[0].points
                self.assertOrthogonal(points)
                self.assertGreater(len(points), 2)
                self.assertEqual(route_usecase_collisions(edge, points, nodes, padding=0), [])

    def test_complex_default_avoids_tall_usecase(self):
        nodes = {
            'user': ActorNode('user', 'User', 104, 138),
            'near': UseCaseNode('near', 'Near', 244, 126, height=120),
            'far': UseCaseNode('far', 'Far', 460, 126, height=120),
        }
        edges = [Edge('user', 'near'), Edge('user', 'far')]
        near, far = route_edges(Diagram(nodes, edges, layout=COMPLEX))
        self.assertEqual(len(near.points), 2)
        self.assertNotEqual(near.points[0], far.points[0])
        self.assertGreater(len(far.points), 2)
        self.assertOrthogonal(far.points)
        self.assertEqual(route_usecase_collisions(far.edge, far.points, nodes), [])

    def test_actor_blocks_default_but_not_explicit_straight_or_simple(self):
        actor = ActorNode('actor', 'Actor', 200, 0)
        nodes = {'a': UseCaseNode('a', 'A', 0, 22), 'b': UseCaseNode('b', 'B', 350, 22), 'actor': actor}
        edge = Edge('a', 'b')
        diagram = Diagram(nodes, [edge])
        self.assertEqual(route_edges(diagram)[0].points, [Point(120, 48), Point(350, 48)])
        diagram.layout = COMPLEX
        points = route_edges(diagram)[0].points
        self.assertOrthogonal(points)
        self.assertFalse(any(actor.bbox().intersects_segment(a, b) for a, b in zip(points, points[1:])))
        edge.route = RouteMode.STRAIGHT
        self.assertEqual(len(route_edges(diagram)[0].points), 2)
        self.assertEqual(len(route_edge(edge, nodes, auto_route=True)), 2)

    def test_only_boundary_heading_blocks_through_routes(self):
        frame = BoundaryNode('frame', 'Maintenance System', 200, 50, 650, 300)
        heading = boundary_heading_box(frame)
        for mode in (None, RouteMode.ORTHOGONAL):
            with self.subTest(mode=mode):
                y = heading.center.y - 26
                nodes = {
                    'a': UseCaseNode('a', 'A', 30, y),
                    'b': UseCaseNode('b', 'B', 640, y),
                    'frame': frame,
                }
                edge = Edge('a', 'b', route=mode)
                diagram = Diagram(nodes, [edge], layout=COMPLEX)
                path = route_edges(diagram)[0].points
                self.assertFalse(any(heading.intersects_segment(a, b) for a, b in zip(path, path[1:])))
                if mode is RouteMode.ORTHOGONAL:
                    self.assertOrthogonal(path)
                nodes['a'].y = nodes['b'].y = heading.bottom + 80
                path = route_edges(diagram)[0].points
                self.assertEqual(len(path), 2)
                self.assertTrue(frame.bbox().intersects_segment(*path))

    def test_orthogonal_fan_uses_nested_bends(self):
        nodes = {'a': ActorNode('a', 'A', 0, 0)}
        edges = []
        for i in range(5):
            nodes[str(i)] = UseCaseNode(str(i), str(i), 300, 70 * i)
            edges.append(Edge('a', str(i), route=RouteMode.ORTHOGONAL))
        routes = route_edges(Diagram(nodes, edges, layout=COMPLEX))
        for route in routes:
            self.assertOrthogonal(route.points)
        turns = [r.points[1].x for r in routes]
        self.assertEqual(turns, sorted(set(turns), reverse=True))

    def test_simple_opt_in_avoids_obstacles_without_changing_layout(self):
        nodes = {i: UseCaseNode(i, i, 50, y) for i, y in zip('abc', (30, 92, 220))}
        diagram = Diagram(nodes, [Edge('a', 'c')])
        default = route_edges(diagram)
        self.assertEqual(len(default[0].points), 2)
        route = route_edges(diagram, RouteOptions(optimize=True))[0]
        self.assertOrthogonal(route.points)
        self.assertEqual(route_usecase_collisions(route.edge, route.points, nodes), [])
        self.assertEqual(route_edges(diagram), default)
        self.assertEqual(diagram.layout.mode, LayoutMode.SIMPLE)
        diagram.edges[0].route = RouteMode.STRAIGHT
        self.assertEqual(len(route_edges(diagram, RouteOptions(optimize=True))[0].points), 2)

    def test_simple_opt_in_keeps_fan_above_wrapped_actor_label(self):
        actor = ActorNode('a', 'Library administration and circulation department\nSupervisor', 0, 200)
        nodes = {'a': actor}
        edges = []
        for i in range(8):
            nodes[str(i)] = UseCaseNode(str(i), str(i), 450, 80 * i)
            edges.append(Edge('a', str(i)))
        lines = len(display_label(actor).splitlines())
        self.assertGreater(lines, 2)
        routes = route_edges(Diagram(nodes, edges), RouteOptions(optimize=True))
        ys = [route.points[0].y for route in routes]
        self.assertEqual(ys, sorted(set(ys)))
        self.assertLessEqual(max(ys), actor.bbox().bottom - 28 - 16 * (lines - 1))

    def test_detail_detour_leaves_side_free_for_include_and_extend(self):
        nodes = {
            'actor': ActorNode('actor', 'User', 56, 201),
            'main': UseCaseNode('main', 'Main', 300, 228, width=187),
            'detail': UseCaseNode('detail', 'Detail', 620, 228, width=170),
        }
        box = nodes['detail'].bbox()
        for kind, mode in [(EdgeType.INCLUDE, None), (EdgeType.EXTEND, RouteMode.ORTHOGONAL)]:
            detour = Edge('actor', 'detail', route=mode)
            relation = Edge('main', 'detail', type=kind, route=RouteMode.STRAIGHT)
            for edges in ([detour, relation], [relation, detour]):
                with self.subTest(kind=kind, first=edges[0].source):
                    routes = route_edges(Diagram(nodes, edges), RouteOptions(optimize=True))
                    self.assertEqual([r.edge for r in routes], edges)
                    by_source = {r.edge.source: r.points for r in routes}
                    actor, main = by_source['actor'], by_source['main']
                    self.assertEqual(len(main), 2)
                    self.assertEqual(main[-1], box.center.shifted(-box.width / 2))
                    self.assertOrthogonal(actor)
                    self.assertIn(actor[-1].y, (box.top, box.bottom))
                    self.assertEqual(actor[-2].x, actor[-1].x)
                    self.assertEqual(route_usecase_collisions(detour, actor, nodes), [])

    def test_close_straight_connections_use_distinct_ellipse_ports(self):
        nodes = {
            'a': ActorNode('a', 'A', 0, 150),
            'b': ActorNode('b', 'B', 0, 270),
            'login': UseCaseNode('login', 'Login', 1200, 240),
        }
        edges = [Edge('a', 'login'), Edge('login', 'b', route=RouteMode.STRAIGHT)]
        first, second = route_edges(Diagram(nodes, edges, layout=COMPLEX))
        self.assertEqual(len(first.points), 2)
        self.assertEqual(len(second.points), 2)
        a, b = first.points[-1], second.points[0]
        self.assertGreater((a.x - b.x) ** 2 + (a.y - b.y) ** 2, 9 ** 2)

    def test_actor_ports_follow_targets_on_both_sides_in_either_direction(self):
        actor = ActorNode('a', 'Actor', 330, 200)
        nodes = {'a': actor}
        edges = []
        for x in [0, 600]:
            for index in [4, 1, 3, 0, 2]:
                name = f'{x}_{index}'
                nodes[name] = UseCaseNode(name, name, x, index * 110)
                edges.append(Edge('a', name) if index % 2 else Edge(name, 'a'))
        diagram = Diagram(nodes, edges, layout=COMPLEX)
        routes = route_edges(diagram)
        self.assertEqual([r.edge for r in routes], edges)
        for side in [actor.bbox().left, actor.bbox().right]:
            ys = []
            for route in routes:
                point = route.points[0] if route.edge.source == 'a' else route.points[-1]
                if point.x == side:
                    ys.append(point.y)
            ordered = [ys[i] for i in (3, 1, 4, 2, 0)]
            self.assertEqual(ordered, sorted(set(ordered)))
            self.assertGreater(ordered[0], actor.bbox().top)
            self.assertLessEqual(ordered[-1], actor.bbox().bottom - 28)

    def test_parallel_and_reverse_edges_remain_on_ellipse(self):
        nodes = {'a': UseCaseNode('a', 'A', 0, 0), 'b': UseCaseNode('b', 'B', 300, 0)}
        for mode in (None, RouteMode.ORTHOGONAL):
            edges = [Edge(a, b, route=mode) for a, b in [('a', 'b'), ('b', 'a'), ('a', 'b')]]
            routes = route_edges(Diagram(nodes, edges, layout=COMPLEX))
            self.assertEqual(len({r.points[0].y for r in routes}), 3)
            for route in routes:
                self.assertEqual(len(route.points), 2)
                self.assertAlmostEqual(route.points[0].y, route.points[-1].y)
                for point, key in zip(route.points, (route.edge.source, route.edge.target)):
                    box = nodes[key].bbox()
                    self.assertAlmostEqual(((point.x - box.center.x) / 60) ** 2 + ((point.y - box.center.y) / 26) ** 2, 1)

    def test_self_loop_and_touching_nodes_do_not_collapse(self):
        nodes = {'a': UseCaseNode('a', 'A', 0, 0), 'b': UseCaseNode('b', 'B', 120, 0)}
        for target in ('a', 'b'):
            points = route_edge(Edge('a', target, route=RouteMode.ORTHOGONAL), nodes)
            self.assertOrthogonal(points)
            self.assertGreater(len(points), 2)
            self.assertNotEqual(points[0], points[-1])
