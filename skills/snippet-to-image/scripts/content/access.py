"""Compatibility import for gui.access.content."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.access.content')
