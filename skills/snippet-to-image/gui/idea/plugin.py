"""IntelliJ IDEA's dark editor and Run/Debug panes."""
from dataclasses import replace

from pygments.style import Style
from pygments.token import Comment, Error, Keyword, Name, Number, String, Token

from scripts.presets import PRESETS
from scripts.apps.editor import styled_lines
from scripts.apps.java_workspace import panes, register_java
from scripts.apps.registry import Template
from .project import _rows, project_settings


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


def register(registry):
    editor = Template('IntelliJ IDEA', 'idea', 'renderIdea', configuration, lambda req: (1080, 14), min_width=480)
    tree = Template('IntelliJ IDEA Project', 'idea', 'renderIdea', configuration, lambda req: (472, 13))
    register_java(registry, editor, tree, framed_editor=True)


def configuration(plan, clock=None):
    config, source, lexer = panes(plan, _DARK, tree_rows=_rows)
    if config['view'] != 'project':
        req = plan.request
        project_settings(config, req, req.input if config['view'] == 'editor' else req.editor_input)
    if source is not None:
        config.update(code=styled_lines(source, _DARK, lexer=lexer), runLines=_run_lines(source, lexer))
    return config
