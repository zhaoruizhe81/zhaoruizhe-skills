"""Shared editor, project and debugging options."""
from dataclasses import dataclass
from pathlib import Path

from scripts.content.project import ProjectEntry, project_entries
from scripts.core.options import option, positions, strings


@dataclass(frozen=True, kw_only=True)
class JavaOptions:
    cli_heading = 'Editors and debugging'

    editor_input: Path | None = option('Source file paired with a log or a debugger', type=Path, exclusive='editor',
                                       clear_explicitly='requires a workspace with an editor pane')
    editor_text: str | None = option('Inline source paired with a log or a debugger', exclusive='editor',
                                     clear_explicitly='requires a workspace with an editor pane')
    run_name: str | None = option('Run or debug configuration name')
    project: str | None = option('Project name or displayed root path', aliases=('pro', 'proj', 'proje', 'projec'))
    project_tree: tuple[str | ProjectEntry, ...] = option('Displayed project entry (repeatable)', default=(), metavar='PATH',
                                                          parse=lambda value, strict: project_entries(value))
    current_line: int | None = option('Active source line, starting at 1', type=int)
    breakpoints: str | None = option('Comma-separated source line numbers', parse=positions)
    variable: tuple[str, ...] = option('Debugger or Watch variable (repeatable)', default=(), metavar='NAME=VALUE', parse=strings)
