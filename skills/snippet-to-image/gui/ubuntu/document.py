"""Ubuntu terminal and its Tango ANSI palette."""
from scripts.apps.document import SYSTEM_FONTS, preset, register_document


_TANGO = """
2e3436 cc0000 4e9a06 c4a000 3465a4 75507b 06989a d3d7cf
555753 ef2929 8ae234 fce94f 729fcf ad7fa8 34e2e2 eeeeec
"""
PRESETS = {'ubuntu': preset('300a24', 'eeeeec', '9a95a3', _TANGO, 15, 1, SYSTEM_FONTS['linux'])}


def register(registry):
    register_document(registry, 'ubuntu', ('terminal',))
