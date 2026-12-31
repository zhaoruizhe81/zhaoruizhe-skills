"""Compatibility import for gui.ensp.content."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.ensp.content')
