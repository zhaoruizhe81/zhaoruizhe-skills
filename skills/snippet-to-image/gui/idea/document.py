"""IDEA's plain editor and terminal precede the framed editor variant."""
from scripts.apps.document import JETBRAINS_CONSOLE, jetbrains_fonts as system_fonts, register_document


PRESETS = {'idea': JETBRAINS_CONSOLE}


def register(registry):
    register_document(registry, 'idea', ('editor', 'terminal'))
