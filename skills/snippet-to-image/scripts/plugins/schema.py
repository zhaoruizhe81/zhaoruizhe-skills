"""Validate an entire candidate installation from data, without running its entries."""
import re
from dataclasses import fields

from scripts.apps.registry import QueryInput, ViewSpec

from .assets import ComponentError, validate_assets
from .discovery import ID
from .options import SHARED_VIEW_OPTIONS, option_names


_WINDOW_FIELDS = {'width', 'tabs', 'active_tab', 'rows', 'box'}
_CONFIGURE_FIELDS = {
    'id', 'name', 'version', 'api_version', 'entry', 'provider', 'requires', 'components', 'sample',
    'default', 'views', 'aliases', 'versions', 'suffixes', 'implicit', 'order', 'surface_order',
    'option_groups', 'platforms', 'locales', 'ui_versions', 'targets', 'surfaces', 'resources', 'component_versions',
}
_REGISTRY_FIELDS = _CONFIGURE_FIELDS | {
    'document', 'inherit', 'session_os', 'default_for_os', 'default_for_shell',
    'legacy_frame', 'layout_view', 'diagnostic_view', 'infer_on', 'bracket_prompt', 'sql_lexer',
}
_VIEW_FIELDS = {f.name for f in fields(ViewSpec) if f.name != 'app'} | {'framed', 'document'}
_QUERY_FIELDS = {f.name for f in fields(QueryInput)}


def _flags(data, keys):
    for key in keys:
        if key in data and type(data[key]) is not bool:
            raise ValueError(f'{key} must be a boolean')


def _registry_view(item, frames, claimed, plugin):
    # These values are passed directly to ViewSpec and QueryInput at CLI startup.
    if unknown := item.keys() - _VIEW_FIELDS:
        raise ValueError(f'unknown view fields {sorted(unknown)}')
    _flags(item, ('prompt', 'external_tabs', 'isolated_source', 'document'))
    if item.get('framed') and item.get('document'):
        raise ValueError('a framed alternative must be a window')
    if 'log_frame' in item and item['log_frame'] not in frames:
        raise ValueError('invalid log_frame')
    for key in ('binary', 'rules', 'validate'):
        if key in item and item[key] != 'hook':
            raise ValueError(f'{key} requires a hook')
    if 'grid' in item and item['grid'] != 'hook':
        _flags(item, ('grid',))
    if 'query' in item:
        query = item['query']
        if not isinstance(query, dict) or query.keys() - _QUERY_FIELDS:
            raise ValueError('invalid query declaration')
        _flags(query, _QUERY_FIELDS)
    if 'panel_flag' in item:
        if not plugin.builtin:
            raise ValueError('panel_flag is reserved for built-in routing')
        if item['panel_flag'] not in ('grid', 'messages', 'structure'):
            raise ValueError('invalid panel_flag')
        _claim(claimed, plugin, 'panel_flag', item['panel_flag'])
        _claim(claimed, plugin, 'database view', item['view'])


def _claim(claimed, plugin, key, value):
    if owner := claimed.get((key, value)):
        raise ValueError(f'duplicate {key} {value} (conflicts with {owner})')
    claimed[key, value] = plugin.id


def names(values, key, default=()):
    items = values.get(key, default)
    if (not isinstance(items, (list, tuple)) or not all(isinstance(x, str) and x.strip() for x in items)
            or len(items) != len(set(items))):
        raise ValueError(f'{key} must contain distinct nonempty strings')
    return tuple(items)


def surface_data(plugin):
    data = plugin.data
    if 'surfaces' in data:
        return data['surfaces']
    return {plugin.id: dict(versions=data.get('ui_versions', ['default']), locales=data.get('locales', ['zh-CN']),
                            targets={'workspace': '#workspace', **data.get('targets', {})})}


def _surfaces(plugin):
    surfaces = surface_data(plugin)
    if not isinstance(surfaces, dict):
        raise ValueError('surfaces must be an object')
    for folder, spec in surfaces.items():
        parts = folder.split('/')
        if parts[0] != plugin.id or not all(ID.fullmatch(x) for x in parts):
            raise ValueError(f'invalid template folder {folder}')
        page = plugin.path.joinpath(*parts[1:], 'index.html')
        if not page.is_file() or not page.resolve().is_relative_to(plugin.path.resolve()):
            raise ValueError(f'missing or invalid template {folder}/index.html')
        if not names(spec, 'locales') or not names(spec, 'versions'):
            raise ValueError('a surface requires locales and versions')
        if set(spec['locales']) - {'zh-CN', 'en-US'}:
            raise ValueError('unknown locale')
        targets = spec.get('targets')
        if (not isinstance(targets, dict) or targets.get('workspace') != '#workspace'
                or not all(k and isinstance(v, str) and v.strip() for k, v in targets.items())):
            raise ValueError('surface targets must include workspace = #workspace')
    validate_assets(plugin)
    return surfaces


def _validate(plugin, options, claimed):
    data = plugin.data
    entry = plugin.path / data['entry']
    if entry.is_symlink() or not entry.is_file():
        raise ValueError('missing or invalid Python entry')
    registry = data.get('provider') == 'registry'
    platforms = names(data, 'platforms', ('windows',))
    if not platforms or set(platforms) - {'linux', 'windows', 'macos'}:
        raise ValueError('invalid platforms')
    allowed = _REGISTRY_FIELDS if registry else _CONFIGURE_FIELDS
    if not plugin.builtin and registry:
        allowed = _CONFIGURE_FIELDS | {'inherit'}
    if unknown := data.keys() - allowed:
        raise ValueError(f'unknown {data.get("provider", "configure")} fields {sorted(unknown)}')
    if registry:
        _flags(data, ('inherit', 'legacy_frame', 'bracket_prompt'))
        for key in ('session_os', 'default_for_os'):
            if key in data and data[key] not in ('windows', 'linux', 'macos'):
                raise ValueError(f'invalid {key}')
        for key in ('default_for_shell', 'sql_lexer'):
            if key in data and not (isinstance(data[key], str) and data[key].strip()):
                raise ValueError(f'invalid {key}')
        if set(names(data, 'infer_on')) - options:
            raise ValueError('unknown input inference option')
    local_fields = {field['name'] for group in data.get('option_groups', ()) for field in group['fields']}
    declared = set()
    if 'document' in data:
        doc = data['document']
        if (type(doc.get('order')) is not int or type(doc.get('views_order')) not in (int, type(None))
                or not all(type(doc.get(key)) is bool for key in ('diagnostics', 'system_fonts'))
                or not names(doc, 'presets')):
            raise ValueError('invalid document metadata')
        for preset in doc['presets']:
            if preset not in (plugin.id, *names(data, 'aliases')):
                raise ValueError(f'invalid document preset {preset}')
            _claim(claimed, plugin, 'preset', preset)
    if 'sample' in data and not isinstance(data['sample'], dict):
        raise ValueError('sample must be an object')
    folders = _surfaces(plugin)
    used, views, framed = set(), {}, set()
    for item in data['views']:
        view = item.get('view')
        if not isinstance(view, str) or not ID.fullmatch(view):
            raise ValueError(f'invalid view {view!r}')
        frames = names(item, 'frames', ('none',) if registry else ('workspace',))
        if not frames or set(frames) - {'workspace', 'session', 'none'}:
            raise ValueError(f'{view}: invalid frames')
        _flags(item, ('framed', 'allow_empty', 'line_numbers'))
        if registry:
            _registry_view(item, frames, claimed, plugin)
        if item.get('framed'):
            if view not in views or view in framed or set(frames).intersection(views[view]):
                raise ValueError(f'duplicate or conflicting framed view {view}')
            framed.add(view)
        elif view in views:
            raise ValueError(f'duplicate view {view}')
        else:
            views[view] = frames
        for key in ('options', 'modes', 'alternate_inputs'):
            unknown = set(names(item, key)) - options
            if unknown:
                raise ValueError(f'{view}: unknown {key} {sorted(unknown)}')
        assets = names(item, 'assets')
        if not set(names(item, 'trim_assets')).issubset(assets):
            raise ValueError(f'{view}: trim_assets must be a subset of assets')
        declared.update(item.get('options', ()))
        shared = SHARED_VIEW_OPTIONS if registry else ()
        if unowned := declared.difference(_WINDOW_FIELDS, local_fields, shared):
            raise ValueError(f'{view}: options must belong to this plugin or be window controls: {sorted(unowned)}')
        if not registry:
            if set(item.get('modes', ())) - {'ansi', 'plain_text', 'lexer', 'mysql_table'}:
                raise ValueError(f'{view}: invalid input modes')
        if item.get('document'):
            if not plugin.builtin or not registry or 'template' in item:
                raise ValueError(f'{view}: invalid document')
            continue
        template = item.get('template', {})
        if registry and template.keys() - {'name', 'folder', 'function', 'min_width', 'paginate'}:
            raise ValueError(f'{view}: unknown template field')
        if not isinstance(template.get('name', data['name']), str):
            raise ValueError(f'{view}: invalid template name')
        _flags(template, ('paginate',))
        folder = template.get('folder', plugin.id)
        if folder not in folders:
            raise ValueError(f'{view}: unknown template folder {folder}')
        used.add(folder)
        if not re.fullmatch(r'[A-Za-z_$][\w$]*', template.get('function', 'renderWorkspace')):
            raise ValueError(f'{view}: invalid render function')
        limit = template.get('min_width', 240)
        if type(limit) is not int or not 1 <= limit <= 8192:
            raise ValueError(f'{view}: invalid min_width')
        if not registry and (set(item) - {'view', 'frames', 'framed', 'options', 'allow_empty', 'template',
                                          'modes', 'assets', 'trim_assets', 'line_numbers'} or
                             template.keys() - {'name', 'folder', 'function', 'min_width'}):
            raise ValueError(f'{view}: unsupported configure provider field')
    if not registry and local_fields - declared:
        raise ValueError(f'unused plugin options {sorted(local_fields - declared)}')
    if used != set(folders):
        raise ValueError('unused template declaration')
    if not data.get('default') and not data.get('document'):
        raise ValueError('a window plugin requires a default view')
    for key in ('default', 'layout_view', 'diagnostic_view'):
        if key in data and data[key] not in views:
            raise ValueError(f'unknown {key} {data[key]}')
    if set(names(data, 'implicit')) - views.keys():
        raise ValueError('unknown implicit view')
    versions = data.get('versions', {})
    if not isinstance(versions, dict) or not all(isinstance(v, str) and v for v in versions.values()):
        raise ValueError('invalid version aliases')
    for name in (plugin.id, *names(data, 'aliases'), *versions):
        if not ID.fullmatch(name):
            raise ValueError(f'invalid preset {name}')
        _claim(claimed, plugin, 'id', name)
    for key in ('suffixes', 'implicit', 'infer_on', 'default_for_os', 'default_for_shell', 'legacy_frame', 'layout_view'):
        if key not in data:
            continue
        for name in names(data, key) if key in ('suffixes', 'implicit', 'infer_on') else [data[key]]:
            if key == 'suffixes' and (not data.get('default') or not re.fullmatch(r'\.[a-z0-9.-]+', name)):
                raise ValueError(f'invalid {key} {name}')
            _claim(claimed, plugin, key, name)
    if registry:
        # compile_entry imports these helpers even when the selected view is a window.
        helpers = ('surface.py', 'document.py') if 'document' in data else ('surface.py',)
        for name in helpers:
            path = plugin.path / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'missing or invalid {name}')


_INVALID = (AttributeError, TypeError, KeyError, ValueError, OSError, RuntimeError, OverflowError)


def validate_one(plugin, accepted, claimed):
    try:
        _validate(plugin, option_names([*accepted, plugin]), claimed)
    except ComponentError:
        raise
    except _INVALID as exc:
        raise ValueError(f'{plugin.id}: invalid plugin.json: {exc}') from None


def validate_declarations(plugins):
    try:
        options = option_names(plugins)
        claimed = {}
        for plugin in plugins:
            _validate(plugin, options, claimed)
    except _INVALID as exc:
        raise ValueError(str(exc)) from None
