"""Resolve a request into one immutable plan per SQL statement or ordinary input."""
from dataclasses import dataclass
from pathlib import Path

from ..apps.catalog import DIAGNOSTICS, ViewSpec, app_name, has_view, lookup
from ..content.source import TextSource, classify, inputs
from ..parsers import THEMES, Theme
from ..presets import PRESETS, Preset
from ..prompts import make_prompt, resolve_os
from .limits import validate_numbers, MAX_GUI_SIDE
from .output import output_path
from .presentation import validate_presentation
from .request import Request
from .validation import Validation


@dataclass(frozen=True)
class RenderPlan:
    request: Request
    spec: ViewSpec
    frame: str
    system: str | None
    ui_os: str | None
    preset: str | None
    theme: Theme | Preset | None
    font_size: int
    line_gap: int
    width: int | None
    raw: str
    source: TextSource | None
    prompt: str | None
    results: tuple[Path, ...]
    output: Path
    statement: int | None

    @property
    def boundary(self):
        if self.spec.template:
            return 'viewport'
        if self.results:
            return 'combined'
        return 'grid' if self.spec.view in ('result', 'structure') else 'ink'


def _route(req):
    validate_numbers(req)
    values = {key: value for key, value in vars(req).items()
              if value is not None and value is not False and value != ()}
    if req.ui_scale == 1 and not req.origin('ui_scale'):
        values.pop('ui_scale')
    preset, spec = Validation(values).resolve()
    # Auto mode chooses the document view after classifying the input.
    spec = spec or lookup(None, 'editor')
    if not spec.allow_empty and not any(getattr(req, k) for k in spec.alternate_inputs) and all(
            value is None for value in (req.text, req.input, req.sql_file, req.command, req.editor_input, req.editor_text)):
        raise ValueError('supply --text, --input, --sql-file, --command, editor content or --batch')
    if req.ui_os and req.ui_os not in spec.platforms:
        raise ValueError(f'{preset} {spec.view} supports --ui-os {spec.platforms[0]} only. Use --os for the terminal system')
    if spec.validate:
        spec.validate(req, spec.view)
    validate_presentation(req, spec)
    return preset, spec


def _legacy_spec(req, source, preset):
    if source and source.diagnostics and app_name(preset) in DIAGNOSTICS:
        return lookup(preset, DIAGNOSTICS[app_name(preset)])
    terminal = req.mysql_table or req.command is not None or source.ansi
    view = 'terminal' if terminal else 'editor'
    if has_view(preset, view):
        spec = lookup(preset, view)
        if not spec.template:
            return spec
    return lookup(None, view)


def _appearance(req, spec, preset, system):
    if spec.template:
        default_width, default_size = spec.template.defaults(req)
        width = req.width if req.width is not None else default_width
        size, gap = req.font_size or default_size, req.line_gap or 0
        minimum = spec.template.min_width
        if not minimum <= width <= 8192 or width * req.scale > MAX_GUI_SIDE:
            raise ValueError(f'--width must be {minimum}–8192 and at most {MAX_GUI_SIDE} pixels after scaling')
        width = round(width / req.ui_scale)
        if width < minimum:
            raise ValueError(f'--width divided by --ui-scale must be at least {minimum}')
        if not 6 <= size <= 96 or gap > 96:
            raise ValueError('GUI requires --font-size 6–96 and --line-gap 0–96')
        return req.ui_os or spec.platforms[0], preset, None, size, gap, width
    client = req.ui_os or system
    if not (preset or req.theme) and (not req.ui_os or spec.view == 'terminal'):
        if client == 'windows':
            preset = 'cmd' if not req.ui_os and req.shell == 'cmd' else 'powershell'
        elif client == 'linux':
            preset = 'ubuntu'
    theme = PRESETS[preset] if preset else THEMES[req.theme or 'light']
    size = req.font_size or getattr(theme, 'font_size', 18)
    gap = req.line_gap if req.line_gap is not None else getattr(theme, 'line_gap', 4)
    return client, preset, theme, size, gap, None


def make_plans(request):
    preset, spec = _route(request)
    output = output_path(request)
    panel = spec.panel_flag
    prompt, system = None, request.os
    if request.command is not None:
        system = resolve_os(system, request.shell, request.cwd, preset)
        if not spec.template:
            prompt = make_prompt(system, request.shell, request.username, request.hostname,
                                 request.cwd, request.command, preset)
    image = spec.binary and spec.binary(request.input)
    for index, raw, results in ([(None, '', request.result)] if image else inputs(request, spec.query)):
        if results and not raw.strip() and not (spec.query and spec.query.from_catalog and (image or request.catalog_file)):
            raise ValueError('query-result requires nonempty SQL')
        source = None
        if not (spec.template or request.mysql_table or (panel and not results)):
            default_lexer = 'mysql' if request.sql_file or results else getattr(PRESETS.get(preset), 'default_lexer', None)
            source = classify(raw, request, default_lexer)
        resolved = spec if request.view or panel or spec.template else _legacy_spec(request, source, preset)
        client, style, theme, size, gap, width = _appearance(request, resolved, preset, system)
        has_editor = request.editor_input is not None or request.editor_text is not None
        yield RenderPlan(request, resolved, request.frame or resolved.default_frame(has_editor), system, client, style, theme,
                         size, gap, width, raw, source, prompt, results, output, index)
