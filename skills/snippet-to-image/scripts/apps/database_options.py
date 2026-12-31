"""Database workspace and exported result options."""
import re
from dataclasses import dataclass
from pathlib import Path

from scripts.core.options import names, option


def cell(value, strict):
    if not isinstance(value, str) or (strict and not re.fullmatch(r'[1-9][0-9]*,[1-9][0-9]*', value)):
        raise ValueError('expects ROW,COL starting at 1')
    return value


@dataclass(frozen=True, kw_only=True)
class DatabaseOptions:
    cli_heading = 'Access, Navicat, SSMS and SQL'

    layout: str | None = option('Place SQL above exported results', choices=('query-result',))
    result: tuple[Path, ...] = option('Repeat for query tabs or in SQL statement order', aliases=('re',),
                                      type=Path, action='append', default=())
    select_cell: str | None = option('Highlight a grid cell (1-based)', metavar='ROW,COL', parse=cell)
    active_result: int | None = option('Selected result, starting at 1', type=int)
    connection: str | None = option('Connection in the tree and toolbar')
    database: str | None = option('Selected database name')
    tables: str | None = option('Comma-separated table names', parse=names)
    highlight_lines: str | None = option('Access or SSMS SQL selection, e.g. 3-6', metavar='FIRST-LAST')
    catalog_file: Path | None = option('Local Access or SSMS catalog JSON, or an Access database', type=Path)
    record: int | None = option('Current Access form record, starting at 1', type=int)
