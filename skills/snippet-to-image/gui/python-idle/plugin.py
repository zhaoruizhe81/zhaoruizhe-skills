"""Windows IDLE editor and Shell. All code and transcripts are display data."""
import re
from dataclasses import replace

from scripts.apps.editor import label, styled_lines
from scripts.apps.registry import CODE, LOG, WORKBENCH, Template, ViewSpec
from scripts.content.source import classify, prepare_text, read_source_text, source_lexer
from scripts.terminal import text_rows
from .document import PRESETS


_THEME = PRESETS['python-idle']
_PROMPT = re.compile(r'(>>>|\.\.\.)(?: |$)')
_RESTART = re.compile(r'^(?:=+\s*)?RESTART:')
_EXCEPTION = re.compile(r'^(?:[\w.]*(?:Error|Exception|Warning)|KeyboardInterrupt|SystemExit)(?::|$)')


def _rules(view, values):
    yield ('os', 'shell', 'cwd', 'username', 'hostname'), 'is not used by the Python IDLE window'
    yield ('sql_file',), 'requires --input for Python code'
    if view == 'run' and all(values.get(key) is None for key in ('editor_input', 'editor_text')):
        yield ('line_numbers',), 'requires --editor-input or --editor-text'


def register(registry):
    window = Template('Python IDLE', 'python-idle', 'renderIdle', configuration, lambda req: (760, 14))
    options = ('width', 'current_line')
    registry.add(ViewSpec('python-idle', 'editor', window, WORKBENCH[:2], options, rules=_rules,
                          modes=CODE, line_numbers=True), framed=True)
    for view in ('terminal', 'shell'):
        framed = view == 'terminal'
        registry.add(ViewSpec('python-idle', view, window, WORKBENCH[:2] if framed else WORKBENCH,
                              (*options, 'rows'), rules=_rules, modes=LOG, prompt=True, allow_empty=True),
                     framed=framed)
    registry.add(ViewSpec('python-idle', 'run', window, WORKBENCH,
                          (*options, 'rows', 'editor_input', 'editor_text', 'run_name'),
                          log_frame='session', rules=_rules, modes=LOG, line_numbers=True,
                          alternate_inputs=('run_name',)))
    registry.application('python-idle')


def _editor(plan):
    req = plan.request
    standalone = plan.spec.view == 'editor'
    if standalone:
        source = prepare_text(plan.raw, decode=req.decode_escapes)
    elif req.editor_input is not None:
        source = read_source_text(req.editor_input)
    else:
        source = req.editor_text
    if source is None:
        return None
    lexer = None if standalone and req.plain_text else source_lexer(req.lexer or 'python', None, source)
    return styled_lines(source, _THEME, lexer=lexer)


def _after_prompt(spans, length):
    """An ANSI style change can fall in the middle of the four prompt characters."""
    for i, span in enumerate(spans):
        if length < len(span['text']):
            return [dict(span, text=span['text'][length:]), *spans[i + 1:]]
        length -= len(span['text'])
    return []


def _transcript(text, req, *, ansi=False):
    """The Shell sidebar owns prompts. Only input following a prompt is Python."""
    if ansi:
        styled = styled_lines(text, _THEME, ansi=True, tab_size=req.tab_size)
        lines = ((''.join(span['text'] for span in row), row) for row in styled)
    else:
        lines = ((line, None) for line in text_rows(text.replace('\r', '\n')))
    lexer = None if req.plain_text or ansi else source_lexer('python', None, text)
    traceback = False
    for line, spans in lines:
        if match := _PROMPT.match(line):
            traceback = False
            code = (_after_prompt(spans, match.end()) if ansi else
                    styled_lines(line[match.end():], _THEME, lexer=lexer)[0])
            yield dict(kind='stdin', prompt=match[0], spans=code)
            continue
        if _RESTART.match(line):
            traceback = False
            kind = 'restart'
        elif line.startswith(('Python 3.', 'Python 2.', 'Enter "help"', 'Type "help"')):
            kind = 'banner'
        elif line.startswith('Traceback (most recent call last):'):
            traceback = True
            kind = 'stderr'
        elif _EXCEPTION.match(line):
            traceback = False
            kind = 'stderr'
        else:
            kind = 'stderr' if traceback else 'stdout'
        yield dict(kind=kind, spans=spans if ansi else [dict(text=line)])


def _shell(plan):
    req = plan.request
    log = classify(plan.raw, replace(req, lexer=None))
    rows = []
    if req.command is not None:
        command = req.command.replace('\r\n', '\n').replace('\r', '\n')
        rows.extend(_transcript('>>> ' + command.replace('\n', '\n... '), req))
    if log.text:
        rows.extend(_transcript(log.text, req, ansi=log.ansi))
    if req.run_name is not None:
        name = label(req.run_name, 'run-name')
        if not any(row['kind'] == 'restart' for row in rows):
            # Match IDLE's balanced separator after the browser has measured the actual font.
            rows.insert(0, dict(kind='restart', module=name, spans=[]))
    if not rows:
        rows.append(dict(kind='stdin', prompt='>>>', spans=[]))
    return rows


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    code = _editor(plan)
    console = None if view == 'editor' else _shell(plan)
    count = len(code if code is not None else console)
    current = count if req.current_line is None else req.current_line
    if not 1 <= current <= count:
        raise ValueError(f'--current-line outside the IDLE window (1–{count})')
    first = max(1, len(console) - req.rows + 1) if console and req.rows else 1
    if code is None and current < first:
        raise ValueError('--current-line is outside the visible --rows')
    return dict(view=view, frame=plan.frame, width=plan.width, locale='en-US', font=req.font,
                fontSize=plan.font_size, lineGap=plan.line_gap, tabSize=req.tab_size,
                code=code, lineNumbers=req.line_numbers, currentLine=current, firstLine=first,
                console=console[first - 1:] if console else None, plain=req.plain_text)
