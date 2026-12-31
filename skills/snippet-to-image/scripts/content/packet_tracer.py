"""Compatibility import for gui.packet-tracer.content."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.packet-tracer.content')
