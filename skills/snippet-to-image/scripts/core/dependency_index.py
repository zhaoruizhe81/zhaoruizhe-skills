"""Read-only input declarations, independent of which providers can run."""
from dataclasses import dataclass

from ..capabilities.media import ImageField, image_fields
from ..plugins.discovery import report
from ..plugins.lifecycle import scoped
from ..plugins.options import option_names


def _entries(data, key, kind):
    # Disabled and quarantined manifests have not necessarily passed schema validation.
    items = data.get(key)
    if isinstance(items, list):
        yield from (item for item in items if isinstance(item, kind))


@dataclass(frozen=True)
class Inputs:
    owner: str | None
    assets: tuple[ImageField, ...]
    paths: frozenset[str]
    fields: frozenset[str]


@scoped
def _index():
    by_name = {}
    all_assets = set()
    all_paths = set()
    state = report()
    active = {p.id for p in state.active}
    common = option_names(())
    # A disabled provider cannot claim the spelling of a working provider.
    for plugin in sorted(state.plugins, key=lambda p: p.id not in active):
        data = plugin.data
        assets = set()
        for view in _entries(data, 'views', dict):
            names = filter(bool, _entries(view, 'assets', str))
            assets.update(image_fields(names, set(_entries(view, 'trim_assets', str))))
        # Unchecked declarations must never shadow host inputs, including `input` itself.
        fields = [field for group in _entries(data, 'option_groups', dict)
                  for field in _entries(group, 'fields', dict)
                  if isinstance(field.get('name'), str) and field['name'] not in common]
        paths = frozenset(field['name'] for field in fields
                          if field.get('type') == 'path' and field.get('exclusive') != 'output')
        model = Inputs(plugin.id, tuple(sorted(assets)), paths, frozenset(f['name'] for f in fields))
        versions = data.get('versions')
        names = (plugin.id, *_entries(data, 'aliases', str), *(versions if isinstance(versions, dict) else ()))
        for name in names:
            by_name.setdefault(name, model)
        all_assets.update(assets)
        all_paths.update(paths)
    return by_name, Inputs(None, tuple(sorted(all_assets)), frozenset(all_paths), frozenset())


def declared_inputs(name):
    """An unknown selector can still refer to any known scene field, never arbitrary JSON keys."""
    by_name, fallback = _index()
    return by_name.get(name, fallback) if isinstance(name, str) else fallback
