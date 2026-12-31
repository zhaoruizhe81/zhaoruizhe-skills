"""Compatibility import for gui.access.plugin."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.access.plugin')
