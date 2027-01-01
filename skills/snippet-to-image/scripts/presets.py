"""Index document names from manifests and load styles only on value access."""
from collections.abc import Mapping

from scripts.apps.document import (DarculaStyle, MonokaiStyle, Preset, RGB, SYSTEM_FONTS, Style, TerminalTheme,
                                   VSCodeLightStyle, preset as _preset)
from scripts.plugins import discovery
from scripts.plugins.lifecycle import scoped


@scoped
def _index(capability):
    plugins = (p for p in discovery.active() if p.data.get('document') is not None)
    owners = {}
    for plugin in sorted(plugins, key=lambda p: p.data['document']['order']):
        if capability and not plugin.data['document'][capability]:
            continue
        for name in plugin.data['document']['presets']:
            if name in owners:
                raise ValueError(f'duplicate document preset {name} in {plugin.id}')
            owners[name] = plugin
    return owners


@scoped
def _load(plugin_id):
    return discovery.load_module(discovery.by_id()[plugin_id], 'document')


class _DocumentValues(Mapping):
    def __init__(self, capability=None, attribute=None):
        self._capability = capability
        self._attribute = attribute

    @property
    def _owners(self):
        return _index(self._capability)

    def __iter__(self):
        return iter(self._owners)

    def __reversed__(self):
        return reversed(self._owners)

    def __len__(self):
        return len(self._owners)

    def __contains__(self, name):
        # Mapping's default membership test would fetch the value.
        return name in self._owners

    def __getitem__(self, name):
        from scripts.plugins.runtime import provider_guard

        plugin = self._owners[name]
        # Keep the key lookup above outside this guard so Mapping.get still handles unknown styles.
        with provider_guard(plugin.id, '加载文档样式'):
            document = _load(plugin.id)
            if self._attribute:
                return getattr(document, self._attribute)
            return document.PRESETS[name]


PRESETS: Mapping[str, Preset] = _DocumentValues()
DIAGNOSTIC_COLORS = _DocumentValues('diagnostics', 'diagnostic')
_FONT_OVERRIDES = _DocumentValues('system_fonts', 'system_fonts')


def font_candidates(system, preset):
    if not system:
        return PRESETS[preset].fonts if preset else ()
    if preset in _FONT_OVERRIDES:
        return _FONT_OVERRIDES[preset](system)
    return SYSTEM_FONTS[system]
