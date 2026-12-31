"""Compatibility import for gui.ssms.content."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.ssms.content')
