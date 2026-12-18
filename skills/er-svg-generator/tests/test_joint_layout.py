import unittest
from pathlib import Path

from benchmarks.cases import make_case
from benchmarks.svg_audit import audit_svg, has_conflicts
from er.cli import clear_manual_layout_hints
from er.layout import build_layout
from er.model import turn_count
from er.parser import load_spec, parse_spec
from er.post_layout import apply_post_layout
from er.render_svg import render_svg
from er.score import HARD_METRICS, layout_quality
from er.stats import route_stats
from er.topology import bridge_chain, entity_adjacency


EXAMPLES = Path(__file__).resolve().parents[1] / 'assets' / 'examples'


def diagram(ids, participants):
    return parse_spec({
        'entities': [{'id': name, 'attributes': [{'id': 'id', 'key': True}]} for name in ids],
        'relationships': [{'id': 'r', 'participants': participants}],
    })


class JointLayoutTests(unittest.TestCase):
    def test_dense_graph_limits_detours_without_more_crossings(self):
        spec = parse_spec(make_case('dense', 12, 1))
        layout = build_layout(spec)
        apply_post_layout(layout, spec.layout.post_layout)
        report = audit_svg(render_svg(layout))
        self.assertLessEqual(report['crossing_pairs'], 19)
        self.assertLessEqual(report['max_detour_ratio'], 2)
        self.assertEqual(report['overlap_pairs'], 0)
        stats = route_stats(layout)
        self.assertFalse([k for k in HARD_METRICS if k != 'relationship_crossings' and stats[k]])

    def test_bridge_chain_exposes_shared_terminal(self):
        spec = parse_spec(make_case('modular', 12, 1))
        chain = bridge_chain(entity_adjacency(spec))
        self.assertEqual([len(block) for block, _, _ in chain], [4, 4, 4])
        self.assertIsNotNone(chain[1][1])
        self.assertEqual(chain[1][1], chain[1][2])
        layout = build_layout(spec)
        apply_post_layout(layout, spec.layout.post_layout)
        report = audit_svg(render_svg(layout))
        self.assertEqual(report['edges'], 84)
        self.assertFalse(has_conflicts(report), report)
        self.assertLessEqual(report['max_detour_ratio'], 1.15)

    def test_bridge_chain_skips_forests_and_disconnected_graphs(self):
        for family in ('star', 'ring', 'tree'):
            self.assertFalse(bridge_chain(entity_adjacency(parse_spec(make_case(family, 8, 2)))))
        disconnected = entity_adjacency(parse_spec(make_case('modular', 12, 1)))
        disconnected['extra'] = set()
        self.assertFalse(bridge_chain(disconnected))

    def test_large_diagram_after_svg_rounding(self):
        spec = load_spec(EXAMPLES / 'twenty_four_entity.json')
        clear_manual_layout_hints(spec)
        layout = build_layout(spec)
        apply_post_layout(layout, spec.layout.post_layout)
        report = audit_svg(render_svg(layout))
        self.assertEqual((report['relationship_edges'], report['attribute_edges']), (58, 68))
        self.assertFalse(has_conflicts(report), report)
        self.assertLessEqual(report['max_detour_ratio'], 1.15)
        stats = route_stats(layout)
        self.assertEqual({k: stats[k] for k in HARD_METRICS if stats[k]}, {})

    def test_repeated_participants_have_independent_paths_and_clean_labels(self):
        spec = diagram(['person'], [{'entity': 'person', 'role': 'peer', 'cardinality': 'N'}] * 2)
        layout = build_layout(spec)
        apply_post_layout(layout, 'arrange')
        svg = render_svg(layout)
        report = audit_svg(svg)
        self.assertEqual(report['relationship_edges'], 2)
        self.assertEqual(len(layout.paths), 3)
        self.assertFalse(has_conflicts(report), report)
        self.assertEqual([label for label, *_ in layout.edge_labels], ['N', 'N'])
        self.assertNotIn('peer', svg)

    def test_partial_pins_survive_ternary_layout(self):
        spec = diagram('abc', [{'entity': name} for name in 'abc'])
        spec.layout.entity_positions['b'] = (-220, 60)
        spec.layout.relationship_positions['r'] = (80, 40)
        layout = build_layout(spec)
        apply_post_layout(layout, 'align-arrange')
        for name, point in [('b', (-220, 60)), ('rel:r', (80, 40))]:
            self.assertEqual((layout.nodes[name].x, layout.nodes[name].y), point)
        self.assertEqual(audit_svg(render_svg(layout))['relationship_edges'], 3)

    def test_clean_drawing_beats_shorter_conflicted_drawing(self):
        metrics = dict.fromkeys(HARD_METRICS, 0)
        metrics.update(max_relationship_detour_penalty=30, total_relationship_length=5000,
                       max_relationship_length=900, relationship_bends=8, layout_area=10000,
                       aspect_ratio_penalty=0)
        for key in HARD_METRICS:
            short = dict(metrics, max_relationship_detour_penalty=0, total_relationship_length=2000)
            short[key] = 1
            self.assertLess(layout_quality(metrics), layout_quality(short), key)

    def test_diagonal_turn_and_reversal(self):
        self.assertEqual(turn_count([(0, 0), (5, 5), (10, 10), (15, 5), (10, 10)]), 2)
