import unittest

from usecase_diagram.geometry import boundary_heading_box
from usecase_diagram.layout import LayoutOptions, layout_diagram
from usecase_diagram.model import Rect, load_diagram
from usecase_diagram.typography import text_width


class SystemLayoutTests(unittest.TestCase):
    def assert_inside(self, child, frame):
        self.assertGreaterEqual(child.left, frame.left)
        self.assertGreaterEqual(child.top, frame.top)
        self.assertLessEqual(child.right, frame.right)
        self.assertLessEqual(child.bottom, frame.bottom)

    def test_right_actor_clears_both_systems(self):
        data = {
            "layout": {"mode": "complex"},
            "boundaries": [{"id": "A"}, {"id": "B"}],
            "usecases": [{"id": "a", "boundary": "A"}, {"id": "b", "boundary": "B"}],
            "actors": [{"id": "r", "side": "right"}],
            "edges": [{"source": "r", "target": "b"}],
        }
        diagram = layout_diagram(load_diagram(data))
        a, b, r, first, second = (diagram.node(key).bbox() for key in "abrAB")
        self.assert_inside(a, first)
        self.assert_inside(b, second)
        self.assertLess(first.right, second.left)
        self.assertGreater(r.left, second.right)
        self.assertEqual(r.center.y, b.center.y)

    def test_interleaved_groups_and_cross_system_include(self):
        for mode in ("simple", "complex"):
            with self.subTest(mode=mode):
                diagram = layout_diagram(load_diagram({
                    "layout": {"mode": mode},
                    "boundaries": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
                    "usecases": [
                        {"id": "a", "boundary": "A"}, {"id": "b", "boundary": "B"},
                        {"id": "c", "boundary": "A"}, {"id": "d", "boundary": "B"},
                        {"id": "free"},
                    ],
                    "edges": [{"source": "a", "target": "b", "type": "include"}],
                    "actors": [{"id": "l", "side": "left"}, {"id": "r", "side": "right"}],
                }))
                boxes = {key: node.bbox() for key, node in diagram.nodes.items()}
                for child, frame in (("a", "A"), ("b", "B"), ("c", "A"), ("d", "B")):
                    self.assert_inside(boxes[child], boxes[frame])
                for left, right in zip(("l", "A", "B", "C", "free"), ("A", "B", "C", "free", "r")):
                    self.assertLess(boxes[left].right, boxes[right].left)

    def test_fixed_group_declared_last_reserves_space(self):
        for mode in ("simple", "complex"):
            with self.subTest(mode=mode):
                data = {
                    "layout": {"mode": mode},
                    "boundaries": [
                        {"id": "A"},
                        {"id": "B", "x": 180, "y": 400, "width": 480, "height": 320},
                    ],
                    "usecases": [{"id": "a", "boundary": "A"}, {"id": "b", "boundary": "B"}],
                    "actors": [{"id": "l", "side": "left"}, {"id": "r", "side": "right"}],
                }
                diagram = layout_diagram(load_diagram(data))
                a, b, l, r, first, second = (diagram.node(key).bbox() for key in "ablrAB")
                self.assertEqual(second, Rect(180, 400, 480, 320))
                self.assert_inside(b, second)
                self.assert_inside(a, first)
                self.assertLess(l.right, second.left)
                self.assertLess(second.right, first.left)
                self.assertLess(first.right, r.left)
                self.assertEqual(l.center.y, (first.top + second.bottom) / 2)

    def test_detail_stack_stays_below_explicit_frame_top(self):
        diagram = layout_diagram(load_diagram({
            "boundaries": [{"id": "A", "y": 200}, {"id": "B"}],
            "usecases": [{"id": key, "boundary": "A"} for key in "abcd"],
            "edges": [{"source": "a", "target": key, "type": "include"} for key in "bcd"],
        }))
        first = diagram.node("A").bbox()
        self.assertEqual(first.top, 200)
        for key in "abcd":
            self.assert_inside(diagram.node(key).bbox(), first)
        self.assertLess(first.right, diagram.node("B").bbox().left)

    def test_single_boundary_preserves_legacy_coordinates(self):
        data = {
            "boundaries": [{"id": "A"}],
            "usecases": [{"id": key, "width": 120, "height": 52} for key in "ab"],
            "actors": [{"id": "l", "width": 72, "height": 96}],
            "edges": [{"source": "l", "target": "a"}, {"source": "a", "target": "b", "type": "include"}],
        }
        default = layout_diagram(load_diagram(data))
        self.assertEqual(default.node("A").bbox(), Rect(258, 22, 524, 136))
        self.assertEqual(default.node("l").bbox(), Rect(56, 42, 72, 96))
        fixed = layout_diagram(load_diagram(dict(data, boundaries=[{"id": "A", "y": 0}])))
        self.assertEqual(fixed.node("a").bbox(), default.node("a").bbox())
        self.assertEqual(fixed.node("b").bbox(), default.node("b").bbox())
        complex_diagram = layout_diagram(load_diagram(dict(data, layout={"mode": "complex"})))
        self.assertEqual(complex_diagram.node("A").bbox(), Rect(188, 98, 448, 176))
        self.assertEqual(complex_diagram.node("l").bbox(), Rect(48, 138, 72, 96))

    def test_boundary_fits_longest_title_line_and_respects_fixed_width(self):
        title = "Wide system title " * 6
        for mode in ("simple", "complex"):
            for label in (title, "Small\n" + title + "\nLast"):
                with self.subTest(mode=mode, label=label):
                    diagram = layout_diagram(load_diagram({
                        "layout": {"mode": mode},
                        "boundaries": [{"id": "A", "label": label}, {"id": "B", "label": label, "width": 300}],
                        "usecases": [{"id": "a", "boundary": "A"}, {"id": "b", "boundary": "B"}],
                    }))
                    first, second = (diagram.node(key).bbox() for key in "AB")
                    self.assertAlmostEqual(first.width, text_width(title) + 36)
                    self.assertLess(first.right, second.left)
                    self.assertEqual(second.width, 300)

    def test_multiline_headings_clear_all_rows_in_each_system(self):
        for mode in ("simple", "complex"):
            for frames in ("A", "AB"):
                with self.subTest(mode=mode, frames=frames):
                    diagram = layout_diagram(load_diagram({
                        "layout": {"mode": mode},
                        "boundaries": [
                            {"id": "A", "label": "One\nTwo\nThree"},
                            {"id": "B", "label": "One\nTwo\nThree\nFour"},
                        ][:len(frames)],
                        "usecases": [
                            {"id": frame + suffix, "boundary": frame}
                            for frame in frames for suffix in "abc"
                        ],
                        "edges": [
                            {"source": "Aa", "target": "A" + suffix, "type": "include"}
                            for suffix in "bc"
                        ],
                    }))
                    for frame in frames:
                        boundary = diagram.node(frame)
                        heading = boundary_heading_box(boundary)
                        for suffix in "abc":
                            child = diagram.node(frame + suffix).bbox()
                            self.assert_inside(child, boundary.bbox())
                            self.assertGreaterEqual(child.top - heading.bottom, 12)

    def test_fixed_frame_top_reserves_heading_without_moving_pinned_children(self):
        for mode in ("simple", "complex"):
            for count in (1, 2):
                with self.subTest(mode=mode, count=count):
                    diagram = layout_diagram(load_diagram({
                        "layout": {"mode": mode},
                        "boundaries": [
                            {"id": "A", "label": "One\nTwo\nThree", "y": 200, "height": 240},
                            {"id": "B"},
                        ][:count],
                        "usecases": [
                            {"id": "a", "boundary": "A"},
                            {"id": "b", "boundary": "A", "x": 380, "y": 370},
                        ],
                    }))
                    frame = diagram.node("A").bbox()
                    self.assertEqual((frame.top, frame.height), (200, 240))
                    self.assertGreaterEqual(diagram.node("a").y, 270)
                    self.assert_inside(diagram.node("a").bbox(), frame)
                    self.assertEqual((diagram.node("b").x, diagram.node("b").y), (380, 370))

    def test_adjacent_detail_groups_follow_source_order_without_overlap(self):
        for order in ("aabb", "bbaa"):
            with self.subTest(order=order):
                edges = [
                    {"source": "a", "target": "c", "type": "include"},
                    {"source": "a", "target": "d", "type": "include"},
                    {"source": "b", "target": "e", "type": "extend"},
                    {"source": "b", "target": "f", "type": "extend"},
                ]
                diagram = layout_diagram(load_diagram({
                    "boundaries": [{"id": "A"}],
                    "usecases": [{"id": key, "boundary": "A"} for key in "abcdef"],
                    "edges": edges if order == "aabb" else edges[2:] + edges[:2],
                }))
                details = [diagram.node(key).bbox() for key in "cdef"]
                for previous, current in zip(details, details[1:]):
                    self.assertGreaterEqual(current.top - previous.bottom, LayoutOptions().detail_vertical_gap)
                for box in details:
                    self.assert_inside(box, diagram.node("A").bbox())


class CrossingTests(unittest.TestCase):
    def test_association_order_is_opt_in_and_bidirectional(self):
        data = {
            "actors": [{"id": "top"}, {"id": "bottom"}],
            "usecases": [{"id": "a"}, {"id": "b"}],
            "edges": [{"source": "bottom", "target": "a"}, {"source": "b", "target": "top"}],
        }

        def crosses(diagram):
            top, bottom, a, b = (diagram.node(key).bbox().center for key in ("top", "bottom", "a", "b"))
            return (top.y - bottom.y) * (b.y - a.y) < 0

        self.assertTrue(crosses(layout_diagram(load_diagram(data))))
        optimized = layout_diagram(load_diagram(data), LayoutOptions(minimize_crossings=True))
        self.assertFalse(crosses(optimized))
        self.assertLess(optimized.node("b").y, optimized.node("a").y)

    def test_fixed_actor_order_and_partial_usecase_coordinates(self):
        for mode in ("simple", "complex"):
            with self.subTest(mode=mode):
                data = {
                    "layout": {"mode": mode},
                    "actors": [
                        {"id": "bottom", "side": "left", "x": -10, "y": 350},
                        {"id": "top", "side": "left", "y": 0},
                    ],
                    "usecases": [{"id": "a", "x": 410}, {"id": "b"}, {"id": "c", "y": 610}],
                    "edges": [
                        {"source": "a", "target": "bottom"}, {"source": "top", "target": "b"},
                        {"source": "top", "target": "c"},
                    ],
                }
                diagram = layout_diagram(load_diagram(data), LayoutOptions(minimize_crossings=True))
                self.assertEqual(diagram.node("bottom").x, -10)
                self.assertEqual(diagram.node("bottom").y, 350)
                self.assertEqual(diagram.node("top").y, 0)
                self.assertEqual(diagram.node("a").x, 410)
                self.assertEqual(diagram.node("c").y, 610)
                self.assertLess(diagram.node("b").y, diagram.node("a").y)

    def test_fixed_usecases_inform_auto_actor_order(self):
        diagram = load_diagram({
            "actors": [{"id": "p"}, {"id": "q"}],
            "usecases": [{"id": "a", "y": 400}, {"id": "b", "y": 60}],
            "edges": [{"source": "p", "target": "a"}, {"source": "q", "target": "b"}],
        })
        layout_diagram(diagram, LayoutOptions(minimize_crossings=True))
        self.assertLess(diagram.node("q").y, diagram.node("p").y)
        self.assertEqual(diagram.node("a").y, 400)
        self.assertEqual(diagram.node("b").y, 60)
