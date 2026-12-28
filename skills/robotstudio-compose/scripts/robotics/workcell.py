"""One source of validated workcell objects for the CLI, Python clients and executors."""

import json
import math
import shutil
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory

from compile_plan import digest
from planning import load, require, validate

from . import object_graph
from .object_graph import Graph, lookup
from .project import encode, put, sha

FAMILIES = {2: 'platform', 3: 'assembly', 4: 'coupled', None: 'abb'}
FORMAT = 'rsq.workcell/1'
BACKENDS = ('auto', 'offline', 'kinematic', 'mujoco', 'robotstudio')
ACTIONS = ('lint', 'preflight', 'simulate', 'compile', 'stage', 'run', 'audit')


def capabilities(family, bound=False):
    if family == 'coupled':
        return dict(routes={'auto': ['lint'], 'mujoco': ['preflight', 'simulate', 'run', 'audit']},
                    prepend=[], native_binding=False,
                    defaults=dict(preflight='mujoco', simulate='mujoco', run='mujoco'))
    abb = family == 'abb'
    routes = {'auto': ['lint'] if abb else ['lint', 'compile']}
    if abb:
        routes['offline'] = ['preflight', 'simulate']
    else:
        for key in ('kinematic', 'mujoco'):
            routes[key] = ['preflight', 'simulate', 'run', 'audit']
    if family != 'platform' or bound:
        routes['robotstudio'] = ['stage', 'run', 'audit']
    return dict(
        routes=routes,
        prepend=['delay'] if abb else ['delay', 'set', 'wait', 'move'],
        native_binding=bound,
        defaults=dict(
            simulate='offline' if abb else 'kinematic',
            preflight='offline' if abb else 'mujoco' if family == 'assembly' else 'kinematic',
            run={'abb': 'robotstudio', 'platform': 'kinematic', 'assembly': 'mujoco'}[family],
        ),
    )


def _read(path):
    data = load(path)
    require(isinstance(data, dict), f'需要 JSON 对象 {path.name}')
    source = path.read_bytes()
    require(json.loads(source.decode('utf-8-sig')) == data, '读取期间输入变化')
    return data, sha(source)


def _dependency(root, name):
    path = Path(name)
    require(
        name
        and not PureWindowsPath(name).drive
        and '\\' not in name
        and '..' not in path.parts
        and path.as_posix() == name
        and not path.is_absolute(),
        f'依赖相对路径无效 {name}',
    )
    file = root / path
    require(file.resolve().is_relative_to(root.resolve()) and file.is_file(), f'依赖缺失或越界 {name}')
    return file


@dataclass
class Workcell:
    path: Path
    raw: dict
    family: str
    prepared: tuple
    binding: Path | None
    document: dict
    snapshot: Path | None = None

    @property
    def graph(self):
        return self.document['graph']

    @property
    def fingerprint(self):
        return self.document['fingerprint']

    def check_inputs(self):
        doc = self.document
        require(
            sha(encode({k: v for k, v in doc.items() if k != 'fingerprint'})) == self.fingerprint,
            '运行期间统一对象图变化',
        )
        inputs = doc['inputs']
        require(digest(self.path) == inputs['plan'] and load(self.path) == self.raw, '规划原件变化')
        require(bool(self.binding) == bool(inputs['binding']), '设备绑定与模型不符')
        if self.binding:
            require(digest(self.binding) == inputs['binding'], '设备绑定变化')
        for key, expected in inputs['dependencies'].items():
            require(digest(_dependency(self.path.parent, key)) == expected, f'依赖指纹不符 {key}')
        if self.snapshot:
            require(
                encode(load(self.snapshot)) == encode(doc),
                '统一对象图已更改，请用 model --changes 生成新副本',
            )

    def save(self, directory, changes=None):
        """Stage original bytes and assets together. Re-import before publishing."""
        self.check_inputs()
        directory = Path(directory).absolute()
        require(not directory.exists() and not directory.is_symlink(), '模型输出目录必须是新目录')
        raw = amend(self, changes) if changes is not None else self.raw
        directory.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=directory.parent) as tmp:
            staged = Path(tmp) / 'cell'
            inputs = staged / 'input'
            inputs.mkdir(parents=True)
            for key in self.document['inputs']['dependencies']:
                target = inputs / key
                target.parent.mkdir(parents=True, exist_ok=True)
                with (
                    _dependency(self.path.parent, key).open('rb') as reader,
                    target.open('xb') as writer,
                ):
                    shutil.copyfileobj(reader, writer)
            plan = inputs / 'plan.json'
            # Action order and task arbitration must survive an edit, including object key order.
            data = (
                self.path.read_bytes()
                if raw == self.raw
                else (json.dumps(raw, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode()
            )
            put(plan, data)
            binding = None
            if self.binding:
                binding = staged / 'binding.json'
                put(binding, self.binding.read_bytes())
            compiled = load_cell(plan, binding=binding)
            if changes is None:
                require(self.fingerprint == compiled.fingerprint, '模型导出后内容变化')
            put(staged / 'cell.json', compiled.document)
            self.check_inputs()
            require(not directory.exists(), '模型目录已存在')
            staged.rename(directory)
        return load_cell(directory)


def load_cell(path, *, binding=None, fingerprint=None):
    """Accept a source plan, a portable folder or its cell.json. Never trust cached nodes."""
    path = Path(path)
    directory = path.is_dir()
    if directory:
        path = path / 'cell.json'
    # A portable entry point must not fall back to interpreting its index as a plan.
    if directory or path.name.casefold() == 'cell.json':
        require(not path.is_symlink(), '统一模型索引不能为符号链接')
    raw, mark = _read(path)
    if directory or path.name.casefold() == 'cell.json' or 'format' in raw:
        require(raw.get('format') == FORMAT, 'cell.json 必须是 rsq.workcell/1 统一模型索引')
    snapshot = None
    if raw.get('format') == FORMAT:
        require(binding is None, '已封装模型的绑定由 cell.json 固定')
        snapshot = path
        base = path.parent
        path = base / 'input/plan.json'
        require(
            path.resolve().is_relative_to(base.resolve()) and not path.is_symlink(), '模型规划路径越界'
        )
        binding = base / 'binding.json' if (base / 'binding.json').exists() else None
        require(not binding or not binding.is_symlink(), '绑定不能引用符号链接')
        raw, mark = _read(path)
    version = raw.get('version')
    require('version' not in raw or type(version) is int and version in FAMILIES, '不支持的规划版本')
    family = FAMILIES[version]
    graph = Graph(raw)
    dependencies = {}
    binding_mark = None
    require(binding is None or family == 'platform', '仅通用规划可附加 ABB 设备绑定')
    if family == 'platform':
        from .model import normalize

        p = normalize(raw)
        object_graph.platform(graph, p)
        if binding is not None:
            from bridge import translate

            binding = Path(binding)
            data, binding_mark = _read(binding)
            translated, mapping = translate(raw, data)
            object_graph.attach_binding(graph, translated, mapping)
        prepared = (p,)
    elif family == 'assembly':
        from .machine import resolve

        prepared = resolve(raw, path.parent)
        a, p, files = prepared
        dependencies = {k: sha(data) for k, data in files.items()}
        object_graph.mechanism(graph, a, p)
    elif family == 'coupled':
        from .coupled import project

        exp, graph = project(raw, path.parent)
        dependencies = exp.dependencies
        prepared = (exp,)
    else:
        from actions import compile_actions

        from .abb_graph import project

        p = validate(raw, path.parent, check_schedule=False)
        ir = compile_actions(p)
        prepared = (p, ir)
        project(graph, p, ir)
        dependencies = {
            row['step']: row['sha256'] for row in p['assets'].values() if isinstance(row, dict)
        }
    doc = dict(
        format=FORMAT,
        family=family,
        name=exp.p['name'] if family == 'coupled' else raw.get('name', raw.get('title')),
        capabilities=capabilities(family, binding is not None),
        units=dict(length='m', angle='rad', time='s', pose=['x', 'y', 'z', 'roll', 'pitch', 'yaw']),
        inputs=dict(plan=mark, dependencies=dependencies, binding=binding_mark),
        graph=graph.finish(),
    )
    doc['fingerprint'] = sha(encode(doc))
    cell = Workcell(path, raw, family, prepared, binding, doc, snapshot)
    cell.check_inputs()
    require(fingerprint is None or fingerprint == cell.fingerprint, '统一模型与指定指纹不符')
    return cell


def amend(cell, changes):
    """Lower only exposed parameters and portable operations, then recompile the result."""
    require(cell.family != 'coupled', '闭环模型只读，请修改来源后重新生成')
    require(
        isinstance(changes, dict)
        and changes.keys() <= {'fingerprint', 'set', 'prepend'}
        and changes.get('fingerprint') == cell.fingerprint,
        '修改需绑定原始模型 fingerprint',
    )
    values, programs = changes.get('set', {}), changes.get('prepend', {})
    require(
        isinstance(values, dict) and isinstance(programs, dict) and (values or programs),
        '需要 set 或 prepend',
    )
    raw = deepcopy(cell.raw)
    assigned = set()
    for key, fields in values.items():
        slots = cell.graph['edits'].get(key, {})
        require(
            isinstance(fields, dict) and fields and fields.keys() <= slots.keys(),
            f'未知或只读参数 {key}',
        )
        for field, value in fields.items():
            require(type(value) in (int, float) and math.isfinite(value), f'{key}.{field} 需要有限数值')
            prop = slots[field]
            path = prop['path']
            require(tuple(path) not in assigned, f'{key}.{field} 与另一设置指向同一源字段')
            assigned.add(tuple(path))
            if value == prop['value']:
                continue
            unit = prop['source_unit']
            dest = lookup(raw, path[:-1])
            native = (
                math.degrees(value)
                if unit == 'deg'
                else value * 1000
                if unit in ('ms', 'mm', 'mm/s')
                else value
            )
            if unit in ('ms', 'mm/s'):
                require(abs(native - round(native)) < 1e-8, f'{field} 无法精确表示为整数 {unit}')
                native = round(native)
            dest[path[-1]] = native
    for name, ops in programs.items():
        require(
            name in cell.graph['tasks'] and isinstance(ops, list) and 0 < len(ops) <= 128,
            f'无效任务或步骤 {name}',
        )
        task = cell.graph['tasks'][name]['name']
        steps = [_step(cell, task, op, i) for i, op in enumerate(ops, 1)]
        if cell.family == 'abb':
            _abb_prefix(raw, task, steps)
        elif cell.family == 'assembly':
            raw['program'][task][:0] = steps
        else:
            raw['tasks'][task]['steps'][:0] = steps
            # The order check refers to expanded positions, not to the new prelude.
            for c in raw['checks']:
                for k in ('before', 'after'):
                    if c.get(k, '').startswith(task + '/'):
                        c[k] = task + '/' + str(int(c[k].split('/')[1]) + len(steps))
    return raw


def _step(cell, task, row, i):
    require(isinstance(row, dict) and row.keys() <= {'op', 'args', 'refs'}, '步骤限 op、args 和 refs')
    op, args, refs = row.get('op'), row.get('args', {}), row.get('refs', {})
    require(isinstance(args, dict) and isinstance(refs, dict), '步骤参数和引用须为对象')
    if op == 'delay':
        require(
            not refs
            and args.keys() == {'seconds'}
            and type(args['seconds']) in (int, float)
            and 0 < args['seconds'] <= 3600,
            'delay 需要正秒数',
        )
        if cell.family == 'abb':
            ms = args['seconds'] * 1000
            require(abs(ms - round(ms)) < 1e-8, 'ABB 延时须为整数毫秒')
            return dict(op='delay', id=f'prefix{i}', ms=round(ms))
        return dict(op='delay', **args)
    require(cell.family != 'abb', 'ABB 固定握手只允许前置 delay')
    if op in ('set', 'wait'):
        require(refs.keys() == {'signal'} and refs['signal'] in cell.graph['signals'], '信号引用不存在')
        require(args.keys() == ({'value', 'timeout'} if op == 'wait' else {'value'}), f'{op} 参数不符')
        return dict(op=op, signal=refs['signal'].split('/', 1)[1], **args)
    require(
        op == 'move'
        and args.keys() == {'target', 'mode', 'speed'}
        and args['mode'] == 'linear'
        and refs.keys() == {'tool'}
        and refs['tool'] in cell.graph['nodes']
        and refs['tool'].startswith('tool/'),
        '仅支持 delay、set、wait 和给定工具、目标及速度的直线 move',
    )
    tool = refs['tool'].split('/', 1)[1]
    if cell.family == 'platform':
        require(cell.raw['tasks'][task].get('robot') == tool, '该工具不属于此任务')
        return dict(op='move', to=args['target'], speed=args['speed'])
    return dict(op='line', tool=tool, target=args['target'], speed=args['speed'])


def _abb_prefix(raw, task, steps):
    from actions import defaults

    require(task in ('pick', 'spray'), 'ABB 前置步骤只用于控制器任务，每个工件执行一次')
    if 'tasks' not in raw:
        raw['tasks'] = {}
        for role, controller in list(raw['controllers'].items()):
            raw['controllers'][role] = {'name': controller.pop('name')}
            raw['tasks'][role] = dict(controller, controller=role, actions=defaults(role))
    actions = raw['tasks'][task].setdefault('actions', defaults(task))
    used = {a['id'] for a in actions}
    for action in steps:
        index = 1
        while f'prefix{index}' in used:
            index += 1
        action['id'] = f'prefix{index}'
        used.add(action['id'])
    actions[:0] = steps
