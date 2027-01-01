"""Shared option declarations and metadata for CLI and manifest parsing."""
from dataclasses import dataclass, field
from pathlib import Path

from .presentation import Annotation, parse_annotations


def option(help='', *, default=None, exclusive=None, aliases=(), choices_from=None, bounds=None,
           parse=None, clear_explicitly=None, tab_names=None, **kwargs):
    if default is False:
        kwargs['action'] = 'store_true'
    if default == () and 'type' not in kwargs:
        kwargs['action'] = 'append'
    metadata = {'exclusive': exclusive, 'arg': dict(kwargs, help=help)}
    if aliases:
        metadata['aliases'] = aliases
    if choices_from:
        metadata['choices_from'] = choices_from
    if kwargs.get('type') is int and bounds is None:
        bounds = (1, None)
    if bounds:
        metadata['bounds'] = bounds
    if clear_explicitly:
        metadata['clear_explicitly'] = clear_explicitly
    if tab_names:
        metadata['tab_names'] = tab_names
    if parse:
        metadata['parse'] = parse
    return field(default=default, metadata=metadata)


def strings(value, strict):
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and value and all(isinstance(s, str) and s for s in value):
        return value
    raise ValueError('requires a string or a nonempty list of nonempty strings')


def selectors(value, strict):
    parts = strings(value, strict)
    if strict and any(not s.strip() for s in parts):
        raise ValueError('requires nonempty box selectors')
    return parts


def names(value, strict):
    text = ','.join(strings(value, strict))
    if strict and any(not s.strip() or not s.strip().isprintable() for s in text.split(',')):
        raise ValueError('requires nonempty printable names')
    return text


def positions(value, strict):
    if isinstance(value, str):
        return value
    if not isinstance(value, list) or not value or any(type(i) is not int or i < 1 for i in value):
        raise ValueError('requires positive integer positions')
    return ','.join(map(str, value))


@dataclass(frozen=True, kw_only=True)
class InputOptions:
    cli_heading = None

    input: Path | None = option('Text, data, scene or notebook file', type=Path, exclusive='source', aliases=('i', 'in'))
    text: str | None = option('Inline source', exclusive='source')
    sql_file: Path | None = option('One numbered image per SQL statement (SSMS: per GO batch)', type=Path, exclusive='source')
    output: Path | None = option('PNG destination', type=Path, exclusive='output')
    output_dir: Path | None = option('Directory for numbered SQL output', type=Path, exclusive='output')
    lexer: str | None = option('Pygments lexer, normally inferred from filename')
    ansi: bool = option('Replay terminal styles', default=False, exclusive='mode', aliases=('an',))
    plain_text: bool = option('Literal text', default=False, exclusive='mode')
    grid: bool = option('Navicat result grid', default=False, exclusive='mode')
    structure: bool = option('Navicat field definitions', default=False, exclusive='mode', aliases=('st',))
    messages: bool = option('Navicat execution messages', default=False, exclusive='mode', aliases=('me',))
    mysql_table: bool = option('MySQL console table from exported records', default=False, exclusive='mode')
    decode_escapes: bool = option(r'Expand literal \n, \r, \b, \t, \\ and ESC sequences once', default=False)


@dataclass(frozen=True, kw_only=True)
class StyleOptions:
    cli_heading = 'Style and layout'

    theme: str | None = option(exclusive='colors')
    preset: str | None = option('Software ID or style name', exclusive='colors')
    view: str | None = option('Application view or bottom panel in a query layout', aliases=('v',))
    font: str | None = option('Installed font family')
    font_size: int | None = option(type=int)
    line_gap: int | None = option('Extra pixels between rows', type=int, bounds=(0, None))
    max_columns: int | None = option('Wrap at this display width (per cell for tables)', type=int, bounds=(2, None))
    split_lines: int | None = option('Rows or records per numbered page', type=int, aliases=('split-',))
    line_numbers: bool = option(default=False)
    tab_size: int = option('Tab stops in columns (default 4)', type=int, default=4)
    scale: float = option('Output pixel multiplier', type=float, default=1.0)
    dpi: int = option('PNG metadata only (default 300)', type=int, default=300)
    ui_os: str | None = option('Client style. Ubuntu windows use linux, other GUI templates use windows', aliases=('ui', 'ui-'))


@dataclass(frozen=True, kw_only=True)
class WindowOptions:
    cli_heading = 'Window and capture'

    frame: str | None = option(choices=('none', 'session', 'workspace'))
    width: int | None = option('GUI viewport width in CSS pixels', type=int, bounds=(240, 8192))
    tabs: str | None = option('Comma-separated sessions, machines, queries or file paths', parse=names)
    active_tab: int | None = option('Selected tab, starting at 1', type=int, tab_names='tabs',
                                    aliases=('ac', 'act', 'acti', 'activ', 'active', 'active-'))
    ui_version: str | None = option('Require an exact application look (independent of manifest version)')
    locale: str | None = option('Require a supported interface language', choices=('zh-CN', 'en-US'))
    ui_scale: float = option('Interface zoom at fixed viewport width, 0.5 to 3', type=float, default=1.0, bounds=(0.5, 3))
    region: str | None = option('Capture a GUI region or workspace, text, line-N, query, grid or messages',
                                aliases=('reg', 'regi'))
    annotations: tuple[Annotation, ...] = option('JSON array of named box/arrow annotations',
                                                type=parse_annotations, default=(), metavar='JSON')


@dataclass(frozen=True, kw_only=True)
class TerminalOptions:
    cli_heading = 'Terminal (display only)'

    os: str | None = option('Session system, also fonts if --ui-os is absent')
    command: str | None = option('Display a simulated command. Never executed', aliases=('co',))
    shell: str | None = option(choices=('cmd', 'powershell', 'bash', 'zsh'), aliases=('sh',))
    username: str | None = option(aliases=('u',))
    hostname: str | None = option()
    cwd: str | None = option('Displayed working directory')
    rows: int | None = option('Visible rows at the end of a terminal log', type=int,
                              bounds=(1, 512))
    box: tuple[str, ...] = option('Mark a range (2-5), text, or START..END', default=(), parse=selectors)


# Legacy exports only. New groups belong in Request's base list.
__all__ = ('option', 'Annotation', 'parse_annotations', 'ProjectEntry', 'InputOptions', 'StyleOptions',
           'WindowOptions', 'TerminalOptions', 'XshellOptions', 'DatabaseOptions', 'JavaOptions',
           'NotebookOptions', 'PacketOptions', 'MachineOptions', 'NetworkOptions', 'ClusterOptions')


def __getattr__(name):
    # Application groups import option() from this module, so resolve old imports on demand.
    if name == 'ProjectEntry':
        from ..content.project import ProjectEntry
        return ProjectEntry
    if name in __all__:
        from . import request
        return getattr(request, name)
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
