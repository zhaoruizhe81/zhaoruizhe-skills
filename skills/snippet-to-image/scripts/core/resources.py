"""Resolve file dependencies without opening ordinary text, SQL, or table inputs."""
import json
from dataclasses import dataclass, fields
from pathlib import Path

from ..apps.catalog import ALL_SPECS, resolve
from ..content.scene import IMAGE_MIMES
from ..content.source import read_source_text
from .manifest import GROUPS
from .request import Request


INPUT_FIELDS = tuple(f.name for f in fields(Request)
                     if f.metadata.get('arg', {}).get('type') is Path and f.metadata['exclusive'] != 'output')
ALL_ASSETS = tuple(sorted({name for spec in ALL_SPECS for name in spec.assets}))


@dataclass(frozen=True)
class Resource:
    path: Path
    assets: tuple[str, ...] = ()


def dependencies(values):
    _, _, spec = resolve(values)
    for key in INPUT_FIELDS:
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
    active = {k for k, v in item.items() if v is not None and v is not False} if strict else item.keys()
    replaced = {k for group in GROUPS if group & active for k in group if k not in item}
    for key in INPUT_FIELDS:
        if key in replaced:
            continue
        value = item.get(key, defaults.get(key))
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


def _values(node, keys):
    if isinstance(node, list):
        for child in node:
            yield from _values(child, keys)
    elif keys and isinstance(node, dict):
        yield from _values(node.get(keys[0]), keys[1:])
    elif not keys and isinstance(node, str):
        yield node


def scene_images(path, assets):
    try:
        if not path.is_file():
            return
        scene = json.loads(read_source_text(path))
    except (OSError, ValueError, RecursionError):
        return  # The owning request reports input errors in manifest order.
    if not isinstance(scene, dict):
        return
    for field in assets:
        for name in _values(scene, field.split('.')):
            if '://' in name or name.startswith(('//', '\\\\')) or '\0' in name:
                continue
            if Path(name).suffix.lower() in IMAGE_MIMES:
                try:
                    yield path.parent / Path(name).expanduser()
                except RuntimeError:
                    continue  # Unknown home directory, not a usable local image.
