"""Compatibility import for gui.vmware.plugin."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.vmware.plugin')
