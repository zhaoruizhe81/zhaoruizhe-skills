"""Combine input capabilities without teaching the render planner individual file formats."""
from ..apps import catalog
from ..content.source import classify
from ..presets import PRESETS
from . import database, ide, media


def require_input(request, spec):
    if spec.allow_empty or any(getattr(request, key) for key in spec.alternate_inputs):
        return
    if not ide.has_editor(request) and all(value is None for value in (
            request.text, request.input, request.sql_file, request.command)):
        raise ValueError('supply --text, --input, --sql-file, --command, editor content or use snip batch')


def _document_spec(request, source, preset):
    if diagnostic := ide.diagnostic_view(preset, source):
        return catalog.lookup(preset, diagnostic)
    terminal = request.mysql_table or request.command is not None or source.ansi
    view = 'terminal' if terminal else 'editor'
    if catalog.has_view(preset, view):
        spec = catalog.lookup(preset, view)
        if not spec.template:
            return spec
    return catalog.lookup(None, view)


def inputs(request, spec, preset):
    binary = media.binary_input(spec, request.input)
    for index, raw, results in database.statements(request, spec, binary):
        source = None
        if not (spec.template or request.mysql_table or (spec.panel_flag and not results)):
            lexer = (catalog.metadata(preset).get('sql_lexer', 'sql') if request.sql_file or results
                     else getattr(PRESETS.get(preset), 'default_lexer', None))
            source = classify(raw, request, lexer)
        resolved = spec if request.view or spec.panel_flag or spec.template else _document_spec(request, source, preset)
        yield index, raw, results, source, resolved
