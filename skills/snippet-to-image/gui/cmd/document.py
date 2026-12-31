"""Classic Windows command prompt."""
from scripts.apps.document import WINDOWS_CONSOLE, register_document


PRESETS = {'cmd': WINDOWS_CONSOLE}


def register(registry):
    register_document(registry, 'cmd', ('terminal',))
