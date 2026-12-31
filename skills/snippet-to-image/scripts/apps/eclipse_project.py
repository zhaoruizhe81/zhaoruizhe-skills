"""Compatibility import for gui.eclipse.project."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.eclipse.project')
