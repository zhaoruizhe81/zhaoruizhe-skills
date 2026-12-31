"""Shared source, line markers and independent console input for Java workbenches."""
import re
from dataclasses import replace
from pathlib import Path

from ..content.source import classify, prepare_text, read_source_text, source_lexer
from .editor import label, names, settings, styled_lines
from .idea_project import project_only
from .registry import CODE, LOG, TABS, WORKBENCH, Template, ViewSpec


def _rules(view, values):
    yield ('os',), 'requires --ui-os windows for the IDE'
    yield ('sql_file',), 'requires --input for source code'
    if view == 'project':
        yield ('decode_escapes', 'plain_text', 'lexer', 'ansi'), 'conflicts with project paths'
        return
    paired = any(values.get(key) is not None for key in ('editor_input', 'editor_text'))
    if view in ('run', 'debug') and not paired:
        yield ('current_line', 'breakpoints', 'tabs', 'active_tab', 'project', 'project_tree', 'variable'), \
            'requires --editor-input or --editor-text'
    if values.get('frame') != 'workspace':
        yield ('project_tree', 'variable'), 'requires --frame workspace'


def _validate_project(req, view):
    if req.project_tree and (req.input or req.text is not None):
        raise ValueError('use either --project-tree or a path list in --input or --text')
    if not (req.project_tree or req.input or req.text):
        raise ValueError('--view project requires --project-tree, --input or --text')


def _inherit(inherited, defaults, item):
    active = {k for k, v in item.items() if v is not None and v is not False}
    changed = {k for k in item if item[k] != defaults.get(k)}
    view = item.get('view', inherited.get('view'))
    source = {'input', 'text', 'sql_file'}
    editor = {'editor_input', 'editor_text'}
    if active & editor or (active & source and view == 'editor'):
        for key in ('current_line', 'breakpoints', 'variable'):
            inherited.pop(key, None)
    if changed & {'current_line', 'project', 'active_tab', 'tabs'}:
        inherited.pop('variable', None)
    if 'project' in changed or (view == 'project' and active & source):
        inherited.pop('project_tree', None)
    if view == 'project' and 'project_tree' in active:
        for key in source:
            inherited.pop(key, None)
    if view == 'project':
        for key in editor:
            inherited.pop(key, None)


def register(registry):
    from . import eclipse, idea
    editor = (*TABS, 'project', 'project_tree', 'current_line', 'breakpoints')
    run = (*editor, 'editor_input', 'editor_text', 'run_name')
    for app, template, tree in (
        ('idea', Template('IntelliJ IDEA', 'idea', 'renderIdea', idea.configuration, lambda req: (1080, 14), min_width=480),
         Template('IntelliJ IDEA Project', 'idea', 'renderIdea', idea.configuration, lambda req: (472, 13))),
        ('eclipse', Template('Eclipse', 'eclipse', 'renderEclipse', eclipse.configuration, lambda req: (1920, 16), min_width=480),
         Template('Eclipse Package Explorer', 'eclipse', 'renderEclipse', eclipse.configuration, lambda req: (480, 16))),
    ):
        jdt = app == 'eclipse'
        registry.add(ViewSpec(app, 'project', tree, ('session', 'none') if jdt else ('none',),
                              ('width', 'project', 'project_tree'), rules=_rules, validate=_validate_project,
                              isolated_source=True, alternate_inputs=('project_tree',)))
        registry.add(ViewSpec(app, 'editor', template, WORKBENCH if jdt else ('session', 'workspace'),
                              editor, rules=_rules, modes=CODE), framed=not jdt)
        for view in ('run', 'debug'):
            options = (*run, 'variable') if jdt and view == 'debug' else run
            registry.add(ViewSpec(app, view, template, WORKBENCH if jdt else ('session', 'workspace', 'none'),
                                  options, log_frame='session', rules=_rules, modes=LOG))
        registry.application(app, default='editor' if jdt else None, inherit=_inherit)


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
