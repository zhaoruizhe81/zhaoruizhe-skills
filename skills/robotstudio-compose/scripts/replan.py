"""Compare two plans and prepare a fresh first run. Never edit or import the old station."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from actions import compile_actions
import checks
import compile_plan
from compile_plan import digest
from planning import load, physical_port, read_plan, require


def _diff(before, after, *, recursive=False):
    """Keep unchanged subtrees compact. Report array indices in source order."""
    changed, unchanged = [], []

    def compare(path, old, new):
        if path and old == new:
            unchanged.append(path)
        elif (recursive or not path) and isinstance(old, dict) and isinstance(new, dict):
            for name in dict.fromkeys([*old, *new]):
                compare(path+'.'+name if path else name, old.get(name), new.get(name))
        elif recursive and isinstance(old, list) and isinstance(new, list):
            for i in range(max(len(old), len(new))):
                compare(f'{path}[{i}]', old[i] if i < len(old) else None, new[i] if i < len(new) else None)
        else:
            # The plan schema and the compiled tables contain no null entries.
            kind = 'added' if old is None else 'removed' if new is None else 'changed'
            changed.append(dict(path=path, kind=kind, before=old, after=new))

    compare('', before, after)
    return dict(changed=changed, unchanged=unchanged)


def _layout(p):
    world = compile_plan.poses(p)
    roles = sorted(p['controllers'])
    equipment = {}
    for role, ctrl in p['controllers'].items():
        equipment[ctrl['robot']] = ('base', [role])
        equipment[ctrl['tool']] = ('tool', [role])
    result, linked = {}, {}
    for name, item in p['layout'].items():
        if name in equipment:
            kind, affected = equipment[name]
        elif 'grid' in item:
            kind, affected = 'tray', ['pick']
        elif 'surface' in item:
            kind, affected = 'conveyor', roles
        else:
            # Unlabelled fixtures may support a process point expressed directly in world XYZ.
            kind, affected = ('piece' if name == 'piece' else 'fixture'), roles
        linked[name] = affected
        result[name] = dict(kind=kind, world=world.get(name), model=p['assets'][item['asset']],
                            settings={k: v for k, v in item.items() if k not in ('asset', 'frame', 'pose')})
    return result, linked


def _binding(p, role):
    ctrl = p['controllers'].get(role)
    return {k: v for k, v in ctrl.items() if k != 'actions'} if ctrl else None


def _wires(p):
    result = {}
    for src, dst in p['io']:
        role = (src if '.' in src else dst).split('.')[0]
        result[src+' -> '+dst] = dict(role=role, source=physical_port(p,src), target=physical_port(p,dst))
    return result


def _steps(ir, role):
    # jN indices are local to a compilation. A piece and expanded step ID identify each use.
    table, uses = {}, {}
    lines = ir['tasks'].get(role, [])
    labels = ir['steps'].get(role, [])
    for order, ((piece, step), line) in enumerate(zip(labels, lines, strict=True), 1):
        key = f'Panel_{piece}/{step}'
        require(key not in table, role+' 动作标识重复 '+key)
        table[key] = dict(order=order, instruction=line)
        if line[0] in ('joint', 'linear'):
            uses.setdefault(line[1], []).append(key)
            table[key]['xyz_mm'] = ir['points'][role][line[1]]
    return table, uses


def _panels(p, ir):
    return {f'Panel_{i}': dict(tray=tray, slot=n+1, color=color, spray=painted)
            for i, ((tray, n, color), painted) in enumerate(zip(compile_plan.jobs(p), ir['painted'], strict=True), 1)}


def _cell_inputs(p):
    return dict(picker=p['controllers']['pick']['robot'], feed_mm=p['process'].get('feed', p['process']['pick']))


def _changes(old, new, before, after):
    left, old_links = _layout(old)
    right, new_links = _layout(new)
    layout = _diff(left, right)
    for row in layout['changed']:
        name = row['path']
        row['roles'] = sorted(set(old_links.get(name, [])) | set(new_links.get(name, [])))
    wire_map = _wires(new)
    wires = _diff(_wires(old), wire_map)
    controllers = {}
    roles = sorted(old['controllers'].keys() | new['controllers'].keys())
    for role in roles:
        a, b = _binding(old, role), _binding(new, role)
        steps_a, uses_a = _steps(before, role)
        steps_b, uses_b = _steps(after, role)
        actions = _diff(steps_a, steps_b)
        points_a, points_b = before['points'].get(role, {}), after['points'].get(role, {})
        geometry = [row['path'] for row in layout['changed'] if role in row['roles']]
        ports = [row['path'] for row in wires['changed'] if (row['before'] or row['after'])['role'] == role]
        points = {}
        for key in dict.fromkeys([*points_a, *points_b]):
            xyz_a, xyz_b = points_a.get(key), points_b.get(key)
            points[key] = dict(before_mm=xyz_a, after_mm=xyz_b, xyz_changed=xyz_a != xyz_b,
                               before_steps=uses_a.get(key, []), after_steps=uses_b.get(key, []))
        xyz = [k for k, row in points.items() if row['xyz_changed']]
        reasons = ['layout.'+k for k in geometry]
        if a != b:
            reasons.append('binding')
        if xyz:
            reasons.append('points')
        if actions['changed']:
            reasons.append('actions')
        if ports:
            reasons.append('wires')
        # Rebuilding solves *every* target, including unchanged XYZ under a new robot or TCP.
        inputs = ('robot', 'tool')
        review_all = geometry or not a or not b or any(a[k] != b[k] for k in inputs)
        controllers[role] = dict(before=a, after=b, reasons=reasons, actions=actions, points=points,
            module={'pick': 'PalletCycle', 'spray': 'SprayCycle'}[role],
            ik=dict(status='pending' if b else 'removed', review=[k for k in points_b if review_all or k in xyz],
                    solve_on_build=list(points_b)), changed_wires=ports)

    affected = [r for r in roles if controllers[r]['reasons']]
    cell = dict(component='CellProcess.dll', linked_roles=affected, inputs=_diff(_cell_inputs(old), _cell_inputs(new)),
                actions=_diff(_steps(before, 'cell')[0], _steps(after, 'cell')[0]),
                panels=_diff(_panels(old, before), _panels(new, after)))
    cell_changed = any(cell[k]['changed'] for k in ('inputs', 'actions', 'panels'))
    wires['recheck'] = [v for v in wire_map.values() if cell_changed or v['role'] in affected]
    cell['review_surfaces'] = [row['path'] for row in layout['changed']
                               if row['after'] and row['after']['kind'] in ('tray', 'conveyor', 'fixture')]
    return dict(layout=layout, controllers=controllers, affected_roles=affected,
                unchanged_roles=[r for r in roles if r not in affected], cell=cell, wires=wires)


def _check_sources(plan, candidate, revised, fingerprints):
    for key, path in [('plan', plan), ('candidate', candidate), ('revised', revised)]:
        require(digest(path) == fingerprints[key], key+' 文件在重新规划期间变化')


def _prepare(out, revised, p, ir, report, plan, candidate):
    if out.exists() or out.is_symlink():
        raise FileExistsError('输出根目录已存在 '+str(out))
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        first = Path(tmp)/'first'
        stage = compile_plan.stage(revised, p, first)
        saved = load(first/'stage.json')
        require(saved['mode'] == 'first' and saved['run'] == stage['run'] and saved['package'] == '' and
                saved['component'] == '' and not (first/'candidate.rspag').exists(), '首跑模式或运行标识不符')
        require(digest(first/'plan.json') == saved['plan'] == report['sha256']['revised'], '首跑规划指纹错误')
        require(load(first/'actions.json') == ir, '首跑动作或点位与预览不符')
        for name, item in p['layout'].items():
            asset = p['assets'][item['asset']]
            if isinstance(asset, dict):
                require(digest(first/'Assets'/(name+'.stp')) == asset['sha256'], '首跑 STEP 指纹错误 '+name)
        _check_sources(plan, candidate, revised, report['sha256'])
        stage['directory'] = str(out/'first')
        stage['sha256'] = {name: digest(first/name) for name in ('stage.json', 'actions.json', 'Recipe.cs')}
        report.update(status='staged', stage=stage, directory=str(out))
        path = Path(tmp)/'replan.json'
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')
        out.mkdir(exist_ok=False)
        first.rename(out/'first')
        path.rename(out/path.name)


def replan(plan: Path, candidate: Path, revised: Path, out: Path | None = None):
    """Bind the old package first, then compare or stage the revised plan in isolation."""
    original = digest(plan)
    old = read_plan(plan)
    report = dict(ok=False, status='blocked', delivered=False, mode='rebuild',
                  scope='按新规划从空站重建，原包仅用于核验绑定。未知对象和包内自定义内容不迁移。',
                  comparison='两份规划按当前编译器展开。显式世界点不随工作面自动移动，需检查实际支撑与交接。')
    try:
        binding = checks.verify(plan, old, candidate)
        require(binding['ok'] and binding['plan'] == original and binding['package'] == digest(candidate),
                '原规划与原包绑定不符')
    except ValueError as exc:
        return dict(report, blockers=[str(exc)])

    fingerprints = dict(plan=original, candidate=binding['package'], revised=digest(revised))
    new = read_plan(revised,check_schedule=False)
    # read_plan normalizes task bindings. Use the original JSON for exact input paths.
    fields = _diff(load(plan), load(revised), recursive=True)
    before, after = compile_actions(old), compile_actions(new)
    report.update(_changes(old, new, before, after))
    report.update(ok=True, status='preview' if fields['changed'] else 'unchanged',
                  sha256=fingerprints, source_verification=binding, fields=fields,
                  pending=['原生建站与工作面、工具校验', 'IK、RAPID、EIO 与工艺组件',
                           '首跑与新包回读', '同一新包独立解包复开', '两轮复判、关节连续性与碰撞检查'])
    _check_sources(plan, candidate, revised, fingerprints)
    if fields['changed']:
        from preflight import evaluate
        preview = report['preflight'] = dict(evaluate(new,after),plan=fingerprints['revised'])
        if not preview['ok']:
            unmet = preview['first_unmet']
            return dict(report, ok=False, status='blocked', blockers=[unmet['reason']], first_unmet=unmet)
    if out is not None and fields['changed']:
        _prepare(out, revised, new, after, report, plan, candidate)
    return report
