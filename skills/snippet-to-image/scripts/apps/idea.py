"""IntelliJ IDEA's dark editor and Run/Debug panes."""
from dataclasses import replace

from pygments.style import Style
from pygments.token import Comment, Error, Keyword, Name, Number, String, Token

from ..presets import PRESETS
from .editor import styled_lines
from .idea_project import project_settings
from .java_workspace import panes


class _IdeaDark(Style):
    background_color = '#1e1f22'
    styles = {
        Token: '#bcbec4', Comment: '#7a7e85', Keyword: '#cf8e6d', Name.Function: '#56a8f5',
        Name.Decorator: '#b3ae60', Number: '#2aacb8', String: '#6aab73', String.Escape: '#cf8e6d',
        Error: '#f75464',
    }


_DARK = replace(PRESETS['idea'], code_style=_IdeaDark, background=(30, 31, 34), foreground=(188, 190, 196))


def _run_lines(text, lexer):
    if not lexer or 'java' not in lexer.aliases:
        return []
    # Ignore class/main lookalikes in comments and string literals.
    line, declaration = 1, None
    markers = []
    for _, token, value in lexer.get_tokens_unprocessed(text):
        if token in Name.Class:
            declaration = line
        elif token in Name.Function and value == 'main':
            if declaration:
                markers.append(declaration)
            markers.append(line)
        line += value.count('\n')
    return sorted(set(markers))


def configuration(plan, clock=None):
    config, source, lexer = panes(plan, _DARK)
    if config['view'] != 'project':
        req = plan.request
        project_settings(config, req, req.input if config['view'] == 'editor' else req.editor_input)
    if source is not None:
        config.update(code=styled_lines(source, _DARK, lexer=lexer), runLines=_run_lines(source, lexer))
    return config
