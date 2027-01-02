"""Merge manifest layers and report failures at the item that supplied them."""
import argparse
from pathlib import Path

from .core.inheritance import inherit
from .core.manifest import layer, legacy_item, read_manifest, unpack
from .core.resources import dependencies, qualified_inputs, recover_inputs, recover_layer
from .core.validation import Validation


def batch_items(manifest: Path, parser: argparse.ArgumentParser, *, data=None, indexing=False):
    """Yield render jobs, or just their input resources during the preflight pass."""
    manifest = manifest.expanduser()
    strict, defaults, items = unpack(read_manifest(manifest) if data is None else data)
    actions = parser.option_specs
    if strict:
        legacy_default = 'preset' in defaults
        try:
            defaults = layer(defaults, actions, manifest.parent, 'defaults')
            app_default = 'preset' in defaults and not legacy_default
        except ValueError as exc:
            raise ValueError(f'item 1: {exc}') from None
    for index, raw in enumerate(items, 1):
        item = raw
        values = None
        displaced = None
        recovered = False
        try:
            if not isinstance(raw, dict):
                raise ValueError('must be an object')
            if strict:
                try:
                    item = layer(raw, actions, manifest.parent, 'item', legacy_app=legacy_default,
                                 inherited=defaults.get('preset'))
                except ValueError:
                    if not indexing:
                        raise
                    recovered = True
                    item = recover_layer(raw, actions, manifest.parent, legacy_app=legacy_default,
                                         inherited=defaults.get('preset'))
                    bound = item.get('preset', defaults.get('preset'))
                    yield from qualified_inputs(raw, manifest.parent, bound_preset=bound)
                    if isinstance(item.get('input'), list):
                        # Routing expects one suffix. Index each usable filename without
                        # passing a malformed array through the normal request pipeline.
                        yield from recover_inputs(defaults, item, manifest.parent, strict=True)
                        continue
                modern = 'preset' not in raw and ('preset' in item or app_default)
                values, displaced = inherit(defaults, item, mode_given='mode' in raw, app=modern)
                Validation(values, item, app=modern).resolve(defaults)
                explicit = item.keys()
            else:
                values, explicit = legacy_item(defaults, raw, actions, manifest.parent)
        except ValueError as exc:
            if not indexing:
                raise ValueError(f'item {index}: {exc}') from None
            if isinstance(raw, dict):
                yield from recover_inputs(defaults, item, manifest.parent, strict=strict,
                                          merged=values, displaced=displaced)
            continue
        if indexing:
            yield from dependencies(values, displaced=displaced if recovered else None)
            continue
        origins = {k: 'item' if k in explicit else 'defaults' for k in values}
        yield index, {k: v.copy() if isinstance(v, list) else v for k, v in values.items()}, origins
