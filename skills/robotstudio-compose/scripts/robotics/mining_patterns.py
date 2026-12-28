"""Discover repeated v3 action sequences and compile their typed anti-unifiers."""

from collections import defaultdict
from copy import deepcopy

from planning import require

from . import behaviors
from .project import encode, sha


KINDS = dict(joint='motion', move='motion', line='motion', guard='perception',
             wait='perception', set='control')


def _blocks(program):
    def walk(path, steps):
        yield path, steps
        for i, step in enumerate(steps):
            for key in ('steps', 'then', 'else'):
                if key in step:
                    yield from walk((*path, i, key), step[key])

    for task, steps in program.items():
        yield from walk((task,), steps)


def _shape(plan, steps):
    # Keep polarity, identifier aliasing, pose dimension and joint dictionary keys structural.
    ids = {}
    signature = []
    for step in steps:
        token = [step['op']]
        if 'to' in step:
            token.append(sorted(step['to']))
        if 'target' in step:
            token.append(len(step['target']))
        if step['op'] == 'wait':
            token.append(plan['inputs'][step['signal']]['source'])
        if 'signal' in step:
            token.append(step['value'])
        for key in ('signal', 'joint', 'tool'):
            if key in step:
                token.append(ids.setdefault((key, step[key]), len(ids)))
        signature.append(token)
    return encode(signature)


def _windows(plans, width):
    groups = defaultdict(list)
    for index, plan in enumerate(plans):
        for path, steps in _blocks(plan['program']):
            for start in range(len(steps)):
                if steps[start]['op'] not in KINDS:
                    continue
                for end in range(start + 1, min(len(steps), start + width) + 1):
                    step = steps[end - 1]
                    op = step['op']
                    if op == 'delay':
                        continue
                    if op not in KINDS or (op == 'wait' and
                            plan.get('inputs', {}).get(step['signal'], {}).get('source')
                            not in ('joint', 'tool')):
                        break
                    rows = steps[start:end]
                    where = dict(example=index, path=list(path), span=[start, end])
                    groups[_shape(plan, rows)].append((where, rows))
    return groups


def _columns(steps):
    for i, step in enumerate(steps):
        for key in sorted(step.keys() - {'op'}):
            if key == 'to':
                for axis in sorted(step[key]):
                    yield (i, key, axis), 'number', 'position'
            elif key == 'value' and step['op'] == 'guard':
                yield (i, key), 'number', 'position'
            else:
                yield (i, key), behaviors.ARG_TYPES[key], key


def _at(obj, path):
    for part in path:
        obj = obj[part]
    return obj


def _semantic(item):
    # A different JSON spelling of the same coordinate is not a new task or argument.
    if isinstance(item, dict):
        return tuple((k, _semantic(v)) for k, v in sorted(item.items()))
    if isinstance(item, list):
        return tuple(_semantic(v) for v in item)
    return ('bool', item) if type(item) is bool else item


def _abstract(samples):
    template = deepcopy(samples[0][1])
    params, slots, names = {}, {}, {}
    for path, kind, role in _columns(template):
        values = [encode(_at(rows, path)) for _, rows in samples]
        if len(set(values)) == 1:
            continue
        # Only tie fields with the same semantic role AND identical vectors over all examples.
        name = names.setdefault((role, *values), role + str(len(names) + 1))
        params[name] = kind
        slots.setdefault(name, []).append(list(path))
        _at(template, path[:-1])[path[-1]] = '$' + name
    return dict(params=params, slots=slots, template=template)


def _args(pattern, rows):
    args = {k: _at(rows, paths[0]) for k, paths in pattern['slots'].items()}
    for key, kind in pattern['params'].items():
        behaviors.value(kind, args[key])
    if encode(behaviors.substitute(pattern['template'], args)) == encode(rows):
        return args
    return None


def _checks(step):
    op = step['op']
    if op == 'joint':
        return [dict(kind='axis', joint=k, value=v, tolerance=1e-8)
                for k, v in sorted(step['to'].items())]
    if op in ('move', 'line'):
        return [dict(kind='at', tool=step['tool'], target=step['target'], tolerance=1e-4)]
    if op == 'guard':
        return [dict(kind='axis', joint=step['joint'], value=step['value'],
                     tolerance=step['tolerance'])]
    return [dict(kind='signal', signal=step['signal'], value=step['value'])]


def _export(exports, kind, params, steps, checks):
    body = dict(params=params, steps=steps, checks=checks)
    name = kind.title() + '_' + sha(encode(body))[:16]
    require(exports.setdefault(name, body) == body, '导出名冲突')
    return name


def _compile(pattern, exports):
    template = pattern['template']
    params = pattern['params']
    calls, kinds = [], set()
    for step in template:
        if step['op'] == 'delay':
            calls.append(step)
            continue
        kind = KINDS[step['op']]
        kinds.add(kind)
        refs = [_at([step], path) for path, _, _ in _columns([step])]
        fields = {k: v for k, v in params.items() if '$' + k in refs}
        key = _export(exports, kind, fields, [step], _checks(step))
        calls.append(dict(op='call', name=key, args={k: '$' + k for k in fields}))
    kind = next(iter(kinds)) if len(kinds) == 1 else 'composition'
    if len(template) == 1:
        return calls[0]['name'], kind
    checks = _checks(template[-1])
    # A closed pulse has a duration contract in addition to its two edge contracts.
    for left, hold, right in zip(template, template[1:], template[2:]):
        if (left['op'] == right['op'] == 'set' and hold['op'] == 'delay'
                and left['value'] and not right['value'] and left['signal'] == right['signal']
                and sum(s.get('signal') == left['signal'] and s['op'] == 'set' for s in template) == 2):
            checks.append(dict(kind='pulse', signal=left['signal'], count=1, minimum=hold['seconds']))
    return _export(exports, kind, params, calls, checks), kind


def _occupied(where):
    return {(where['example'], tuple(where['path']), i) for i in range(*where['span'])}


def _disjoint(group, used):
    taken, samples = set(), []
    for where, rows in group:
        cells = _occupied(where)
        if cells.isdisjoint(used) and cells.isdisjoint(taken):
            taken.update(cells)
            samples.append((where, rows))
    return taken, samples


def _training_args(patterns, programs):
    # Shapes constrain matching, but are not parameters of the exported program. Include
    # overlapping and unselected windows, including leaves hidden inside other calls.
    roots = {p['name']: p for p in patterns}
    seen = {name: {} for name in roots}
    for program in programs:
        for _, block in _blocks(program):
            rows = [s for s in block if s['op'] not in ('enter', 'leave')]
            for name, pattern in roots.items():
                template = pattern['template']
                for i in range(len(rows) - len(template) + 1):
                    window = rows[i:i + len(template)]
                    if any(x['op'] != y['op'] or x.get('to', {}).keys() != y.get('to', {}).keys()
                           for x, y in zip(template, window)):
                        continue
                    args = {k: _at(window, paths[0]) for k, paths in pattern['slots'].items()}
                    if _semantic(behaviors.substitute(template, args)) == _semantic(window):
                        seen[name].setdefault(_semantic(args), args)
    return {name: list(values.values()) for name, values in seen.items()}


def discover(plans, width, *, programs=None):
    """Rank disjoint repetitions by the number of repeated steps they cover."""
    sources = [frozenset(_semantic(steps) for steps in p['program'].values()) for p in plans]
    groups = _windows(plans, width)

    def rank(signature):
        group = groups[signature]
        support = len(_disjoint(group, set())[1])
        length = len(group[0][1])
        return (-length * (support - 1), -support, -length, signature)

    used, exports, patterns = set(), {}, []
    for signature in sorted(groups, key=rank):
        taken, samples = _disjoint(groups[signature], used)
        if (len({sources[s['example']] for s, _ in samples}) < 2
                or len({_semantic(rows) for _, rows in samples}) < 2):
            continue
        pattern = _abstract(samples)
        if not 1 <= len(pattern['params']) <= 32:
            continue
        name, kind = _compile(pattern, exports)
        occurrences = []
        for where, rows in samples:
            args = _args(pattern, rows)
            require(args is not None, '训练样本回填不一致')
            occurrences.append(dict(where, args=args))
        patterns.append(dict(pattern, name=name, kind=kind, shape=sha(signature),
                             occurrences=occurrences))
        used.update(taken)
    require(len(exports) <= 64, '发现超过 64 个导出，请缩小训练批次')
    if programs is None:
        programs = [p['program'] for p in plans]
    return dict(format='rsq.patterns/2', width=width, groups=len(groups), patterns=patterns,
                training_args=_training_args(patterns, programs)), exports


def match(catalog, targets):
    groups = {sha(k): v for k, v in _windows(targets, catalog['width']).items()}
    used, matches = set(), []
    seen = {key: set(map(_semantic, args)) for key, args in catalog['training_args'].items()}
    for pattern in catalog['patterns']:
        for where, rows in groups.get(pattern['shape'], []):
            cells = _occupied(where)
            if cells.isdisjoint(used):
                args = _args(pattern, rows)
                if args is not None:
                    matches.append(dict(where, name=pattern['name'], args=args,
                                        novel=_semantic(args) not in seen[pattern['name']]))
                    used.update(cells)
    return matches


def rewrite(plan, bindings):
    copy = deepcopy(plan)
    # Splice inner lists before their parents, right to left within each list.
    for item in sorted(bindings, key=lambda b: (len(b['path']), b['span'][0]), reverse=True):
        steps = _at(copy['program'], item['path'])
        lo, hi = item['span']
        steps[lo:hi] = [dict(op='call', name=item['name'], args=item['args'])]
    return copy
