"""Compatibility import for gui.hadoop.content."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.hadoop.content')
