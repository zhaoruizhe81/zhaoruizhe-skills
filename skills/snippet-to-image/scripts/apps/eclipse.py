"""Compatibility import for gui.eclipse.plugin."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.eclipse.plugin')
