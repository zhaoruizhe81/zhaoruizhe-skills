"""Resolve file dependencies without opening ordinary text, SQL, or table inputs."""
from dataclasses import dataclass
from pathlib import Path

from ..apps.catalog import app_name, current, resolve
from ..capabilities.media import scene_images
from ..plugins.lifecycle import scoped
from ..plugins.namespaces import fields_for, private_names


@scoped
def input_fields(app):
    return tuple(name for name, field in fields_for(app).items()
                 if field.metadata['arg'].get('type') is Path and field.metadata['exclusive'] != 'output')


@scoped
def all_assets():
    return tuple(sorted({name for spec in current().index['ALL_SPECS'] for name in spec.assets}))


@dataclass(frozen=True)
class Resource:
    path: Path
    assets: tuple[str, ...] = ()


def dependencies(values):
    preset, _, spec = resolve(values)
    for key in input_fields(app_name(preset)):
        value = values.get(key)
        if value is not None:
            for path in value if isinstance(value, (tuple, list)) else (value,):
                yield Resource(path, spec.assets if key == 'input' and spec else ())


def recover_inputs(defaults, item, base, *, strict):
    """Protect recognizable paths even if some unrelated field makes a later job invalid."""
    values = {}
    for key in ('preset', 'view', 'frame'):
        value = item.get(key, defaults.get(key))
        if strict and key == 'preset' and 'preset' not in item:
            value = item.get('app', value)
        if isinstance(value, str):
            values[key] = value
    if strict and 'preset' not in values:
        # An invalid sibling field can prevent V2 from returning the inferred owner.
        owners = set()
        for key in item:
            owner, dot, name = key.partition('.')
            if dot and name in private_names(owner):
                owners.add(owner)
        if len(owners) == 1:
            values['preset'] = owners.pop()
    active = {k for k, v in item.items() if v is not None and v is not False} if strict else item.keys()
    from .manifest import options_for
    app = app_name(values.get('preset'))
    replaced = {k for group in options_for(app).GROUPS if group & active for k in group if k not in item}
    for key in input_fields(app):
        if key in replaced:
            continue
        qualified = f'{app}.{key}'
        value = item.get(qualified, item.get(key, defaults.get(qualified, defaults.get(key))))
        paths = []
        for name in value if isinstance(value, (tuple, list)) else (value,):
            if isinstance(name, Path):  # V2 defaults have already been resolved.
                paths.append(name)
            elif isinstance(name, str) and name and '\0' not in name:
                try:
                    paths.append(base / Path(name).expanduser())
                except RuntimeError:
                    continue
        if paths:
            values[key] = paths[0] if key == 'input' else paths
    return values
