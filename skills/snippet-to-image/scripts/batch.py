"""Merge manifest layers and report failures at the item that supplied them."""
import argparse
from pathlib import Path

from .core.inheritance import inherit
from .core.manifest import layer, legacy_item, read_manifest, unpack
from .core.resources import recover_inputs
from .core.validation import Validation


def batch_items(manifest: Path, parser: argparse.ArgumentParser, *, data=None, indexing=False):
    """Keep render order even when pre-indexing the paths of later items."""
    manifest = manifest.expanduser()
    strict, defaults, items = unpack(read_manifest(manifest) if data is None else data)
    actions = parser.option_specs
    if strict:
        legacy_default = 'preset' in defaults and 'app' in actions
        app_default = 'app' in defaults and not legacy_default
        try:
            defaults = layer(defaults, actions, manifest.parent, 'defaults', legacy_app=legacy_default)
        except ValueError as exc:
            raise ValueError(f'item 1: {exc}') from None
    for index, raw in enumerate(items, 1):
        try:
            if not isinstance(raw, dict):
                raise ValueError('must be an object')
            if strict:
                legacy_app = 'app' in actions and ('preset' in raw or legacy_default)
                item = layer(raw, actions, manifest.parent, 'item', legacy_app=legacy_app)
                modern = ('app' in raw and not legacy_app) or (app_default and 'preset' not in raw)
                values = inherit(defaults, item, mode_given='mode' in raw, app=modern)
                Validation(values, item, app=modern).resolve(defaults)
                explicit = item.keys()
            else:
                values, explicit = legacy_item(defaults, raw, actions, manifest.parent)
        except ValueError as exc:
            if indexing:
                if isinstance(raw, dict):
                    yield index, recover_inputs(defaults, raw, manifest.parent, strict=strict), {}
                continue
            raise ValueError(f'item {index}: {exc}') from None
        origins = {k: 'item' if k in explicit else 'defaults' for k in values}
        yield index, {k: v.copy() if isinstance(v, list) else v for k, v in values.items()}, origins
