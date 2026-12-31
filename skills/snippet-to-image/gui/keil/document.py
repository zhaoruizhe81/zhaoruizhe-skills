"""Keil Build Output with ARM and C51 diagnostics."""
import re

from scripts.apps.document import LIGHT, VSCodeLightStyle, preset, register_document


PRESETS = {'keil': preset('ffffff', '000000', '808080', LIGHT, 13, 1,
                          ('Courier New', 'Consolas', 'Liberation Mono'), VSCodeLightStyle)}
_SUMMARY = re.compile(r'\b(\d+) Error\(s\),\s*(\d+) Warning\(s\)', re.I)
_DIAGNOSTIC = re.compile(
    r'(?:^|:\s*|^\*{3}\s+)(?:fatal\s+)?(error|warning)(?=\s*:|\s+[a-z]*\d+)', re.I
)


def diagnostic(text):
    error, warning = (192, 0, 0), (170, 94, 0)
    summary = _SUMMARY.search(text)
    if summary:
        if summary[1] != '0':
            return error
        return warning if summary[2] != '0' else (0, 112, 0)
    match = _DIAGNOSTIC.search(text)
    if match:
        return error if match[1].lower() == 'error' else warning
    if text.startswith(('Build target ', 'Rebuild target ', 'Build Time Elapsed:')):
        return (0, 0, 160)


def register(registry):
    register_document(registry, 'keil', ('build',))
