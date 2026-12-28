"""有界机械拓扑搜索、原题测量、接触验收及整批复算。"""

import json
import math
from collections import Counter, deque
from pathlib import Path
from tempfile import TemporaryDirectory

from planning import load, require, unique

from . import machine, topology
from .morphology_search import Request, State
from .project import encode, put, sha


def _measure(req, assembly, trace, motion, physical, drives=None):
    """原题给定时刻逐工具验收。用实际树轴恢复圈数，保留引擎实测偏差上界。"""
    frames, dt = trace['frames'], trace['dt']
    require(
        assembly.names == motion['v3_axes'] and len(frames) == len(motion['frames']),
        '控制重放与拓扑轨迹的轴序或帧数不符',
    )
    order = [motion['axes'].index(k) for k in assembly.names]
    for observed, expected in zip(frames, motion['frames']):
        require(
            observed['t'] == expected['t'] and observed['q'] == [expected['q'][j] for j in order],
            '控制重放偏离已验证的传动轨迹',
        )
    peaks = physical['peaks']
    position = peaks['trace_tool_position']['error']
    rotation = peaks['trace_tool_rotation']['error']
    signs = {link['id']: link['axis'][2] for link in assembly.spec['links'] if link['joint'] == 'revolute'}
    report = {
        'position_margin': position,
        'rotation_margin': rotation,
        'max_error': 0.0,
        'samples': [],
        'first_unmet': None,
    }
    if req.version == 1:
        drives = {'Motor': req.drive}
    for i, t in enumerate(req.times):
        frame = frames[round(t / dt)]
        require(
            abs(frame['t'] - t) < 1e-9 and all(
                abs(frame['q'][assembly.names.index(key)] - law['points'][i][1]) < 1e-9
                for key, law in drives.items()),
            '目标时刻或输入轴实测偏离原题',
        )
        for goal in req.targets:
            tool, target = goal['tool'], goal['poses'][i]
            actual = frame['tools'][tool]
            turns = sum(
                frame['q'][j] * signs[assembly.names[j]] for j in assembly.indices(tool) if assembly.names[j] in signs
            )
            reference = (goal['poses'][0][3] if len(target) == 4 else 0) + turns
            yaw = actual[5] + math.tau * round((reference - actual[5]) / math.tau)
            meters = math.dist(actual[:3], target[:3]) + position
            radians = abs(yaw - target[3]) + rotation if len(target) == 4 else 0.0
            sample = {
                'tool': tool,
                't': t,
                'target': target,
                'actual': [*actual[:3], yaw] if len(target) == 4 else actual[:3],
                'position_bound': meters,
                'yaw_bound': radians if len(target) == 4 else None,
            }
            report['samples'].append(sample)
            report['max_error'] = max(report['max_error'], meters / req.tol, radians / req.yaw_tol)
            if not report['first_unmet'] and (meters > req.tol or radians > req.yaw_tol):
                report['first_unmet'] = dict(code='target', **sample)
    return report


def _evaluate(req, row):
    source = encode(row['topology'])
    with TemporaryDirectory() as temp:
        path, out = Path(temp) / 'input.json', Path(temp) / 'motion'
        put(path, source)
        result = row['motion'] = topology.run(path, out)
        if not result['ok']:
            row['first_unmet'] = result['first_unmet']
            return None
        plan = (out / 'plan.json').read_bytes()
        motion = load(out / 'trace.json')
        if req.version == 2:
            graph = (out / 'topology.json').read_bytes()
    assembly, program, _ = machine.resolve(json.loads(plan), Path('.'))
    verdict, evidence = machine.simulate(assembly, program, 'mujoco')
    physical = evidence['mujoco.json']
    row['engine'] = {k: physical[k] for k in ('ok', 'version', 'steps', 'contact_count', 'first_unmet')}
    row['engine']['fingerprint'] = sha(encode(physical))
    # 固定障碍物也在拓扑中，首帧相邻穿入不可当作已有配合放行。
    overlaps = physical.get('exemptions', {}).get('initial_overlap', [])
    if overlaps:
        row['first_unmet'] = dict(code='initial_overlap', t=0, **overlaps[0])
        return None
    if not verdict['ok']:
        row['first_unmet'] = verdict['first_unmet']
        return None
    checked = _measure(req, assembly, evidence['trace.json'], motion, physical, row['topology']['drives'])
    if checked['first_unmet']:
        row['first_unmet'] = checked['first_unmet']
        return None
    metrics = row['metrics']
    row.update(ok=True, score=[metrics['joints'], metrics['volume'], checked['max_error'], row['index']])
    files = {
        'topology.json': source,
        'plan.json': plan,
        'measurements.json': encode(checked),
        'trace.json': encode(evidence['trace.json']),
        'mujoco.json': encode(physical),
        'model.xml': evidence['model.xml'],
    }
    if req.version == 2:
        row['score'][2:2] = [metrics['moving_drives'], -metrics['actuation_margin']]
        files.update({'kinematics.json': encode(motion), 'graph.json': graph})
    return files


def _search(req):
    if req.version == 2:
        from .topology_search import proposals, stock

        pairs = stock(req)
        rows, best, files = [], None, {}
        complete = True
        for row in proposals(req, pairs):
            if len(rows) == req.budget:
                complete = False
                break
            rows.append(row)
            if row['stage'] != 'actuation' or row['first_unmet']:
                continue
            payload = _evaluate(req, row)
            if payload and (best is None or row['score'] < best):
                best, files = row['score'], payload
        space = dict(pins=req.points, grounded=req.ground, pairs=pairs, tips=req.tips)
        if req.intersections:
            space['constructions'] = req.constructions
        return _rank(req, rows, files, complete, space=space)

    queue = deque([(None, State.initial(req))])
    rows, best, files = [], None, {}
    complete = True
    while queue and complete:
        parent, state = queue.popleft()
        for proposed in state.extend(req):
            if len(rows) == req.budget:
                complete = False
                break
            metrics, issue = proposed.screen(req)
            assigned = len(proposed.spec['tools'])
            row = {
                'index': len(rows),
                'parent': parent,
                'assigned': assigned,
                'topology': proposed.spec,
                'metrics': metrics,
                'first_unmet': issue,
                'decision': 'rejected',
                'ok': False,
            }
            rows.append(row)
            if issue:
                continue
            if assigned < len(req.targets):
                row.update(decision='prefix', ok=None)
                queue.append((row['index'], proposed))
                continue
            payload = _evaluate(req, row)
            if payload and (best is None or row['score'] < best):
                best, files = row['score'], payload
    return _rank(req, rows, files, complete)


def _rank(req, rows, files, complete, **details):
    ranked = sorted((row for row in rows if row['ok']), key=lambda r: r['score'])
    for rank, row in enumerate(ranked, 1):
        row.update(rank=rank, decision='selected' if rank == 1 else 'outscored')
    ranking = [r['index'] for r in ranked]
    failures = Counter(r['first_unmet']['code'] for r in rows if r['first_unmet'])
    summary = {
        'ok': bool(ranked),
        'status': 'selected' if ranked else 'unsolved',
        'selected': ranking[0] if ranking else None,
        'complete': complete,
        'budget': req.budget,
        'attempted': len(rows),
        'evaluated': sum('motion' in r for r in rows),
        'feasible': len(ranking),
        'failures': dict(failures),
        'verified_contacts': bool(ranked),
        'delivered': False,
        'first_unmet': None,
    }
    if ranked:
        summary.update(
            metrics=ranked[0]['metrics'],
            topology=sha(files['topology.json']),
            plan=sha(files['plan.json']),
            duration=ranked[0]['motion']['duration'],
        )
    else:
        summary['first_unmet'] = {
            'code': 'no_solution' if complete else 'budget_exhausted',
            'first': next((r['first_unmet'] for r in rows if r['first_unmet']), None),
        }
    objective = ['joints', 'volume', 'max_error', 'index']
    if req.version == 2:
        objective[2:2] = ['moving_drives', '-actuation_margin']
        summary['stages'] = dict(Counter(row['stage'] for row in rows))
        if ranked:
            summary['drives'] = ranked[0]['motors']
    files['search.json'] = encode(dict(summary, candidates=rows, ranking=ranking, objective=objective, **details))
    return files, summary


def _compute(plan):
    source = Path(plan).read_bytes()
    data = json.loads(source.decode('utf-8-sig'), object_pairs_hook=unique)
    encode(data)
    files, summary = _search(Request(data))
    require(Path(plan).read_bytes() == source, '搜索期间原始需求发生变化')
    summary.update(fingerprint=sha(source), search=sha(files['search.json']))
    files['source.json'] = source
    files['result.json'] = encode(summary)
    files['manifest.json'] = encode({'version': 1, 'files': {k: sha(v) for k, v in files.items()}})
    return files, summary


def run(plan: Path, out: Path) -> dict:
    out = Path(out)
    require(not out.exists() and not out.is_symlink(), '机构搜索输出必须为新目录')
    files, summary = _compute(plan)
    out.mkdir(parents=True, exist_ok=False)
    for key, blob in files.items():
        put(out / key, blob)
    return summary


def audit(plan: Path, directory: Path) -> dict:
    directory = Path(directory)
    require(directory.is_dir() and not directory.is_symlink(), '机构搜索证据目录缺失或为符号链接')
    files, summary = _compute(plan)
    entries = list(directory.iterdir())
    require(all(f.is_file() and not f.is_symlink() for f in entries), '机构搜索证据只接受普通文件')
    require({f.name for f in entries} == files.keys(), '机构搜索证据缺失或存在多余文件')
    for key, expected in files.items():
        path = directory / key
        require(
            path.stat().st_size == len(expected) and path.read_bytes() == expected,
            f'按原始需求重新搜索不符 {key}',
        )
    return dict(summary, reproduced=True)
