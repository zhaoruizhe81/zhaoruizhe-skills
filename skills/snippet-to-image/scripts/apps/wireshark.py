"""Compatibility import for gui.wireshark.plugin."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.wireshark.plugin')
