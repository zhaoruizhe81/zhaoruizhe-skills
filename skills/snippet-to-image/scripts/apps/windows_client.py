"""Compatibility import for gui.windows-client.plugin."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.windows-client.plugin')
