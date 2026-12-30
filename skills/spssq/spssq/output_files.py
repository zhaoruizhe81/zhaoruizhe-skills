"""Check a completed native export before pinning its bytes. Also used by IBM Python 3.8."""

import hashlib
import os
import re
import stat
import zipfile
import zlib
from pathlib import Path


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _spv(stream):
    with zipfile.ZipFile(stream) as archive:
        names = archive.namelist()
        if (
            len(names) != len(set(names))
            or "META-INF/MANIFEST.MF" not in names
            or not any(re.fullmatch(r"outputViewer\d+(_heading)?\.xml", name) for name in names)
        ):
            raise ValueError("SPV 目录缺失或重复")
        if archive.testzip() is not None:
            raise ValueError("SPV 成员 CRC 有误")


def _pdf(stream, size):
    if stream.read(5) != b"%PDF-":
        raise ValueError("PDF 缺少文件头")
    stream.seek(max(0, size - 2048))
    end = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*\Z", stream.read())
    if end is None or not 0 < int(end[1]) < size:
        raise ValueError("PDF 缺少完整交叉引用或结束标记")
    stream.seek(int(end[1]))
    header = stream.read(2048)
    # Native SPSS uses an xref table. PDF 1.5+ also permits an xref stream.
    if not re.match(rb"xref\s+\d+\s+\d+\s+", header) and not (
        re.match(rb"\d+\s+\d+\s+obj\s*<<", header)
        and re.search(rb"/Type\s*/XRef\b", header.partition(b"stream")[0])
    ):
        raise ValueError("PDF 交叉引用位置与实际内容不符")


def completed_digest(path):
    """Require a stable regular file and a closed container, not just nonzero length."""
    path = Path(path)
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or not info.st_size:
            raise ValueError("文件为空或不是普通文件")
        with path.open("rb") as stream:
            if path.suffix.lower() == ".spv":
                _spv(stream)
            else:
                _pdf(stream, info.st_size)
            stream.seek(0)
            h = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(chunk)
            if _identity(os.fstat(stream.fileno())) != _identity(info):
                raise ValueError("读取期间文件发生变化")
        if _identity(path.lstat()) != _identity(info):
            raise ValueError("文件已被替换")
        return h.hexdigest()
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, EOFError, zlib.error) as exc:
        raise ValueError(f"输出尚未写完或文件损坏 {path.name}，{exc}") from exc
