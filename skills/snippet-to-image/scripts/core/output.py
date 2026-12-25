"""One naming, duplicate-check and PNG policy for all backends."""
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image


@dataclass(frozen=True)
class Page:
    number: int | None
    draw: Callable[[], Image.Image]


def output_path(request):
    target = request.output
    if request.output_dir:
        if not request.sql_file:
            raise ValueError('--output-dir requires --sql-file')
        target = request.output_dir / (request.sql_file.stem + '.png')
    if target is None:
        raise ValueError('--output is required (or --output-dir for --sql-file)')
    if target.suffix.lower() != '.png':
        raise ValueError('output path must end with .png')
    return target.expanduser()


def numbered(target: Path, statement=None, page=None):
    suffix = ''.join(f'-{index:03d}' for index in (statement, page) if index is not None)
    return target.with_name(target.stem + suffix + target.suffix)


def save_png(image, path, dpi):
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format='PNG', dpi=(dpi, dpi))


class Output:
    def __init__(self):
        self.written = set()

    def save(self, plan, page):
        path = numbered(plan.output, plan.statement, page.number)
        key = path.resolve()
        if key in self.written:
            raise ValueError(f'duplicate batch output: {path}')
        with page.draw() as image:
            save_png(image, path, plan.request.dpi)
        self.written.add(key)
        print(f'Rendered {path}')
