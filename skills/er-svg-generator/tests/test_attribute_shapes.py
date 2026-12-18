import unittest

from er.attributes import place_attributes
from er.geometry import path_collision_counts, relationship_obstacles, segments_intersect
from er.layout import rebuild_territories
from er.model import (
    AttributeSpec, Edge, EntitySpec, ERSpec, Layout, Node, RelationshipSpec, path_segments,
)
from er.router import route_attribute_edge
from er.ports import make_port
from er.stats import node_overlap_count


def attributes(count):
    return [AttributeSpec(str(i), f'a{i}', key=i == 0, multivalued=i == 1, derived=i == 2)
            for i in range(count)]


def horizontal_layout(count, *, diamond=False):
    attrs = attributes(count)
    if diamond:
        spec = ERSpec(None, {}, [RelationshipSpec('r', 'R', [], attributes=attrs)])
        owner = Node('rel:r', 'R', 'relationship', 0, 0, 90, 64)
    else:
        spec = ERSpec(None, {'e': EntitySpec('e', 'E', attrs)}, [])
        owner = Node('e', 'E', 'entity', 0, 0, 104, 48)
    layout = Layout(spec, {owner.id: owner})
    for sign in (-1, 1):
        if diamond:
            source, target = Node(str(sign), '', 'entity', sign * 340, 0, 104, 48), owner
        else:
            source, target = owner, Node(str(sign), '', 'relationship', sign * 340, 0, 90, 64)
        layout.nodes.update({source.id: source, target.id: target})
        layout.edges.append(Edge(source.id, target.id, '', 'relationship-edge'))
    rebuild_territories(layout)
    return layout


class AttributeShapeTests(unittest.TestCase):
    def assert_clear(self, layout, channels):
        self.assertEqual(node_overlap_count(layout), 0)
        obstacles = relationship_obstacles(layout, layout.edges[0])
        for channel in channels:
            self.assertEqual(path_collision_counts(channel, obstacles).attributes, 0)
        for edge in layout.edges:
            if edge.class_name != 'attribute-edge':
                continue
            line = route_attribute_edge(layout, edge)
            self.assertEqual(path_collision_counts(line, obstacles).nodes, 0, edge.target)
            for channel in channels:
                for segment in path_segments(channel):
                    self.assertFalse(segments_intersect(line, segment), edge.target)

    def test_entity_uses_both_sides_of_horizontal_connections(self):
        layout = horizontal_layout(5)
        place_attributes(layout.spec, layout)
        self.assert_clear(layout, [[(-295, 0), (-52, 0)], [(52, 0), (295, 0)]])
        bounds = layout.territories['e'].attribute_rect
        for attr in layout.spec.entities['e'].attributes:
            node = layout.nodes[f'attr:e.{attr.id}']
            self.assertTrue(bounds.contains(node.rect.left, node.rect.top))
            self.assertTrue(bounds.contains(node.rect.right, node.rect.bottom))

    def test_relationship_fan_does_not_cut_through_inner_ellipses(self):
        for count in (4, 6, 8):
            with self.subTest(count=count):
                layout = horizontal_layout(count, diamond=True)
                place_attributes(layout.spec, layout)
                self.assert_clear(layout, [[(-288, 0), (-45, 0)], [(45, 0), (288, 0)]])
                self.assertEqual(len(layout.edges), count + 2)
                for attr in layout.spec.relationships[0].attributes:
                    node = layout.nodes[f'attr:r.{attr.id}']
                    self.assertEqual((node.owner, node.key, node.multivalued, node.derived),
                                     ('rel:r', attr.key, attr.multivalued, attr.derived))

    def test_existing_route_blocks_only_the_attribute_connector(self):
        layout = horizontal_layout(1, diamond=True)
        # A nearby routed edge cuts the old upper-left connector, clear of its ellipse.
        layout.nodes['a'] = Node('a', '', 'entity', -310, -220, 104, 48)
        layout.nodes['b'] = Node('b', '', 'relationship', 310, -220, 90, 64)
        layout.edges.append(Edge('a', 'b', '', 'relationship-edge', 'right', 'left'))
        path = [(-258, -220), (-200, -220), (-200, -40), (200, -40), (200, -220), (265, -220)]
        layout.paths['a', 'b', ''] = path
        place_attributes(layout.spec, layout)
        self.assert_clear(layout, [path])

    def test_assigned_port_takes_precedence_over_center_direction(self):
        layout = horizontal_layout(1)
        edge = layout.edges[0]
        key = (edge.source, edge.target, edge.label, edge.source)
        port = make_port(layout.nodes['e'], 'top', 0, 34)
        layout.ports[key] = port
        place_attributes(layout.spec, layout)
        self.assert_clear(layout, [[port.anchor, port.outside]])
        self.assertEqual(layout.ports, {key: port})

    def test_odd_group_keeps_all_four_ports_open(self):
        layout = horizontal_layout(5)
        channels = [[(-295, 0), (-52, 0)], [(52, 0), (295, 0)]]
        for sign in (-1, 1):
            key = f'v{sign}'
            layout.nodes[key] = Node(key, '', 'relationship', 0, sign * 340, 90, 64)
            layout.edges.append(Edge('e', key, '', 'relationship-edge'))
            channels.append([(0, sign * 24), (0, sign * 308)])
        place_attributes(layout.spec, layout)
        self.assert_clear(layout, channels)

    def test_manual_compact_side_stays_fixed(self):
        layout = horizontal_layout(3)
        layout.spec.entities['e'].layout.attributes_side = 'left'
        rebuild_territories(layout)
        place_attributes(layout.spec, layout)
        for attr in layout.spec.entities['e'].attributes:
            self.assertLess(layout.nodes[f'attr:e.{attr.id}'].rect.right, layout.nodes['e'].rect.left)
