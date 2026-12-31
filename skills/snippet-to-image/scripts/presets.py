"""Ordered document presets and the public style types used by callers."""
from scripts.apps._plugins import documents
from scripts.apps.document import (DarculaStyle, MonokaiStyle, Preset, RGB, SYSTEM_FONTS, Style, TerminalTheme,
                                   VSCodeLightStyle, preset as _preset)


PRESETS: dict[str, Preset] = {}
DIAGNOSTIC_COLORS = {}
_FONT_OVERRIDES = {}
for _folder, _provider in documents():
    for _name, _style in _provider.PRESETS.items():
        if _name in PRESETS:
            raise ValueError(f'duplicate document preset {_name} in {_folder}')
        PRESETS[_name] = _style
        if hasattr(_provider, 'diagnostic'):
            DIAGNOSTIC_COLORS[_name] = _provider.diagnostic
        if hasattr(_provider, 'system_fonts'):
            _FONT_OVERRIDES[_name] = _provider.system_fonts


# Keep the original class imports, including IDLE's hyphenated package.
VSCodeDarkStyle = PRESETS['vscode-dark'].code_style
NavicatStyle = PRESETS['navicat'].code_style
NavicatDarkStyle = PRESETS['navicat-dark'].code_style
IDLEStyle = PRESETS['python-idle'].code_style


def font_candidates(system, preset):
    if not system:
        return PRESETS[preset].fonts if preset else ()
    if preset in _FONT_OVERRIDES:
        return _FONT_OVERRIDES[preset](system)
    return SYSTEM_FONTS[system]
