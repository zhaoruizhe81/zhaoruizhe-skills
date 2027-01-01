"""Independent editor and transcript inputs, including auto-selected diagnostics."""


def has_editor(request):
    return request.editor_input is not None or request.editor_text is not None


def paired(spec, fields, options):
    return bool(spec and spec.log_frame and options.EDITOR.intersection(fields))


def check_lexer(check):
    if not check.paired and (check.values.get('ansi') or check.values.get('plain_text')):
        check.exclude({'lexer'}, 'requires code or a query-result layout')


def diagnostic_view(preset, source):
    from ..apps import catalog

    if source and source.diagnostics:
        return catalog.DIAGNOSTICS.get(catalog.app_name(preset))


def diagnostic_lines(lines, plan):
    if plan.source.diagnostics:
        from ..console_styles import iter_console
        return iter_console(lines, plan.preset)
    return lines
