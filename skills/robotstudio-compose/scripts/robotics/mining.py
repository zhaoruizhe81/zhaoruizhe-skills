"""Train on independent v3 plans, test frozen exports on held-out plans, replay from bytes."""

import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from planning import require

from . import machine, mining_cases, mining_patterns
from .project import encode, file_digest, put, sha
from .skillshelf import _fresh, _inventory
from .skillshelf_plan import actions, bind, fields, read, relative


def _ordered(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()


def _example(item, folder, origin, replay, pins):
    base = origin
    require(isinstance(item, (dict, str)), '示例需为 v3 对象或相对文件名')
    if replay or isinstance(item, str):
        path = origin / folder.name / 'plan.json' if replay else relative(origin, item)
        plan, blob = read(path)
        if isinstance(item, dict):
            require(blob == _ordered(item), '内嵌示例与快照不一致')
        pins[path] = sha(blob)
        base = path.parent
    else:
        plan, blob = item, _ordered(item)
    for ref in plan.get('modules', []):
        fields(ref, 'path sha256', label='示例模块')
        relative(base, ref['path'])
    _, p, files = machine.resolve(plan, base)
    require(len(files) < 16, '需为发现的模块保留一个引用位置')
    require(sum(1 for rows in p['program'].values() for _ in actions(rows)) <= 256,
            '单个示例展开后至多 256 步')
    folder.mkdir()
    put(folder / 'plan.json', blob)
    for name, data in files.items():
        pins[base / name] = sha(data)
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        put(folder / name, data)
    return plan, files, p['program']


def _project(folder, example, bindings, exports, module):
    raw, files, _ = example
    original = deepcopy(raw)
    (folder / 'modules').mkdir(parents=True)
    for i, ref in enumerate(original.get('modules', [])):
        data = files[ref['path']]
        ref['path'] = f'modules/context{i}.json'
        put(folder / ref['path'], data)
    plan = mining_patterns.rewrite(original, bindings)
    plan.setdefault('modules', []).append(dict(path='modules/mined.json', sha256=sha(module)))
    put(folder / 'modules/mined.json', module)
    put(folder / 'plan.json', _ordered(plan))
    put(folder / 'bindings.json', bindings)
    return mining_cases.certify(plan, folder, exports, original)


def _build(path, out, *, replay=False):
    raw, request = read(path)
    fields(raw, 'train targets', 'width require', '发现请求')
    width = raw.get('width', 12)
    require(type(width) is int and 1 <= width <= 16, 'width 应为 1~16 的整数')
    kinds = raw.get('require', [])
    allowed = ('motion', 'perception', 'control', 'composition')
    require(isinstance(kinds, list) and all(k in allowed for k in kinds)
            and len(set(kinds)) == len(kinds), 'require 需要互异的能力类别')
    for key, low in (('train', 2), ('targets', 1)):
        require(isinstance(raw[key], list) and low <= len(raw[key]) <= 8,
                f'{key} 需要 {low}~8 个规划')
    _fresh(out)
    out.mkdir(parents=True)
    source = out / 'source'
    source.mkdir()
    put(source / 'request.json', request)
    pins = {path: sha(request)}

    def load_group(key):
        return [_example(item, source / f'{key}-{i}', path.parent, replay, pins)
                for i, item in enumerate(raw[key])]

    training = load_group('train')
    catalog, exports = mining_patterns.discover([p for p, _, _ in training], width,
                                               programs=[p for _, _, p in training])
    put(out / 'catalog.json', catalog)
    patterns = catalog['patterns']
    module = encode(dict(version=1, exports=exports))
    if patterns:
        put(out / 'library.json', module)

    # The target programs cannot contribute slots, constants, naming or boundaries.
    targets = load_group('targets')
    matches = mining_patterns.match(catalog, [p for p, _, _ in targets])
    put(out / 'matches.json', matches)
    occurrences = [dict(row, name=pat['name']) for pat in patterns for row in pat['occurrences']]
    first = None if patterns else dict(reason='训练规划中未发现跨例变化的重复片段')
    projects, observed, visited = [], set(), set()
    for key, group, rows in (('train', training, occurrences), ('targets', targets, matches)):
        for i, example in enumerate(group):
            selected = [b for b in rows if b['example'] == i]
            label = f'{key}-{i}'
            if not selected:
                projects.append(dict(project=label, bindings=0, calls=0, faults=0, skipped=True))
                if key == 'targets':
                    first = first or dict(project=label, reason='留出规划未匹配到已冻结的能力')
                continue
            proof = _project(out / label, example, selected, exports, module)
            projects.append(dict(project=label, ok=proof['ok'], bindings=len(selected),
                                 calls=len(proof['invocations']), faults=len(proof['faults'])))
            if not proof['ok']:
                first = first or dict(proof['first_unmet'], project=label)
            elif key == 'targets':
                if not any(row['novel'] for row in selected):
                    first = first or dict(project=label, reason='留出规划只重复了已有实参')
                observed.update(row['kind'] for row in proof['invocations'])
                visited.update(row['name'] for row in proof['invocations'])
    missing = sorted({pat['name'] for pat in patterns} - {m['name'] for m in matches if m['novel']})
    if missing or exports.keys() - visited or set(kinds) - observed:
        first = first or dict(reason='留出规划未覆盖全部导出、必需类别或新参数',
                              missing=missing, untested=sorted(exports.keys() - visited),
                              kinds=sorted(set(kinds) - observed))
    require(all(not f.is_symlink() and file_digest(f) == digest for f, digest in pins.items()),
            '发现期间输入变化')
    result = dict(ok=first is None, status='certified' if first is None else 'failed',
                  certified=first is None, physical=False, backend='mujoco', request=sha(request),
                  catalog_sha256=sha(encode(catalog)), module_sha256=sha(module) if patterns else None,
                  roots=list(catalog['training_args']), exports=len(exports),
                  kinds=sorted(observed), projects=projects, first_unmet=first)
    if result['ok']:
        lock = dict(format='rsq.mining-lock/1', request=result['request'],
                    module=result['module_sha256'], files=_inventory(out))
        put(out / 'lock.json', lock)
        result['lock_sha256'] = sha(encode(lock))
    put(out / 'mining.json', result)
    return result


def run(plan: Path, out: Path) -> dict:
    return _build(Path(plan), Path(out))


def _replay(plan, directory, scratch, *, snapshots=False):
    files = _inventory(directory)
    result = _build(plan, scratch, replay=snapshots)
    require(files == _inventory(scratch) == _inventory(directory), '重放与发现记录不一致')
    return dict(result, reproduced=True)


def audit(plan: Path, directory: Path) -> dict:
    try:
        with TemporaryDirectory() as tmp:
            return _replay(Path(plan), Path(directory), Path(tmp) / 'replay')
    except (ValueError, OSError, TypeError, KeyError, IndexError) as exc:
        return dict(ok=False, certified=False, status='failed', reproduced=False,
                    first_unmet=dict(reason=str(exc)))


def reuse(inputs, store, folder):
    """Bind a proved export or a child to fresh arguments without needing a target demonstration."""
    raw = inputs.raw
    fields(raw, 'op test', 'name lock_sha256', '复用请求')
    replay = folder.parent / 'replay'
    result = _replay(store / 'source/request.json', store, replay, snapshots=True)
    require(result['certified'], '未认证的发现记录')
    if 'lock_sha256' in raw:
        require(raw['lock_sha256'] == result['lock_sha256'], '发现记录锁指纹不符')
    exports = read(replay / 'library.json')[0]['exports']
    name = raw.get('name', result['roots'][0] if len(result['roots']) == 1 else None)
    require(isinstance(name, str) and name in exports, '请指定已认证的导出名')
    closure = {}

    def collect(key):
        closure[key] = exports[key]
        for step in exports[key]['steps']:
            if step['op'] == 'call' and step['name'] not in closure:
                collect(step['name'])

    collect(name)
    data = encode(dict(version=1, exports=closure))
    plan, binding = bind(inputs, name, raw['test'], {name: data})
    (folder / 'modules').mkdir(parents=True)
    put(folder / 'modules' / f'{name}.json', data)
    put(folder / 'plan.json', _ordered(plan))
    checked = mining_cases.certify(plan, folder, closure)
    inputs.save(folder)
    summary = dict(ok=checked['ok'], status='bound' if checked['ok'] else 'failed', name=name,
                   binding=binding, certified=checked['ok'], backend='mujoco', physical=False,
                   retested=True, lock_sha256=result['lock_sha256'], module_sha256=sha(data),
                   invocations=len(checked['invocations']), faults=len(checked['faults']),
                   first_unmet=checked['first_unmet'])
    if checked['ok']:
        put(folder / 'binding.json', dict(result=summary, files=_inventory(folder)))
    require(_inventory(store) == _inventory(replay), '复用期间发现记录变化')
    return summary
