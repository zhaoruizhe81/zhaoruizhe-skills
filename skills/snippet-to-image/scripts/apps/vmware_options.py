"""Compatibility import for gui.vmware.options."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module('gui.vmware.options')
