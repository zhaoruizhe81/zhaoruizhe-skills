"""Run a v3 controller and a constrained rigid plant on a shared clock."""

import hashlib
import json
from pathlib import Path

from planning import require, unique

from . import controller, coupled_checks, feedback, machine, topology
from .assembly import _fields
from .coupled_closure import Closure
from .executed_motion import Motion
from .project import encode, put, sha
from .rigid import Plant
from .servo import Loop


def _json(data):
    raw = json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique)
    encode(raw)
    require(isinstance(raw, dict), '工程应为 JSON 对象')
    return raw


def _resolve(raw, root, files, dependencies):
    _fields(raw, '闭环工程', 'version physics checks',
            'mechanism topology morphology servo sensors samples bindings')
    require(type(raw['version']) is int and raw['version'] == 4, '需要 version=4')
    sources = raw.keys() & {'mechanism', 'topology', 'morphology'}
    require(len(sources) == 1, 'mechanism、topology 和 morphology 须选一项')
    kind = sources.pop()
    spec = raw[kind]
    require(isinstance(spec, dict), '机构来源须为对象')
    prefix = Path()
    if 'path' in spec:
        _fields(spec, kind, 'path sha256')
        from .workcell import _dependency

        require(isinstance(spec['path'], str) and spec['path'].casefold() != 'plan.json',
                '引用应为相对文件名，plan.json 为模型入口保留名称')
        path = _dependency(root, spec['path'])
        data = path.read_bytes()
        require(sha(data) == spec['sha256'], '机构来源指纹不符')
        dependencies[spec['path']] = sha(data)
        prefix = Path(spec['path']).parent
        files['origin.json'] = data
        spec, root = _json(data), path.parent
    model, initial, demand = None, None, None
    if kind == 'morphology':
        from . import morphology

        if spec.get('version') == 2:
            demand = spec
        selected, result = morphology._search(morphology.Request(spec))
        require(result['ok'], f"机构搜索失败 {result['first_unmet']}")
        files['search.json'] = selected['search.json']
        spec = _json(selected['topology.json'])
    if kind != 'mechanism':
        model = topology.Model(spec)
        if demand is not None:
            model.demand = demand
        design, result = topology._build(model, encode(spec))
        require(result['ok'], f"拓扑规划失败 {result['first_unmet']}")
        files.update({'topology.json': encode(spec), 'graph.json': design['topology.json'],
                      'kinematics.json': design['trace.json'], 'design.json': design['result.json']})
        initial = _json(design['trace.json'])['frames'][0]['q']
        spec = _json(design['plan.json'])
    require('native_choice' not in spec, '原生选择分支请用分支试验，闭环使用 inputs')
    a, p, modules = machine.resolve(spec, root)
    files.update({'plan.json': encode(spec), 'resolved.json': encode(p)})
    for i, (key, blob) in enumerate(modules.items()):
        dependencies[(prefix / key).as_posix()] = sha(blob)
        files[f'module-{i}.json'] = blob
    return kind, model, initial, a, p, spec


class Experiment:
    def __init__(self, raw, root, *, compliance=None):
        self.files, self.dependencies = {}, {}
        self.kind, model, initial, a, p, self.plan = _resolve(raw, root, self.files, self.dependencies)
        self.a, self.p = a, p
        self.drives = list(a.names if model is None else model.drives)
        physics = raw['physics']
        require(isinstance(physics, dict), 'physics 须为对象')
        self.closure = None
        if model is not None and (model.cuts or model.branches or hasattr(model, 'demand')):
            self.closure = Closure(model, initial, physics.get('dt', 0.001))
        extras = {'compliance': compliance} if compliance is not None else {}
        self.plant = Plant(a, p['obstacles'], physics, drives=self.drives, **extras,
                           transmissions=model.ratios if model else (),
                           transform=self.closure.transform if self.closure else None)
        self.files['model.xml'] = self.plant.xml.encode()
        self.loop = Loop(self.plant, self.drives, raw.get('servo', {}), raw.get('sensors', {}))
        self.stride = round(p['dt'] / self.plant.dt)
        require(self.stride >= 1 and abs(self.stride * self.plant.dt - p['dt']) <= 1e-12,
                '控制周期须为物理步长的整数倍')
        self.schedule = feedback._schedule(raw.get('samples', []))
        self.bindings = raw.get('bindings', {})
        require(isinstance(self.bindings, dict), 'bindings 须为模拟输入到传感器的映射')
        for key, channel in self.bindings.items():
            require(p.get('inputs', {}).get(key, {}).get('source') == 'analog' and
                    isinstance(channel, str) and channel in self.loop.bank.channels,
                    f'{key} 须绑定模拟输入与已声明的物理传感器')
            require(self.loop.bank.channels[channel].required,
                    f'{key} 绑定的反馈传感器 {channel} 必须 required=true')
        for packet in self.schedule.values():
            for sample in packet:
                require(isinstance(sample, dict) and isinstance(sample.get('signal'), str) and
                        sample['signal'] not in self.bindings, '采样缺信号名或与传感器绑定冲突')
        self.readings = {}
        coupled_checks.validate(raw['checks'], a, p, physics)
        # The generated topology program has near-exact kinematic checks, already verified above.
        checks = ([] if model else p['checks']) + raw['checks']
        self.metrics = coupled_checks.Measurements(a, checks)
        self.motion = Motion(a, self.loop, checks, model is not None)
        self.online = 'online' in raw.get('servo', {})
        self.physics = physics
        self.failure = None
        self.steps = 0
        self.events = []

    def _inputs(self, tick):
        # Consume only arrived packets. An invalid reading cannot refresh an expired input.
        packet = list(self.schedule.pop(tick, ()))
        for key, name in self.bindings.items():
            sample = self.readings.get(name)
            if sample and sample['valid']:
                packet.append(dict(signal=key, seq=sample['seq'], t=sample['t'], value=sample['value']))
        return packet

    def _observe(self, state, ref, sweep=None, command=None):
        first = state['failure']
        if self.closure and not first:
            first = self.closure.observe(self.plant, state)
        if sweep is not None:
            earlier = sweep.advance()
            if earlier and (not first or earlier['t'] < first['t']):
                first = earlier
        self.metrics.record(state, ref)
        self.motion.record(state, ref, command)
        self.failure = first

    def _advance(self, start, end, write, sweep):
        for i in range(1, self.stride + 1):
            # Preserve scan endpoints exactly, including a subsequent pressure hold.
            ref = list(end) if i == self.stride else [x + (y - x) * (i / self.stride) for x, y in zip(start, end)]
            targets = {k: x for k, x in zip(self.a.names, ref) if k in self.drives}
            cmd = self.loop.step(self.state, targets)
            self.events.extend(cmd['events'])
            if cmd['failure']:
                self.failure = cmd['failure']
                self.files['stop.json'] = encode(cmd)
                return
            state = self.plant.step(cmd['efforts'])
            if state['t'] <= self.state['t']:
                self.failure = state['failure'] or dict(code='clock', t=state['t'], reason='物理时钟未推进')
                self.files['stop.json'] = encode(dict(command=cmd, state=state))
                return
            self.state = state
            self.readings = cmd['samples']
            self.steps += 1
            self._observe(state, ref, sweep, cmd)
            self.failure = self.failure or self.loop.check_travel(state, targets)
            write(encode(dict(state=state, command=cmd)) + b'\n')
            if self.failure:
                return

    def execute(self, write):
        from .rigid_sweep import Sweep

        sweep = Sweep(self.plant, self.physics)
        self.state = self.plant.state()
        self._observe(self.state, self.a.home)
        self.failure = self.failure or sweep.summary()['first_unmet']
        write(encode(dict(state=self.state, command=None)) + b'\n')
        scans = controller.cycles(self.a, self.p, measured=lambda: self.metrics.frames[-1])
        previous = next(scans)
        tick = 0
        try:
            while not self.failure:
                current = scans.send(self._inputs(tick))
                if self.steps + self.stride > 60000:
                    self.failure = dict(code='budget', t=self.state['t'], reason='单次试验超过 60000 个物理步')
                    break
                self._advance(previous['q'], current['q'], write, sweep)
                previous = current
                tick += 1
            scans.throw(ValueError(self.failure['reason']))
        except StopIteration as done:
            trace = done.value
        if not self.failure and not trace['ok']:
            self.failure = dict(trace['first_unmet'], code='controller')
        if not self.failure and self.loop.recovering:
            self.failure = dict(code='recovery_incomplete', t=self.state['t'], reason='终止时仍在预热或恢复')
        if not self.failure and self.online:
            self.failure = self.loop.check_online(self.state)
        if self.schedule and not self.failure:
            self.failure = dict(code='unused_input', t=self.state['t'], tick=min(self.schedule),
                                reason='输入文件含程序结束后的采样')
        checks = self.metrics.finish(trace, self.stride)
        motions, process = self.motion.finish(self.metrics.frames, trace, self.stride)
        if not self.failure:
            for check in checks:
                if not check['ok']:
                    self.failure = dict(code='check', reason='实测未达到验收要求', **check)
                    break
        for constraint in process:
            if not self.failure and not constraint['ok']:
                self.failure = dict(code='pressure_loss', reason='搬运过程中已建立的反力中断', **constraint)
        for motion in motions:
            if not self.failure and not motion['ok']:
                self.failure = dict(code='motion', reason='实测动作未完成或偏离路径', **motion)
        self.files['scans.json'] = encode(trace)
        self.files['actual.json'] = encode(self.metrics.frames[::self.stride])
        ok = self.failure is None
        coverage = sweep.summary()
        result = dict(ok=ok, status='verified' if ok else 'failed', source=self.kind, backend='mujoco',
                    axes=self.a.names, drives=self.drives, dt=self.plant.dt, stride=self.stride,
                    steps=self.steps, duration=self.state['t'], recovery=self.loop.recovery,
                    checks=checks, peaks=self.metrics.peaks, events=self.events, sweep=coverage,
                    verified_contacts=coverage['ok'] or coverage['first_unmet']['code'] != 'ccd_unresolved',
                    first_unmet=self.failure, unused_ticks=sorted(self.schedule),
                    motion=motions, process=process,
                    closure=(dict(peaks=self.closure.peaks, minimum_area=self.closure.minimum_area)
                             if self.closure else None))
        if self.closure and getattr(self.closure, 'targets', None) is not None:
            result['targets'] = self.closure.targets
        return result


def validate(raw: dict, root: Path) -> None:
    encode(raw)
    Experiment(raw, Path(root))


def project(raw, root):
    from . import object_graph

    exp = Experiment(raw, root)
    graph = object_graph.Graph(exp.plan)
    object_graph.mechanism(graph, exp.a, exp.p)
    # A generated plan and a pinned source remain read-only in a portable cell.
    graph.edits.clear()
    for table in (graph.nodes, graph.tasks, graph.actions, graph.checks):
        for row in table.values():
            if row.get('source'):
                row['source'] = ('/mechanism' if exp.kind == 'mechanism' and 'path' not in raw[exp.kind]
                                 else 'plan.json#') + row['source']
    for row in graph.checks.values():
        row['metadata']['stage'] = 'measured' if exp.kind == 'mechanism' else 'design'
    graph.time.update(physics_step=exp.plant.dt, stride=exp.stride)
    device = graph.nodes['device/' + exp.p['name']]['properties']
    device.update(drives=exp.drives, source_kind=exp.kind, physics=raw['physics'],
                  servo=raw.get('servo', {}), bindings=exp.bindings)
    if 'graph.json' in exp.files:
        device['topology'] = _json(exp.files['graph.json'])
    for key, load in raw['physics'].get('loads', {}).items():
        graph.node('load', key, parent='frame/world', pose=load['pose'], datum='frame',
                   source='/physics/loads/' + key, body=load)
    for key, sensor in raw.get('sensors', {}).items():
        graph.node('sensor', key, source='/sensors/' + key, sensor=sensor)
    refs = dict(tool='tool', load='load', axis='joint', joint='joint', signal='signal')
    for i, c in enumerate(raw['checks']):
        args, linked = object_graph.arguments(c, refs)
        graph.check(f'physical/{i+1}', c['kind'], args=args, refs=linked,
                    source=f'/checks/{i}', stage='measured')
    return exp, graph


def _process(plan, directory, replay, *, prepared=None):
    plan, directory = Path(plan), Path(directory)
    source = plan.read_bytes()
    exp = prepared if prepared is not None else Experiment(_json(source), plan.parent)
    exp.files['source.json'] = source
    if replay:
        require(directory.is_dir() and not directory.is_symlink(), '缺少闭环原始记录')
        require(all(f.is_file() and not f.is_symlink() for f in directory.iterdir()), '仅接受普通文件')
    else:
        require(not directory.is_symlink(), '闭环输出须为新目录')
        directory.mkdir(parents=True, exist_ok=False)
    digest = hashlib.sha256()
    with (directory / 'steps.jsonl').open('rb' if replay else 'xb') as fp:
        def write(row):
            if replay:
                require(fp.read(len(row)) == row, f'物理步 {exp.steps} 与原始输入重放不符')
            else:
                fp.write(row)
            digest.update(row)

        result = exp.execute(write)
        if replay:
            require(not fp.read(1), '记录包含多余物理步')
    require(plan.read_bytes() == source, '运行期间规划已变化')
    for key, expected in exp.dependencies.items():
        require(sha((plan.parent / key).read_bytes()) == expected, f'运行期间依赖变化 {key}')
    result.update(fingerprint=sha(source), trace=digest.hexdigest())
    files = exp.files
    files['result.json'] = encode(result)
    hashes = {k: sha(b) for k, b in files.items()}
    hashes['steps.jsonl'] = result['trace']
    files['manifest.json'] = encode(dict(version=1, files=hashes))
    if replay:
        require({f.name for f in directory.iterdir()} == files.keys() | {'steps.jsonl'}, '闭环档案缺件或多件')
        for key, blob in files.items():
            path = directory / key
            require(path.stat().st_size == len(blob) and path.read_bytes() == blob, f'重放不符 {key}')
        return dict(result, reproduced=True)
    for key, blob in files.items():
        put(directory / key, blob)
    return result


def run(plan: Path, out: Path) -> dict:
    return _process(plan, out, False)


def audit(plan: Path, directory: Path) -> dict:
    return _process(plan, directory, True)
