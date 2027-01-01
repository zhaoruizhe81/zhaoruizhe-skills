"""Typed host arguments and plain, validated JSON replies for external ViewSpecs."""
from datetime import datetime
from pathlib import Path

from scripts.content.project import ProjectEntry
from scripts.core.presentation import Annotation
from .declarations import GENERATED


def _pack(value):
    if isinstance(value, Path):
        return {'path': str(value)}
    if isinstance(value, datetime):
        return {'datetime': value.isoformat()}
    if isinstance(value, (Annotation, ProjectEntry)):
        return {type(value).__name__: vars(value)}
    if isinstance(value, dict):
        return {'dict': {k: _pack(v) for k, v in value.items()}}
    if isinstance(value, tuple):
        return {'tuple': [_pack(v) for v in value]}
    if isinstance(value, list):
        return [_pack(v) for v in value]
    return value


def _unpack(value):
    if isinstance(value, list):
        return [_unpack(v) for v in value]
    if not isinstance(value, dict):
        return value
    (kind, data), = value.items()
    if kind == 'dict':
        return {k: _unpack(v) for k, v in data.items()}
    if kind == 'tuple':
        return tuple(_unpack(v) for v in data)
    if kind == 'path':
        return Path(data)
    if kind == 'datetime':
        return datetime.fromisoformat(data)
    return {'Annotation': Annotation, 'ProjectEntry': ProjectEntry}[kind](**data)


def arguments(hook, args, clock):
    if hook in ('template.configure', 'template.paginate'):
        plan, *rest = args
        values = vars(plan).copy()
        del values['spec']  # A ViewSpec contains callables. Resolve it from the local registration.
        values['request'] = vars(plan.request)
        if hook == 'template.configure':
            if rest:
                clock, = rest
            return dict(plan=_pack(values), now=_pack(clock()) if clock is not None else None)
        config, = rest
        return dict(plan=_pack(values), config=config)
    if hook in ('validate', 'template.defaults'):
        args = (vars(args[0]), *args[1:])
    return dict(args=_pack(args))


def _request(values):
    from scripts.core.request import Request
    origins = dict(values.pop('origins'))
    index, base = values.pop('index'), values.pop('base')
    return Request.from_values(values, origins=origins, index=index, base=base)


def invoke(spec, hook, params):
    """Only the worker reconstructs types. The host never decodes type tags from a reply."""
    if hook in ('template.configure', 'template.paginate'):
        from scripts.capabilities.media import scene_call
        from scripts.core.plan import RenderPlan
        values = _unpack(params['plan'])
        values['request'] = _request(values['request'])
        plan = RenderPlan(spec=spec, **values)
        if hook == 'template.paginate':
            return scene_call(spec.template.paginate, plan, params['config'], paginate=True)
        now = _unpack(params['now'])
        return scene_call(spec.template.configure, plan, clock=None if now is None else lambda: now)
    args = _unpack(params['args'])
    if hook == 'inherit':
        inherited, defaults, item = args
        original = inherited.copy()
        spec(inherited, defaults, item)
        if any(k not in original or original[k] != v for k, v in inherited.items()):
            raise ValueError('inherit may only remove inherited fields')
        return sorted(original.keys() - inherited.keys())
    if hook == 'template.defaults':
        return spec.template.defaults(_request(args[0]))
    if hook == 'validate':
        spec.validate(_request(args[0]), args[1])
        return None
    if hook == 'query.splitter':
        return spec.query.splitter(*args)
    if hook == 'rules':
        return ((list(keys) if isinstance(keys, (set, frozenset)) else keys, reason)
                for keys, reason in spec.rules(*args))
    if hook in ('binary', 'grid'):
        return bool(getattr(spec, hook)(*args))
    raise ValueError(f'unknown hook {hook}')


def _strings(value):
    return isinstance(value, list) and all(isinstance(s, str) for s in value)


def _pair(value):
    return isinstance(value, list) and len(value) == 2


def result(hook, value, args):
    if hook in ('check', 'validate') and value is None:
        return None
    if hook == 'describe' and isinstance(value, dict) and not value.keys() - set(GENERATED) and value.get('views'):
        return value
    if hook in ('binary', 'grid') and type(value) is bool:
        return value
    if hook == 'query.splitter' and _strings(value):
        return value
    if hook == 'inherit' and _strings(value) and set(value) <= args[0].keys():
        for key in value:
            args[0].pop(key, None)
        return None
    if hook == 'rules' and isinstance(value, list) and all(
            _pair(row) and _strings(row[0]) and isinstance(row[1], str) for row in value):
        return [(tuple(keys), reason) for keys, reason in value]
    if hook == 'template.defaults' and _pair(value) and all(type(n) is int and n > 0 for n in value):
        return tuple(value)
    if hook == 'template.configure':
        if not isinstance(value, dict):
            raise ValueError('configure must return a dictionary')
        value['width'] = args[0].width
        return value
    if hook == 'template.paginate' and isinstance(value, list) and value:
        seen = set()
        for row in value:
            if not _pair(row) or not isinstance(row[1], dict):
                raise ValueError('paginate must yield (page, configuration) pairs')
            number, config = row
            if not (number is None and len(value) == 1 or type(number) is int and number > 0 and number not in seen):
                raise ValueError('paginate requires distinct positive page numbers or a single unnumbered page')
            seen.add(number)
            config['width'] = args[0].width
        return [(number, config) for number, config in value]
    raise ValueError(f'invalid {hook} result')
