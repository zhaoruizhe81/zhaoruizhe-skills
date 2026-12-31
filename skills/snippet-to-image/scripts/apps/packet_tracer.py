"""Compatibility import for gui.packet-tracer.plugin."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.packet-tracer.plugin')
