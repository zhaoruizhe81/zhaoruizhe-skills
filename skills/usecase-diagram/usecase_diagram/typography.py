"""Deterministic label metrics shared by both renderers. Only PNG loads Pillow."""

from __future__ import annotations

from functools import lru_cache
from math import ceil
from pathlib import Path
import re
from typing import TYPE_CHECKING
from unicodedata import category, east_asian_width

if TYPE_CHECKING:
    from .model import Node


def _em(char: str) -> float:
    if category(char) in {"Mn", "Me", "Cf"}:
        return 0.0
    if east_asian_width(char) in {"F", "W"}:
        return 1.0
    if char in "W@%":
        return 1.05
    if char in "Mm":
        return 0.98
    if char in "w&":
        return 0.85
    if char in " ilIj.,:;!'|":
        return 0.38
    if char in "frt()[]{}-/\\\"*":
        return 0.5
    if char.isascii():
        return 0.8 if char.isupper() else 0.67
    return 1.0


def text_width(text: str, size: int = 13) -> float:
    """Estimate one line in diagram units, independent of installed fonts."""
    return sum((_em(char) for char in text), 0.0) * size


def _wrap_line(line: str, limit: int) -> str:
    width = text_width(line)
    if width <= limit:
        return line

    # Spread a short final fragment across the lines. Keep English words intact
    # unless a single word exceeds the hard limit.
    target = min(limit, ceil(width / ceil(width / limit)) + 12)
    lines = []
    current = []
    used = 0.0
    for match in re.finditer(r"[a-zA-Z0-9_]+|.", line):
        word = match.group()
        pieces = word if text_width(word) > limit else (word,)
        for piece in pieces:
            advance = text_width(piece)
            if used and advance and used + advance > target:
                lines.append("".join(current).rstrip())
                current = []
                used = 0.0
            if current or not piece.isspace():
                current.append(piece)
                used += advance
    if current:
        lines.append("".join(current))
    return "\n".join(lines)


def display_label(node: Node) -> str:
    """Keep wrapping stable when layout writes measured dimensions back."""
    if node.kind == "boundary":
        return node.label
    limit = 156 if node.kind == "actor" else 208
    return "\n".join(_wrap_line(line, limit) for line in node.label.split("\n"))


# Collection indices select Simplified Chinese regular faces (Songti.ttc
# defaults to Black, and the Noto CJK collections default to Japanese).
_SONG = (
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 6),
    ("C:/Windows/Fonts/simsun.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 2),
    ("/usr/share/fonts/truetype/arphic/uming.ttc", 0),
    ("NotoSerifCJKsc-Regular.otf", 0),
)
_SANS = (
    ("/System/Library/Fonts/PingFang.ttc", 0),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
    ("/System/Library/Fonts/STHeiti Light.ttc", 1),
    ("C:/Windows/Fonts/msyh.ttc", 0),
    ("C:/Windows/Fonts/simhei.ttf", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
    ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
    ("NotoSansCJKsc-Regular.otf", 0),
)


@lru_cache(maxsize=64)
def font(size: int, theme: str = "default"):
    """Load a cached PNG font, preferring a Song face for thesis diagrams."""
    from PIL import ImageFont

    candidates = _SONG + _SANS if theme == "thesis" else _SANS + _SONG
    for path, index in candidates + (("Arial Unicode.ttf", 0), ("DejaVuSans.ttf", 0)):
        if "/" in path and not Path(path).is_file():
            continue
        try:
            return ImageFont.truetype(path, size=max(1, size), index=index)
        except OSError:
            continue
    return ImageFont.load_default(size=max(1, size))
