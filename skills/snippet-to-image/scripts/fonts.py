"""Resolve fontconfig faces and select a covering face per grapheme."""

import subprocess
import unicodedata
import warnings
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont, TTLibError
from PIL import ImageFont

_CJK = ("Sarasa Mono SC", "Noto Sans Mono CJK SC", "Source Han Mono SC",
        "LXGW WenKai Mono", "Hiragino Sans GB", "PingFang SC")
_LATIN = ("Menlo", "Monaco", "SF Mono", "DejaVu Sans Mono")
_FORMAT = "%{file}\t%{index}\t%{family}\n"


@lru_cache(maxsize=128)
def _faces(pattern: str, *, exact: bool = False, listing: bool = False):
    command = "fc-list" if listing else "fc-match"
    output = subprocess.check_output([command, "-f", _FORMAT, "--", pattern], text=True)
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
        bundled = Path('/Applications/IntelliJ IDEA.app/Contents/jbr/Contents/Home/lib/fonts/JetBrainsMono-Regular.ttf')
        if bundled.is_file():
            faces.append((str(bundled), 0, ['jetbrains mono']))
    return faces


@lru_cache(maxsize=32)
def _coverage(path: str, index: int) -> frozenset[int]:
    # FreeType encodes a variable font's named instance in the upper bits.
    with TTFont(path, fontNumber=index & 0xFFFF, lazy=True) as font:
        return frozenset(font.getBestCmap() or ())


def has_wide(text: str) -> bool:
    return not text.isascii() and any(unicodedata.east_asian_width(c) in 'WF' for c in text)


class FontSet:
    def __init__(self, text: str, requested: str | None, size: int):
        self._size = size
        self._loaded = {}
        self._colors = set()
        self._clusters = {}
        self._preferred = _CJK + _LATIN if has_wide(text) else _LATIN + _CJK
        if requested is not None:
            primary = self._find(_faces(requested.strip(), exact=True))
            if primary is None:
                raise ValueError(f"Requested font is not installed or usable: {requested}")
        else:
            primary = self._find(self._candidates())
            if primary is None:
                raise ValueError("No usable font found")
        self.primary: ImageFont.FreeTypeFont = primary

    def _candidates(self, code=None):
        available = _faces(f":charset={code:x}", listing=True) if code is not None else None
        for name in self._preferred:
            if available is None or any(name.casefold() in names for _, _, names in available):
                yield from _faces(name, exact=True)
        if available is not None:
            yield from available
            return
        yield from _faces("monospace")

    def _find(self, faces, codes=(), *, color=False, glyph=None):
        for path, index, families in faces:
            # Bitmap emoji fonts expose discrete strikes. Some sizes open but
            # produce empty masks, so verify the actual glyph before using one.
            sizes = (max(self._size, 64), 64, 109, 160, 32, self._size) if color else (self._size,)
            for size in dict.fromkeys(sizes):
                font = self._load(path, index, families, size, codes)
                if font is None:
                    continue
                if color:
                    self._colors.add(font)
                    try:
                        if not font.getmask(glyph, mode='RGBA').getbbox():
                            continue
                    except (OSError, ValueError):
                        continue
                return font
        return None

    def _load(self, path, index, families, size, codes):
        key = path, index, size
        if key not in self._loaded:
            try:
                coverage = _coverage(path, index)
                if not coverage or not coverage.issuperset(codes):
                    return None
                font = ImageFont.truetype(path, size, index=index)
                if font.getname()[0].casefold() not in families:
                    return None
                self._loaded[key] = font, coverage
            except (OSError, TTLibError):
                return None
        font, coverage = self._loaded[key]
        return font if coverage.issuperset(codes) else None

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
            face = self._find(_faces(':color=true', listing=True), codes, color=True, glyph=glyph)
            if face:
                return face
        for font, cmap in self._loaded.values():
            if font.size == self._size and font not in self._colors and cmap.issuperset(codes):
                return font
        if codes:
            face = self._find(self._candidates(codes[-1]), codes)
            if face:
                return face
        missing = ' '.join(f'U+{code:04X}' for code in codes)
        warnings.warn(f'Missing glyph for {missing}', stacklevel=2)
        return self.primary

    def for_char(self, char: str) -> ImageFont.FreeTypeFont:
        if len(char) != 1:
            raise ValueError("Expected a single Unicode code point")
        return self.for_cluster(char)
