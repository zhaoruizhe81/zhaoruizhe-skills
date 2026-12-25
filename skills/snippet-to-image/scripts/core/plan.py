"""Resolve a request into one immutable plan per SQL statement or ordinary input."""
import math
from dataclasses import dataclass
from pathlib import Path

from ..apps import navicat
from ..apps.catalog import DEFAULT_VIEWS, VIEW_OPTIONS, ViewSpec, app_name, has_view, infer_notebook, lookup
from ..content.source import LOG_VIEWS, TextSource, classify, inputs
from ..parsers import THEMES, Theme
from ..presets import PRESETS, Preset
from ..prompts import make_prompt, resolve_os
from .output import output_path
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
        if self.results:
            return 'combined'
        return 'grid' if self.spec.view in ('result', 'structure') else 'ink'


def _validate_request(req):
    separate_editor = req.editor_input is not None or req.editor_text is not None
    if req.view == 'project':
        if req.lexer or req.ansi or req.plain_text or req.decode_escapes:
            raise ValueError('--view project takes literal paths or JSON, without code or log options')
        if req.project_tree and (req.input or req.text is not None):
            raise ValueError('use either --project-tree or a path list in --input or --text')
        if not (req.project_tree or req.input or req.text):
            raise ValueError('--view project requires --project-tree, --input or --text')
    elif req.text is None and not (req.input or req.sql_file) and req.command is None and not separate_editor:
        raise ValueError('supply --text, --input, --sql-file, --command, editor content or --batch')
    if req.command is None and any(v is not None for v in (req.shell, req.username, req.hostname, req.cwd)):
        raise ValueError('--shell, --username, --hostname and --cwd require --command')
    if req.lexer and not separate_editor and (req.ansi or req.plain_text or req.view in LOG_VIEWS):
        raise ValueError('--lexer requires code or a query-result layout')
    if (req.view or DEFAULT_VIEWS.get(req.preset)) == 'editor' and req.ansi:
        raise ValueError('--view editor conflicts with --ansi')
    if req.line_gap is not None and req.line_gap < 0:
        raise ValueError('--line-gap must be nonnegative')
    if req.max_columns is not None and req.max_columns < 2:
        raise ValueError('--max-columns must be at least 2')
    if req.split_lines is not None and req.split_lines <= 0:
        raise ValueError('--split-lines must be positive')
    for key in ('font_size', 'tab_size', 'scale', 'dpi'):
        value = getattr(req, key)
        if value is not None and (value <= 0 or not math.isfinite(value)):
            raise ValueError(f"--{key.replace('_', '-')} must be positive and finite")


def _route(req, panel):
    preset = req.preset or infer_notebook(req.input, req.view, req.theme, req.ansi or req.plain_text or req.lexer)
    if req.view == 'notebook' and req.theme:
        raise ValueError('--view notebook requires Jupyter without --theme')
    if panel and (req.theme or app_name(preset) not in (None, 'navicat')):
        raise ValueError('Navicat results support --preset navicat or navicat-dark')
    if req.view == 'query' and req.theme:
        raise ValueError('--view query requires --preset navicat or navicat-dark')
    if panel or req.view == 'query' or (req.sql_file and not req.theme):
        preset = preset or 'navicat'
    elif req.mysql_table and not req.theme:
        preset = preset or 'mysql'
    view = panel or req.view or DEFAULT_VIEWS.get(preset)
    # Old text commands can use any Pillow preset purely as a palette.
    spec = lookup(preset, view, req.frame) if view else lookup(None, 'editor')
    if view and req.command is not None and not spec.prompt:
        raise ValueError(f'--command requires a system terminal, not {preset or "generic"} {view}')
    if req.mysql_table and req.view and (view != 'terminal' or spec.template or spec.app == 'python-idle'):
        raise ValueError('--mysql-table requires a plain text terminal')
    if req.frame and req.frame not in spec.frames:
        raise ValueError(f'--frame {req.frame} is unavailable here (choose {", ".join(spec.frames)})')
    if req.ui_os and req.ui_os not in spec.platforms:
        raise ValueError(f'{preset} {view} supports --ui-os windows only. Use --os for the terminal system')
    for name in sorted(VIEW_OPTIONS):
        if name in spec.options:
            continue
        value = getattr(req, name)
        if value is not None and value is not False and value != ():
            raise ValueError(f"--{name.replace('_', '-')} is not supported by this view")
    if spec.template:
        if spec.view == 'notebook' and (req.sql_file or req.ansi or req.os or req.plain_text):
            raise ValueError('Jupyter takes a notebook or code, without --sql-file, --ansi, --os or --plain-text')
        if req.mysql_table or req.line_numbers or req.split_lines or req.max_columns:
            raise ValueError(f'{spec.template.name} uses automatic GUI layout. Use --width for the viewport')
        if spec.view == 'terminal' and (req.lexer or req.sql_file):
            raise ValueError(f'{spec.template.name} takes terminal logs only')
        if spec.view == 'editor' and spec.app in ('idea', 'eclipse') and req.sql_file:
            raise ValueError(f'use --input for {spec.template.name} source code')
    return preset, spec


def _legacy_spec(req, source, preset):
    if source and source.diagnostics and preset in ('pycharm', 'devcpp', 'keil'):
        return lookup(preset, 'build' if preset == 'keil' else 'run')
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
        if not minimum <= width <= 8192 or width * req.scale > 16384:
            raise ValueError(f'--width must be {minimum}–8192 and at most 16384 pixels after scaling')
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
    _validate_request(request)
    output = output_path(request)
    panel = navicat.database_view(request)
    preset, spec = _route(request, panel)
    prompt, system = None, request.os
    if request.command is not None:
        system = resolve_os(system, request.shell, request.cwd, preset)
        if not spec.template:
            prompt = make_prompt(system, request.shell, request.username, request.hostname,
                                 request.cwd, request.command, preset)
    for index, raw, results in inputs(request):
        if results and not raw.strip():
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
