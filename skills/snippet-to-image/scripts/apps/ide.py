"""Editor data shared by VS Code, PyCharm, Dev-C++ and µVision."""
import re
from dataclasses import replace
from pathlib import PureWindowsPath

from scripts.apps.editor import bindings, label, markers, settings, span_lines, styled_lines
from scripts.apps.java_project import project_settings
from scripts.apps.registry import CODE, LOG, TABS, WORKBENCH, ViewSpec
from scripts.console_styles import style_console
from scripts.content.source import classify, prepare_text, read_source_text, source_lexer
from scripts.parsers import parse_lines
from scripts.prompts import make_prompt


def _rules(view, values):
    yield ('sql_file',), 'requires --input for source code'
    if view != 'terminal':
        yield ('os',), 'requires --view terminal for a shell system'
    if values.get('frame') != 'workspace':
        yield ('project_tree',), 'requires --frame workspace'
    if view not in ('editor', 'debug') and not any(values.get(k) is not None for k in ('editor_input', 'editor_text')):
        yield ('current_line', 'breakpoints'), 'requires --editor-input or --editor-text'


def _inherit(inherited, defaults, item):
    view = item.get('view', inherited.get('view'))
    changed = {key for key in item if item[key] != defaults.get(key)}
    if 'project' in changed:
        inherited.pop('project_tree', None)
    source = {'editor_input', 'editor_text'}
    if view in ('editor', 'debug') and not any(k in inherited or item.get(k) is not None for k in source):
        source.update(('text', 'input'))
    if changed & source:
        for key in ('current_line', 'breakpoints'):
            inherited.pop(key, None)
    if changed & (source | {'project', 'current_line', 'tabs', 'active_tab'}):
        for key in ('variable', 'register', 'memory'):
            inherited.pop(key, None)


def register_ide(registry, template, views, *, aliases=(), shared=()):
    app = template.folder
    for view, extra in views.items():
        framed = (app, view) in registry.views
        options = (*TABS, 'project', 'project_tree', 'current_line', 'breakpoints', *shared, *extra)
        modes = CODE if view == 'editor' else (*LOG, 'lexer') if view == 'debug' else LOG
        if view != 'editor':
            options += ('editor_input', 'editor_text')
        alternate = tuple(k for k in extra if k in ('register', 'variable', 'memory'))
        registry.add(ViewSpec(app, view, template, WORKBENCH[:2] if framed else WORKBENCH,
                              options, modes=modes, rules=_rules, prompt=view == 'terminal',
                              alternate_inputs=alternate, log_frame=None if view == 'editor' else 'workspace'),
                     framed=framed)
    registry.application(app, aliases=aliases, inherit=_inherit)


def _tree(entries, selected):
    # Build the visible tree iteratively. A hidden active file remains open in its tab.
    children = {}
    for path in entries:
        children.setdefault(path.parent, []).append(path)
    rows, stack = [], [PureWindowsPath()]
    while stack:
        path = stack.pop()
        if path in entries:
            entry = entries[path]
            expanded = entry.folder and entry.expanded is not False
            rows.append(dict(name=path.name, depth=len(path.parts), folder=entry.folder,
                             expanded=expanded, selected=path == selected))
            if not expanded:
                continue
        stack.extend(sorted(children.get(path, ()), key=lambda p: (not entries[p].folder, p.name.casefold()),
                            reverse=True))
    return rows


_LOCATION = re.compile(r'^(.+?)(?::(\d{1,9})(?::(\d{1,9}))?|\((\d{1,9})(?:,(\d{1,9}))?\))\s*:\s*'
                       r'(?:fatal\s+)?(error|warning|info|note|错误|警告|信息)\s*:?[ \t]*(.*)$', re.I)


def diagnostics(lines):
    for spans in lines:
        text = ''.join(span['text'] for span in spans).strip()
        match = _LOCATION.match(text)
        if match:
            file, line, col, paren_line, paren_col, kind, message = match.groups()
            severity = {'错误': 'error', '警告': 'warning', '信息': 'info', 'note': 'info'}.get(kind.lower(), kind.lower())
            yield dict(file=file, line=int(line or paren_line), column=int(col or paren_col or 1),
                       severity=severity, message=message)
        elif text:
            yield dict(file='', line=None, column=None, severity='info', message=text)


def _locate(data, active):
    for issue in data['diagnostics']:
        path = PureWindowsPath(issue['file'])
        shorter, longer = sorted((path, active), key=lambda p: len(p.parts))
        issue['active'] = bool(path.name and PureWindowsPath(*longer.parts[-len(shorter.parts):]) == shorter)
        if issue['active'] and data['code'] and not data['currentLine'] and 0 < issue['line'] <= len(data['code']):
            data['currentLine'] = issue['line']


def workspace(plan, filename, theme, locale, *, console_theme=None):
    req, view = plan.request, plan.spec.view
    primary = view == 'editor' or (view == 'debug' and req.editor_input is None and req.editor_text is None)
    path = req.input if primary else req.editor_input
    if primary:
        source = prepare_text(plan.raw, decode=req.decode_escapes)
    else:
        source = read_source_text(path) if path else req.editor_text
    data = settings(plan, path.name if path else filename)
    project_settings(data, req, path, rows=_tree, path_tabs=True)
    active = PureWindowsPath(data['tabs'][data['activeTab'] - 1])
    data.update(view=view, locale=req.locale or locale, tree=data.pop('projectTree', []),
                code=None, console=None, currentLine=None, breakpoints=[], diagnostics=[],
                runName=label(req.run_name, 'run-name') if req.run_name is not None else active.stem,
                variables=bindings(req.variable))
    if view == 'terminal':
        data['runName'] = req.shell or {'linux': 'bash', 'macos': 'zsh'}.get(plan.system, 'powershell')
    if source is not None:
        source = source.replace('\r\n', '\n').replace('\r', '\n')
        lexer = None if primary and req.plain_text else source_lexer(req.lexer, active, source)
        data['code'] = styled_lines(source, theme, lexer=lexer)
        data['currentLine'], data['breakpoints'] = markers(req, len(data['code']))
    if not primary and view in ('run', 'build', 'debug', 'terminal', 'problems'):
        log = classify(plan.raw, replace(req, lexer=None, view='terminal'))
        text = log.text
        if req.command is not None:
            prompt = make_prompt(plan.system or 'windows', req.shell, req.username, req.hostname,
                                 req.cwd, req.command, plan.preset)
            text = prompt + ('\n' + text if text else '')
        rows = parse_lines(text, console_theme or theme, ansi=log.ansi, tab_size=req.tab_size)
        if not (log.ansi or req.plain_text or view == 'terminal'):
            rows = style_console(rows, plan.preset)
        data['console'] = span_lines(rows)
        if view in ('problems', 'build'):
            data['diagnostics'] = [d for d in diagnostics(data['console']) if d['line'] is not None or view == 'problems']
            _locate(data, active)
    return data
