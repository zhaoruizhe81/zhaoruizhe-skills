"""Make one data-only v3 export and splice its calls into a copy of a task."""

import json
import re
from copy import deepcopy
from pathlib import Path, PureWindowsPath

from planning import require, unique

from . import behaviors, controller
from .behaviors import name
from .project import encode, file_digest, put, sha


def fields(row, required, optional='', label='请求'):
    keys = set(required.split())
    require(isinstance(row, dict), f'{label} 需要 JSON 对象')
    require(keys <= row.keys(), f'{label} 缺少 {sorted(keys - row.keys())}')
    extra = row.keys() - keys - set(optional.split())
    require(not extra, f'{label} 多余字段 {sorted(extra)}')


def read(path):
    require(path.is_file() and not path.is_symlink(), f'缺少普通文件 {path}')
    require(path.stat().st_size <= 4 * 1024**2, f'输入超过 4 MiB {path}')
    blob = path.read_bytes()
    data = json.loads(blob.decode('utf-8-sig'), object_pairs_hook=unique)
    require(isinstance(data, dict), f'{path.name} 需要 JSON 对象')
    encode(data)  # Also reject non-finite numbers before interpreting the request.
    return data, blob


def relative(root, value):
    require(isinstance(value, str) and value.endswith('.json'), '需要相对 JSON 文件名')
    item = Path(value)
    require(
        item.as_posix() == value
        and not PureWindowsPath(value).drive
        and '\\' not in value
        and not item.is_absolute()
        and '..' not in item.parts,
        f'相对路径越界 {value}',
    )
    for part in item.parts:
        root = root / part
        require(not root.is_symlink(), f'输入路径含符号链接 {value}')
    return root


class Inputs:
    """On replay, read only fixed snapshot names, never a path supplied by the archive."""

    def __init__(self, path, replay=False):
        self.path, self.replay = path, replay
        self.raw, blob = read(path)
        self.files = {'request.json': blob}
        self.pins = {path: sha(blob)}

    def resolve(self, test, key):
        obj, root = test[key], self.path.parent
        if isinstance(obj, str):
            target = key + '.json'
            path = root / target if self.replay else relative(root, obj)
            obj, data = read(path)
            self.files[target] = data
            self.pins[path] = sha(data)
            root = path.parent
        require(isinstance(obj, dict), f'{key} 需要对象或相对 JSON 路径')
        if key == 'plan' and not self.replay:
            _, files = behaviors.registry(obj.get('modules', []), root)
            for filename, blob in files.items():
                self.pins[relative(root, filename)] = sha(blob)
        return deepcopy(obj)

    def unchanged(self):
        for path, digest in self.pins.items():
            require(not path.is_symlink() and file_digest(path) == digest, f'运行期间输入变化 {path}')

    def save(self, dest):
        self.unchanged()
        (dest / 'source').mkdir()
        for filename, blob in self.files.items():
            put(dest / 'source' / filename, blob)


def actions(steps):
    for step in steps:
        require(isinstance(step, dict) and 'op' in step, '动作需要 op')
        yield step
        if step['op'] == 'repeat':
            yield from actions(step['steps'])
        elif step['op'] == 'if':
            for branch in ('then', 'else'):
                yield from actions(step[branch])


def _selection(plan, spec, extracting):
    program = plan['program']
    require(isinstance(program, dict) and program, '需要有任务的 v3 规划')
    task = spec.get('task', next(iter(program)) if len(program) == 1 else None)
    require(name(task) in program, f'找不到任务 {task}')
    steps = program[task]
    n = len(steps)
    span = spec.get('range', [0 if extracting else n, n])
    require(
        isinstance(span, list)
        and len(span) == 2
        and all(type(i) is int for i in span)
        and 0 <= span[0] <= span[1] <= n
        and (not extracting or span[0] < span[1]),
        f'{task}.range 需为从 0 起的左闭右开区间，任务长度 {n}',
    )
    return task, steps, span


def _extract(plan, spec, params):
    _, rows, (start, end) = _selection(plan, spec, True)
    steps = deepcopy(rows[start:end])
    slots = spec['slots']
    require(isinstance(slots, dict) and slots.keys() == params.keys(), 'slots 应覆盖所有参数')
    args = {}
    for key, paths in slots.items():
        require(isinstance(paths, list) and paths, f'{key} 缺少字段位置')
        for path in paths:
            require(isinstance(path, str) and path, f'{key} 字段位置无效')
            node = steps
            for token in path.split('.'):
                parent = node
                if isinstance(parent, list):
                    require(re.fullmatch(r'0|[1-9][0-9]*', token), f'无效数组下标 {path}')
                    token = int(token)
                    require(token < len(parent), f'数组下标越界 {path}')
                else:
                    require(isinstance(parent, dict) and token in parent, f'字段不存在或重叠 {path}')
                node = parent[token]
            behaviors.value(params[key], node)
            require(encode(args.setdefault(key, node)) == encode(node), f'{key} 对应的原始值不一致')
            parent[token] = '$' + key
    require(encode(behaviors.substitute(steps, args)) == encode(rows[start:end]), '回填后动作变化')
    return steps, args


def declaration(inputs, modules):
    raw = inputs.raw
    extracting = 'extract' in raw
    fields(
        raw,
        'op name version params checks ' + ('extract' if extracting else 'steps test'),
        'description tags dependencies backend',
    )
    params = raw['params']
    require(isinstance(params, dict), 'params 需要对象')
    require(len({k.lower() for k in params}) == len(params), '参数名称大小写冲突')
    desc, tags = raw.get('description', ''), raw.get('tags', [])
    require(isinstance(desc, str) and len(desc) <= 512, 'description 最多 512 字')
    require(
        isinstance(tags, list)
        and len(tags) <= 32
        and all(isinstance(x, str) and x.strip() == x and 0 < len(x) <= 64 for x in tags)
        and len({x.casefold() for x in tags}) == len(tags),
        'tags 需要至多 32 个不重复的短标签',
    )
    if extracting:
        spec = raw['extract']
        fields(spec, 'plan slots', 'task range', 'extract')
        plan = inputs.resolve(spec, 'plan')
        _check_plan(plan, modules, True)
        steps, args = _extract(plan, spec, params)
        test = dict(plan=plan, args=args, **{k: spec[k] for k in ('task', 'range') if k in spec})
        if 'range' not in test:
            test['range'] = [0, len(steps)]
    else:
        steps, test = raw['steps'], raw['test']
    export = {'params': params, 'steps': steps, 'checks': raw['checks']}
    used = {name(s['name']) for s in actions(steps) if s['op'] == 'call'}
    listed = {d['name'] for d in raw.get('dependencies', [])}
    require(used == listed, f'dependencies 必须精确匹配直接调用 {sorted(used)}')
    return encode({'version': 1, 'exports': {raw['name']: export}}), test


def _check_plan(plan, modules, extracting):
    # Existing modules may be reused only if their exact bytes belong to this closure.
    refs = plan.get('modules', [])
    require(isinstance(refs, list), '规划 modules 应为数组')
    approved = {sha(blob): blob for blob in modules.values()}
    exports = {}
    for ref in refs:
        fields(ref, 'path sha256', label='原规划模块')
        require(ref['sha256'] in approved, f'原规划含未锁定模块 {ref["path"]}')
        exports.update(json.loads(approved[ref['sha256']])['exports'])
    if extracting:
        controller.prepare(plan, exports)
    else:
        behaviors.expand(plan['program'], exports)


def _signal_fixture():
    return {
        'links': [
            {
                'id': 'Idle',
                'parent': 'base',
                'joint': 'prismatic',
                'origin': [0] * 6,
                'axis': [1, 0, 0],
                'limits': [0, 1],
                'speed': 1,
                'shapes': [{'kind': 'box', 'size': [0.01] * 3, 'pose': [0] * 6}],
            }
        ],
        'tools': {'Tip': {'link': 'Idle', 'pose': [0] * 6}},
    }


def bind(inputs, key, test, modules):
    """Preserve every existing check and every action outside the selected interval."""
    require(isinstance(test, dict), 'test 需要对象')
    if 'plan' in test:
        fields(test, 'plan args', 'task range', 'test')
        extracting = 'extract' in inputs.raw
        plan = deepcopy(test['plan']) if extracting else inputs.resolve(test, 'plan')
        if not extracting:
            _check_plan(plan, modules, False)
        task, steps, (start, end) = _selection(plan, test, False)
        fixture = 'plan'
    else:
        fields(test, 'args', 'assembly task checks name dt timeout obstacles', 'test')
        fixture = 'assembly' if 'assembly' in test else 'signals'
        if fixture == 'signals':
            for data in modules.values():
                for export in json.loads(data)['exports'].values():
                    require(
                        all(
                            s['op'] not in ('joint', 'line', 'move', 'guard')
                            for s in actions(export['steps'])
                        )
                        and all(c['kind'] in ('pulse', 'signal', 'duration') for c in export['checks']),
                        '涉及机构的能力需在 test 中给出 assembly 或 plan',
                    )
            require(
                'obstacles' not in test
                and all(c['kind'] in ('pulse', 'signal', 'duration') for c in test.get('checks', [])),
                '纯信号试验仅允许时间和信号要求',
            )
        task, steps, start, end = test.get('task', 'Process'), [], 0, 0
        plan = dict(
            version=3,
            name=test.get('name', 'AbilityTest'),
            program={name(task): steps},
            assembly=inputs.resolve(test, 'assembly') if fixture == 'assembly' else _signal_fixture(),
            checks=test.get('checks', [{'kind': 'duration', 'maximum': test.get('timeout', 60)}]),
            **{k: test[k] for k in ('dt', 'timeout', 'obstacles') if k in test},
        )
    args = test['args'] if isinstance(test['args'], list) else [test['args']]
    require(0 < len(args) <= 256 and all(isinstance(a, dict) for a in args), '需要 1~256 组 args')
    steps[start:end] = [{'op': 'call', 'name': key, 'args': a} for a in args]
    plan['modules'] = [{'path': f'modules/{k}.json', 'sha256': sha(modules[k])} for k in sorted(modules)]
    return plan, {'fixture': fixture, 'task': task, 'range': [start, end], 'calls': len(args)}
