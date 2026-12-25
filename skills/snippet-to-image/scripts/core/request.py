"""Immutable, typed settings shared by the CLI and JSON reader."""
from dataclasses import dataclass
from pathlib import Path

from ..content.project import ProjectEntry


@dataclass(frozen=True, kw_only=True)
class Request:
    index: int | None = None
    base: Path = Path('.')
    origins: tuple[tuple[str, str], ...] = ()
    input: Path | None = None
    text: str | None = None
    sql_file: Path | None = None
    output: Path | None = None
    output_dir: Path | None = None
    result: tuple[Path, ...] = ()
    layout: str | None = None
    select_cell: str | None = None
    active_result: int | None = None
    connection: str | None = None
    database: str | None = None
    tables: str | None = None
    editor_input: Path | None = None
    editor_text: str | None = None
    run_name: str | None = None
    project: str | None = None
    project_tree: tuple[str | ProjectEntry, ...] = ()
    current_line: int | None = None
    breakpoints: str | None = None
    variable: tuple[str, ...] = ()
    cells: str | None = None
    active_cell: int | None = None
    split_cells: int | None = None
    notebook_name: str | None = None
    execution_count: int | None = None
    cell_output: str | None = None
    lexer: str | None = None
    ansi: bool = False
    plain_text: bool = False
    decode_escapes: bool = False
    grid: bool = False
    messages: bool = False
    structure: bool = False
    mysql_table: bool = False
    theme: str | None = None
    preset: str | None = None
    view: str | None = None
    frame: str | None = None
    ui_os: str | None = None
    os: str | None = None
    command: str | None = None
    shell: str | None = None
    username: str | None = None
    hostname: str | None = None
    cwd: str | None = None
    font: str | None = None
    font_size: int | None = None
    line_gap: int | None = None
    max_columns: int | None = None
    split_lines: int | None = None
    line_numbers: bool = False
    tab_size: int = 4
    scale: float = 1.0
    dpi: int = 300
    right_input: Path | None = None
    right_text: str | None = None
    clock: bool = False
    tabs: str | None = None
    right_tabs: str | None = None
    active_tab: int | None = None
    right_active_tab: int | None = None
    focus: str | None = None
    split: int | None = None
    width: int | None = None
    rows: int | None = None
    box: tuple[str, ...] = ()
    right_box: tuple[str, ...] = ()

    @classmethod
    def from_values(cls, values, *, origins=None, index=None, base=Path('.')):
        options = {key: tuple(value) if isinstance(value, list) else value for key, value in values.items()}
        sources = origins if origins is not None else dict.fromkeys(values, 'cli')
        return cls(index=index, base=base, origins=tuple(sorted(sources.items())), **options)

    def origin(self, name):
        return dict(self.origins).get(name)
