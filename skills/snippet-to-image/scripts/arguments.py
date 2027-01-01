"""Keep the unified CLI's error reporting independent of argparse's usage output."""
import argparse


def app_frame(frames):
    return 'workspace' if 'workspace' in frames else frames[0]


class HelpExit(SystemExit):
    """Let embedded callers distinguish argparse help from a process exit."""


class SnipParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('allow_abbrev', False)
        super().__init__(*args, **kwargs)

    def error(self, message):
        raise ValueError(message)

    def exit(self, status=0, message=None):
        if status == 0 and message is None:
            raise HelpExit(status)
        super().exit(status, message)
