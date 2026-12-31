"""Compatibility import for gui.access.access_native."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.access.access_native')
