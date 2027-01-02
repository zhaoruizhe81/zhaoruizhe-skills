"""Naming, duplicate checks and atomic PNG output for every page."""
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image

from ..capabilities.database import output_target
from ..capabilities.media import scene_images
from .artifacts import PageHistory, atomic_writer
from .resources import all_assets, Resource, dependencies


@dataclass(frozen=True)
class Page:
    number: int | None
    draw: Callable[[], Image.Image]


def output_path(request):
    target = output_target(request)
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


class Output:
    def __init__(self, cache_dir=None):
        self.progress_to_stderr = False
        self.written = set()
        self._written_ids = set()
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
        for entry in paths:
            if entry is None:
                continue
            # Plain paths are the legacy API, without a known consuming view.
            resource = entry if isinstance(entry, Resource) else Resource(Path(entry), all_assets())
            path = resource.path.expanduser()
            self._protect_path(path)
            if resource.assets and path.suffix.lower() == '.json' and resource not in self._scanned:
                self._scanned.add(resource)
                for image in scene_images(path, resource.assets):
                    self._protect_path(image)

    def protect(self, request):
        if self._active is not None:
            self._failed = True
        self._active = request
        self.protect_paths(dependencies(vars(request)))

    def _is_input(self, path):
        return path in self._inputs or (bool(self._input_ids) and _identity(path) in self._input_ids)

    def _is_written(self, path):
        return path in self.written or (bool(self._written_ids) and _identity(path) in self._written_ids)

    def save(self, plan, page):
        path = numbered(plan.output, plan.statement, page.number)
        key = path.resolve()
        if self._is_written(key):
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
            if self._is_written(key):
                raise ValueError(f'duplicate batch output: {path}')
            save_png(image, target.with_name(path.name), plan.request.dpi)
        self.written.add(key)
        # Atomic replacement leaves old hard links pointing to the previous file.
        if (identity := _identity(key)) is not None:
            self._written_ids.add(identity)
        self._history[target] = history
        history.record(target.with_name(path.name))
        stream = sys.stderr if self.progress_to_stderr else sys.stdout
        if stream is not None:
            stream.write(f'Rendered {path}\n')

    def finish_request(self, request):
        if self._active is request:
            self._active = None

    def finish(self):
        if self._failed or self._active is not None:
            return

        def keep(path):
            return path in self._history or self._is_written(path) or self._is_input(path)

        # An unnumbered cover and numbered pages can share a basename under two spellings.
        grouped = {}
        for history in self._history.values():
            if history.cache is not None:
                group = grouped.setdefault(history.cache, history)
                if group is not history:
                    group.pages.update(history.pages)
        for history in grouped.values():
            history.finish(keep)
        self._history.clear()
