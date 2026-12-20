"""Check serialized SVG geometry against the input tree, independent of layout offsets."""

from collections import deque
import unittest
import xml.etree.ElementTree as ET

from scripts.draw_module_diagram import Style, build_svg, layout_tree


def group(label, *children):
    return {'label': label, 'children': list(children)}


def uneven(left, right):
    return group('系统', group('用户', *(['登录'] * left)), group('后台', *(['审核'] * right)))


def attrs(element, names):
    return tuple(float(element.get(name)) for name in names.split())


class LayoutTests(unittest.TestCase):
    def check_svg(self, tree, style):
        diagram = layout_tree(tree, style)
        svg = build_svg(diagram)
        self.assertEqual(svg, build_svg(diagram))
        doc = ET.fromstring(svg)
        x0, y0, width, height = map(float, doc.get('viewBox').split())
        # Normalize left-to-right geometry so the same assertions apply on both axes.
        sideways = diagram.sideways
        boxes = deque()
        inset = style.stroke_width / 2 - 0.00001
        for rect in doc.findall('.//{*}rect'):
            if rect.get('class') == 'background':
                continue
            x, y, w, h = attrs(rect, 'x y width height')
            self.assertGreaterEqual(x, x0 + inset)
            self.assertGreaterEqual(y, y0 + inset)
            self.assertLessEqual(x + w, x0 + width - inset)
            self.assertLessEqual(y + h, y0 + height - inset)
            boxes.append((y, x, h, w) if sideways else (x, y, w, h))
        segments = deque()
        for line in doc.findall('.//{*}line'):
            x, y, u, v = attrs(line, 'x1 y1 x2 y2')
            segments.append((y, x, v, u) if sideways else (x, y, u, v))

        def expect(*coords):
            for actual, expected in zip(segments.popleft(), coords):
                self.assertAlmostEqual(actual, expected, places=5)

        queue = deque([(tree, boxes.popleft(), 0)])
        right, leaf_height = {}, {}
        while queue:
            node, (x, y, w, h), depth = queue.popleft()
            if depth in right:
                self.assertGreaterEqual(x, right[depth] + 2 * inset)
            right[depth] = x + w
            children = node.get('children', []) if isinstance(node, dict) else []
            if not children:
                size = w if sideways else h
                self.assertEqual(size, leaf_height.setdefault(depth, size))
                continue
            centers = []
            for child in children:
                box = boxes.popleft()
                queue.append((child, box, depth + 1))
                centers.append(box[0] + box[2] / 2)
                if len(centers) == 1:
                    end = box[1]
                self.assertEqual(box[1], end)
            center, start = x + w / 2, y + h
            self.assertGreater(end, start)
            if len(centers) == 1:
                self.assertAlmostEqual(center, centers[0], places=5)
                expect(center, start, center, end)
            else:
                self.assertLessEqual(centers[0], center)
                self.assertLessEqual(center, centers[-1])
                bus = segments[0][3]
                self.assertTrue(start < bus < end)
                expect(center, start, center, bus)
                expect(centers[0], bus, centers[-1], bus)
                for child_center in centers:
                    expect(child_center, bus, child_center, end)
        self.assertFalse(boxes or segments)
        return diagram, doc

    def test_original_matrix(self):
        for left in range(1, 11):
            for right in range(1, 11):
                with self.subTest(left=left, right=right):
                    diagram, _ = self.check_svg(uneven(left, right), Style())
                    self.assertEqual(diagram.boxes[0].w, 60)

    def test_mixed_levels_wide_parents_and_single_children(self):
        tree = group('功能<&>', '查看', '查', group('标题很长的分组', uneven(9, 1)),
                     group('模块', 'API V2.0', group('数据', '记录', '审计日志')), '退出')
        for mode in ('classic', 'balanced', 'left-right', 'compact', 'auto', 'horizontal'):
            with self.subTest(mode=mode):
                style = Style(layout=mode, font_size=13.5, margin=0, stroke_width=2.5)
                diagram, doc = self.check_svg(tree, style)
                self.assertEqual(doc.find('.//{*}text').text, tree['label'])
                if mode == 'classic':
                    a, b, c = diagram.boxes[0].children[:3]
                    self.assertEqual(b.x - a.x - a.w, 10)
                    self.assertEqual(c.offset - b.offset - b.span, 34)

    def test_leaf_forms_and_horizontal_title(self):
        label = '用户API V2.0'
        tree = group('系统', label, {'label': label}, group(label))
        classic, _ = self.check_svg(tree, Style())
        horizontal, _ = self.check_svg(tree, Style(layout='horizontal'))
        for leaf in classic.boxes[1:]:
            self.assertEqual(leaf.lines, ['用', '户', 'API', 'V2.0'])
        for leaf in horizontal.boxes[1:]:
            self.assertEqual(leaf.lines, [label])
        for root in (label, group(label)):
            single, _ = self.check_svg(root, Style())
            self.assertEqual(single.boxes[0].lines, [label])

    def test_uneven_modes(self):
        tree = uneven(6, 1)
        normal, _ = self.check_svg(tree, Style())
        compact, _ = self.check_svg(tree, Style(layout='compact'))
        self.assertLess(compact.width, normal.width)
        self.assertLess(compact.height, normal.height)
        balanced, _ = self.check_svg(tree, Style(layout='balanced'))
        root, left, right = balanced.boxes[:3]
        self.assertEqual(root.cx, (left.cx + right.cx) / 2)
        self.assertNotEqual(root.cx, normal.boxes[0].cx)
        wide = uneven(25, 25)
        automatic, _ = self.check_svg(wide, Style(layout='auto'))
        self.assertGreater(automatic.fit_scale(), layout_tree(wide, Style()).fit_scale())

    def test_thick_strokes_preserve_inner_space(self):
        tree = group('订单管理系统', group('用户', 'API管理', '下单'), group('后台', '审核'))
        for mode in ('classic', 'compact', 'balanced', 'horizontal', 'left-right', 'auto'):
            normal = layout_tree(tree, Style(layout=mode))
            for stroke in (16, 48):
                with self.subTest(mode=mode, stroke=stroke):
                    style = Style(layout=mode, stroke_width=stroke, margin=0,
                                  sibling_gap=0, group_gap=0, level_gap=0)
                    thick, _ = self.check_svg(tree, style)
                    for before, after in zip(normal.boxes, thick.boxes):
                        self.assertGreaterEqual(after.w - stroke, before.w - normal.style.stroke_width - 1e-6)
                        self.assertGreaterEqual(after.h - stroke, before.h - normal.style.stroke_width - 1e-6)
                        for left, right in zip(after.children, after.children[1:]):
                            gap = (right.y - left.y - left.h if thick.sideways
                                   else right.x - left.x - left.w)
                            self.assertGreater(gap, stroke)
                            rise = (left.x - after.x - after.w if thick.sideways
                                    else left.y - after.y - after.h)
                            self.assertGreater(rise, 2 * stroke)

    def test_page_bounds_background_and_corners(self):
        for page, dims in [('a4-portrait', ('210mm', '297mm')),
                           ('a4-landscape', ('297mm', '210mm')),
                           ('a4-auto', ('297mm', '210mm'))]:
            style = Style(page=page, corner_radius=0, background='#abc')
            _, doc = self.check_svg(uneven(10, 3), style)
            self.assertEqual((doc.get('width'), doc.get('height')), dims)
            self.assertEqual(doc.find('{*}rect').get('fill'), '#abc')
            self.assertEqual(doc.find('{*}g/{*}rect').get('rx'), '0')
        _, doc = self.check_svg(uneven(1, 1), Style(page='a4-auto', background='transparent'))
        self.assertEqual(doc.get('width'), '210mm')
        self.assertIsNone(doc.find('{*}rect'))

    def test_two_hundred_levels(self):
        tree = '末级'
        for _ in range(199):
            tree = group('功能', tree)
        diagram, _ = self.check_svg(tree, Style())
        self.assertEqual(len(diagram.boxes), 200)
