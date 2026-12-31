"""Compatibility import for gui.jupyter.plugin."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.jupyter.plugin')
