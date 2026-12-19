"""Decode one ZIP central-directory name without relying on other entries."""
import re
import struct
from dataclasses import dataclass
from zlib import crc32


ENCODINGS = ("auto", "utf-8", "gbk", "gb18030", "cp437", "double")


@dataclass(frozen=True)
class DecodedName:
    name: str
    method: str
    confidence: str
    candidates: tuple[str, ...]
    warning: str = ""


def _decode(raw: bytes, encoding: str) -> str | None:
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError:
        return None


def _unicode_path(raw: bytes, extra: bytes) -> tuple[str | None, str]:
    pos = 0
    warning = ""
    checksum = crc32(raw) if extra else None
    while pos + 4 <= len(extra):
        tag, size = struct.unpack_from("<HH", extra, pos)
        start = pos + 4
        pos = start + size
        if tag != 0x7075:
            continue
        warning = "ignored invalid Unicode Path (0x7075)"
        if pos > len(extra) or size <= 5 or extra[start] != 1:
            continue
        if struct.unpack_from("<I", extra, start + 1)[0] != checksum:
            warning += ": CRC mismatch"
            continue
        name = _decode(extra[start + 5:pos], "utf-8")
        if name:
            return name, ""
    return None, warning


def _han_count(text: str) -> int:
    return sum("\u4e00" <= c <= "\u9fff" for c in text)


def _reverse_run(run: str) -> str | None:
    # Each extra UTF-8-as-Latin-1 pass shortens the run when reversed.
    data = run.encode("latin-1")
    while (text := _decode(data, "utf-8")) is not None:
        if _han_count(text):
            return text
        if any(ord(c) > 255 for c in text):
            break  # GBK for 目录 also happens to be UTF-8 for Ŀ¼.
        data = text.encode("latin-1")
    return _decode(data, "gbk")


def _repair(text: str) -> tuple[str, str]:
    # Never consume a following ASCII letter as a GBK trail byte (e.g. über).
    parts = re.split(r"([\x80-\xff]+)", text)
    best = parts.copy()
    for i in range(1, len(parts), 2):
        run = parts[i]
        if len(run) < 2:
            continue
        decoded = _reverse_run(run)
        if not decoded:
            continue
        han = _han_count(decoded)
        if not han:
            continue
        parts[i] = decoded
        # For letters alone require the common GB2312 level-one rows. Even
        # natural accents like ÄÖÜß can form a pair of legal GBK characters.
        if run.isalpha() and not all(0xB0 <= ord(c) <= 0xD7 for c in run[::2]):
            continue
        if han >= 2 and len(set(run)) > 1 and sum(not c.islower() for c in run) >= 2:
            best[i] = decoded
    return "".join(best), "".join(parts)


def decode_name(gpf: int, raw: bytes, extra: bytes = b"", encoding: str = "auto") -> DecodedName:
    """Return the preferred name first in candidates. Explicit codecs are strict."""
    if encoding not in ENCODINGS:
        raise ValueError(f"unknown ZIP name encoding: {encoding}")
    if encoding != "auto":
        if encoding == "double":
            text = raw.decode("utf-8")
            _, name = _repair(text)
            if name == text:
                name = text.encode("latin-1").decode("gbk")
        else:
            name = raw.decode(encoding)
        return DecodedName(name, encoding, "high", (name,))

    name, warning = _unicode_path(raw, extra)
    if name is not None:
        return DecodedName(name, "unicode-path", "high", (name,))
    if raw.isascii():
        name = raw.decode("ascii")
        return DecodedName(name, "ascii", "high", (name,), warning)

    efs = bool(gpf & 0x800)
    text = _decode(raw, "utf-8")
    legacy = None
    if not efs or text is None:
        for codec in ("gbk", "gb18030"):
            legacy = _decode(raw, codec)
            if legacy is not None:
                break

    if text is not None:
        name, possible = _repair(text)
        method = "double" if name != text else "utf-8"
        # With no EFS, prefer readable Chinese to stray controls or fractions.
        if (legacy and name == text and not _han_count(text)
                and re.search(r"[\u4e00-\u9fff]{2}", legacy)
                and any(not c.isprintable() or c in "¼½¾" for c in text)):
            name, method = legacy, codec
        candidates = tuple(dict.fromkeys(n for n in (name, text, possible, legacy) if n is not None))
        confidence = "high" if efs and name == text else "medium"
        if possible != name or (legacy is not None and legacy != text):
            confidence = "low"
            warning = (warning + " ambiguous filename encoding").strip()
        return DecodedName(name, method, confidence, candidates, warning)

    if legacy is not None:
        if efs:
            warning = (warning + " invalid UTF-8 despite EFS").strip()
        return DecodedName(legacy, codec, "low" if efs else "medium", (legacy,), warning)

    name = "_RECOVERFAILED_" + raw.decode("utf-8", errors="replace")
    warning = (warning + " failed to decode filename, used replacement characters").strip()
    return DecodedName(name, "failed", "low", (name, raw.decode("cp437")), warning)
