"""Windows PowerShell consoles and the local ISE script/console layout."""
from dataclasses import replace

from pygments.style import Style
from pygments.token import Comment, Keyword, Name, Number, Operator, String, Token

from scripts.apps.editor import styled_lines
from scripts.apps.registry import TABS, WORKBENCH, Template, ViewSpec
from scripts.apps.windows_terminal import configuration as shell_configuration, register_shell
from scripts.content.source import read_source_text, source_lexer
from .document import PRESETS


class _IseStyle(Style):
    background_color = '#ffffff'
    styles = {
        Token: '#000000', Comment: '#006400', Keyword: '#00008b', Name.Builtin: '#0000ff',
        Name.Variable: '#ff4500', Operator: '#000080', String: '#8b0000', Number: '#800080',
    }


_SCRIPT = replace(PRESETS['powershell'], code_style=_IseStyle, foreground=(0, 0, 0), background=(255, 255, 255))


def _inherit(inherited, defaults, item):
    if 'editor_input' in item or 'editor_text' in item:
        inherited.pop('current_line', None)


def register(registry):
    register_shell(registry, 'powershell', 'Windows PowerShell')
    ise = Template('Windows PowerShell ISE', 'powershell', 'renderIse', configuration,
                   lambda req: (1000, 16), min_width=400)
    options = (*TABS, 'editor_input', 'editor_text', 'current_line', 'rows', 'box')
    registry.add(ViewSpec('powershell', 'ise', ise, WORKBENCH, options, prompt=True, modes=('ansi',)))
    registry.application('powershell', inherit=_inherit)


def configuration(plan, clock=None):
    req = plan.request
    untitled = 'Untitled1.ps1' if req.locale == 'en-US' else '未命名1.ps1'
    config = shell_configuration(plan, title=req.editor_input.name if req.editor_input else untitled)
    script = read_source_text(req.editor_input) if req.editor_input else req.editor_text or ''
    script = script.replace('\r\n', '\n').replace('\r', '\n')
    lexer = source_lexer('powershell', req.editor_input, script)
    lines = styled_lines(script, _SCRIPT, lexer=lexer)
    if req.current_line is not None and not 1 <= req.current_line <= len(lines):
        raise ValueError(f'--current-line outside the script (1–{len(lines)})')
    return dict(config, code=lines, currentLine=req.current_line)
