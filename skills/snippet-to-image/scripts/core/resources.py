"""Resolve file dependencies without opening ordinary text, SQL, or table inputs."""
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from ..apps import catalog
from ..capabilities.media import scene_images
from ..plugins.lifecycle import scoped
from ..plugins.namespaces import fields_for, private_names
from .inheritance import drop_alternatives, isolate
from .manifest import layer, options_for


@scoped
def input_fields(app):
    return tuple(name for name, field in fields_for(app).items()
                 if field.metadata['arg'].get('type') is Path and field.metadata['exclusive'] != 'output')


@scoped
def all_assets(app=None):
    specs = (spec for spec in catalog.ALL_SPECS if app is None or spec.app == app)
    return tuple(sorted({name for spec in specs for name in spec.assets}))


@dataclass(frozen=True)
class Resource:
    path: Path
    assets: tuple[str, ...] = ()


def dependencies(values):
    preset, view, spec = catalog.resolve(values)
    app = catalog.app_name(preset)
    assets = spec.assets if spec else ()
    if app and view and not spec:
        # A misspelled or incompatible view still identifies the scene's application.
        assets = all_assets(app)
    for key in input_fields(app):
        value = values.get(key)
        if value is not None:
            for path in value if isinstance(value, (tuple, list)) else (value,):
                yield Resource(path, assets if key == 'input' else ())


def _paths(value, base):
    for name in value if isinstance(value, (tuple, list)) else (value,):
        if isinstance(name, Path):
            yield name
        elif isinstance(name, str) and name and '\0' not in name:
            with suppress(RuntimeError):
                yield base / Path(name).expanduser()


def _owner(raw):
    # A mistyped option can still identify the owner of a different short key.
    owners, files = set(), set()
    for key in raw:
        owner, dot, name = key.partition('.')
        if dot and name in private_names(owner):
            owners.add(owner)
            if name in input_fields(owner):
                files.add(owner)
    candidates = files or owners
    return next(iter(candidates)) if len(candidates) == 1 else None


def _file_value(app, name, value, previous, base):
    # Keep usable paths from a partial list or conflicting long and short names.
    paths = [*_paths(previous, base), *_paths(value, base)]
    if not paths:
        return None
    repeated = fields_for(app)[name].metadata['arg'].get('action') == 'append'
    if repeated or (len(paths) > 1 and name != 'input'):
        return paths
    return paths[0]


def recover_layer(raw, actions, base, *, inherited, legacy_app):
    """Type usable V2 fields independently, keeping resets and owner-specific meanings."""
    selectors = {k: raw[k] for k in ('preset', 'app') if k in raw}
    if not selectors and not inherited and (owner := _owner(raw)):
        selectors['app'] = owner
    try:
        item = layer(selectors, actions, base, 'item', inherited=inherited, legacy_app=legacy_app)
    except ValueError:
        item = {'preset': raw.get('preset') if isinstance(raw.get('preset'), str) else None}
    preset = item.get('preset', inherited)
    app = catalog.app_name(preset)
    for key, value in raw.items():
        if key in selectors or (not preset and '.' in key):
            continue
        try:
            name = key
            if '.' in key:
                # Resolve the spelling before looking up its type, even for a malformed value.
                name, = layer({key: None}, actions, base, 'item', inherited=preset)
            if name in input_fields(app):
                item[name] = _file_value(app, name, value, item.get(name), base)
            else:
                item.update(layer({key: value}, actions, base, 'item', inherited=preset))
        except ValueError:
            if key == 'view':
                item[key] = value if isinstance(value, str) else None
    return item


def recover_inputs(defaults, item, base, *, strict):
    """Yield input groups by owner when inheritance or a legacy merge itself failed."""
    active = {k for k, v in item.items() if v is not None and v is not False} if strict else item.keys()
    preset = item.get('preset', None if 'theme' in active else defaults.get('preset'))
    app = catalog.app_name(preset) if isinstance(preset, str) else None
    options = options_for(app)
    inherited = {k: v for k, v in defaults.items() if k not in item}
    if strict:
        old_app = catalog.app_name(defaults.get('preset'))
        blocked = {}
        isolate(inherited, old_app, app, blocked=blocked)
        if blocked:
            yield dict(blocked, preset=defaults['preset'])
        if old_app != app:
            inherited.pop('view', None)
            inherited.pop('frame', None)
        if 'layout' in item and item['layout'] is None:
            inherited.pop('result', None)
    elif app not in catalog.LEGACY_FRAME:
        for key in catalog.LEGACY_OPTIONS:
            inherited.pop(key, None)
    drop_alternatives(inherited, active, options.GROUPS)
    fields = {**inherited, **item}
    values = {k: fields[k] for k in ('preset', 'view', 'frame') if isinstance(fields.get(k), str)}
    for key in input_fields(app):
        if paths := list(_paths(fields.get(key), base)):
            values[key] = paths[0] if key == 'input' else paths
    yield values
