"""Use the same field and path rules for preflight and actual scene image reads."""
import json
import re
from contextvars import ContextVar, copy_context
from functools import cache
from pathlib import Path
from typing import NamedTuple

from ..content.source import read_source_text
from ..core.limits import valid_path_string


IMAGE_MIMES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}
_check_read = ContextVar('scene_image_check', default=None)


class ImageField(NamedTuple):
    name: str
    trim: bool


def image_fields(assets, trim_assets):
    """Keep each field's spelling rule when combining declarations across views."""
    return tuple(ImageField(field, field in trim_assets) for field in assets)


def binary_input(spec, path):
    return bool(spec.binary and spec.binary(path))


def _expanded(path):
    try:
        return path.expanduser()
    except RuntimeError as exc:
        raise ValueError(str(exc)) from None


def image_path(name: str | Path, base: Path) -> Path:
    """A request Path is complete. Only scene strings are relative to the scene directory."""
    direct = isinstance(name, Path)
    text = str(name)
    path = name if direct else Path(name)
    if (not valid_path_string(text) or '://' in text or text.startswith(('//', '\\\\'))
            or path.suffix.lower() not in IMAGE_MIMES):
        raise ValueError('expected a local PNG or JPEG')
    return path if direct else base / _expanded(path)


def _values(node, keys):
    if isinstance(node, list):
        for child in node:
            yield from _values(child, keys)
    elif keys and isinstance(node, dict):
        yield from _values(node.get(keys[0]), keys[1:])
    elif not keys and isinstance(node, str):
        yield node


def _references(scene, base, fields):
    if not isinstance(scene, dict):
        return
    for field, trim in fields:
        for raw in _values(scene, field.split('.')):
            try:
                yield field, image_path(raw.strip() if trim else raw, base)
            except ValueError:
                continue  # Leave validation and error order to the owning request.


def scene_images(path, assets: tuple[ImageField, ...]):
    try:
        path = _expanded(path)
        if not path.is_file():
            return
        scene = json.loads(read_source_text(path))
    except (OSError, ValueError, RecursionError):
        return  # The owning request reports input errors in manifest order.
    for _, image in _references(scene, path.parent, assets):
        yield image


def check_image(field, path):
    check = _check_read.get()
    if check is not None:
        check(re.sub(r'\[\d+\]', '', field), path)


def _scene_check(plan):
    spec = plan.spec

    @cache
    def declared():
        scene = json.loads(plan.raw)
        base = _expanded(plan.request.input).parent
        fields = image_fields(spec.assets, spec.trim_assets)
        return {(key, path.absolute()) for key, path in _references(scene, base, fields)}

    def check(field, path):
        if field not in spec.assets or (field, path.absolute()) not in declared():
            raise ValueError(f'{spec.app}/{spec.view}: {field} ({path}) does not match ViewSpec.assets '
                             'and the source JSON')
    return check


def _direct_check(plan):
    source = _expanded(plan.request.input).absolute()

    def check(field, path):
        if path.absolute() != source:
            raise ValueError(f'{plan.spec.app}/{plan.spec.view}: {field} ({path}) does not match input image {source}')
    return check


def scene_call(callback, plan, *args, paginate=False, **kwargs):
    """Check reads inside a hook, including reads deferred until the next page."""
    path = plan.request.input
    if path and path.suffix.lower() == '.json':
        check = _scene_check(plan)
    elif path and path.suffix.lower() in IMAGE_MIMES and plan.spec.binary:
        check = _direct_check(plan)
    else:
        return callback(plan, *args, **kwargs)
    context = copy_context()
    context.run(_check_read.set, check)
    result = context.run(callback, plan, *args, **kwargs)
    if not paginate or isinstance(result, (dict, str, bytes)):
        return result

    def pages():
        iterator = context.run(iter, result)
        end = object()
        try:
            while (page := context.run(next, iterator, end)) is not end:
                yield page
        finally:
            if close := getattr(iterator, 'close', None):
                context.run(close)
    return pages()
