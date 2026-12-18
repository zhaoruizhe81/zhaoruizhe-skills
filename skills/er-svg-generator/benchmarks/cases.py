"""Generate independent, replayable Chen ER inputs. No renderer imports."""

from __future__ import annotations

import random
from itertools import combinations, product


FAMILIES = ("tree", "star", "ring", "modular", "dense", "self", "nary", "long_attributes")
SIZES = (6, 8, 12, 16, 24)
SEEDS = (1, 2, 3, 4, 5, 6, 7)


def cases(families=FAMILIES, sizes=SIZES, seeds=SEEDS):
    for size, seed, family in product(sizes, seeds, families):
        yield family, size, seed


def _links(family: str, nodes: list[str], rng: random.Random) -> list[tuple[str, ...]]:
    n = len(nodes)
    if family == "star":
        return [(nodes[0], leaf) for leaf in nodes[1:]]
    if family == "modular":
        # Dense local groups with a single bridge between consecutive groups.
        groups = [nodes[i::max(2, n // 4)] for i in range(max(2, n // 4))]
        links = [pair for group in groups for pair in combinations(group, 2)]
        links.extend((rng.choice(a), rng.choice(b)) for a, b in zip(groups, groups[1:]))
        return links
    if family in {"ring", "dense"}:
        links = list(zip(nodes, nodes[1:] + nodes[:1]))
        if family == "dense":
            used = {frozenset(pair) for pair in links}
            chords = [pair for pair in combinations(nodes, 2) if frozenset(pair) not in used]
            links.extend(rng.sample(chords, min(len(chords), n + n // 2)))
        return links
    if family == "nary":
        # Each new relationship retains one existing participant to keep the graph connected.
        links = []
        for start in range(1, n, 2):
            fresh = nodes[start:start + 2]
            links.append(tuple(rng.sample(nodes[:start], 3 - len(fresh)) + fresh))
        return links
    links = [(nodes[rng.randrange(i)], nodes[i]) for i in range(1, n)]
    if family == "self":
        links.extend((entity, entity) for entity in rng.sample(nodes, max(1, n // 4)))
    return links


def make_case(family: str, size: int, seed: int) -> dict:
    if family not in FAMILIES or size < 4:
        raise ValueError("Choose a known family and at least four entities")
    name = f"{family}-{size}-{seed}"
    rng = random.Random(name)
    nodes = [f"e{i}" for i in range(size)]
    entities = []
    for i, node in enumerate(nodes):
        labels = ["编号", "名称", "状态", "创建时间", "所属地区"]
        if family == "long_attributes":
            labels = ["跨部门业务流水唯一标识", "最近一次人工复核完成时间", "跨区域结算最终确认金额",
                      "历史数据变更原因详细说明", "默认收件地址所在行政区划"]
        count = rng.randint(3 if family == "long_attributes" else 2, len(labels))
        entities.append({
            "id": node, "label": f"实体{i + 1}",
            "attributes": [{"id": f"a{j}", "label": label, "key": j == 0}
                           for j, label in enumerate(labels[:count])],
        })
    rng.shuffle(nodes)
    relationships = []
    for i, link in enumerate(_links(family, nodes, rng)):
        participants = [{"entity": node, "cardinality": "N" if j else "1"} for j, node in enumerate(link)]
        relationship = {"id": f"r{i}", "label": f"联系{i + 1}", "participants": participants}
        if len(link) > 2:
            relationship["attributes"] = [{"id": "date", "label": "生效日期"}]
        relationships.append(relationship)
    return {"title": name, "entities": entities, "relationships": relationships}
