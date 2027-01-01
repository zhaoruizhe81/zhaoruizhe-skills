"""Jupyter Notebook cell options."""
from dataclasses import dataclass

from scripts.core.options import option, positions


@dataclass(frozen=True, kw_only=True)
class NotebookOptions:
    __module__ = 'scripts.apps.jupyter_options'  # Preserve the public pickle path.
    cli_heading = 'Jupyter Notebook'
    cli_order = 80

    cells: str | None = option('Select original cells in document order', metavar='1,3-5', parse=positions)
    active_cell: int | None = option('Highlight by original 1-based position', type=int)
    split_cells: int | None = option('Selected cells per numbered PNG', type=int)
    notebook_name: str | None = option('Displayed notebook name', aliases=('n', 'no'))
    execution_count: int | None = option('Execution number for a single source snippet', type=int, bounds=(0, None))
    cell_output: str | None = option('Recorded stdout for a single source snippet')
