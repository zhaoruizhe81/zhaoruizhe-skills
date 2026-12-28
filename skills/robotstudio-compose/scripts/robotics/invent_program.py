"""从失败的受力积分记录生长无量纲反馈表达式。程序不含机构名或目标值。"""

import math
import random

import numpy as np

from .project import encode, sha


INPUTS = ('error', 'rate_error', 'velocity', 'flow', 'acceleration', 'integral')
FEEDBACK = {'error', 'rate_error', 'velocity', 'integral'}


def program(terms=()):
    return dict(format='rsq.feedback-expression/1', inputs=list(INPUTS),
                seed=[dict(expr='error', gain=100), dict(expr='rate_error', gain=20)],
                terms=list(terms))


def leaves(expr):
    if isinstance(expr, str):
        return {expr}
    keys = leaves(expr['x'])
    if 'y' in expr:
        keys.update(leaves(expr['y']))
    return keys


def value(expr, sample):
    if isinstance(expr, str):
        return sample[expr]
    x = value(expr['x'], sample)
    op = expr['op']
    if op == 'mul':
        return x * value(expr['y'], sample)
    if op == 'abs':
        return abs(x)
    if op == 'tanh':
        return math.tanh(x / expr['scale'])
    if op == 'deadzone':
        return math.copysign(max(0.0, abs(x) - expr['scale']), x)
    raise ValueError(f'未知反馈运算 {op}')


def command(policy, sample):
    return sum(term['gain'] * value(term['expr'], sample)
               for term in policy['seed'] + policy['terms'])


def _grow(basis, samples):
    # 已学子树可以继续作为运算数。非线性节点的尺度取自这批失败状态。
    operands = list(INPUTS) + [x for x in basis if isinstance(x, dict)]
    for i, x in enumerate(operands):
        if isinstance(x, str) and x not in ('error', 'rate_error'):
            yield x
        yield dict(op='abs', x=x)
        amplitude = sorted(abs(value(x, s)) for s in samples)
        for j in (1, 3, 6):
            scale = amplitude[j * len(amplitude) // 8]
            if scale > 1e-6:
                for op in ('tanh', 'deadzone'):
                    yield dict(op=op, x=x, scale=scale)
        for y in operands[:i + 1]:
            yield dict(op='mul', x=x, y=y)


def observations(episodes, shuffled):
    """用失败轮每个未饱和的转移估计未补偿加速度。对照只打乱同一轴的偏差时序。"""
    samples, targets = [], []
    for episode in episodes:
        if episode['result']['ok']:
            continue
        for key in sorted(episode['initial']['q']):
            data = [r['axes'][key] for r in episode['rows'] if not r['saturated'] and not r['failure']]
            residual = [item['command'] - item['measured'] for item in data]
            if shuffled:
                random.Random(7301).shuffle(residual)
            for item, loss in zip(data, residual):
                sample = item['sample']
                samples.append(sample)
                targets.append(sample['acceleration'] + loss)
    return samples, targets


def proposals(policy, samples, targets, width, tried):
    """对每个结构重新拟合全部系数，只把相互不同的头部候选送入真实闭环。"""
    basis = [t['expr'] for t in policy['terms']]
    columns = [[value(x, s) for s in samples] for x in basis]
    candidates, seen = [], set(map(encode, basis))
    for expr in _grow(basis, samples):
        key = encode(expr)
        if key in seen:
            continue
        seen.add(key)
        if basis and not any(isinstance(x, dict) and leaves(x) & FEEDBACK for x in basis + [expr]):
            continue
        matrix = np.array(columns + [[value(expr, s) for s in samples]]).T
        gains, _, rank, _ = np.linalg.lstsq(matrix, targets, rcond=1e-9)
        if rank != len(gains) or not all(1e-8 <= abs(g) <= 1e4 for g in gains):
            continue
        candidate = program(dict(expr=x, gain=float(g)) for x, g in zip(basis + [expr], gains))
        if sha(encode(candidate)) in tried:
            continue
        residual = matrix @ gains - targets
        mse = float(residual @ residual / len(targets))
        if math.isfinite(mse):
            candidates.append((mse, key, candidate))
    candidates.sort(key=lambda c: c[:2])
    return len(candidates), [dict(mse=loss, policy=p) for loss, _, p in candidates[:width]]
