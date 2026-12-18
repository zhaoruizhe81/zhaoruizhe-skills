# ER JSON Format

Use this reference when creating or checking input JSON for `er-svg-generator`.

## Minimal Shape

```json
{
  "title": "图书借阅 ER 图",
  "layout": {
    "mode": "joint",
    "center": "borrow_record",
    "postLayout": "arrange",
    "targetAspect": 1.6,
    "territory": {
      "safeGap": 120,
      "attributePadding": 36,
      "portLane": 52
    }
  },
  "entities": [],
  "relationships": []
}
```

`layout.mode` defaults to `joint`. Older `greedy` inputs also use the joint search. Set `legacy` for the previous placement strategy with current routing and statistics. `layout.center` breaks ties between entities of equal degree in the greedy seed.

## Entities

```json
{
  "id": "borrow_record",
  "label": "借阅记录",
  "layout": {
    "priority": 100,
    "attributes": { "mode": "compact", "side": "top" }
  },
  "attributes": [
    { "id": "record_id", "label": "记录编号", "key": true },
    { "id": "borrow_date", "label": "借阅日期" },
    { "id": "due_date", "label": "应还日期" }
  ]
}
```

Required fields:

- `id`: stable unique id, preferably `snake_case`.
- `label`: diagram label.
- `attributes`: non-empty array. Final ER diagrams must render attributes for every entity; include the primary/identifier attribute and concise core business attributes.

Attribute completeness rules:

- Do not leave an entity with `attributes: []` in final output.
- Do not use `hidden` or `keys_only` in final output unless the user explicitly requests an attribute-suppressed variant.
- When converting SQL DDL, map table columns to attributes and mark primary keys with `key: true`.
- When converting natural-language descriptions, infer a stable identifier plus the essential business attributes where the source is clear; ask for missing attributes if they cannot be inferred safely.
- If an entity has too many fields, choose representative attributes or split the diagram instead of omitting all attributes.

Attribute options:

- `key: true`: underline the label.
- `multivalued: true`: draw a double ellipse.
- `derived: true`: draw dashed outline.

Attribute layout modes:

- `auto` (default) compares attribute groups and reserves space for incident edges.
- `radial` spreads attributes around the entity.
- `split` distributes attributes over two sides.
- `compact`: puts attributes on one preferred side.
- `keys_only`: renders only key attributes; use only for debugging or an explicitly requested compact variant, not final ER output.
- `hidden`: hides attributes; use only for debugging or an explicitly requested attribute-suppressed variant, not final ER output.

## Relationships

```json
{
  "id": "student_borrow_record",
  "label": "产生",
  "layout": { "order": 1 },
  "participants": [
    { "entity": "student", "cardinality": "1", "role": "借阅人" },
    { "entity": "borrow_record", "cardinality": "N", "role": "记录" }
  ]
}
```

Rules:

- `id` must be unique.
- `participants` must reference existing entity ids.
- Binary relationships are preferred for clean Chen-style diagrams.
- `role` distinguishes participants internally. The visible label contains only `cardinality`. Repeated participants retain independent paths even with identical metadata.
- Participant `side` is a preference. Ports can move along the perimeter to avoid blocked or overlapping paths.

### Relationship Attributes

Relationships can carry their own `attributes` array. This is **required** for M:N relationships that produce business data (e.g. order quantity, supply date). Attributes render as ellipses connected to the diamond.

```json
{
  "id": "order",
  "label": "订购",
  "attributes": [
    { "id": "amount", "label": "订购数量" },
    { "id": "odate", "label": "订购日期" }
  ],
  "participants": [
    { "entity": "client", "cardinality": "N" },
    { "entity": "product", "cardinality": "M" }
  ]
}
```

- Attribute format is the same as entity attributes (`id`, `label`, `key`, `multivalued`, `derived`).
- `attribute_shapes.py` compares positions around the diamond while reserving space for relationship lines.
- Derived / aggregated tables (e.g. materialized views, trigger-populated stats tables) should generally **not** be modeled as separate entities in the conceptual ER diagram.

## Layout Behavior

Joint search combines a greedy seed with spring layouts of entities and diamonds. Each participant contributes a separate connection. The solver compares routed candidates after placing attributes. Position overrides, `zone` or `near` guides retain the guided placement strategy. `--auto-layout-clean` clears positions and entity attribute sides, preserving guides and explicit attribute modes. See [layout details](layout.md).

Debug output:

- `--debug-territory` draws entity territory circles and inner attribute territory circles.
- Each debug circle is labeled with the greedy placement order, e.g. `#1 订单`.

## Validation Metrics

Clean diagrams should have:

```text
relationship_crossings: 0
attribute_edge_crossings: 0
edge_overlaps: 0
attribute_edge_obstacle_hits: 0
relationship_obstacle_hits: 0
territory_overlaps: 0
attribute_out_of_territory: 0
relationship_crosses_territory: 0
node_overlaps: 0
```

Useful secondary metrics:

- `total_relationship_length`
- `max_relationship_length`
- `max_relationship_detour_ratio`
- `relationship_bends`
- `aspect_ratio_penalty`
- `layout_score`
