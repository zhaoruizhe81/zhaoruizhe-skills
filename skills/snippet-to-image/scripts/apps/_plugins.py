"""Compatibility iterators for code that explicitly asks for every provider."""
from scripts.plugins.discovery import active, load_module
from scripts.plugins.schema import surface_data
from .surface import Surface


def documents(*, views=False):
    key = 'views_order' if views else 'order'
    plugins = (p for p in active() if p.data.get('document', {}).get(key) is not None)
    for plugin in sorted(plugins, key=lambda p: p.data['document'][key]):
        yield plugin.id, load_module(plugin, 'document')


def plugins():
    for plugin in active():
        yield plugin.id, load_module(plugin, plugin.data['entry'][:-3])


def compatibility_group(name):
    return {p.id: p for p in active() if p.builtin and p.data.get('compat_group') == name}


def implementation(plugin):
    return load_module(plugin, plugin.data['entry'][:-3])


def surfaces():
    for plugin in sorted(active(), key=lambda p: p.data.get('surface_order', 1000)):
        for folder, spec in surface_data(plugin).items():
            first, *other = spec['versions']
            yield folder, Surface(first, tuple(spec['locales']), tuple(spec['targets'].items()), tuple(other))
