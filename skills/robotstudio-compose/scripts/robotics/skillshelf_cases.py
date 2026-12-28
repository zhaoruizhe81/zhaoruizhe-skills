"""Derive fault inputs from expanded v3 calls and check their actual coverage."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from planning import load, require

from . import certification, machine
from .project import encode, file_digest, put, sha


def _required(program):
    outputs, edges = set(), set()

    def visit(rows, stack):
        for step in rows:
            op = step['op']
            if op == 'enter':
                if stack:
                    edges.add((stack[-1], step['name']))
                stack.append(step['name'])
            elif op == 'leave':
                stack.pop()
            elif op == 'if':
                for key in ('then', 'else'):
                    visit(step[key], stack.copy())
            elif op == 'set' and step['value']:
                outputs.update((owner, step['signal']) for owner in stack)

    for steps in program.values():
        visit(steps, [])
    return outputs, edges


def _motion(assembly, trace, roots):
    # A parallel task, a move outside the call, or a zero-distance command cannot lend motion.
    moving = set()
    frames = trace['frames']
    for event in trace['events']:
        if event['op'] not in ('joint', 'line', 'move'):
            continue
        action = event['action']
        axes = (
            [assembly.names.index(k) for k in action['to']]
            if 'to' in action
            else assembly.indices(action['tool'])
        )
        start, end = event['start'], event['end']
        if any(
            abs(frames[t]['q'][j] - frames[start]['q'][j]) > 1e-9
            for t in range(start + 1, end + 1)
            for j in axes
        ):
            moving.update(
                c['site']
                for c in roots
                if c['task'] == event['task'] and c['start'] <= start and end <= c['end']
            )
    return sorted(moving)


def _trace(folder, choice, branch):
    trace = load(folder / 'trace.json')
    if choice:
        decisions = [e for e in trace['events'] if e.get('signal') == choice['input']]
        # A blocked output may have stopped the controller before the choice tick.
        if trace['ok'] or decisions:
            require(
                len(decisions) == 1
                and decisions[0]['start'] == choice['tick']
                and decisions[0]['observed'] is (branch == 'high'),
                f'{folder.parent.name}/{branch} 选择输入与分支不符',
            )
    return trace


def _verdict(folder, expected, backend):
    verdict = load(folder / 'verdict.json')
    if expected is not None:
        require(verdict['ok'] is expected, '正反例判决与预期不符')
    if backend == 'mujoco':
        require(verdict['verified_contacts'] is True, '缺少 MuJoCo 复核')
        geometry = load(folder / 'mujoco.json')
        if geometry['ok'] is not True:
            require(isinstance(geometry['first_unmet'], dict), 'MuJoCo 失败缺少首错')
            return verdict, geometry['first_unmet']
    return verdict, None


def certify(key, version, plan, binding, modules, out, backend):
    # Preserve task order, including when the operator replays the generated plan via rsq.
    source = json.dumps(plan, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / 'modules').mkdir()
        for name, blob in modules.items():
            put(root / 'modules' / f'{name}.json', blob)
        assembly, resolved, _ = machine.resolve(plan, root)
        outputs, edges = _required(resolved['program'])
        blocks = sorted({signal for _, signal in outputs})
        require(0 < len(blocks) <= 16, '认证需要模块内 1~16 个可置高的输出，纯运动需另做轨迹反例')
        proof = machine.certify(plan, source, root, out, backend, blocks)

    certificate = out / 'certification.json'
    require(certificate.read_bytes() == encode(proof), '机器认证报告与返回结果不符')
    evidence = {
        f.relative_to(out).as_posix(): file_digest(f)
        for f in out.rglob('*')
        if f.is_file() and f != certificate
    }
    require(
        evidence == proof['files']
        and evidence['plan.json'] == sha(source)
        and all(evidence[path] == digest for path, digest in resolved['modules'].items()),
        '机器认证证据变化',
    )

    def case(signal=None):
        flags = ['--block', signal] if signal else []
        return {
            'expect_ok': signal is None,
            'argv': ['simulate', 'plan.json', '--backend', backend, *flags],
        }

    cases = {
        'format': 'rsq.ability-cases/1',
        'name': key,
        'version': version,
        'backend': backend,
        'plan': sha(source),
        'modules': resolved['modules'],
        'binding': binding,
        'positive': case(),
        'negatives': [case(s) for s in blocks],
        'certify': [
            'certify',
            'plan.json',
            '--backend',
            backend,
            *(arg for signal in blocks for arg in ('--block', signal)),
        ],
    }
    put(out / 'cases.json', cases)
    sites = proof['invocations']
    choice = resolved.get('native_choice')
    branches = ('low', 'high') if choice else (None,)
    by_site = {(row.get('branch'), row['site']): row['module'] for row in sites}
    roots = [r for r in sites if r['module'] == key and r['parent'] is None]
    covered = {(r['module'], s) for r in sites for s in r['detected']}
    reached = {
        (by_site.get((r.get('branch'), r['parent'])), r['module'])
        for r in sites
        if r['parent'] is not None
    }
    missing = {'outputs': sorted(outputs - covered), 'calls': sorted(edges - reached)}
    report = {
        'ok': False,
        'status': 'failed',
        'backend': backend,
        'physical': False,
        'scope': 'unverified',
        'name': key,
        'version': version,
        'plan': cases['plan'],
        'binding': binding,
        'blocks': blocks,
        'positive': proof['positive'],
        'invocations': len(sites),
        'negatives': len(proof['negatives']),
        'certification': file_digest(certificate),
    }
    if not proof['ok']:
        return dict(report, first_unmet=proof['first_unmet'], missing=missing)
    require(
        proof['positive'] is True
        and proof['certified'] is (backend == 'mujoco')
        and not proof['unexercised']
        and not proof['undetected']
        and proof['backend'] == backend
        and proof['plan'] == cases['plan']
        and proof['modules'] == cases['modules']
        and set(proof['local_checks']) == set(modules)
        and len(by_site) == len(sites)
        and {r.get('branch') for r in sites} == set(branches)
        and all(parent is not None for parent, _ in reached)
        and all(
            sum(r.get('branch') == b and r['task'] == binding['task'] for r in roots) >= binding['calls']
            for b in branches
        )
        and all(r['outputs'] and set(r['outputs']) == set(r['detected']) for r in sites)
        and [c['blocked'] for c in proof['negatives']] == blocks
        and all(c['detected_by'] and c['first_unmet'] for c in proof['negatives']),
        '认证结果和本次规划、调用或故障集合不一致',
    )
    if any(missing.values()):
        return dict(report, first_unmet=dict(reason='存在未覆盖的输出或调用边', **missing))
    moving = []
    for branch in branches:
        rows = [r for r in sites if r.get('branch') == branch]
        branch_roots = [r for r in roots if r.get('branch') == branch]
        positive = out / 'positive' / (branch or '')
        _, failure = _verdict(positive, True, backend)
        if failure is not None:
            return dict(report, first_unmet=failure, trial=positive.relative_to(out).as_posix())
        trace = _trace(positive, choice, branch)
        ids = _motion(assembly, trace, branch_roots)
        if choice:
            moving.extend({'branch': branch, 'site': site} for site in ids)
            observed = certification.effects(trace)
        else:
            moving.extend(ids)

        for i, signal in enumerate(blocks):
            folder = out / f'negative-{i}' / (branch or '')
            expected = False if any(signal in r['outputs'] for r in rows) else None
            verdict, failure = _verdict(folder, expected, backend)
            if failure is not None:
                return dict(report, first_unmet=failure, trial=folder.relative_to(out).as_posix())
            if choice:
                # Aggregate detected_by can hide a miss at the same site in the other branch.
                certification.attribute(observed, signal, _trace(folder, choice, branch), verdict)
        if choice:
            require(
                encode([dict(r, branch=branch) for r in observed]) == encode(rows),
                f'{branch} 分支的输出或局部检出记录与轨迹不符',
            )
    scope = 'motion_' + backend if len(moving) == len(roots) else 'signals'
    return dict(
        report,
        ok=True,
        status='tested' if backend == 'mujoco' else 'logic_only',
        scope=scope,
        moving_calls=moving,
        root_calls=len(roots),
    )
