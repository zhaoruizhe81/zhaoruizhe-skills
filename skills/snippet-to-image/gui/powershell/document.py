"""Windows PowerShell console with the classic blue background."""
from scripts.apps.document import CONSOLE, WINDOWS, preset, register_document


PRESETS = {'powershell': preset('012456', 'eeedf0', '92aacf', WINDOWS, 16, 0, CONSOLE)}


def register(registry):
    register_document(registry, 'powershell', ('terminal',))
