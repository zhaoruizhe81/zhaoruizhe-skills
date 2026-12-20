"""Style validation and label metrics for module diagrams."""

import os
import re
import stat
import sys
import unicodedata
from dataclasses import dataclass, fields
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import List, Optional


_LAYOUTS = ("classic", "horizontal", "compact", "left-right", "balanced", "auto")
_PAGES = ("natural", "a4-portrait", "a4-landscape", "a4-auto")
_BACKGROUND = re.compile(r"white|transparent|#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?")
# Unquoted family names only. Keep CSS syntax and XML delimiters out of SVG attributes.
_FAMILY = re.compile(r"[^\W\d][\w-]*(?: +[^\W\d][\w-]*)*")
_TOKEN = re.compile(r"[A-Za-z0-9]+(?:[._-][A-Za-z0-9]+)*|\S")
_MAX_FONT_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class Style:
    layout: str = "classic"
    page: str = "natural"
    font_family: str = "PingFang SC, Microsoft YaHei, Noto Sans CJK SC, Arial, sans-serif"
    font_size: float = 14
    stroke_width: float = 1.5
    corner_radius: float = 2
    background: str = "white"
    level_gap: float = 40
    sibling_gap: float = 10
    group_gap: float = 34
    margin: float = 20
    png_scale: float = 1
    font_path: Optional[str] = None

    def __post_init__(self):
        if self.layout not in _LAYOUTS:
            raise ValueError(f"layout must be one of {', '.join(_LAYOUTS)}")
        if self.page not in _PAGES:
            raise ValueError(f"page must be one of {', '.join(_PAGES)}")
        if not isinstance(self.background, str) or not _BACKGROUND.fullmatch(self.background):
            raise ValueError("background must be white, transparent, #RGB or #RRGGBB")
        if not isinstance(self.font_family, str) or not all(
            _FAMILY.fullmatch(name.strip(" ")) for name in self.font_family.split(",")
        ):
            raise ValueError("font_family must contain comma-separated unquoted font names")
        if self.font_path is not None and (
            not isinstance(self.font_path, str) or not self.font_path.strip() or "\0" in self.font_path
        ):
            raise ValueError("font_path must be a non-empty file path or null")

        for key in ("font_size", "stroke_width", "corner_radius", "level_gap",
                    "sibling_gap", "group_gap", "margin", "png_scale"):
            value = getattr(self, key)
            if type(value) not in (int, float) or not 0 <= value <= sys.float_info.max:
                raise ValueError(f"{key} must be a finite non-negative number")
            if key in ("font_size", "stroke_width") and value == 0:
                raise ValueError(f"{key} must be positive")
        if not 1 <= self.png_scale <= 4:
            raise ValueError("png_scale must be between 1 and 4")


def parse_style(raw: dict) -> Style:
    """Validate JSON style options. Font file loading is deferred until measurement."""
    if not isinstance(raw, dict):
        raise ValueError("style must be an object")
    known = {field.name for field in fields(Style)}
    for key in raw:
        if key not in known:
            raise ValueError(f"Unknown style key {key!r}")
    return Style(**raw)


def _font_key(info):
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("expected a regular file")
    if not 0 <= info.st_size <= _MAX_FONT_BYTES:
        raise ValueError(f"file exceeds {_MAX_FONT_BYTES} bytes ({_MAX_FONT_BYTES / 2**20:g} MiB)")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@lru_cache(maxsize=1)
def _load_font(path, size, key):
    from PIL import ImageFont

    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        # Recheck the opened file in case the path changed after the cache lookup.
        info = os.fstat(fd)
        if _font_key(info) != key:
            raise ValueError("file changed while opening")
        data = os.read(fd, info.st_size + 1)
        if len(data) != info.st_size:
            raise ValueError("file size changed or incomplete read")
    finally:
        os.close(fd)

    # Pillow reads the entire stream and retains the font bytes.
    with BytesIO(data) as source:
        return ImageFont.truetype(source, size)


def _em_width(ch):
    if unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0.0
    if unicodedata.east_asian_width(ch) in ("W", "F") or ch in "WMwm@%":
        return 1.0
    if ch.isupper():
        return 0.8
    return 0.65


def text_width(label: str, style: Style) -> float:
    """Measure horizontal advance in pixels, estimating it when no file is specified."""
    if style.font_path is None:
        return sum((_em_width(ch) for ch in label), 0.0) * style.font_size
    # Integer pixel sizes also work on older Pillow versions.
    size = max(1, round(style.font_size))
    try:
        path = Path(style.font_path).resolve()
        font = _load_font(path, size, _font_key(path.stat()))
    except ImportError as exc:
        raise ValueError("font_path requires Pillow with FreeType support") from exc
    except (OSError, ValueError, OverflowError, RuntimeError) as exc:
        raise ValueError(f"Cannot load font_path {style.font_path!r} at size {size}: {exc}") from exc
    if not hasattr(font, "getlength"):
        raise ValueError("font_path requires Pillow with FreeTypeFont.getlength support")
    return font.getlength(label) * (style.font_size / size)


def vertical_lines(label: str) -> List[str]:
    """Keep ASCII words and versions intact. Spaces separate words without adding rows."""
    lines = []
    for match in _TOKEN.finditer(label):
        token = match.group()
        if lines and unicodedata.category(token[0]) in ("Mn", "Me"):
            lines[-1] += token
        else:
            lines.append(token)
    return lines or [" "]
