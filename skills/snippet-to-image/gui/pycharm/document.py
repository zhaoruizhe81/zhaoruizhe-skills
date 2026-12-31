"""PyCharm editor, terminal and Run output."""
import re

from scripts.apps.document import JETBRAINS_CONSOLE, jetbrains_fonts as system_fonts, register_document


PRESETS = {'pycharm': JETBRAINS_CONSOLE}
_EXIT = re.compile(r'Process finished with exit code (-?\d+)\b')
_FRAME = re.compile(r'File ".+", line \d+\b')
_EXCEPTION = re.compile(r'(?:[\w.]*?(?:Error|Exception)|KeyboardInterrupt|SystemExit|StopIteration)(?:$|:)')


def diagnostic(text):
    error = (255, 107, 104)
    status = _EXIT.match(text)
    if status:
        return (145, 145, 145) if status[1] == '0' else error
    if _FRAME.match(text):
        return (88, 157, 246)
    if text == 'Traceback (most recent call last):' or _EXCEPTION.match(text):
        return error


def register(registry):
    register_document(registry, 'pycharm', ('editor', 'terminal', 'run'))
