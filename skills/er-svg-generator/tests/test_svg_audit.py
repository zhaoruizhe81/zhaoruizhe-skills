import unittest

from benchmarks.cases import FAMILIES, cases, make_case
from benchmarks.svg_audit import audit_svg, has_conflicts


def svg(*paths):
    elements = [f'<path class="{kind}-edge" d="{data}"/>' for kind, data in paths]
    return '<svg xmlns="http://www.w3.org/2000/svg"><g class="edges">' + ''.join(elements) + '</g></svg>'


class SvgAuditTests(unittest.TestCase):
    def test_shared_port_does_not_hide_two_interior_crossings_of_one_pair(self):
        result = audit_svg(svg(
            ("relationship", "M0,0 L10,0"),
            ("relationship", "M0,0 L2,2 L4,-2 L6,2"),
        ))
        self.assertEqual(result["crossing_pairs"], 1)
        self.assertEqual(result["crossing_indices"], [(1, 2)])
        self.assertEqual(result["overlap_pairs"], 0)

    def test_attribute_edges_and_crossings_at_vertices(self):
        result = audit_svg(svg(
            ("relationship", "M -5 0 L 0 0 L 5 0"),
            ("attribute", "M -2 -3 L 0 0 L 1 4"),
            ("attribute", "M 3 -2 L -3 2"),
        ))
        self.assertEqual(result["crossing_pairs"], 3)
        self.assertEqual(result["crossing_types"]["attribute_attribute"], 1)
        self.assertEqual(result["crossing_types"]["attribute_relationship"], 2)

    def test_touching_bends_and_endpoints_are_not_crossings(self):
        result = audit_svg(svg(
            ("relationship", "M0 0 L5 0 L10 0"),
            ("relationship", "M4 1 L5 0 L6 1"),
            ("attribute", "M0 0 L0 3"),
            ("attribute", "M10 0 L11 0"),
        ))
        self.assertFalse(has_conflicts(result))

    def test_reversed_overlap_and_duplicate_paths_count_once_per_pair(self):
        diagonal = ("relationship", "M-2.15 -2.15 L0 0 L0 0 L2 2")
        result = audit_svg(svg(diagonal, diagonal, ("attribute", "M1 1 L-1 -1"),
                               ("attribute", "M1 1.01 L-1 -.99")))
        self.assertEqual(result["overlap_indices"], [(1, 2), (1, 3), (2, 3)])
        self.assertEqual(result["crossing_pairs"], 0)

    def test_pair_can_overlap_then_cross_elsewhere(self):
        result = audit_svg(svg(
            ("relationship", "M0 0 L0 10"),
            ("attribute", "M0 0 L0 2 L2 4 L-2 6"),
        ))
        self.assertEqual((result["overlap_pairs"], result["crossing_pairs"]), (1, 1))

    def test_absolute_and_relative_detour_have_different_worst_edges(self):
        result = audit_svg(svg(
            ("relationship", "M0 0 L0 60 L100 60 L100 0"),
            ("attribute", "M200 0 L200 4 L201 4 L201 0"),
        ))
        self.assertEqual((result["max_detour"], result["max_detour_edge"]), (120, 1))
        self.assertEqual((result["max_detour_ratio"], result["max_detour_ratio_edge"]), (9, 2))

    def test_closed_path_is_reported_without_a_finite_ratio(self):
        result = audit_svg(svg(("relationship", "M0 0 L3 4 L0 0")))
        self.assertEqual(result["closed_edges"], [1])
        self.assertEqual(result["max_detour"], 10)
        self.assertIsNone(result["max_detour_ratio"])
        self.assertTrue(has_conflicts(result))

    def test_unknown_or_degenerate_paths_do_not_pass_silently(self):
        for data in ("", "M0 0 L0 0", "M0 0 Q1 2 3 4", "M0 0 L1 1 Z"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                audit_svg(svg(("attribute", data)))


class BenchmarkCaseTests(unittest.TestCase):
    def test_matrix_and_independent_seed_replay(self):
        matrix = list(cases())
        self.assertEqual(len(matrix), 280)
        self.assertEqual(len(set(matrix)), 280)
        original = make_case("tree", 12, 1)
        other = make_case("tree", 12, 2)
        self.assertNotEqual(original["relationships"], other["relationships"])
        self.assertEqual(make_case("tree", 12, 1), original)

    def test_family_structure(self):
        from er.parser import parse_spec

        for family in FAMILIES:
            with self.subTest(family=family):
                spec = parse_spec(make_case(family, 6, 1))
                links = [[p.entity for p in rel.participants] for rel in spec.relationships]
                self.assertTrue(all(e.attributes for e in spec.entities.values()))
                self.assertEqual({node for link in links for node in link}, set(spec.entities))
                if family == "self":
                    self.assertTrue(any(a == b for a, b in links))
                elif family == "nary":
                    self.assertTrue(all(len(set(link)) == 3 for link in links))
                    self.assertTrue(all(rel.attributes for rel in spec.relationships))
                elif family == "long_attributes":
                    self.assertTrue(all(len(a.label) >= 10 for e in spec.entities.values() for a in e.attributes))
                elif family == "star":
                    self.assertEqual(len(set.intersection(*map(set, links))), 1)
                elif family == "ring":
                    self.assertTrue(all(sum(node in link for link in links) == 2 for node in spec.entities))
                elif family == "dense":
                    self.assertEqual(len({frozenset(link) for link in links}), 15)
                elif family == "modular":
                    self.assertEqual(len(links), 7)
                else:
                    self.assertEqual(len(links), 5)
