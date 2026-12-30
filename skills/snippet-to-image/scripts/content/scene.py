"""Validate static workspace data without coercing JSON values."""
from pathlib import Path

from ..core.limits import read_bytes


IMAGE_MIMES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}


def local_image(name, base, label):
    from .notebook_rich import image_url

    path = Path(name)
    mime = IMAGE_MIMES.get(path.suffix.lower())
    if not mime or '://' in name or name.startswith(('//', '\\\\')):
        raise ValueError(f'{label}: expected a local PNG or JPEG')
    try:
        path = base / path.expanduser()
        if not path.is_file():
            raise ValueError(f'file not found: {path}')
        return image_url(mime, read_bytes(path))
    except (OSError, ValueError) as exc:
        raise ValueError(f'{label}: {name}: {exc}') from None


def fields(raw, label, **defaults):
    if not isinstance(raw, dict):
        raise ValueError(f'{label} must be an object')
    unknown = raw.keys() - defaults.keys()
    if unknown:
        raise ValueError(f'{label}: unknown field {sorted(unknown)[0]}')
    for key, value in raw.items():
        if type(value) is not type(defaults[key]):
            raise ValueError(f'{label}.{key} requires {type(defaults[key]).__name__}')
    return defaults | raw


def strings(values, label):
    if not all(isinstance(v, str) and v.strip() for v in values):
        raise ValueError(f'{label} expects an array of nonempty strings')
