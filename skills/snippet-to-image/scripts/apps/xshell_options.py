"""Compatibility import for gui.xshell.options."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.xshell.options')
