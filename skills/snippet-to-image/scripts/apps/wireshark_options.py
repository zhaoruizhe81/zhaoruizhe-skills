"""Compatibility import for gui.wireshark.options."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.wireshark.options')
