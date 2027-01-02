"""Resolve fontconfig faces and select a covering face per grapheme."""

import subprocess
import unicodedata
import warnings
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from math import ceil
from pathlib import Path
from struct import error as StructError
from threading import Lock

from fontTools.ttLib import TTFont, TTLibError

_CJK = ("Sarasa Mono SC", "Noto Sans Mono CJK SC", "Source Han Mono SC",
        "LXGW WenKai Mono", "Hiragino Sans GB", "PingFang SC")
_LATIN = ("Menlo", "Monaco", "SF Mono", "DejaVu Sans Mono")
_FORMAT = "%{file}\t%{index}\t%{family}\n"
_IDEA_MONO = Path('/Applications/IntelliJ IDEA.app/Contents/jbr/Contents/Home/lib/fonts/JetBrainsMono-Regular.ttf')


def _fontconfig(command, pattern):
    try:
        return subprocess.check_output([command, '-f', _FORMAT, '--', pattern], text=True,
                                       stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError as exc:
        raise OSError(f'{command} 执行失败（退出码 {exc.returncode}）') from exc


def check_fontconfig():
    # A primary font covering all samples can hide a broken fallback command.
    _fontconfig('fc-match', 'monospace')
    _fontconfig('fc-list', ':charset=4e2d')


def _query_faces(pattern, exact, listing):
    output = _fontconfig('fc-list' if listing else 'fc-match', pattern)
    faces = []
    for line in output.splitlines():
        path, index, names = line.split("\t")
        families = names.casefold().split(",")
        # fc-match silently substitutes a different family for unknown names.
        if exact and pattern.casefold() not in families:
            continue
        if families[0].lstrip(".") == "lastresort":
            continue
        faces.append((path, int(index), families))
    if exact and not faces and pattern.casefold() == 'jetbrains mono':
        if _IDEA_MONO.is_file():
            faces.append((str(_IDEA_MONO), 0, ['jetbrains mono']))
    return faces


def _read_metrics(path, index):
    # FreeType encodes a variable font's named instance in the upper bits.
    with TTFont(path, fontNumber=index & 0xFFFF, lazy=True) as font:
        cmap = font.getBestCmap() or {}
        hhea, names = font['hhea'], font['name']
        family = names.getBestFamilyName() or names.getDebugName(1)
        style = names.getBestSubFamilyName() or 'Regular'
        if not family or not cmap or not font['head'].unitsPerEm:
            raise TTLibError('Missing font name, coverage or units per em')
        advances = font['hmtx'].metrics
        widths = {code: advances[glyph][0] for code, glyph in cmap.items()}
        return (family, style), font['head'].unitsPerEm, hhea.ascent, abs(hhea.descent), widths


class _LRU:
    """Keep lookups and publication separate so only validated results are shared."""

    def __init__(self, capacity):
        self._capacity = capacity
        self._entries = OrderedDict()
        self._lock = Lock()

    def get(self, key):
        with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
                return self._entries[key]

    def remember(self, key, value):
        with self._lock:
            self._entries.setdefault(key, value)
            if len(self._entries) > self._capacity:
                self._entries.popitem(last=False)


class _FontCache:
    def __init__(self):
        self.matches = _LRU(128)
        self._metrics = _LRU(16)

    def faces(self, pattern, *, exact=False, listing=False):
        key = pattern, exact, listing
        return self.matches.get(key) or _query_faces(*key)

    def metrics(self, path, index, families=None):
        key = path, index
        cached = self._metrics.get(key)
        data = cached or _read_metrics(path, index)
        if families is not None and (data[0][0] or '').casefold() not in families:
            return None
        if cached is None:
            self._metrics.remember(key, data)
        return data


_cache = ContextVar('snip_font_cache', default=_FontCache())


@contextmanager
def fresh_font_cache():
    """Keep a diagnostic and its optional GUI probe independent of other calls and renders."""
    token = _cache.set(_FontCache())
    try:
        yield
    finally:
        _cache.reset(token)


def application_font(family):
    """Only the IDE's private fallback needs to be registered with Chromium."""
    if family == 'JetBrains Mono':
        faces = _cache.get().faces(family, exact=True)
        if any(path == str(_IDEA_MONO) for path, _, _ in faces):
            return _IDEA_MONO


@dataclass(frozen=True)
class FontFace:
    """OpenType metrics for the fixed cell model. Chromium shapes and paints the text."""
    path: str
    index: int
    size: int

    def getname(self):
        return _cache.get().metrics(self.path, self.index)[0]

    def getmetrics(self):
        _, em, up, down, _ = _cache.get().metrics(self.path, self.index)
        return ceil(up * self.size / em), ceil(down * self.size / em)

    def getlength(self, text):
        _, em, _, _, widths = _cache.get().metrics(self.path, self.index)
        return sum(widths.get(ord(c), em / 2) for c in text) * self.size / em


def has_wide(text: str) -> bool:
    return not text.isascii() and any(unicodedata.east_asian_width(c) in 'WF' for c in text)


class FontSet:
    def __init__(self, text: str, requested: str | None, size: int, *, strict_glyphs: bool = False):
        self._size = size
        self._strict_glyphs = strict_glyphs
        self._loaded = {}
        self._failed = set()
        # Retry misses in the next layout, not for every cluster in this one.
        self._cache = _cache.get()
        self._faces = lru_cache(maxsize=32)(self._cache.faces)
        self._colors = set()
        self._clusters = {}
        self._preferred = _CJK + _LATIN if has_wide(text) else _LATIN + _CJK
        if requested is not None:
            primary = self._find(requested.strip(), exact=True)
            if primary is None:
                raise ValueError(f"Requested font is not installed or usable: {requested}")
        else:
            primary = self._preferred_face() or self._find('monospace')
            if primary is None:
                raise ValueError("No usable font found")
        self.primary = primary

    def _preferred_face(self, codes=(), available=None):
        for name in self._preferred:
            if available is None or any(name.casefold() in names for _, _, names in available):
                face = self._find(name, codes, exact=True)
                if face:
                    return face

    def _find(self, pattern, codes=(), *, exact=False, listing=False, color=False):
        key = pattern, exact, listing
        faces = self._faces(pattern, exact=exact, listing=listing)
        if listing and not color:
            preferred = self._preferred_face(codes, faces)
            if preferred:
                self._cache.matches.remember(key, faces)
                return preferred
        for path, index, families in faces:
            font = self._load(path, index, families, self._size, codes)
            if font is None:
                continue
            self._cache.matches.remember(key, faces)
            if color:
                self._colors.add(font)
            return font
        return None

    def _load(self, path, index, families, size, codes):
        key = path, index, size
        if key in self._failed:
            return None
        if key not in self._loaded:
            try:
                metrics = self._cache.metrics(path, index, families)
            except (OSError, TTLibError, KeyError, StructError, AssertionError, ValueError, IndexError):
                self._failed.add(key)
                return None
            if metrics is None:
                return None
            coverage = metrics[-1].keys()
            if not coverage or not all(code in coverage for code in codes):
                return None
            self._loaded[key] = FontFace(path, index, size), coverage
        font, coverage = self._loaded[key]
        return font if all(code in coverage for code in codes) else None

    def is_color(self, font):
        return font in self._colors

    def for_cluster(self, glyph):
        if glyph not in self._clusters:
            if len(self._clusters) >= 4096:
                self._clusters.clear()
            self._clusters[glyph] = self._for_cluster(glyph)
        return self._clusters[glyph]

    def _for_cluster(self, glyph):
        if not glyph:
            raise ValueError('Expected a non-empty grapheme')
        codes = [ord(c) for c in glyph if unicodedata.category(c) != 'Cf'
                 and not 0xfe00 <= ord(c) <= 0xfe0f and not 0xe0100 <= ord(c) <= 0xe01ef]
        emoji = '\ufe0e' not in glyph and (
            '\ufe0f' in glyph or '\u20e3' in glyph or any(
                0x1f000 <= c <= 0x1faff or
                (0x2300 <= c <= 0x2bff and unicodedata.east_asian_width(chr(c)) == 'W')
                for c in codes))
        if emoji:
            face = self._find(':color=true', codes, listing=True, color=True)
            if face:
                return face
        for font, cmap in self._loaded.values():
            if font not in self._colors and all(code in cmap for code in codes):
                return font
        if codes:
            face = self._find(f':charset={codes[-1]:x}', codes, listing=True)
            if face:
                return face
        missing = ' '.join(f'U+{code:04X}' for code in codes)
        message = f'Missing glyph for {missing}'
        if self._strict_glyphs:
            raise ValueError(message)
        warnings.warn(message, stacklevel=2)
        return self.primary

    def for_char(self, char: str) -> FontFace:
        if len(char) != 1:
            raise ValueError("Expected a single Unicode code point")
        return self.for_cluster(char)
