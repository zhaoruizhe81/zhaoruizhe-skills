"""Index document names from manifests and load styles only on value access."""
from collections.abc import Mapping

from scripts.apps.document import (DarculaStyle, MonokaiStyle, Preset, RGB, SYSTEM_FONTS, Style, TerminalTheme,
                                   VSCodeLightStyle, preset as _preset)
from scripts.plugins import discovery


def _index():
    plugins = (p for p in discovery.active() if p.data.get('document') is not None)
    owners = {}
    for plugin in sorted(plugins, key=lambda p: p.data['document']['order']):
        for name in plugin.data['document']['presets']:
            if name in owners:
                raise ValueError(f'duplicate document preset {name} in {plugin.id}')
            owners[name] = plugin
    return owners


_OWNERS = _index()
_LOADED = {}


class _DocumentValues(Mapping):
    def __init__(self, capability=None, attribute=None):
        self._owners = {name: p for name, p in _OWNERS.items()
                        if capability is None or p.data['document'][capability]}
        self._attribute = attribute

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
            if plugin.id not in _LOADED:
                _LOADED[plugin.id] = discovery.load_module(plugin, 'document')
            document = _LOADED[plugin.id]
            if self._attribute:
                return getattr(document, self._attribute)
            style = document.PRESETS[name]
            _STYLE_PRESETS.setdefault(style.code_style.__name__, name)
            return style


PRESETS: Mapping[str, Preset] = _DocumentValues()
DIAGNOSTIC_COLORS = _DocumentValues('diagnostics', 'diagnostic')
_FONT_OVERRIDES = _DocumentValues('system_fonts', 'system_fonts')

# Legacy direct imports must also work before the first preset lookup.
_LEGACY_STYLES = {
    'VSCodeDarkStyle': 'vscode-dark', 'NavicatStyle': 'navicat',
    'NavicatDarkStyle': 'navicat-dark', 'IDLEStyle': 'python-idle',
}
_STYLE_PRESETS = {name: key for name, key in _LEGACY_STYLES.items() if key in PRESETS}
__all__ = ('DarculaStyle', 'MonokaiStyle', 'Preset', 'RGB', 'SYSTEM_FONTS', 'Style', 'TerminalTheme',
           'VSCodeLightStyle', 'PRESETS', 'DIAGNOSTIC_COLORS', 'font_candidates', *_STYLE_PRESETS)


def __dir__():
    return globals().keys() | _STYLE_PRESETS.keys()


def __getattr__(name):
    if name in _STYLE_PRESETS:
        return PRESETS[_STYLE_PRESETS[name]].code_style
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')


def font_candidates(system, preset):
    if not system:
        return PRESETS[preset].fonts if preset else ()
    if preset in _FONT_OVERRIDES:
        return _FONT_OVERRIDES[preset](system)
    return SYSTEM_FONTS[system]
