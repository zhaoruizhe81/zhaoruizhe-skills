"""Build lazy ViewSpecs. Only built-in implementations run in this interpreter."""
from contextlib import contextmanager
from functools import partial

from scripts.apps.registry import QueryInput, Template, ViewSpec
from scripts.capabilities.media import scene_call
from .declarations import GENERATED, compile_entry
from .discovery import by_id
from .lifecycle import scoped


@contextmanager
def provider_guard(name, stage, *, input_errors=False):
    try:
        yield
    except (Exception, SystemExit) as exc:
        # Validation errors from a selected view concern its input, not its installation.
        if input_errors and isinstance(exc, (ValueError, OSError)):
            raise
        detail = str(exc) or type(exc).__name__
        raise ValueError(f'插件 {name} {stage}失败（{type(exc).__name__}） {detail}。'
                         f'请运行 snip plugin check {name} 检查入口') from exc


@scoped
def _implementation(name):
    with provider_guard(name, '加载'):
        plugin = by_id()[name]
        if not plugin.builtin:
            raise ValueError('external implementations require a worker')
        return _checked_registry(plugin)


def _checked_registry(plugin):
    registry, actual = compile_entry(plugin)
    for key in GENERATED:
        if not plugin.builtin and key in ('resources', 'component_versions') and key not in plugin.data:
            continue
        if actual.get(key) != plugin.data.get(key):
            raise ValueError(f'{plugin.id}: {key} differs from plugin.json. Rebuild the plugin manifest')
    return registry


def describe_external(plugin):
    """Compile a development package before it has an installed or complete manifest."""
    from .worker import call
    if plugin.builtin or plugin.data.get('provider') != 'registry':
        raise ValueError('expected an external registry plugin')
    with provider_guard(plugin.id, '生成清单'):
        return call(plugin, 'describe')


def _hook(plugin, view, framed, path):
    name = plugin.id

    def invoke(*args, **kwargs):
        stage = f'{view}.{path}' if view else path
        if not plugin.builtin:
            from .worker import call
            with provider_guard(name, stage):
                return call(plugin, path, view, framed, *args, **kwargs)
        impl = _implementation(name)
        with provider_guard(name, stage, input_errors=True):
            if path == 'inherit':
                return impl.inheritance[name](*args, **kwargs)
            spec = (impl.framed if framed else impl.views)[name, view]
            for part in path.split('.'):
                spec = getattr(spec, part)
            if path in ('template.configure', 'template.paginate'):
                return scene_call(spec, *args, paginate=path == 'template.paginate', **kwargs)
            return spec(*args, **kwargs)
    return invoke


def _spec(plugin, item, *, configure=None):
    data = plugin.data
    name, view = plugin.id, item['view']
    registry = data.get('provider') == 'registry'
    hook = partial(_hook, plugin, view, item.get('framed', False))
    params = {k: tuple(v) if isinstance(v, list) else v for k, v in item.items()
              if k not in ('view', 'framed', 'template', 'document')}
    for key in ('validate', 'rules', 'grid', 'binary'):
        if params.get(key) == 'hook':
            params[key] = hook(key)
    if 'query' in params:
        query = dict(params['query'])
        if query.get('splitter'):
            query['splitter'] = hook('query.splitter')
        params['query'] = QueryInput(**query)
    if not item.get('document'):
        info = item.get('template', {})
        minimum = info.get('min_width', 240)
        params['template'] = Template(
            info.get('name', data['name']), info.get('folder', name), info.get('function', 'renderWorkspace'),
            configure if configure is not None else hook('template.configure'),
            hook('template.defaults') if registry else lambda req: (max(minimum, 900), 14),
            min_width=minimum, paginate=hook('template.paginate') if info.get('paginate') else None,
            platforms=tuple(data.get('platforms', ('windows',))))
    if not registry:
        params.setdefault('frames', ('workspace',))
    return ViewSpec(name, view, **params)


def register_plugins(registry, plugins, *, configure=None):
    def early(p):
        return p.data.get('document', {}).get('views_order')

    for plugin in sorted((p for p in plugins if early(p) is not None), key=early):
        for item in plugin.data['views']:
            if item.get('document'):
                registry.add(_spec(plugin, item))
    for plugin in plugins:
        data = plugin.data
        for item in data['views']:
            if item.get('document') and early(plugin) is not None:
                continue
            registry.add(_spec(plugin, item, configure=configure), framed=item.get('framed', False))

        registry.application(plugin.id, default=data.get('default'), aliases=data.get('aliases', ()),
                             versions=data.get('versions'), suffixes=data.get('suffixes', ()),
                             implicit=data.get('implicit', ()),
                             inherit=_hook(plugin, None, False, 'inherit') if data.get('inherit') else None)


def sample_request(plugin):
    from scripts.batch import batch_items
    from scripts.cli import make_parser
    from scripts.core.request import Request
    sample = plugin.data.get('sample', {'text': 'OK'})
    item = {**sample, 'output': 'unused.png'}
    if 'preset' not in item:
        item.setdefault('app', plugin.id)
    # Give example files, typed options and resets the same semantics as a V2 batch.
    batch = batch_items(plugin.path / 'plugin.json', make_parser(), data={'version': 2, 'items': [item]})
    _, values, origins = next(batch)
    return Request.from_values(values, origins=origins, base=plugin.path)


def check_plugin(name, *, render=False, preview=None):
    from scripts.apps.catalog import REGISTRY
    plugin = by_id()[name]
    if name not in REGISTRY.applications:
        raise ValueError(f'{name}: missing application registration')
    if plugin.builtin:
        _implementation(name)
    else:
        from .worker import call
        with provider_guard(name, '加载'):
            call(plugin, 'check')
    result = dict(id=name, version=plugin.version, views=len(plugin.data['views']))
    if render or preview is not None:
        from scripts.core.plan import make_plans
        from scripts.core.session import RenderSession
        plan = next(make_plans(sample_request(plugin)))
        if plan.spec.app != name or not plan.spec.template:
            raise ValueError(f'{name}: sample must select its own window')
        with RenderSession() as session:
            page = next(session._pages(plan))
            with session.gui.render(page) as image:
                image.load()
                if preview is not None:
                    from scripts.core.output import save_png
                    save_png(image, preview, plan.request.dpi)
                result.update(width=image.width, height=image.height)
    return result
