"""三轴机构的有限参数网格。结构试算和控制细化共用一个候选预算。"""

from dataclasses import dataclass
from itertools import product

from planning import require

from .behaviors import real

WEIGHTS = {'time': 1, 'slides': 0.4, 'rotation': 0.12, 'material': 0.04}
EXTRAS = ('settle_ticks', 'pulse_extra_ticks', 'dwell_extra_ticks')
TERMS = (*WEIGHTS, 'speed', 'settle', 'pulse', 'dwell', 'retract')
COMPACT = {'speed_factor': 1, 'settle_ticks': 0, 'pulse_extra_ticks': 0, 'dwell_extra_ticks': 0}


@dataclass(frozen=True)
class Structure:
    mount: tuple
    section: float
    route: str
    vias: dict
    targets: list
    lift_extra: float = 0
    retract_extra: float = 0

    def placement(self, spec):
        family, xy, yaw = self.mount
        base = [*xy, spec['workspace']['min'][2], 0, 0, yaw]
        return {'topology': family, 'base': base, 'route': self.route}


def validate(spec):
    options = spec['optimization']
    fields = {'sections', 'lift_extra', 'retract_extra', 'speed_factors', *EXTRAS, 'weights'}
    require(
        isinstance(options, dict) and options.keys() <= fields, 'optimization 需要对象且只接受已知字段'
    )
    for key, values in options.items():
        label = 'optimization.' + key
        if key == 'weights':
            require(isinstance(values, dict) and values.keys() <= set(TERMS), f'{label} 代价项无效')
            for term, weight in values.items():
                real(weight, label + '.' + term, 0)
            require(any(values.values()), f'{label} 至少需要一个正权重')
            continue
        require(isinstance(values, list) and 1 <= len(values) <= 4, f'{label} 需要 1~4 个备选')
        for value in values:
            if key in EXTRAS:
                require(type(value) is int and 0 <= value <= 1000, f'{label} 需要 0~1000 的整数')
                if key == 'settle_ticks':
                    require(
                        not value or any('pulse' in t or 'line' in t for t in spec['targets']),
                        f'{label} 需要脉冲或加工直线',
                    )
                else:
                    operation = key.split('_')[0]
                    require(
                        not value or any(operation in t for t in spec['targets']),
                        f'{label} 缺少 {operation}',
                    )
            elif key == 'sections':
                real(value, label, 0.006, 0.015)
            elif key in ('lift_extra', 'retract_extra'):
                real(value, label, 0)
            else:
                real(value, label, 0, 1)
                require(value * spec['speed']['tcp'] >= 1e-6, f'{label} 折算速度小于 1e-6')
        require(len(set(values)) == len(values), f'{label} 备选重复')


def _profiles(spec):
    options = spec['optimization']
    has_pulse = any('pulse' in t for t in spec['targets'])
    speeds = sorted(options.get('speed_factors', [1]), reverse=True)
    counts = [
        sorted(options.get(k, [0, 1] if k == 'pulse_extra_ticks' and has_pulse else [0])) for k in EXTRAS
    ]
    for speed, *extras in product(speeds, *counts):
        profile = dict(speed_factor=speed, **dict(zip(EXTRAS, extras)))
        # 软目标只在给定备选内比较。越慢、稳定和工艺保持越充分，相应损失越小。
        costs = {'speed': speed}
        for key, value, choices in zip(('settle', 'pulse', 'dwell'), extras, counts):
            costs[key] = (choices[-1] - value) / (choices[-1] or 1)
        yield profile, costs


def search(spec, structures, evaluate, budget):
    """每个结构先试最快指令，按实测代价分配剩余控制试算。静态淘汰只算一次。"""
    joint = 'optimization' in spec
    options = spec.get('optimization', {})
    weights = options.get('weights', WEIGHTS)
    max_retract = max(options.get('retract_extra', [0]))

    def cost(terms):
        # 保持原始浮点加法顺序，旧搜索目录逐字节复算。
        total = 0.0
        for k in TERMS:
            if k in terms:
                total += terms[k] * weights.get(k, 0)
        return total

    if joint:
        fastest, *alternatives = _profiles(spec)
        # 先覆盖最快组合，再按工艺偏好试算。同分时先试另一端，避免小预算只改变末维。
        alternatives.reverse()
        alternatives.sort(key=lambda item: cost(item[1]))
        profiles = [fastest, *alternatives]
    else:
        profiles = [(None, {}), (COMPACT.copy(), {})]
    rows = []
    catalog = [
        dict(
            **s.placement(spec),
            section=s.section,
            lift_extra=s.lift_extra,
            retract_extra=s.retract_extra,
            tried=0,
            pruned=0,
        )
        for s in structures
    ]

    def trial(index, choice):
        item = catalog[index]
        profile, costs = profiles[choice]
        structure = structures[index]
        row = evaluate(structure, profile)
        if joint or choice:
            row.update(structure=index, profile=choice)
        item['tried'] += 1
        if not row['evaluated']:
            item['pruned'] = len(profiles) - 1
        elif row['ok']:
            row['score'].update(costs)
            if joint:
                row['score']['retract'] = (max_retract - structure.retract_extra) / (max_retract or 1)
            row['score']['total'] = cost(row['score'])
        rows.append(row)
        return row

    # 默认先完整保留旧候选。全败时才动用剩余预算尝试按下降沿压缩脉冲。
    if not joint:
        for index in range(min(budget, len(structures))):
            trial(index, 0)
        if (
            any(r['ok'] for r in rows)
            or not any(r['evaluated'] for r in rows)
            or not any('pulse' in t for t in spec['targets'])
        ):
            return rows, len(structures), None
        for index, row in enumerate(rows[:]):
            row.update(structure=index, profile=0)
            if row['evaluated'] and len(rows) < budget:
                trial(index, 1)
    else:
        # 先交错覆盖结构和路线，再把控制预算优先分配给已通过的低代价机构。
        def refine(group):
            for choice, row in product(range(1, len(profiles)), group):
                if len(rows) == budget:
                    break
                trial(row['structure'], choice)

        batch = budget if len(profiles) == 1 else (budget + 1) // 2
        first = 0
        failed = []
        while first < len(structures) and len(rows) < budget:
            stop = min(first + batch, len(structures), first + budget - len(rows))
            sample = [trial(i, 0) for i in range(first, stop)]
            first = stop
            refine(sorted((r for r in sample if r['ok']), key=lambda r: r['score']['total']))
            failed.extend(r for r in sample if r['evaluated'] and not r['ok'])
        # 一轮动态失败不代表同一路线的其他控制参数都失败，预算允许时仍需试算。
        refine(failed)

    size = len(structures) * len(profiles)
    pruned = sum(item['pruned'] for item in catalog)
    details = {
        'strategy': 'joint' if joint else 'pulse_recovery',
        'weights': dict(weights),
        'structures': catalog,
        'profiles': [p if p is not None else {'legacy': True} for p, _ in profiles],
        'combinations': size,
        'pruned': pruned,
        'remaining': size - pruned - len(rows),
    }
    return rows, size - pruned, details
