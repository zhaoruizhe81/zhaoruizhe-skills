"""Dev-C++ Run console with a Chinese monospace fallback on Windows."""
from dataclasses import replace

from scripts.apps.document import SYSTEM_FONTS, WINDOWS_CONSOLE, register_document


PRESETS = {'devcpp': replace(WINDOWS_CONSOLE, fonts=('Consolas', 'Lucida Console', 'Sarasa Mono SC', 'Courier New'))}


def system_fonts(system):
    return PRESETS['devcpp'].fonts if system == 'windows' else SYSTEM_FONTS[system]


def register(registry):
    register_document(registry, 'devcpp', ('run',))
