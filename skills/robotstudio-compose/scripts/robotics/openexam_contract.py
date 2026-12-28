"""Private, cited exam contracts. There is no reference assembly or controller."""

import math
import re
from copy import deepcopy

from planning import require

from . import feedback, openexam_checks, trials_contract
from .assembly import _fields, _vector, validate_shape
from .behaviors import exact, name, real, value
from .challenge import _json
from .controller import ticks
from .project import encode, sha
from .rigid_model import _friction, _scalar


def _citations(text, rules):
    covered = bytearray(len(text))
    for field, content in (('requirements', 'check'), ('unquantified', 'reason')):
        rows = rules[field]
        require(isinstance(rows, list) and int(field == 'requirements') <= len(rows) <= 256,
                f'{field} 须为至多 256 项的数组，且至少需要一个实测判据')
        for item in rows:
            exact(item, 'quote ' + content, field)
            quote = item['quote']
            require(isinstance(quote, str) and quote.strip() and quote in text, f'{field} 引文与原题不符')
            if content == 'reason':
                require(isinstance(item['reason'], str) and item['reason'].strip(), '须说明未量化原因')
            for match in re.finditer(re.escape(quote), text):
                covered[match.start():match.end()] = b'\1' * len(quote)
    for i, char in enumerate(text):
        require(char.isspace() or covered[i], f'第 {i + 1} 字起有未引用内容 {text[i:i + 24]}')


def _admission(spec, port):
    _fields(spec, 'admission', '', 'control_dt inputs joints mounts max_axes max_effort max_speed obstacles')
    if 'control_dt' in spec:
        real(spec['control_dt'], 'control_dt', 0.001, 0.25)
    if 'max_axes' in spec:
        require(type(spec['max_axes']) is int and 1 <= spec['max_axes'] <= 12, 'max_axes 须为 1~12 的整数')
    for k in ('max_effort', 'max_speed'):
        if k in spec:
            value('positive', spec[k])
    joints = spec.get('joints', {})
    require(isinstance(joints, dict) and len(joints) <= spec.get('max_axes', 12), 'admission.joints 无效')
    for key, kind in joints.items():
        port(key)
        require(kind in ('prismatic', 'revolute'), f'{key} 的关节类型错误')
    mounts = spec.get('mounts', {})
    require(isinstance(mounts, dict) and len(mounts) <= 12, 'admission.mounts 应为测点到连杆的映射')
    for tool, link in mounts.items():
        port(tool)
        port(link)
    obstacles = spec.get('obstacles', [])
    require(isinstance(obstacles, list) and len(obstacles) <= 128, '障碍物声明无效')
    for shape in obstacles:
        validate_shape(shape)
    inputs = spec.get('inputs', {})
    require(isinstance(inputs, dict) and len(inputs) <= 64, 'admission.inputs 无效')
    require(not inputs or 'control_dt' in spec, '有外部输入须冻结 control_dt')
    for key, row in inputs.items():
        port(key)
        _fields(row, key, 'source initial max_age', 'threshold')
        digital = row['source'] == 'digital'
        require(row['source'] in ('digital', 'analog') and ('threshold' not in row) == digital,
                f'{key} 须为数字输入或含阈值的模拟输入')
        value('bool' if digital else 'number', row['initial'])
        if not digital:
            real(row['threshold'], key)
        real(row['max_age'], key + '.max_age', 0, 3600)


def _physics(physics, port, *, baseline):
    _fields(physics, 'physics', '', 'gravity links loads motors obstacle_friction' +
            (' dt max_penetration allow' if baseline else ''))
    if 'dt' in physics:
        _scalar(physics['dt'], 'physics.dt', 1e-6, 0.01)
    if 'max_penetration' in physics:
        _scalar(physics['max_penetration'], '穿入深度', 0, 0.01)
    if 'gravity' in physics:
        _vector(physics['gravity'], 3, '重力')
    if 'allow' in physics:
        pairs = physics['allow']
        require(isinstance(pairs, list) and len(pairs) <= 256, '许可接触对无效')
        seen = set()
        for pair in pairs:
            require(isinstance(pair, list) and len(pair) == 2 and pair[0] != pair[1], '许可接触对无效')
            for key in pair:
                port(key, body=True)
            require(frozenset(pair) not in seen, '许可接触对重复')
            seen.add(frozenset(pair))
    allowed = {'links': 'mass friction', 'loads': 'mass friction' + (' pose shapes' if baseline else ''),
               'motors': 'damping frictionloss' + (' limit armature' if baseline else '')}
    for table in (*allowed, 'obstacle_friction'):
        if table not in physics:
            continue
        rows = physics[table]
        require(isinstance(rows, dict) and rows, f'{table} 须为非空对象')
        for key, row in rows.items():
            if table == 'obstacle_friction':
                port(key, body=True)
                require(key.startswith('obstacle/'), '障碍物摩擦须指定 obstacle/序号')
                _friction(row, key)
                continue
            port(key)
            _fields(row, table + '.' + key, '', allowed[table])
            require(row, f'{key} 缺少物理参数')
            for prop, x in row.items():
                if prop == 'friction':
                    _friction(x, key)
                elif prop == 'pose':
                    _vector(x, 6, key + '.pose')
                elif prop == 'shapes':
                    require(isinstance(x, list) and 1 <= len(x) <= 16, f'{key} 需要 1~16 个形体')
                    for shape in x:
                        validate_shape(shape)
                else:
                    _scalar(x, key + '.' + prop, 1e-12 if prop in ('mass', 'limit') else 0)


def _apply(base, patch, *, compare=False, path=''):
    """A variant can replace only declared leaves. Arrays are atomic (including all samples)."""
    for k, v in patch.items():
        loc = f'{path}.{k}' if path else k
        require(isinstance(base, dict) and k in base, f'缺少基线参数 {loc}')
        if isinstance(v, dict):
            _apply(base[k], v, compare=compare, path=loc)
        elif compare:
            require(base[k] == v, f'交卷更改了公开工况 {loc}')
        else:
            base[k] = deepcopy(v)


def _timing(checks, admission, physics):
    """Use the latest attainable scan, or an optimistic budget for a free clock."""
    cap = min((c['maximum'] for c in checks if c['kind'] == 'duration'), default=3600)
    dt, step = admission.get('control_dt'), physics.get('dt')
    if dt:
        if step:
            stride = round(dt / step)
            require(stride >= 1 and abs(stride * step - dt) <= 1e-12, '控制周期与物理步长不匹配')
        else:
            stride = ticks(dt - 1e-12, 0.01)
        period = stride * step if step else dt
        last_tick = min(60000 // stride, math.floor((cap + 1e-9) / period))
        require(last_tick >= 1, '试验时限不足一个完整控制周期')
        duration = last_tick * stride * step if step else last_tick * dt
    else:
        # A free controller may choose any legal period, not just multiples of 1 ms.
        period = last_tick = None
        shortest = ticks(0.001 - 1e-12, step) * step if step else 0.001
        duration = min(60000, math.floor((cap + 1e-9) / step)) * step if step else min(cap, 600)
        require(duration + 1e-12 >= shortest, '试验时限不足一个完整控制周期')
    required = trials_contract.validate_windows(checks, step, duration, control_dt=period)
    overlaps = openexam_checks.check_windows(checks, step, duration, admission, physics)
    for c in checks:
        if c['kind'] == 'pulse':
            # Initial low, then one rising edge and at least one high interval
            # per pulse. The final falling edge may be the very last frame.
            width = c['minimum'] - 1e-9  # assembly_audit.measure uses this clock slack
            if dt:
                needed = c['count'] * (1 + ticks(width, period))
                require(needed <= last_tick, f'{c["signal"]} 完整脉冲至少需要 {needed} 拍，时限仅 {last_tick} 拍')
                required = max(required, needed)
            else:
                high = max(shortest, ticks(width, step) * step if step else width)
                require(c['count'] * (shortest + high) <= duration + 1e-12,
                        f'{c["signal"]} 完整脉冲超出试验时限')
        elif not dt and c['kind'] in ('visits', 'axis_visits'):
            points = c.get('targets', c.get('values'))
            require((len(points) - 1) * shortest <= duration + 1e-12, '试验时限不足以完成实测控制帧')
    return last_tick, max(1, required), overlaps


def _scenarios(rules, admission, checks, port):
    public, hidden = rules['public'], rules['hidden']
    require(isinstance(public, list) and 1 <= len(public) <= 32, '每题须有 1~32 个公开工况')
    require(isinstance(hidden, list) and 2 <= len(hidden) <= 32, '每题须有 2~32 个隐藏工况')
    dt = admission.get('control_dt')
    scenarios = {}
    for label, changes in (('public', public), ('hidden', hidden)):
        for i, patch in enumerate(changes):
            tag = f'{label}-{i:03d}'
            _fields(patch, tag, '', 'physics samples')
            require(patch and ('physics' not in patch or patch['physics']), f'{tag} 为空')
            if 'physics' in patch:
                _physics(patch['physics'], port, baseline=not scenarios)
            current = deepcopy(public[0])
            if scenarios:
                _apply(current, patch)
            else:
                # Neither clock nor any requirement can be changed by a variant.
                last_tick, required, overlaps = _timing(checks, admission, current.get('physics', {}))
            if 'samples' in current or admission.get('inputs'):
                require(dt and admission.get('inputs'), '外部采样缺少输入声明或控制周期')
                schedule = feedback._schedule(current.get('samples', []))
                observed = trials_contract.validate_samples(admission['inputs'], schedule, dt, last_tick,
                                                            required_tick=required)
                for c in checks:
                    if c['kind'] in ('axis_interlock', 'interlock') and c['signal'] in admission['inputs']:
                        require((c['signal'], c.get('high', True)) in observed,
                                f'{tag} 未出现联锁要求的 {c["signal"]} 电平')
            scenarios[tag] = current
    trials_contract.distinct_scenarios(scenarios.items())
    return scenarios, overlaps


def compile_rules(brief, raw):
    text = brief.decode('utf-8-sig')
    require(text.strip() and '\0' not in text, '需要 UTF-8 文字题面')
    if text.lstrip().startswith(('{', '[')):
        try:
            _json(brief)
        except ValueError:
            pass
        else:
            raise ValueError('公开题面须为文字，禁止发布 JSON 骨架')
    rules = _json(raw)
    _fields(rules, 'rules', 'version domain requirements unquantified public hidden', 'admission')
    require(type(rules['version']) is int and rules['version'] == 1, '规则版本须为整数 1')
    require(isinstance(rules['domain'], str) and rules['domain'].strip(), '须给出领域名')
    _citations(text, rules)
    admission = rules.get('admission', {})

    def port(key, *, body=False):
        if body and isinstance(key, str) and re.fullmatch(r'obstacle/(0|[1-9][0-9]*)', key):
            index = int(key.split('/')[1])
            require(index < 128, '障碍序号超限')
            if 'obstacles' in admission:
                require(index < len(admission['obstacles']), f'未声明的障碍物 {key}')
                return
        else:
            name(key)
        require(re.search(rf'(?<![A-Za-z0-9_]){re.escape(key)}(?![A-Za-z0-9_])', text),
                f'端口名 {key} 未在原题出现')

    _admission(admission, port)
    checks = [row['check'] for row in rules['requirements']]
    roles = openexam_checks.validate(checks, port)
    scenarios, overlaps = _scenarios(rules, admission, checks, port)
    physics = scenarios['public-000'].get('physics', {})
    axes = roles['axis'] | roles['joint'] | set(admission.get('joints', {})) | set(physics.get('motors', {}))
    loads = roles['load'] | set(physics.get('loads', {}))
    mounts = admission.get('mounts', {})
    require(mounts.keys() <= roles['tool'], 'mounts 仅能约束题目实测判据中的工具端口')
    links = axes | set(physics.get('links', {})) | set(mounts.values())
    require(len(axes) <= admission.get('max_axes', 12), '题目要求的轴数超过准入上限')
    require(len(roles['tool']) <= 12 and len(loads) <= 64 and len(links) <= 44, '题目对象数超限')
    bodies = links | loads | roles['a'] | roles['b']
    bodies.update(key for pair in physics.get('allow', []) for key in pair)
    require(not (links & loads or bodies & roles['tool']), '物理对象与端口类型冲突')
    signals = roles['signal'] | set(admission.get('inputs', {}))
    require(len(signals) <= 64, '信号数超限')
    for group, reserved in ((bodies | roles['tool'], 'base'), (signals, 'rsq_hold')):
        lower = {key.lower() for key in group}
        require(reserved not in lower and len(lower) == len(group), '端口重名或使用保留名')
    for check in checks:
        if check['kind'] in ('pulse', 'signal'):
            require(check['signal'] not in admission.get('inputs', {}), '输出判据引用了外部输入')
        if 'a' in check and 'allow' in physics:
            needed = (check['kind'] == 'contact' or
                      check.get('metric') == 'normal' and check['minimum'] > 0 or
                      check.get('metric') == 'gap' and check['maximum'] == 0)
            require(not needed or any(set(pair) == {check['a'], check['b']} for pair in physics['allow']),
                    '要求的接触对被公开工况禁止')
    for spec in physics.get('motors', {}).values():
        require(spec.get('limit', 0) <= admission.get('max_effort', 1e6), '题目电机上限超过准入上限')
    contract = dict(domain=rules['domain'], brief_sha256=sha(brief), rules_sha256=sha(raw),
                    admission=admission, requirements=rules['requirements'],
                    unquantified=rules['unquantified'], scenarios=scenarios)
    if overlaps:
        contract['window_overlaps'] = overlaps
    return contract


def _admit(contract, exp):
    spec, p, a = contract['admission'], exp.p, exp.a
    require(p['dt'] == spec.get('control_dt', p['dt']), '控制周期与原题不符')
    require(len(a.names) <= spec.get('max_axes', 12), '活动轴数超限')
    if 'max_speed' in spec:
        require(all(speed <= spec['max_speed'] for speed in a.speeds), '额定轴速超限')
    if 'max_effort' in spec:
        require(all(m['limit'] <= spec['max_effort'] for m in exp.physics['motors'].values()), '额定电机输出超限')
    joints = {link['id']: link['joint'] for link in a.spec['links']}
    for key, kind in spec.get('joints', {}).items():
        require(joints.get(key) == kind, f'关节 {key} 类型不符')
    require(p['obstacles'] == spec.get('obstacles', p['obstacles']), '障碍物与原题不符')
    inputs = {k: row for k, row in p.get('inputs', {}).items()
              if row['source'] in ('digital', 'analog') and k not in exp.bindings}
    require(inputs == spec.get('inputs', {}), '外部输入定义与原题不符')
    checks = [r['check'] for r in contract['requirements']]
    openexam_checks.check_ports(checks, exp, inputs)
    parents = {link['id']: link['parent'] for link in a.spec['links'] if link['joint'] == 'fixed'}
    for tool, owner in spec.get('mounts', {}).items():
        mounted = a.spec['tools'][tool]['link']
        link = mounted
        while link != owner and link in parents:
            link = parents[link]
        require(link == owner, f'测点 {tool} 须固定在 {owner} 或其固定子件上，实际安装在 {mounted}')


def prepare(contract, source, root):
    from . import coupled

    original = _json(source)
    require(isinstance(original, dict), '交卷须为 v4 工程对象')
    for key in original.keys() & {'mechanism', 'topology', 'morphology'}:
        model = original[key]
        require(isinstance(model, dict) and 'path' not in model and model.get('modules', []) == [],
                '仅接受自包含的 v4 工程')
    # Validate the original before overlaying any conditions, including bool-vs-number types.
    exp = coupled.Experiment(_json(encode(original)), root)
    _admit(contract, exp)
    base = contract['scenarios']['public-000']
    require(original.get('samples', []) == base.get('samples', []), '交卷擅自更改外部采样')
    trials_contract.validate_samples(contract['admission'].get('inputs', {}), exp.schedule, exp.p['dt'], 60000)
    _apply(original, base, compare=True)
    plans = []
    # Canonical JSON sorts hidden before public. Always report the public baseline first.
    for tag in sorted(contract['scenarios'], key=lambda k: (k.startswith('hidden-'), k)):
        plan = deepcopy(original)
        _apply(plan, contract['scenarios'][tag])
        blob = encode(plan)
        if plans:
            coupled.validate(_json(blob), root)
        plans.append((tag, blob))
    return plans
