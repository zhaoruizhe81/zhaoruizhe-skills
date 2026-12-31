"""Compatibility import for gui.idea.project."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.idea.project')
