"""Resolve fontconfig faces and select a covering face per grapheme."""

import subprocess
import unicodedata
import warnings
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from math import ceil
from pathlib import Path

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


class _NoFaces(Exception):
    """An empty match must be retried after Fontconfig recovers."""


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
    if not faces:
        raise _NoFaces
    return faces


def _read_metrics(path, index):
    # FreeType encodes a variable font's named instance in the upper bits.
    with TTFont(path, fontNumber=index & 0xFFFF, lazy=True) as font:
        cmap = font.getBestCmap() or {}
        hhea, names = font['hhea'], font['name']
        family = names.getBestFamilyName() or names.getDebugName(1)
        style = names.getBestSubFamilyName() or 'Regular'
        advances = font['hmtx'].metrics
        widths = {code: advances[glyph][0] for code, glyph in cmap.items()}
        return (family, style), font['head'].unitsPerEm, hhea.ascent, abs(hhea.descent), widths


class _FontCache:
    def __init__(self):
        self._faces = lru_cache(maxsize=128)(_query_faces)
        self.metrics = lru_cache(maxsize=16)(_read_metrics)

    def faces(self, pattern: str, *, exact: bool = False, listing: bool = False):
        try:
            return self._faces(pattern, exact, listing)
        except _NoFaces:
            # lru_cache skips exceptions, so other threads retain their successful matches.
            return []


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
        self._colors = set()
        self._clusters = {}
        self._preferred = _CJK + _LATIN if has_wide(text) else _LATIN + _CJK
        if requested is not None:
            primary = self._find(_cache.get().faces(requested.strip(), exact=True))
            if primary is None:
                raise ValueError(f"Requested font is not installed or usable: {requested}")
        else:
            primary = self._find(self._candidates())
            if primary is None:
                raise ValueError("No usable font found")
        self.primary = primary

    def _candidates(self, code=None):
        faces = _cache.get().faces
        available = faces(f":charset={code:x}", listing=True) if code is not None else None
        for name in self._preferred:
            if available is None or any(name.casefold() in names for _, _, names in available):
                yield from faces(name, exact=True)
        if available is not None:
            yield from available
            return
        yield from faces("monospace")

    def _find(self, faces, codes=(), *, color=False):
        for path, index, families in faces:
            font = self._load(path, index, families, self._size, codes)
            if font is None:
                continue
            if color:
                self._colors.add(font)
            return font
        return None

    def _load(self, path, index, families, size, codes):
        key = path, index, size
        if key not in self._loaded:
            try:
                coverage = _cache.get().metrics(path, index)[-1].keys()
                if not coverage or not all(code in coverage for code in codes):
                    return None
                font = FontFace(path, index, size)
                if (font.getname()[0] or '').casefold() not in families:
                    return None
                self._loaded[key] = font, coverage
            except (OSError, TTLibError, KeyError):
                return None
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
            face = self._find(_cache.get().faces(':color=true', listing=True), codes, color=True)
            if face:
                return face
        for font, cmap in self._loaded.values():
            if font not in self._colors and all(code in cmap for code in codes):
                return font
        if codes:
            face = self._find(self._candidates(codes[-1]), codes)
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
