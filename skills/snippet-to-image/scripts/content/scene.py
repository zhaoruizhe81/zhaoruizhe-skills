"""Validate static workspace data without coercing JSON values."""
from ..capabilities.media import IMAGE_MIMES, check_image, image_path
from ..core.limits import read_bytes


def local_image(name, base, label, *, field=None, cache=None):
    from .notebook_rich import image_url

    try:
        path = image_path(name, base)
        check_image(field or label, path)
        if cache is not None and path in cache:
            return cache[path]
        if not path.is_file():
            raise ValueError(f'file not found: {path}')
        url = image_url(IMAGE_MIMES[path.suffix.lower()], read_bytes(path))
        if cache is not None:
            cache[path] = url
        return url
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
