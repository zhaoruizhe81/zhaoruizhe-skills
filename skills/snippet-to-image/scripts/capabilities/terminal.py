"""Shell prompts, console defaults and streaming layout for plain or ANSI logs."""


def requested(values):
    return values.get('ansi') or values.get('mysql_table') or values.get('command') is not None


def check_prompt(check):
    if check.spec and not check.spec.prompt:
        check.exclude({'command'}, 'requires a system terminal')
    if 'command' not in check.values:
        check.exclude({'shell', 'username', 'hostname', 'cwd'}, 'requires command')


def session(request, spec, preset):
    if request.command is None:
        return request.os, None
    from ..prompts import make_prompt, resolve_os

    system = resolve_os(request.os, request.shell, request.cwd, preset)
    prompt = None
    if not spec.template:
        prompt = make_prompt(system, request.shell, request.username, request.hostname,
                             request.cwd, request.command, preset)
    return system, prompt


def document_style(request, spec, preset, client):
    from ..apps import catalog

    if not (preset or request.theme) and (not request.ui_os or spec.view == 'terminal'):
        return catalog.default_style(client, None if request.ui_os else request.shell)
    return preset


def text_rows(plan, parse):
    from .ide import diagnostic_lines

    source = plan.source
    # The prompt must not pass through escape decoding or cursor replay.
    if plan.prompt is not None:
        yield from parse(plan.prompt, plan.theme)
        if not source.text:
            return
    lines = parse(source.text, plan.theme, lexer=source.lexer, ansi=source.ansi, tab_size=plan.request.tab_size)
    yield from diagnostic_lines(lines, plan)


def streamable(plan):
    from pygments.lexers import TextLexer

    return plan.request.split_lines and (plan.source.lexer is None or isinstance(plan.source.lexer, TextLexer))


def paged_log(doc):
    """Preflight only the information shared by pages. Keep one decoder across page breaks."""
    from ..fonts import has_wide

    plan, req = doc.plan, doc.plan.request
    sample = plan.prompt or ''
    if not has_wide(sample) and not plan.source.ansi:
        sample = plan.source.text
    # An ANSI cursor edit can erase the only wide character in the source.
    need_sample = plan.source.ansi and not plan.source.text.isascii() and not has_wide(sample)
    count = 0
    if need_sample or req.line_numbers:
        for row in doc.text_rows():
            if need_sample:
                sample = next((span.text for span in row if has_wide(span.text)), '')
                need_sample = not sample
            if req.line_numbers:
                count += sum(1 for _ in doc.wrapped((row,))) if req.max_columns else 1
            elif not need_sample:
                break
    digits = len(str(count)) if req.line_numbers else None
    return doc.wrapped(doc.text_rows()), doc.fonts(sample), digits
