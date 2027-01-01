"""Read local scene references for preflight and keep binary inputs out of the text decoder."""
import json
from pathlib import Path

from ..content.scene import IMAGE_MIMES
from ..content.source import read_source_text


def binary_input(spec, path):
    return bool(spec.binary and spec.binary(path))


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
