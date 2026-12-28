"""Typed, data-only control libraries. A call also installs its local postconditions."""

import hashlib
import math
import re
from pathlib import Path

from planning import load, require

ID = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,30}')
OPS = {
    'joint': 'to',
    'move': 'tool target speed',
    'line': 'tool target speed',
    'delay': 'seconds',
    'set': 'signal value',
    'wait': 'signal value timeout',
    'guard': 'joint value tolerance',
    'if': 'signal value then else',
    'repeat': 'count steps',
    'call': 'name args',
}
CHECKS = {
    'at': 'tool target tolerance',
    'visits': 'tool targets tolerance',
    'duration': 'maximum',
    'signal': 'signal value',
    'pulse': 'signal count minimum',
    'interlock': 'signal tool target tolerance',
    'axis': 'joint value tolerance',
}
TYPES = ('positive', 'number', 'id', 'pose', 'bool', 'count')
ARG_TYPES = {
    'tool': 'id',
    'joint': 'id',
    'signal': 'id',
    'target': 'pose',
    'count': 'count',
    'speed': 'positive',
    'seconds': 'positive',
    'timeout': 'positive',
    'maximum': 'positive',
    'minimum': 'positive',
    'tolerance': 'positive',
    'value': 'bool',
}


def name(value, label='标识符'):
    require(isinstance(value, str) and ID.fullmatch(value), f'{label} 无效 {value}')
    return value


def real(x, label, lo=-1e6, hi=1e6):
    require(type(x) in (int, float) and lo <= x <= hi and math.isfinite(x), f'{label} 数值超限 {x}')
    return x


def exact(row, fields, label):
    require(isinstance(row, dict) and set(row) == set(fields.split()), f'{label} 必须且只能含 {fields}')


def value(kind, x):
    if kind == 'pose':
        require(isinstance(x, list) and len(x) in (3, 6), '目标需 xyz 或 xyz+欧拉角')
        for n in x:
            real(n, 'target')
    elif kind == 'id':
        name(x)
    elif kind == 'count':
        require(type(x) is int and 1 <= x <= 4096, '次数应为 1~4096 的整数')
    elif kind == 'bool':
        require(type(x) is bool, '信号电平需布尔值')
    elif kind in ('positive', 'number'):
        real(x, kind, 1e-9 if kind == 'positive' else -1e6)
    else:
        raise ValueError(f'不支持的参数类型 {kind}')


def substitute(node, args):
    if isinstance(node, str) and node.startswith('$'):
        require(node[1:] in args, f'未声明的参数 {node}')
        return args[node[1:]]
    if isinstance(node, list):
        return [substitute(x, args) for x in node]
    if isinstance(node, dict):
        return {k: substitute(x, args) for k, x in node.items()}
    return node


def _template(kind, item, params):
    if isinstance(item, str) and item.startswith('$'):
        actual = params.get(item[1:])
        require(actual is not None, f'未声明的参数 {item}')
        widening = {'number': ('positive', 'count'), 'positive': ('count',)}
        require(
            actual == kind or actual in widening.get(kind, ()),
            f'{item} 参数类型 {actual} 不适用于 {kind}',
        )
    elif kind == 'pose' and isinstance(item, list):
        require(len(item) in (3, 6), '目标需 xyz 或 xyz+欧拉角')
        for n in item:
            _template('number', n, params)
    else:
        value(kind, item)


def _validate_exports(exports):
    """Validate every branch before a module can be discovered, including uncalled exports."""
    edges = {key: set() for key in exports}

    def walk(key, rows, check=False, level=0):
        require(level <= 12 and isinstance(rows, list) and rows, '动作为空或嵌套过深')
        params = exports[key]['params']
        tag, table = ('kind', CHECKS) if check else ('op', OPS)
        for row in rows:
            op = row.get(tag) if isinstance(row, dict) else None
            require(isinstance(op, str) and op in table, f'{key} 未知 {tag} {op}')
            exact(row, tag + ' ' + table[op], key + '/' + op)
            if op == 'call':
                target = name(row['name'])
                require(target in exports, f'{key} 引用了未加载的能力 {target}')
                edges[key].add(target)
                fields = exports[target]['params']
                require(
                    isinstance(row['args'], dict) and row['args'].keys() == fields.keys(),
                    f'{target} 参数不匹配',
                )
                for k, kind in fields.items():
                    _template(kind, row['args'][k], params)
                continue
            for field in table[op].split():
                item = row[field]
                if field in ('steps', 'then', 'else'):
                    walk(key, item, level=level + 1)
                elif field == 'to':
                    require(isinstance(item, dict) and item, 'joint.to 需要目标轴')
                    for axis, angle in item.items():
                        name(axis)
                        _template('number', angle, params)
                elif field == 'targets':
                    require(isinstance(item, list) and 0 < len(item) <= 1024, 'visits.targets 超限')
                    for goal in item:
                        _template('pose', goal, params)
                else:
                    kind = 'number' if field == 'value' and op in ('axis', 'guard') else ARG_TYPES[field]
                    _template(kind, item, params)
                    if not isinstance(item, str) and field in ('seconds', 'timeout', 'speed'):
                        real(item, field, 1e-6, 100 if field == 'speed' else 3600)

    for key, row in exports.items():
        walk(key, row['steps'])
        walk(key, row['checks'], check=True)
    # Follow references only after combining the files. Cross-file calls are valid.
    seen = {}

    def depth(key, stack):
        require(key not in stack and len(stack) < 12, f'能力递归或嵌套过深 {key}')
        if key not in seen:
            seen[key] = 1 + max((depth(child, (*stack, key)) for child in edges[key]), default=0)
        return seen[key]

    for key in exports:
        require(depth(key, ()) <= 12, f'能力嵌套过深 {key}')


def module(path):
    path = Path(path)
    require(path.is_file() and path.stat().st_size <= 1024**2, f'能力包缺失或超过 1 MiB {path}')
    data = path.read_bytes()
    raw = load(path)
    require(path.read_bytes() == data, '读取时能力包变化')
    exact(raw, 'version exports', '能力包')
    require(type(raw['version']) is int and raw['version'] == 1, '能力包版本不匹配')
    exports = raw['exports']
    require(isinstance(exports, dict) and 0 < len(exports) <= 64, '能力包应有 1~64 个导出')
    for key, row in exports.items():
        name(key)
        exact(row, 'params steps checks', key)
        require(isinstance(row['params'], dict) and len(row['params']) <= 32, f'{key} 参数列表无效')
        for field, kind in row['params'].items():
            name(field)
            require(kind in TYPES, f'{key} 参数 {field} 类型无效')
        for k in ('steps', 'checks'):
            require(isinstance(row[k], list) and 0 < len(row[k]) <= 256, f'{key} 缺少 {k} 或过长')
    return dict(sha256=hashlib.sha256(data).hexdigest(), exports=exports), data


def registry(modules, root):
    require(isinstance(modules, list) and len(modules) <= 16, 'modules 需为至多 16 个能力包的列表')
    exports, files = {}, {}
    reserved = {x.lower() for x in OPS}
    for row in modules:
        exact(row, 'path sha256', '模块引用')
        filename = row['path']
        require(
            isinstance(filename, str)
            and re.fullmatch(r'(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.json', filename),
            '能力包需在规划目录下，以相对路径引用',
        )
        require(
            filename.lower() not in {f.lower() for f in files}
            and filename.split('/')[0].lower()
            not in {
                'plan.json',
                'resolved.json',
                'trace.json',
                'run.json',
                'verdict.json',
                'mujoco.json',
                'model.xml',
                'project.zip',
                'certification.json',
                'positive',
                *(f'negative-{i}' for i in range(16)),
            },
            '能力包文件名冲突',
        )
        path = root / filename
        require(path.resolve().is_relative_to(root.resolve()), '能力包超出规划目录')
        info, data = module(path)
        require(info['sha256'] == row['sha256'], f'能力包指纹变化 {filename}')
        for key, entry in info['exports'].items():
            require(key.lower() not in reserved, f'能力名称冲突 {key}')
            reserved.add(key.lower())
            exports[key] = entry
        files[filename] = data
    _validate_exports(exports)
    return exports, files


def discover(paths):
    items, known = [], {x.lower() for x in OPS}
    require(len(paths or []) <= 16, '一次至多发现 16 个能力包')
    for path in paths or []:
        entry, _ = module(path)
        for key in entry['exports']:
            require(key.lower() not in known, f'能力名称冲突 {key}')
            known.add(key.lower())
        items.append(dict(path=str(path), **entry))
    _validate_exports({key: v for item in items for key, v in item['exports'].items()})
    return dict(
        ok=True,
        version=3,
        units=['m', 'rad', 's'],
        joints=['fixed', 'revolute', 'prismatic'],
        operations=OPS,
        checks=CHECKS,
        modules=items,
        parameter_types=TYPES,
        input=dict(
            required=['version', 'name', 'assembly', 'program', 'checks'],
            optional=['dt', 'timeout', 'obstacles', 'modules', 'inputs', 'native_choice'],
            sensors=dict(
                digital=['initial', 'max_age'],
                analog=['initial', 'threshold', 'max_age'],
                joint=['joint', 'value', 'tolerance'],
                tool=['tool', 'target', 'tolerance'],
            ),
            packet=['signal', 'seq', 't', 'value'],
        ),
        parameters=dict(
            defaults=ARG_TYPES,
            numeric_value=['axis', 'guard'],
            to='axis -> number',
            targets='pose[]',
            call={'op': 'call', 'name': 'export', 'args': {'param': '$parameter'}},
        ),
        limits=dict(
            tasks=32,
            signals=64,
            steps=4096,
            depth=12,
            frames=100000,
            native_frames=12000,
            native_min_dt=0.01,
        ),
        native=dict(
            kind='Mechanism',
            driver='SmartComponent',
            hold_input='RSQ_Hold',
            virtual_controller=False,
            native_choice=dict(fields=['input', 'tick'], source='digital', reads=1, tick=[3, 11999]),
        ),
        design=dict(
            topologies=['XYZ', 'RPP'], acceptance='audit-design', optimization='references/synthesis.md'
        ),
        related=dict(
            topology='references/topology.md',
            dynamics='references/dynamics.md',
            control='references/feedback.md',
            ability='references/skillshelf.md',
            rubric='references/challenge.md',
            batch='references/batch.md',
        ),
        entrypoints=[
            'design',
            'audit-design',
            'control',
            'audit-control',
            'ability',
            'certify',
            'lint',
            'compile',
            'simulate',
            'run',
            'audit',
            'build',
            'reopen',
            'verify',
            'accept',
        ],
        reference='references/control.md',
    )


def expand(program, exports):
    require(isinstance(program, dict) and 0 < len(program) <= 32, 'program 需要 1~32 个任务')
    remaining = 4096

    def steps(rows, active=(), depth=0):
        nonlocal remaining
        require(depth <= 12 and isinstance(rows, list) and rows, '动作为空或嵌套过深')
        out = []
        for step in rows:
            remaining -= 1
            require(remaining >= 0, '动作展开超过 4096 步')
            op = step.get('op') if isinstance(step, dict) else None
            require(isinstance(op, str) and op in OPS, f'未知动作 {op}')
            exact(step, 'op ' + OPS[op], op)
            if op == 'call':
                key, args = name(step['name']), step['args']
                require(key in exports and key not in active, f'未加载或递归引用能力 {key}')
                block = exports[key]
                require(
                    isinstance(args, dict) and args.keys() == block['params'].keys(), f'{key} 参数不匹配'
                )
                for field, kind in block['params'].items():
                    value(kind, args[field])
                body = steps(substitute(block['steps'], args), (*active, key), depth + 1)
                out.append(dict(op='enter', name=key))
                out.extend(body)
                out.append(dict(op='leave', name=key, checks=substitute(block['checks'], args)))
            elif op == 'repeat':
                value('count', step['count'])
                for _ in range(step['count']):
                    out.extend(steps(step['steps'], active, depth + 1))
            elif op == 'if':
                out.append(
                    dict(step, **{k: steps(step[k], active, depth + 1) for k in ('then', 'else')})
                )
            else:
                out.append(step)
        return out

    return {name(task): steps(rows) for task, rows in program.items()}
