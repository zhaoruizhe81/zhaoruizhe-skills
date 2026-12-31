"""Compatibility import for gui.ensp.plugin."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.ensp.plugin')
