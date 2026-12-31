"""One declaration for each option's default, CLI spelling and batch type."""
from dataclasses import dataclass, field
from pathlib import Path

from ..content.project import ProjectEntry
from .presentation import Annotation, parse_annotations


def option(help='', *, default=None, exclusive=None, **kwargs):
    if default is False:
        kwargs['action'] = 'store_true'
    if default == () and 'type' not in kwargs:
        kwargs['action'] = 'append'
    return field(default=default, metadata={'exclusive': exclusive, 'arg': dict(kwargs, help=help)})


@dataclass(frozen=True, kw_only=True)
class InputOptions:
    input: Path | None = option('Text, data, scene or notebook file', type=Path, exclusive='source')
    text: str | None = option('Inline source', exclusive='source')
    sql_file: Path | None = option('One numbered image per SQL statement (SSMS: per GO batch)', type=Path, exclusive='source')
    output: Path | None = option('PNG destination', type=Path, exclusive='output')
    output_dir: Path | None = option('Directory for numbered SQL output', type=Path, exclusive='output')
    lexer: str | None = option('Pygments lexer, normally inferred from filename')
    ansi: bool = option('Replay terminal styles', default=False, exclusive='mode')
    plain_text: bool = option('Literal text', default=False, exclusive='mode')
    grid: bool = option('Navicat result grid', default=False, exclusive='mode')
    structure: bool = option('Navicat field definitions', default=False, exclusive='mode')
    messages: bool = option('Navicat execution messages', default=False, exclusive='mode')
    mysql_table: bool = option('MySQL console table from exported records', default=False, exclusive='mode')
    decode_escapes: bool = option(r'Expand literal \n, \r, \b, \t, \\ and ESC sequences once', default=False)


@dataclass(frozen=True, kw_only=True)
class StyleOptions:
    theme: str | None = option(exclusive='colors')
    preset: str | None = option(exclusive='colors')
    view: str | None = option('Application view or bottom panel in a query layout')
    font: str | None = option('Installed font family')
    font_size: int | None = option(type=int)
    line_gap: int | None = option('Extra pixels between rows', type=int)
    max_columns: int | None = option('Wrap at this display width (per cell for tables)', type=int)
    split_lines: int | None = option('Rows or records per numbered page', type=int)
    line_numbers: bool = option(default=False)
    tab_size: int = option('Tab stops in columns (default 4)', type=int, default=4)
    scale: float = option('Output pixel multiplier', type=float, default=1.0)
    dpi: int = option('PNG metadata only (default 300)', type=int, default=300)
    ui_os: str | None = option('Client font style. GUI templates support Windows only')


@dataclass(frozen=True, kw_only=True)
class WindowOptions:
    frame: str | None = option(choices=('none', 'session', 'workspace'))
    width: int | None = option('GUI viewport width in CSS pixels', type=int)
    tabs: str | None = option('Comma-separated sessions, machines, queries or file paths')
    active_tab: int | None = option('Selected tab, starting at 1', type=int)
    ui_version: str | None = option('Require an exact application look (independent of manifest version)')
    locale: str | None = option('Require a supported interface language', choices=('zh-CN', 'en-US'))
    ui_scale: float = option('Interface zoom at fixed viewport width, 0.5 to 3', type=float, default=1.0)
    region: str | None = option('Capture a named region of a GUI template')
    annotations: tuple[Annotation, ...] = option('JSON array of named box/arrow annotations',
                                                type=parse_annotations, default=(), metavar='JSON')


@dataclass(frozen=True, kw_only=True)
class TerminalOptions:
    os: str | None = option('Session system, also fonts if --ui-os is absent')
    command: str | None = option('Display a simulated command. Never executed')
    shell: str | None = option(choices=('cmd', 'powershell', 'bash', 'zsh'))
    username: str | None = option()
    hostname: str | None = option()
    cwd: str | None = option('Displayed working directory')
    rows: int | None = option('Visible rows at the end of an Xshell, Windows, VMware, eNSP or Packet Tracer log', type=int)
    box: tuple[str, ...] = option('Mark a range (2-5), text, or START..END', default=())


@dataclass(frozen=True, kw_only=True)
class XshellOptions:
    right_input: Path | None = option('Second log file', type=Path, exclusive='right')
    right_text: str | None = option('Second pane inline text', exclusive='right')
    clock: bool = option('Simulate date using the local render time', default=False, exclusive='right')
    right_tabs: str | None = option('Session names for the right pane')
    right_active_tab: int | None = option('Selected right tab, starting at 1', type=int)
    focus: str | None = option(choices=('left', 'right'))
    split: int | None = option('Left pane percentage, 20-80 (default 72)', type=int)
    right_box: tuple[str, ...] = option('Mark in the right pane, same format as --box', default=())


@dataclass(frozen=True, kw_only=True)
class DatabaseOptions:
    layout: str | None = option('Place SQL above exported results', choices=('query-result',))
    result: tuple[Path, ...] = option('Repeat for query tabs or in SQL statement order',
                                      type=Path, action='append', default=())
    select_cell: str | None = option('Highlight a grid cell (1-based)', metavar='ROW,COL')
    active_result: int | None = option('Selected result, starting at 1', type=int)
    connection: str | None = option('Connection in the tree and toolbar')
    database: str | None = option('Selected database name')
    tables: str | None = option('Comma-separated table names')
    highlight_lines: str | None = option('Access or SSMS SQL selection, e.g. 3-6', metavar='FIRST-LAST')
    catalog_file: Path | None = option('Local Access or SSMS catalog JSON, or an Access database', type=Path)
    record: int | None = option('Current Access form record, starting at 1', type=int)


@dataclass(frozen=True, kw_only=True)
class JavaOptions:
    editor_input: Path | None = option('Source file above Run or Debug', type=Path, exclusive='editor')
    editor_text: str | None = option('Inline source above Run or Debug', exclusive='editor')
    run_name: str | None = option('Run or debug configuration name')
    project: str | None = option('Project name or displayed root path')
    project_tree: tuple[str | ProjectEntry, ...] = option('Displayed project entry (repeatable)', default=(), metavar='PATH')
    current_line: int | None = option('Active source line, starting at 1', type=int)
    breakpoints: str | None = option('Comma-separated source line numbers')
    variable: tuple[str, ...] = option('Eclipse Debug variable (repeatable)', default=(), metavar='NAME=VALUE')


@dataclass(frozen=True, kw_only=True)
class NotebookOptions:
    cells: str | None = option('Select original cells in document order', metavar='1,3-5')
    active_cell: int | None = option('Highlight by original 1-based position', type=int)
    split_cells: int | None = option('Selected cells per numbered PNG', type=int)
    notebook_name: str | None = option('Displayed notebook name')
    execution_count: int | None = option('Execution number for a single source snippet', type=int)
    cell_output: str | None = option('Recorded stdout for a single source snippet')


@dataclass(frozen=True, kw_only=True)
class PacketOptions:
    packet_number: int | None = option('Original number in the packet list', type=int)
    packet_field: str | None = option('Select a named field and its byte range')


@dataclass(frozen=True, kw_only=True)
class MachineOptions:
    vm_name: str | None = option('Machine name in the console or summary')
    vm_device: str | None = option('Hardware panel for --view settings')


@dataclass(frozen=True, kw_only=True)
class NetworkOptions:
    node: str | None = option('Database object, Windows selection, network node or Hadoop host/IP')
    panel: str | None = option('Access, SSMS or Windows subpage, such as design or security')
    icon_color: str | None = option('eNSP topology icon set', choices=('blue', 'orange'))
    show_ports: bool = option('Show port labels on eNSP or Packet Tracer links', default=False)


@dataclass(frozen=True, kw_only=True)
class ClusterOptions:
    job_id: int | None = option('Spark job ID for the job detail page', type=int)
    stage_id: int | None = option('Spark stage ID for the stage detail page', type=int)
    query_id: int | None = option('Spark SQL execution ID or SSMS ShowPlan statement number (1-based)', type=int)
