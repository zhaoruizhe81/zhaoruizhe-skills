import json
import unittest
from pathlib import Path

from usecase_diagram import load_diagram
from usecase_diagram.scene import prepare_scene


class SceneTests(unittest.TestCase):
    def test_offscreen_actor_and_title(self):
        data = {"title": "系统图", "layout": {"mode": "complex"},
                "actors": [{"id": "left", "side": "left"}],
                "boundaries": [{"id": "A", "x": 48}],
                "usecases": [{"id": "a", "boundary": "A"}]}
        scene = prepare_scene(load_diagram(data))
        self.assertGreater(scene.diagram.node("left").bbox().left, 0)
        self.assertEqual(scene.title.text, data["title"])
        self.assertEqual(scene.report["clipped_elements"], 0)

    def test_library_labels_clear_and_deterministic(self):
        path = Path(__file__).resolve().parents[1] / "examples/library_complex.json"
        d = load_diagram(json.loads(path.read_text(encoding="utf-8")))
        base = prepare_scene(d)
        best = prepare_scene(d, auto_optimize=True)
        self.assertEqual(best, prepare_scene(d, auto_optimize=True))
        self.assertIsNone(d.node("login").x)
        self.assertEqual(base.report["label_overlaps"], 0)
        self.assertEqual(sum(bool(label) for label in best.labels), 3)
        self.assertEqual(best.report["label_overlaps"], 0)
        self.assertEqual(best.report["edge_node_collisions"], 0)
        self.assertLess(best.report["edge_crossings"], base.report["edge_crossings"])
        self.assertEqual(best.report["layout_score"], 100)
        self.assertEqual([r.edge.id for r in best.routes if len(r.points) != 2], [])

    def test_optimization_respects_requested_bends_and_fixed_blocker(self):
        data = {"layout": {"mode": "complex"},
                "usecases": [{"id": name, "x": x, "y": y} for name, x, y in
                             [("a", 60, 60), ("b", 300, 60), ("c", 540, 60)]],
                "edges": [{"source": "a", "target": "c"}]}
        fixed = prepare_scene(load_diagram(data), auto_optimize=True)
        self.assertEqual(fixed.diagram.node("b").y, 60)
        self.assertGreater(len(fixed.routes[0].points), 2)
        self.assertEqual(fixed.report["edge_node_collisions"], 0)
        data["edges"][0]["route"] = "orthogonal"
        del data["usecases"][1]
        data["usecases"][1]["y"] = 180
        explicit = prepare_scene(load_diagram(data), auto_optimize=True)
        points = explicit.routes[0].points
        self.assertGreater(len(points), 2)
        self.assertTrue(all(a.x == b.x or a.y == b.y for a, b in zip(points, points[1:])))

    def test_multiline_heading_stays_inside_tab_and_above_members(self):
        from usecase_diagram.geometry import boundary_heading_box
        from usecase_diagram.scene import node_text_box
        for mode in ("simple", "complex"):
            d = load_diagram({"layout": {"mode": mode},
                              "boundaries": [{"id": "A", "label": "图书管理\n跨校协作\n审核管理"}],
                              "usecases": [{"id": "a", "boundary": "A"}]})
            scene = prepare_scene(d)
            box = scene.diagram.node("A")
            text = node_text_box(box, scene.diagram)
            self.assertGreaterEqual(text.top, box.y)
            self.assertLessEqual(text.bottom, boundary_heading_box(box).bottom)
            self.assertEqual(scene.report["layout_score"], 100)

    def test_optional_avoidance_in_simple_mode(self):
        data = {"usecases": [{"id": name, "x": x, "y": 60}
                             for name, x in [("a", 60), ("b", 300), ("c", 540)]],
                "edges": [{"source": "a", "target": "c"}]}
        diagram = load_diagram(data)
        self.assertEqual(prepare_scene(diagram).report["edge_node_collisions"], 1)
        self.assertEqual(prepare_scene(diagram, auto_optimize=True).report["edge_node_collisions"], 0)
        data["edges"][0]["route"] = "straight"
        explicit = prepare_scene(load_diagram(data), auto_optimize=True)
        self.assertEqual(len(explicit.routes[0].points), 2)
        self.assertEqual(explicit.report["edge_node_collisions"], 1)

    def test_reordering_reduces_crossings(self):
        diagram = load_diagram({"actors": [{"id": "a"}, {"id": "b"}],
                                "usecases": [{"id": "x"}, {"id": "y"}],
                                "edges": [{"source": "a", "target": "y"},
                                          {"source": "b", "target": "x"}]})
        self.assertEqual(prepare_scene(diagram).report["edge_crossings"], 1)
        self.assertEqual(prepare_scene(diagram, auto_optimize=True).report["edge_crossings"], 0)

    def test_score_detects_crossing_and_preserves_explicit_positions(self):
        nodes = [{"id": name, "x": x, "y": y} for name, x, y in
                 [("a", 60, 60), ("b", 460, 280), ("c", 60, 280), ("d", 460, 60)]]
        edges = [{"source": "a", "target": "b"}, {"source": "c", "target": "d"}]
        scene = prepare_scene(load_diagram({"usecases": nodes, "edges": edges}), auto_optimize=True)
        self.assertEqual(scene.report["edge_crossings"], 1)
        self.assertLess(scene.report["layout_score"], 100)
        self.assertEqual(scene.diagram.node("a").x, 60)

    def test_small_manual_size_and_overlapping_nodes(self):
        scene = prepare_scene(load_diagram({"usecases": [
            {"id": "a", "x": 100, "y": 100, "label": "非常长的名称", "width": 20, "height": 24},
            {"id": "b", "x": 105, "y": 100}]}))
        self.assertGreater(scene.report["text_overflows"], 0)
        self.assertEqual(scene.report["node_overlaps"], 1)

    def test_non_incident_line_behind_label(self):
        nodes = [{"id": name, "x": x, "y": y} for name, x, y in
                 [("a", 60, 200), ("b", 520, 200), ("c", 290, 50), ("d", 290, 340)]]
        edges = [{"source": "a", "target": "b", "type": "extend"},
                 {"source": "c", "target": "d"}]
        scene = prepare_scene(load_diagram({"usecases": nodes, "edges": edges}))
        self.assertEqual(scene.report["label_overlaps"], 0)
        self.assertGreater(abs(scene.labels[0].center.x - 350), 30)
