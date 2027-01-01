"""One offline resource plan for declaration checks and Chromium page loading."""
import re
from dataclasses import dataclass
from pathlib import Path

from . import discovery
from .frontend import TemplateSource, reference, static_urls
from .lifecycle import scoped


_MANIFEST = 'components/manifest.json'
_STATIC = {'.html', '.js', '.mjs', '.css', '.json', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp',
           '.avif', '.ico', '.bmp', '.woff', '.woff2', '.ttf', '.otf'}
_SHARED = re.compile(r'(?:components|vendor)/(?:[\w-]+/)*[\w-]+(?:\.[\w-]+)+')


class ComponentError(ValueError):
    def __init__(self, name, reason):
        self.component = name
        super().__init__(f'shared component {name}: {reason}')


def _file(root, name):
    path = root
    for part in name.split('/'):
        if not part or part in ('.', '..') or any(c in part for c in ':\\\0?#%'):
            raise ValueError(f'invalid resource path {name!r}')
        path = path / part
        if path.is_symlink():
            raise ValueError(f'invalid resource symlink {name}')
    if not path.is_file():
        raise ValueError(f'missing or invalid file {name}')
    return path


@scoped
def _catalog(root):
    try:
        data = discovery._json(_file(root, _MANIFEST))
        if not isinstance(data, dict):
            raise ValueError('expected a shared component map')
        return data
    except (OSError, ValueError) as exc:
        raise ComponentError(_MANIFEST, str(exc)) from None


def _resolve(roots, pins, *, generating):
    """Visit only the requested branches. Broken siblings do not disable this plugin."""
    graph, versions, stack = {}, {}, []
    if not isinstance(pins, dict):
        raise ValueError('component_versions must map component paths to integer interface versions')

    def visit(name, expected=None):
        if not _SHARED.fullmatch(name):
            raise ValueError(f'invalid shared component path {name!r}')
        spec = _catalog(discovery.GUI_ROOT).get(name)
        if not isinstance(spec, dict) or spec.keys() - {'version', 'requires'}:
            raise ComponentError(name, f'missing or invalid declaration in {_MANIFEST}')
        version, requires = spec.get('version'), spec.get('requires', {})
        if type(version) is not int or version < 1 or not isinstance(requires, dict):
            raise ComponentError(name, 'expected a positive interface version and a dependency map')
        if expected is None:
            # A pre-versioned manifest targeted the original interface.
            expected = version if generating else pins.get(name, 1)
        for required in (expected, pins.get(name, version)):
            if type(required) is not int or required != version:
                raise ComponentError(name, f'expected interface version {required!r}, found {version}')
        if name in graph:
            return
        if name in stack:
            cycle = stack[stack.index(name):]
            first = cycle.index(min(cycle))
            cycle = cycle[first:] + cycle[:first]
            raise ComponentError(cycle[0], 'cyclic dependency: ' + ' -> '.join([*cycle, cycle[0]]))
        try:
            path = _file(discovery.GUI_ROOT, name)
            if not path.stat().st_size:
                raise ValueError('empty file')
        except (OSError, ValueError) as exc:
            raise ComponentError(name, str(exc).removesuffix(' ' + name)) from None
        stack.append(name)
        for dep, required in requires.items():
            if not _SHARED.fullmatch(dep) or type(required) is not int or required < 1:
                raise ComponentError(name, f'invalid dependency {dep!r} at interface version {required!r}')
            visit(dep, required)
        stack.pop()
        graph[name] = tuple(requires)
        versions[name] = version

    for name in sorted(roots):
        visit(name)
    if extra := pins.keys() - versions.keys():
        raise ValueError(f'component_versions contains undeclared components {sorted(extra)}')
    return graph, versions


def _inventory(root):
    # Also cover package assets consumed by Python, e.g. demo.json and still images.
    return {path.relative_to(root).as_posix() for path in root.rglob('*')
            if path.suffix.lower() in _STATIC and path.name != 'plugin.json' and not path.is_dir()}


def _names(data, key):
    values = data.get(key, [])
    if (not isinstance(values, list) or not all(isinstance(x, str) and x for x in values)
            or len(set(values)) != len(values)):
        raise ValueError(f'{key} must contain distinct nonempty strings')
    return set(values)


@scoped
def _source(path, key, modified):
    try:
        text = path.read_text(encoding='utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError(f'{key}: invalid UTF-8 at byte {exc.start}') from None
    if path.suffix.lower() == '.html':
        page = TemplateSource(key, text)
        return page, page.refs
    kind = 'style' if path.suffix.lower() == '.css' else 'script'
    return None, {ref for url in static_urls(text, kind) if (ref := reference(key, url))}


@dataclass
class Assets:
    owner: str
    root: Path
    resources: set[str]
    components: set[str]
    versions: dict[str, int]
    pages: dict[str, str]

    def resource(self, name):
        if name in self.versions:
            return _file(discovery.GUI_ROOT, name)
        owner, _, local = name.partition('/')
        if owner == self.owner and local in self.resources:
            return _file(self.root, local)
        raise ValueError(f'undeclared resource {name!r}')


def _inspect(plugin, *, surfaces=None):
    generating = surfaces is not None
    data = {} if generating else plugin.data
    local = _names(data, 'resources') if 'resources' in data else _inventory(plugin.path)
    if not generating:
        surfaces = data.get('surfaces', {plugin.id: {}})
    pages, refs = {}, set()
    for folder in surfaces:
        refs.add(f'{folder}/index.html')
    for name in sorted(local):
        suffix = Path(name).suffix.lower()
        if suffix not in _STATIC or name == 'plugin.json':
            raise ValueError(f'invalid frontend resource {name!r}')
        path = _file(plugin.path, name)
        key = f'{plugin.id}/{name}'
        if suffix in ('.html', '.css', '.js', '.mjs'):
            page, discovered = _source(path, key, path.stat().st_mtime_ns)
            if page:
                pages[key] = page
            refs.update(discovered)
    shared = set()
    for name in sorted(refs):
        if name.startswith(('components/', 'vendor/')):
            shared.add(name)
        elif not name.startswith(plugin.id + '/') or name.partition('/')[2] not in local:
            raise ValueError(f'missing or undeclared resource {name}')
    components = shared if generating else _names(data, 'components')
    graph, versions = _resolve(components, data.get('component_versions', {}), generating=generating)
    if missing := shared - graph.keys():
        raise ValueError(f'undeclared shared components {sorted(missing)}')
    return Assets(plugin.id, plugin.path, local, components, versions,
                  {name: page.render(graph) for name, page in pages.items()})


def validate_assets(plugin):
    _inspect(plugin)


def describe_assets(plugin, surfaces):
    plan = _inspect(plugin, surfaces=surfaces)
    return dict(resources=sorted(plan.resources), components=sorted(plan.components),
                component_versions=dict(sorted(plan.versions.items())))


@scoped
def page_assets(name):
    plugin = discovery.by_id().get(name)
    if not plugin:
        raise ValueError(f'unknown or unavailable template owner {name!r}')
    return _inspect(plugin)
