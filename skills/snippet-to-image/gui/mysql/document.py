"""MySQL transcripts keep their own prompt and fixed-width table columns."""
from scripts.apps.document import CONSOLE, WINDOWS, preset, register_document


PRESETS = {'mysql': preset('000000', 'c0c0c0', '808080', WINDOWS, 16, 0, ('Sarasa Mono SC', *CONSOLE))}


def register(registry):
    register_document(registry, 'mysql', ('terminal',), prompt=False)
