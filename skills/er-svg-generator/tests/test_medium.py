import unittest
from pathlib import Path

from er.cli import clear_manual_layout_hints
from er.layout import build_layout
from er.parser import load_spec
from er.post_layout import apply_post_layout
from er.score import HARD_METRICS
from er.stats import route_stats

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "assets" / "examples"
DETOUR_RATIO_LIMIT = 1.15
TWELVE_ENTITIES = (
    "order", "customer", "member", "product", "inventory", "warehouse",
    "payment", "shipment", "coupon", "sku", "order_item", "review",
)
SIXTEEN_ENTITIES = TWELVE_ENTITIES + ("refund", "invoice", "cart", "cart_item")


class MediumExampleTests(unittest.TestCase):
    def assert_medium_example(self, filename, entity_ids, relationship_count):
        spec = load_spec(EXAMPLES_DIR / filename)
        self.assertEqual(set(spec.entities), set(entity_ids), f"{filename}: entity set")
        self.assertEqual(len(spec.relationships), relationship_count, f"{filename}: relationship count")

        expected_attributes = {}
        for entity_id, entity in spec.entities.items():
            self.assertTrue(entity.attributes, f"{filename}: {entity_id} declares no attributes")
            for attr in entity.attributes:
                expected_attributes[f"attr:{entity_id}.{attr.id}"] = (entity_id, attr)
        for relationship in spec.relationships:
            for attr in relationship.attributes:
                expected_attributes[f"attr:{relationship.id}.{attr.id}"] = (f"rel:{relationship.id}", attr)

        clear_manual_layout_hints(spec)
        layout = build_layout(spec)
        apply_post_layout(layout, spec.layout.post_layout)
        stats = route_stats(layout)

        for metric in HARD_METRICS:
            self.assertEqual(stats[metric], 0, f"{filename}: {metric}={stats[metric]}")
        self.assertLessEqual(
            stats["max_relationship_detour_ratio"],
            DETOUR_RATIO_LIMIT,
            f"{filename}: max_relationship_detour_ratio={stats['max_relationship_detour_ratio']}",
        )

        rendered_attributes = {node.id: node for node in layout.nodes.values() if node.kind == "attribute"}
        self.assertEqual(set(rendered_attributes), set(expected_attributes), f"{filename}: rendered attributes")
        for node_id, (owner, attr) in expected_attributes.items():
            node = rendered_attributes[node_id]
            self.assertEqual(node.owner, owner, node_id)
            self.assertEqual(
                (node.label, node.key, node.multivalued, node.derived),
                (attr.label, attr.key, attr.multivalued, attr.derived),
                node_id,
            )
        attribute_edges = [edge for edge in layout.edges if edge.class_name == "attribute-edge"]
        self.assertEqual(len(attribute_edges), len(expected_attributes), f"{filename}: attribute edges")

    def test_twelve_entity_example(self):
        self.assert_medium_example("twelve_entity.json", TWELVE_ENTITIES, 14)

    def test_sixteen_entity_example(self):
        self.assert_medium_example("sixteen_entity.json", SIXTEEN_ENTITIES, 20)


if __name__ == "__main__":
    unittest.main()
