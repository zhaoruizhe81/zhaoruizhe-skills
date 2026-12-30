"""Publish files atomically and retire only previously recorded, unchanged pages."""
import hashlib
import json
import os
import re
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .limits import read_bytes


@contextmanager
def atomic_writer(path, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f'.snippet-{uuid4().hex}.tmp')
    stream = temp.open('xb')  # New PNGs inherit the same umask as a normal save.
    try:
        with stream:
            if mode is not None:
                temp.chmod(mode)
            yield stream
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _stamp(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        return None
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def _fingerprint(path, expected=None):
    """A different task can replace a page with byte-for-byte identical output."""
    try:
        stamp = _stamp(path)
        if stamp is None or (expected is not None and stamp != expected[:-1]):
            return None
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(128 * 1024), b''):
                digest.update(block)
        if _stamp(path) == stamp:
            return [*stamp, digest.hexdigest()]
    except OSError:
        pass
    return None


def _cache_path(cache_dir, target):
    if cache_dir is None:
        root = os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache'
        cache_dir = Path(root) / 'snippet-to-image' / 'pages-v1'
    key = hashlib.sha256(os.fsencode(target)).hexdigest()
    return Path(cache_dir) / f'{key}.json'


def _generation(path):
    """An absent record starts empty. A non-regular file disables tracking."""
    try:
        return _stamp(path)
    except FileNotFoundError:
        return []


def _read_history(path):
    raw = read_bytes(path)
    try:
        data = json.loads(raw.decode('utf-8'))
        if isinstance(data, dict) and data.get('key') == path.stem and isinstance(data.get('pages'), dict):
            return data['pages']
    except (ValueError, RecursionError):
        pass  # Rebuild damaged history without claiming any existing files.
    return {}


class PageHistory:
    """One cache entry per output basename, committed only after batch success."""
    def __init__(self, target, cache_dir):
        self.target = target
        self.pages = {}
        self.generation = None
        try:
            self.cache = _cache_path(cache_dir, target)
            self.generation = _generation(self.cache)
        except (OSError, ValueError, RuntimeError):
            pass

    def record(self, path):
        if self.generation is not None and path.name != self.target.name:
            if (stamp := _fingerprint(path)) is not None:
                self.pages[path.name] = stamp

    def finish(self, keep):
        if self.generation is None or not (self.pages or self.generation):
            return
        try:
            # A newer batch may have finished while this one was rendering.
            if self.generation != _generation(self.cache) or keep(self.cache.resolve()):
                return
            previous = _read_history(self.cache) if self.generation else {}
            if self.generation != _generation(self.cache):
                return
            with atomic_writer(self.cache, 0o600) as stream:
                stream.write(json.dumps({'key': self.cache.stem, 'pages': self.pages}).encode('utf-8'))
        except (OSError, ValueError, RuntimeError):
            return
        _archive_stale(self.target, previous, self.pages, keep)


def _archive_stale(target, previous, pages, keep):
    pattern = re.compile(re.escape(target.stem) + r'(?:-[0-9]{3,}){1,2}' + re.escape(target.suffix))
    archive = target.parent / '.snippet-to-image-archive'
    folder = None
    for name, expected in previous.items():
        if name in pages or not pattern.fullmatch(name) or not isinstance(expected, list):
            continue
        path = target.with_name(name)
        try:
            if keep(path) or _fingerprint(path, expected) != expected:
                continue
            if folder is None:
                archive.mkdir(mode=0o700, exist_ok=True)
                if archive.is_symlink():
                    return
                folder = Path(tempfile.mkdtemp(dir=archive, prefix='pages-'))
            if _stamp(path) == expected[:-1]:
                path.rename(folder / name)
        except OSError:
            continue
