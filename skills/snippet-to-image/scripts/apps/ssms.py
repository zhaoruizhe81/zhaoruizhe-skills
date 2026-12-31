"""Compatibility import for gui.ssms.plugin."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.ssms.plugin')
