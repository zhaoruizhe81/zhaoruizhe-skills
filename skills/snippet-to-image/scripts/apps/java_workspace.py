"""Shared source, line markers and independent console input for Java workbenches."""
import re
from dataclasses import replace
from pathlib import Path

from ..content.source import classify, prepare_text, read_source_text, source_lexer
from .editor import label, names, settings, styled_lines
from .idea_project import project_only


def _markers(req, count):
    current = req.current_line
    points = []
    if req.breakpoints is not None:
        parts = names(req.breakpoints, 'breakpoints')
        if any(not re.fullmatch('[1-9][0-9]*', part) for part in parts):
            raise ValueError('--breakpoints expects positive line numbers separated by commas')
        points = list(dict.fromkeys(map(int, parts)))
    if current is not None and not 1 <= current <= count:
        raise ValueError(f'--current-line outside the source (1–{count})')
    if any(point > count for point in points):
        raise ValueError(f'--breakpoints outside the source (1–{count})')
    return current, points


def panes(plan, theme, *, tree_rows=None):
    """Return display data, the original source, and its lexer before IDE-specific styling."""
    req, view = plan.request, plan.spec.view
    if req.os:
        raise ValueError(f'{plan.spec.template.name} windows use --ui-os windows. For a shell with --os use --view terminal')
    if view == 'project':
        config = dict(view=view, width=plan.width, frame=plan.frame, font=req.font,
                      fontSize=plan.font_size, lineGap=plan.line_gap, tabSize=req.tab_size)
        return project_only(config, plan, rows=tree_rows), None, None
    if view == 'editor':
        source, path = prepare_text(plan.raw, decode=req.decode_escapes), req.input
    else:
        path = req.editor_input
        source = read_source_text(path) if path is not None else req.editor_text
    if req.project_tree and plan.frame != 'workspace':
        raise ValueError('--project-tree requires --frame workspace')
    if source is None:
        if req.project_tree:
            raise ValueError('--project-tree requires --editor-input or --editor-text')
        for key in ('current_line', 'breakpoints', 'tabs', 'active_tab', 'project'):
            if getattr(req, key) is not None:
                raise ValueError(f"--{key.replace('_', '-')} requires --editor-input or --editor-text")
    config = settings(plan, path.name if path else 'Main.java')
    active = Path(config['tabs'][config['activeTab'] - 1].replace('\\', '/'))
    name = active.stem
    config.update(view=view, runName=label(req.run_name, 'run-name') if req.run_name is not None else name,
                  code=None, console=None, currentLine=None, breakpoints=[], runLines=[])
    lexer = None
    if source is not None:
        source = source.replace('\r\n', '\n').replace('\r', '\n')
        lexer = None if view == 'editor' and req.plain_text else source_lexer(req.lexer, path or active, source)
        config['currentLine'], config['breakpoints'] = _markers(req, source.removesuffix('\n').count('\n') + 1)
    if view != 'editor':
        # Code language and escape processing belong to separate panes.
        log = classify(plan.raw, replace(req, lexer=None))
        config['console'] = styled_lines(log.text, theme, ansi=log.ansi, tab_size=req.tab_size)
    return config, source, lexer
