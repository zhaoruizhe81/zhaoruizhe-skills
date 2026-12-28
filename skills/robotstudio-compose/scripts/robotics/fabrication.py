"""P50 固定轴传动几何、装配与准静态制造初筛。"""

import json
from pathlib import Path

import numpy as np
from planning import require, unique

from . import topology
from .fabrication_design import Design
from .project import encode, put, sha
from .topology_model import fields


def _json(blob):
    obj = json.loads(blob.decode('utf-8-sig'), object_pairs_hook=unique)
    require(isinstance(obj, dict), '方案与依赖均须为 JSON 对象')
    encode(obj)
    return obj


def _read(path):
    require(path.is_file() and not path.is_symlink(), f'输入须为普通文件 {path.name}')
    return path.read_bytes()


def _resolve(plan, data, files, sources):
    from .workcell import _dependency

    fields(data, 'version material process service_factor min_safety hours loads shafts stages',
           'morphology topology topology_sha256', 'fabrication')
    require(type(data['version']) is int and data['version'] == 1, '制造方案需要 version=1')
    kinds = data.keys() & {'morphology', 'topology'}
    require(len(kinds) == 1, '需指定 topology 或 morphology 之一')
    kind = kinds.pop()
    ref = data[kind]
    require(isinstance(ref, dict), '拓扑或机构需求须为对象')
    if 'path' in ref:
        fields(ref, 'path sha256', 'scope', kind)
        scope = ref.get('scope', 'plan')
        require(scope in ('plan', 'examples') and isinstance(ref['path'], str) and
                ref['path'].endswith('.json') and '\x00' not in ref['path'], '引用须为限定目录下的 JSON')
        root = plan.parent if scope == 'plan' else Path(__file__).resolve().parents[2] / 'examples'
        path = _dependency(root, ref['path'])
        part = root
        for name in path.relative_to(root).parts:
            part /= name
            require(not part.is_symlink(), '引用路径不得含符号链接')
        source = sources[path] = _read(path)
        require(sha(source) == ref['sha256'], f'{kind} 原始文件指纹不符')
        ref = _json(source)
    else:
        source = encode(ref)
        ref = _json(source)
    if kind == 'morphology':
        from . import morphology

        require('topology_sha256' in data, '生成机构须锁定 topology_sha256')
        selected, verdict = morphology._search(morphology.Request(ref))
        require(verdict['ok'], f'机构搜索未选中可行方案 {verdict["first_unmet"]}')
        files.update({'morphology.json': source, 'search.json': selected['search.json']})
        source = selected['topology.json']
    if 'topology_sha256' in data:
        require(sha(source) == data['topology_sha256'], '选定拓扑指纹与制造方案不符')
    files['topology.json'] = source
    return kind, _json(source)


def _compute(plan):
    plan = Path(plan)
    raw = _read(plan)
    data, files, sources = _json(raw), {'source.json': raw}, {plan: raw}
    kind, spec = _resolve(plan, data, files, sources)
    try:
        with np.errstate(invalid='raise', over='raise', divide='raise'):
            model = topology.Model(spec)
            require(model.ratios, '拓扑没有可校核的传动，纯连杆与混联腕不适用')
            motion, verdict = topology._build(model, files['topology.json'])
            require(verdict['ok'], f'拓扑重放失败 {verdict["first_unmet"]}')
            files.update({'graph.json': motion['topology.json'], 'plan.json': motion['plan.json'],
                          'motion.json': motion['result.json'], 'kinematics.json': motion['trace.json']})
            design = Design(data, spec, model, _json(motion['trace.json']))
            report, assembly, obj, svg = design.compute()
    except (ArithmeticError, np.linalg.LinAlgError) as exc:
        raise ValueError('校核超出数值范围') from exc
    files.update({'calculation.json': encode(report), 'assembly.json': encode(assembly),
                  'assembly.obj': obj, 'drawing.svg': svg})
    failures = report['issues']
    factors = [r['factor'] for r in report['stresses'] if r['factor'] is not None]
    result = dict(name=model.name, ok=not failures, status='failed' if failures else 'screened',
                  fingerprint=sha(raw), origin=kind, topology_sha256=sha(files['topology.json']),
                  v3_replayed=verdict['v3_replayed'], frames=verdict['frames'], stages=len(model.ratios),
                  pairs=assembly['pairs'], conflicts=len(assembly['conflicts']),
                  minimum_factor=min(factors, default=None), issues=len(failures),
                  first_unmet=failures[0] if failures else None,
                  delivered=False, verified_contacts=False, certified=False)
    if kind == 'morphology':
        result['morphology_sha256'] = sha(files['morphology.json'])
    files['result.json'] = encode(result)
    files['manifest.json'] = encode(dict(version=1, files={k: sha(v) for k, v in files.items()}))
    require(all(_read(path) == content for path, content in sources.items()), '计算期间输入发生变化')
    return files, result


def run(plan: Path, out: Path) -> dict:
    """从原始需求或拓扑生成新证据目录。有效的机械反例同样归档。"""
    out = Path(out)
    require(not out.exists() and not out.is_symlink(), '制造校核输出必须是新目录')
    files, result = _compute(plan)
    out.mkdir(parents=True, exist_ok=False)
    for key, blob in files.items():
        put(out / key, blob)
    return result


def audit(plan: Path, directory: Path) -> dict:
    """先从外部输入完整重建，再从归档控制帧独立重放端口、插补、机械校核。"""
    directory = Path(directory)
    require(directory.is_dir() and not directory.is_symlink(), '制造证据目录缺失或为符号链接')
    entries = list(directory.iterdir())
    require(all(f.is_file() and not f.is_symlink() for f in entries), '制造证据只接受普通文件')
    files, result = _compute(plan)
    require({f.name for f in entries} == files.keys(), '制造证据缺失或存在多余文件')
    for key, expected in files.items():
        path = directory / key
        require(path.stat().st_size == len(expected) and _read(path) == expected,
                f'按原始输入重放不符 {key}')
    spec = _json(_read(directory / 'topology.json'))
    model = topology.Model(spec)
    motion = _json(_read(directory / 'motion.json'))
    trace = _json(_read(directory / 'kinematics.json'))
    program = _json(_read(directory / 'plan.json'))
    q = [np.array(row['q']) for row in trace['frames']]
    observed, metrics = topology.verify(model, program, q, 2 ** motion['refinements'])
    require(encode(observed) == files['kinematics.json'] and all(motion[k] == v for k, v in metrics.items()),
            '归档控制帧或刚体端口重放不符')
    design = Design(_json(_read(directory / 'source.json')), spec, model, observed)
    report, assembly, obj, svg = design.compute()
    require(encode(report) == files['calculation.json'] and encode(assembly) == files['assembly.json'] and
            obj == files['assembly.obj'] and svg == files['drawing.svg'], '从归档轨迹复算传动或几何不符')
    return dict(result, reproduced=True, archived_replay=True)
