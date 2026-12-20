import unittest
from unittest.mock import patch

from usecase_diagram.model import ActorNode, ArrowHead, UseCaseNode, load_diagram
from usecase_diagram.typography import display_label, font, text_width


class TypographyTests(unittest.TestCase):
    def test_proportional_mixed_text_without_pillow(self):
        with patch.dict("sys.modules", {"PIL": None, "PIL.ImageFont": None}):
            self.assertEqual(text_width("中文，Ａ"), 52)
            self.assertGreater(text_width("WWW"), text_width("iii") * 2)
            self.assertGreaterEqual(text_width("WWW"), 39)
            self.assertEqual(text_width("e\u0301"), text_width("e"))
            self.assertAlmostEqual(text_width("中文Wi", 26), 2 * text_width("中文Wi"))
            self.assertGreater(UseCaseNode("x", "中W" * 6).measure_size()[0], 156)

    def test_ellipse_contains_padded_text_corners(self):
        for label in ("跨部门订单审核记录管理", "管理 WWW 2026 混合订单", "W" * 80,
                      "查看用户信息与修改记录\n导出\n批量审批历史记录", "订单" * 100):
            with self.subTest(label=label):
                node = UseCaseNode("x", label)
                width, height = node.measure_size()
                lines = display_label(node).splitlines()
                block_width = max(text_width(line) for line in lines)
                block_height = 16 * len(lines)
                self.assertLess(((block_width + 16) / width) ** 2
                                + ((block_height + 6) / height) ** 2, 1)

    def test_long_label_wrap_is_stable_after_layout_assigns_size(self):
        label = "下载订单明细" * 10 + "\n\n" + "W" * 60
        node = UseCaseNode("export", label)
        wrapped = display_label(node)
        self.assertIn("\n\n", wrapped)
        self.assertEqual(wrapped.replace("\n", ""), label.replace("\n", ""))
        self.assertLessEqual(max(map(text_width, wrapped.splitlines())), 210)
        node.width, node.height = node.measure_size()
        self.assertEqual(display_label(node), wrapped)
        self.assertEqual(node.label, label)

    def test_wrap_prefers_word_breaks(self):
        label = "Verify customer account and manage receipts"
        self.assertEqual(display_label(UseCaseNode("u", label)).replace("\n", " "), label)

    def test_actor_name_fits_below_figure(self):
        for label in ("图书馆系统管理员", "跨区域 WWW 订单审核专员" * 5):
            node = ActorNode("manager", label)
            width, height = node.measure_size()
            lines = display_label(node).splitlines()
            self.assertGreaterEqual(width, max(map(text_width, lines)) + 12)
            self.assertGreaterEqual(height, 86 + len(lines) * 16)
            self.assertLess(width, 200)

    def test_png_font_cache(self):
        try:
            default = font(26)
        except ImportError:
            self.skipTest("Pillow is optional")
        self.assertIs(default, font(26))
        self.assertIs(font(26, "thesis"), font(26, "thesis"))
        self.assertIsNot(default, font(39))


class ModelTests(unittest.TestCase):
    def test_explicit_sizes_and_signed_coordinates_survive(self):
        diagram = load_diagram({
            "width": 100, "height": 20,
            "actors": [{"id": "a", "height": 1.5}],
            "usecases": [{"id": "u", "label": "超长名称" * 20, "width": 3, "height": 2,
                          "x": -4.5, "y": 0, "boundary": "b"}],
            "boundaries": [{"id": "b", "width": 4}],
        })
        self.assertEqual((diagram.width, diagram.height), (100, 20))
        self.assertEqual(diagram.node("a").measure_size()[1], 1.5)
        self.assertEqual(diagram.node("b").measure_size()[0], 4)
        self.assertEqual(diagram.node("u").measure_size(), (3, 2))
        self.assertEqual(diagram.node("u").bbox().left, -4.5)
        self.assertEqual(diagram.node("u").bbox().top, 0)

    def test_filled_arrow_and_override(self):
        diagram = load_diagram({
            "layout": {"associationArrow": "filled"},
            "actors": [{"id": "a"}], "usecases": [{"id": "u"}],
            "edges": [{"source": "a", "target": "u"},
                      {"source": "a", "target": "u", "arrow": "none"},
                      {"source": "a", "target": "u", "arrow": "filled"}],
        })
        default = diagram.layout.resolved_association_arrow()
        self.assertIs(diagram.edges[0].resolved_arrow(default), ArrowHead.FILLED)
        self.assertIs(diagram.edges[1].resolved_arrow(default), ArrowHead.NONE)
        self.assertIs(diagram.edges[2].resolved_arrow(), ArrowHead.FILLED)

    def test_invalid_types_and_missing_fields(self):
        for data in ([], None, {"layout": []}, {"actors": {}}, {"usecases": [3]},
                     {"boundaries": None}, {"edges": [None]}, {"title": 3},
                     {"actors": [{}]}, {"actors": [{"id": 1}]},
                     {"actors": [{"id": "a", "label": []}]},
                     {"actors": [{"id": "a", "icon": True}]},
                     {"edges": [{"source": "a"}]}, {"edges": [{"target": "b"}]}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                load_diagram(data)

    def test_invalid_numbers(self):
        invalid = [True, "12", None, float("inf"), float("-inf"), float("nan"), 10**400]
        for key in ("width", "height", "x", "y"):
            dimension = key in {"width", "height"}
            for value in invalid + ([0, -1] if dimension else []):
                with self.subTest(key=key, value=value):
                    with self.assertRaisesRegex(ValueError, key):
                        load_diagram({"usecases": [{"id": "x", key: value}]})
                    if dimension:
                        with self.assertRaisesRegex(ValueError, key):
                            load_diagram({key: value})

    def test_empty_duplicate_and_dangling_ids(self):
        edge = {"source": "a", "target": "b"}
        for data in ({"actors": [{"id": " \t"}]}, {"boundaries": [{"id": "a"}]},
                     {"actors": [{"id": "c", "boundary": "missing"}]},
                     {"actors": [{"id": "c", "boundary": "a"}]},
                     {"edges": [{**edge, "source": "unknown"}]},
                     {"edges": [{**edge, "target": "unknown"}]},
                     {"edges": [{**edge, "id": " "}]},
                     {"edges": [{**edge, "id": "e"}, {**edge, "id": "e"}]},
                     {"edges": [edge, {**edge, "id": "edge_1"}]}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                load_diagram({"usecases": [{"id": "a"}, {"id": "b"}], **data})
