"""Resolve a request into one immutable plan per logical input."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from ..apps.catalog import lookup
from ..apps.registry import ViewSpec
from ..capabilities import database, ide, rendering, terminal
from ..content.source import TextSource
from ..parsers import THEMES, Theme
from ..presets import PRESETS, Preset
from .limits import validate_numbers, MAX_GUI_SIDE
from .output import output_path
from .presentation import validate_presentation
from .validation import Validation

if TYPE_CHECKING:
    from .request import Request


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
        return database.boundary(self.spec, self.results)


def _route(req):
    validate_numbers(req)
    explicit = dict(req.origins)
    values = {key: value for key, value in vars(req).items()
              if key not in ('index', 'base', 'origins') and value is not None
              and (key in explicit or (value is not False and value != ()))}
    if req.ui_scale == 1 and 'ui_scale' not in explicit:
        values.pop('ui_scale')
    preset, spec = Validation(values).resolve()
    # Auto mode chooses the document view after classifying the input.
    spec = spec or lookup(None, 'editor')
    rendering.require_input(req, spec)
    if req.ui_os and req.ui_os not in spec.platforms:
        raise ValueError(f'{preset} {spec.view} supports --ui-os {spec.platforms[0]} only. Use --os for the terminal system')
    if spec.validate:
        spec.validate(req, spec.view)
    validate_presentation(req, spec)
    return preset, spec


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
    preset = terminal.document_style(req, spec, preset, client)
    theme = PRESETS[preset] if preset else THEMES[req.theme or 'light']
    size = req.font_size or getattr(theme, 'font_size', 18)
    gap = req.line_gap if req.line_gap is not None else getattr(theme, 'line_gap', 4)
    return client, preset, theme, size, gap, None


def make_plans(request):
    preset, spec = _route(request)
    output = output_path(request)
    system, prompt = terminal.session(request, spec, preset)
    has_editor = ide.has_editor(request)
    for index, raw, results, source, resolved in rendering.inputs(request, spec, preset):
        client, style, theme, size, gap, width = _appearance(request, resolved, preset, system)
        yield RenderPlan(request, resolved, request.frame or resolved.default_frame(has_editor), system, client, style, theme,
                         size, gap, width, raw, source, prompt, results, output, index)
