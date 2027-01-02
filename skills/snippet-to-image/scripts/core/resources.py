"""Resolve file dependencies without opening ordinary text, SQL, or table inputs."""
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from ..apps import catalog
from ..capabilities.media import ImageField, image_fields
from ..plugins.lifecycle import scoped
from ..plugins.namespaces import fields_for
from .dependency_index import declared_inputs
from .inheritance import drop_alternatives, isolate
from .limits import valid_path_string
from .manifest import layer, options_for


@scoped
def input_fields(app):
    return tuple(name for name, field in fields_for(app).items()
                 if field.metadata['arg'].get('type') is Path and field.metadata['exclusive'] != 'output')


def all_assets(app=None):
    return declared_inputs(app).assets


@dataclass(frozen=True)
class Resource:
    path: Path
    assets: tuple[ImageField, ...] = ()


def dependencies(values):
    preset, _, spec = catalog.resolve(values)
    app = catalog.app_name(preset)
    assets = image_fields(spec.assets, spec.trim_assets) if spec else ()
    if app and not spec:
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
        elif valid_path_string(name):
            with suppress(RuntimeError, OSError):
                yield base / Path(name).expanduser()


def qualified_inputs(fields, base, *, bound_preset=None):
    """Reserve paths that cannot be merged into the selected application's short keys."""
    bound = catalog.app_name(bound_preset)
    for key, value in fields.items():
        owner, dot, name = key.partition('.')
        if not dot or owner == bound:
            continue
        declaration = declared_inputs(owner)
        if declaration.owner is not None and name in declaration.paths:
            for path in _paths(value, base):
                yield Resource(path)


def _recovered_view(value):
    # Only null clears a view. A name outside the view ID grammar keeps routing
    # on the unknown-view branch even for unhashable or false-valued selectors.
    if value is None or (isinstance(value, str) and value):
        return value
    return '<invalid>'


def _owners(raw):
    # A file option can disambiguate a short path key, but not the scene's owner.
    owners, files = set(), set()
    for key in raw:
        owner, dot, name = key.partition('.')
        if dot:
            declaration = declared_inputs(owner)
            if name in declaration.fields:
                owners.add(declaration.owner)
                if name in declaration.paths:
                    files.add(declaration.owner)
    return owners, files


def _file_value(app, name, value, previous, base):
    # Keep usable paths from a partial list or conflicting long and short names.
    paths = [*_paths(previous, base), *_paths(value, base)]
    if not paths:
        return None
    repeated = fields_for(app)[name].metadata['arg'].get('action') == 'append'
    if repeated or len(paths) > 1:
        return paths
    return paths[0]


def recover_layer(raw, actions, base, *, inherited, legacy_app):
    """Type usable V2 fields independently, keeping resets and owner-specific meanings."""
    selectors = {k: raw[k] for k in ('preset', 'app') if k in raw}
    if raw.get('theme') is not None:
        inherited = None
    if selectors.get('preset', selectors.get('app', inherited)) is None:
        owners, _ = _owners(raw)
        if len(owners) > 1 or (owners and selectors):
            # Conflicting prefixes or a selector reset need the original names in recover_inputs.
            raise ValueError('conflicting plugin namespaces')
        if owners:
            selectors['app'], = owners
    # If selectors themselves fail, let recover_inputs see the original names.
    item = layer(selectors, actions, base, 'item', inherited=inherited, legacy_app=legacy_app)
    preset = item.get('preset', inherited)
    app = catalog.app_name(preset)
    for key, value in raw.items():
        if key in selectors or (not preset and '.' in key):
            continue
        if key == 'view':
            item[key] = _recovered_view(value)
            continue
        with suppress(ValueError):
            name = key
            if '.' in key:
                # Resolve the spelling before looking up its type, even for a malformed value.
                name, = layer({key: None}, actions, base, 'item', inherited=preset)
            if name in input_fields(app):
                item[name] = _file_value(app, name, value, item.get(name), base)
            else:
                item.update(layer({key: value}, actions, base, 'item', inherited=preset))
    return item


def recover_inputs(defaults, item, base, *, strict):
    """Reserve recognizable inputs when no effective request could be built."""
    active = {k for k, v in item.items() if v is not None and v is not False} if strict else item.keys()
    preset = item.get('preset', item.get('app', None if 'theme' in active else defaults.get('preset')))
    scene_assets = None
    if preset is None:
        owners, files = _owners(item if strict else {**defaults, **item})
        if len(owners) > 1:
            scene_assets = tuple(sorted({field for owner in owners for field in all_assets(owner)}))
        candidates = files or owners
        if len(candidates) == 1:
            preset, = candidates
    if 'app' in item and 'preset' in item:
        declaration = declared_inputs(None)  # No unique owner for contradictory selectors.
        scene_assets = declaration.assets
    else:
        declaration = declared_inputs(preset) if preset is not None else None
    app = declaration.owner if declaration else None
    options = options_for(app)
    inherited = {k: v for k, v in defaults.items() if k not in item}
    if strict:
        old_app = catalog.app_name(defaults.get('preset'))
        blocked = {}
        isolate(inherited, old_app, app, blocked=blocked)
        if blocked:
            yield from dependencies(dict(blocked, preset=defaults['preset']))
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
    keys = set(input_fields(app))
    if declaration:
        keys.difference_update(declaration.fields)
        keys.update(declaration.paths)
    yield from qualified_inputs(fields, base)
    for key, value in fields.items():
        if '.' in key or key not in keys:
            continue
        for path in _paths(value, base):
            if key != 'input':
                yield Resource(path)
            elif scene_assets is not None:
                yield Resource(path, scene_assets)
            elif declaration and (not app or not catalog.metadata(app)):
                yield Resource(path, declaration.assets)
            else:
                frame = fields.get('frame')
                yield from dependencies(dict(preset=preset, input=path, view=_recovered_view(fields.get('view')),
                                             frame=frame if isinstance(frame, str) else None))
