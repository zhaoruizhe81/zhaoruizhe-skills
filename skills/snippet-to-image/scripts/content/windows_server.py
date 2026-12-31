"""Compatibility import for gui.windows-server.content."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.windows-server.content')
