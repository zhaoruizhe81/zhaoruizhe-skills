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


def _shares_lowercase_name(page):
    """Check the actual PNG on the output volume before sharing a history key."""
    alternate = page.with_name(page.name.lower())
    try:
        return os.path.samestat(page.lstat(), alternate.lstat())
    except OSError:
        return False


def _previous_spelling(target):
    """Find the pre-upgrade cache key before the first numbered PNG is replaced."""
    for number in ('-001', '-001-001'):
        first = target.with_name(target.stem + number + target.suffix)
        try:
            info = first.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            continue
        with os.scandir(target.parent) as entries:
            for entry in entries:
                if entry.name.lower() == first.name.lower() and entry.inode() == info.st_ino:
                    page = Path(entry.name)
                    return target.with_name(page.stem.removesuffix(number) + page.suffix)
    return None


class PageHistory:
    """One cache entry per output basename, committed only after batch success."""
    def __init__(self, target, cache_dir):
        self.target = target
        self.pages = {}
        self.cache = None
        self.generations = {}
        try:
            # Snapshot before drawing, even when the first page and its parent don't exist yet.
            self.exact = _cache_path(cache_dir, target)
            self.folded = _cache_path(cache_dir, target.with_name(target.name.lower()))
            self.generations = {key: _generation(key) for key in {self.exact, self.folded}}
            self.legacy = self.exact
            if all(stamp == [] for stamp in self.generations.values()):
                previous = _previous_spelling(target)
                if previous is not None and previous != target:
                    key = _cache_path(cache_dir, previous)
                    if key not in self.generations:
                        self.generations[key] = _generation(key)
                        self.legacy = key
        except (OSError, ValueError, RuntimeError):
            pass

    def record(self, path):
        if not self.generations:
            return
        if self.cache is None:
            self.cache = self.folded if self.exact != self.folded and _shares_lowercase_name(path) else self.exact
        if self.generations[self.cache] is not None and path.name != self.target.name:
            if (stamp := _fingerprint(path)) is not None:
                self.pages[path.name] = stamp

    def finish(self, keep):
        generation = self.generations.get(self.cache)
        if generation is None:
            return
        try:
            # An older installation may have recorded a mixed-case name verbatim.
            source = self.cache if generation else self.legacy
            if not (self.pages or self.generations[source]) or keep(self.cache.resolve()):
                return
            if self.generations[source] != _generation(source):
                return
            previous = _read_history(source) if self.generations[source] else {}
            stale = _stale_pages(self.target, previous, self.pages, keep)
            if any(self.generations[key] != _generation(key) for key in {source, self.cache}):
                return
            # Commit the verified old stamps before moving anything. Failed moves remain
            # retryable. A moved or replaced page no longer matches on the next pass.
            with atomic_writer(self.cache, 0o600) as stream:
                stream.write(json.dumps({'key': self.cache.stem, 'pages': self.pages | stale}).encode('utf-8'))
        except (OSError, ValueError, RuntimeError):
            return
        _archive_stale(self.target, stale)


def _stale_pages(target, previous, pages, keep):
    pattern = re.compile(re.escape(target.stem) + r'((?:-[0-9]{3,}){1,2})' + re.escape(target.suffix), re.I)
    stale = {}
    for name, expected in previous.items():
        match = pattern.fullmatch(name)
        if name in pages or not match or not isinstance(expected, list):
            continue
        path = target.with_name(name)
        # A spelling match alone cannot authorize moving a different file.
        alias = target.with_name(target.stem + match[1] + target.suffix)
        try:
            if keep(path) or (name != alias.name and _stamp(alias) != expected[:-1]):
                continue
            if _fingerprint(path, expected) == expected:
                stale[name] = expected
        except OSError:
            continue
    return stale


def _archive_stale(target, stale):
    archive = target.parent / '.snippet-to-image-archive'
    folder = None
    for name, expected in stale.items():
        path = target.with_name(name)
        try:
            if folder is None:
                archive.mkdir(mode=0o700, exist_ok=True)
                if archive.is_symlink():
                    return
                folder = Path(tempfile.mkdtemp(dir=archive, prefix='pages-'))
            if _stamp(path) == expected[:-1]:
                path.rename(folder / name)
        except OSError:
            continue
