"""One naming, duplicate-check and PNG policy for all backends."""
import json
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image

from ..content.scene import IMAGE_MIMES
from ..content.source import read_source_text
from .artifacts import PageHistory, atomic_writer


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
    try:
        mode = path.lstat().st_mode
        if not stat.S_ISREG(mode):
            raise ValueError(f'expected a regular output file: {path}')
        mode = stat.S_IMODE(mode)
    except FileNotFoundError:
        mode = None
    with atomic_writer(path, mode) as stream:
        image.save(stream, format='PNG', dpi=(dpi, dpi))


def _identity(path):
    try:
        info = path.stat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    return info.st_dev, info.st_ino


def _scene_images(path):
    # Only fields that are read as images. File labels and VM device paths are display text.
    try:
        if not path.is_file():
            return
        scene = json.loads(read_source_text(path))
    except (OSError, ValueError, RecursionError):
        return  # The owning request reports input errors in manifest order.
    if not isinstance(scene, dict):
        return
    rows = [scene]
    for key in ('messages', 'records', 'songs'):
        if isinstance(scene.get(key), list):
            rows.extend(item for item in scene[key] if isinstance(item, dict))
    for row in rows:
        for key in ('screen', 'avatar', 'cover', 'images', 'references'):
            value = row.get(key)
            names = value if isinstance(value, list) else (value,)
            for name in names:
                if not isinstance(name, str) or '://' in name or name.startswith(('//', '\\\\')) or '\0' in name:
                    continue
                if Path(name).suffix.lower() not in IMAGE_MIMES:
                    continue
                try:
                    yield path.parent / Path(name).expanduser()
                except RuntimeError:
                    continue  # An unknown home directory is not a usable local image.


class Output:
    def __init__(self, cache_dir=None):
        self.written = set()
        self._inputs = set()
        self._input_ids = set()
        self._scanned = set()
        self._cache_dir = cache_dir
        self._history = {}
        self._active = None
        self._failed = False

    def _protect_path(self, path):
        key = path.resolve()
        self._inputs.add(key)
        identity = _identity(key)
        if identity is not None:
            self._input_ids.add(identity)

    def protect_paths(self, paths, *, manifest=None):
        """Reserve all manifest inputs, including assets of later scenes, before drawing."""
        if manifest is not None:
            self._protect_path(manifest)
        for path in paths:
            if path is None:
                continue
            path = Path(path).expanduser()
            self._protect_path(path)
            if path.suffix.lower() == '.json' and path not in self._scanned:
                self._scanned.add(path)
                for image in _scene_images(path):
                    self._protect_path(image)

    def protect(self, request):
        if self._active is not None:
            self._failed = True
        self._active = request
        self.protect_paths((request.input, request.sql_file, request.editor_input,
                            request.right_input, request.catalog_file, *request.result))

    def _is_input(self, path):
        return path in self._inputs or (bool(self._input_ids) and _identity(path) in self._input_ids)

    def save(self, plan, page):
        path = numbered(plan.output, plan.statement, page.number)
        key = path.resolve()
        if key in self.written:
            raise ValueError(f'duplicate batch output: {path}')
        if self._is_input(key):
            raise ValueError(f'output would overwrite an input file: {path}')
        if path.is_symlink():
            raise ValueError(f'expected a regular output file: {path}')
        target = plan.output.parent.resolve() / plan.output.name
        history = self._history.get(target) or PageHistory(target, self._cache_dir)
        with page.draw() as image:
            if path.resolve() != key or self._is_input(key):
                raise ValueError(f'output changed while drawing or points to an input file: {path}')
            save_png(image, target.with_name(path.name), plan.request.dpi)
        self.written.add(key)
        self._history[target] = history
        history.record(target.with_name(path.name))
        print(f'Rendered {path}')

    def finish_request(self, request):
        if self._active is request:
            self._active = None

    def finish(self):
        if self._failed or self._active is not None:
            return

        def keep(path):
            return path in self.written or path in self._history or self._is_input(path)

        for history in self._history.values():
            history.finish(keep)
        self._history.clear()
