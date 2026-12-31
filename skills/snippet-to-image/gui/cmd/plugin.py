"""Command Prompt in a console host or Windows Terminal window."""
from scripts.apps.windows_terminal import register_shell


def register(registry):
    register_shell(registry, 'cmd', 'Command Prompt')
    registry.application('cmd')
