"""Compatibility import for gui.ssms.showplan."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.ssms.showplan')
