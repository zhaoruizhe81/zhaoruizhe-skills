"""IDEA and Eclipse workspace options."""
from dataclasses import dataclass
from pathlib import Path

from scripts.content.project import ProjectEntry, project_entries
from scripts.core.options import option, positions, strings


@dataclass(frozen=True, kw_only=True)
class JavaOptions:
    cli_heading = 'IntelliJ IDEA and Eclipse'

    editor_input: Path | None = option('Source file above Run or Debug', type=Path, exclusive='editor',
                                       clear_explicitly='requires a Run or Debug workspace')
    editor_text: str | None = option('Inline source above Run or Debug', exclusive='editor',
                                     clear_explicitly='requires a Run or Debug workspace')
    run_name: str | None = option('Run or debug configuration name')
    project: str | None = option('Project name or displayed root path', aliases=('pro', 'proj', 'proje', 'projec'))
    project_tree: tuple[str | ProjectEntry, ...] = option('Displayed project entry (repeatable)', default=(), metavar='PATH',
                                                          parse=lambda value, strict: project_entries(value))
    current_line: int | None = option('Active source line, starting at 1', type=int)
    breakpoints: str | None = option('Comma-separated source line numbers', parse=positions)
    variable: tuple[str, ...] = option('Eclipse Debug variable (repeatable)', default=(), metavar='NAME=VALUE', parse=strings)
