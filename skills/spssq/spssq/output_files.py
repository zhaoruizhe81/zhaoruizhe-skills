"""Check a completed native export before pinning its bytes. Also used by IBM Python 3.8."""

import hashlib
import json
import os
import re
import stat
import struct
import zipfile
import zlib
from pathlib import Path


def publish_new(source, target):
    """Publish on the same filesystem without replacing a racing destination."""
    if os.name == "nt":
        os.rename(source, target)
    else:
        os.link(source, target)
        source.unlink()


def receipt_path(work, write_id):
    if not isinstance(write_id, str) or not re.fullmatch(r"[0-9a-f]{32}", write_id):
        raise ValueError("写入编号无效")
    return Path(work).parent / ("write_" + write_id + ".json")


def write_binding(request):
    items = json.dumps(
        request["expected_items"], sort_keys=True, allow_nan=False, separators=(",", ":")
    )
    return dict(
        version=1,
        write_id=request["write_id"],
        operation=request["operation"],
        file=request["file"],
        path=request["path"],
        work_sha256=request["work_sha256"],
        dataset=request["dataset"],
        rows=request["rows"],
        columns=request["columns"],
        output=request["output"],
        editor_pid=request["editor_pid"],
        viewer_hwnd=request.get("viewer_hwnd"),
        items_sha256=hashlib.sha256(items.encode("utf-8")).hexdigest(),
    )


def write_receipt(path, binding, checksum):
    # The CLI may have timed out and removed the bridge's response directory.
    tmp = path.with_suffix(".tmp")
    with tmp.open("x", encoding="utf-8") as stream:
        json.dump(dict(binding=binding, sha256=checksum), stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    publish_new(tmp, path)


def read_receipt(path, binding):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("写入回执字段重复")
        return obj

    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("回执不是普通文件")
    receipt = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(receipt, dict) or set(receipt) != {"binding", "sha256"}:
        raise ValueError("写入回执字段不完整")
    if json.dumps(receipt["binding"], sort_keys=True) != json.dumps(binding, sort_keys=True):
        raise ValueError("写入编号、目标、工作副本或查看器与回执不符")
    checksum = receipt.get("sha256")
    if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError("回执缺少有效摘要")
    return checksum


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


class _ZipView:
    """Hide signatures inside a valid binary comment from zipfile's backwards search."""

    def __init__(self, stream, comment_start):
        self.stream = stream
        self.seek, self.tell, self.seekable = stream.seek, stream.tell, stream.seekable
        self.comment_start = comment_start

    def read(self, size=-1):
        data = self.stream.read(size)
        overlap = min(len(data), self.tell() - self.comment_start)
        if overlap > 0:
            return data[:-overlap] + bytes(overlap)
        return data


def _directory(stream):
    # ZipFile accepts a short archive comment. Require the entire declared tail
    # before recording a digest, even when all member CRCs already match.
    size = stream.seek(0, os.SEEK_END)
    stream.seek(max(0, size - 22 - 65535))
    tail = stream.read()
    for match in re.finditer(rb"PK\x05\x06", tail):
        end = match.start() + 22
        if end > len(tail):
            raise ValueError("SPV 目录尾截断")
        disk, start, here, count, length, offset, comment = struct.unpack_from(
            "<4H2IH", tail, match.end()
        )
        if end + comment != len(tail):
            continue
        directory_end = size - comment - 22
        if offset + length == directory_end and disk == start == 0 and here == count and count:
            return offset, length, count, size - comment
        # ZIP64 writers may use sentinel counts even for a small archive.
        if directory_end < 76:
            continue
        stream.seek(directory_end - 20)
        sig, disk, pos, disks = struct.unpack("<4sIQI", stream.read(20))
        if sig != b"PK\x06\x07" or disk or disks != 1 or pos > directory_end - 76:
            continue
        stream.seek(pos)
        sig, record, disk, start, here, count, length, offset = struct.unpack(
            "<4sQ4xII4Q", stream.read(56)
        )
        if (
            sig == b"PK\x06\x06"
            and pos + 12 + record == directory_end - 20
            and disk == start == 0
            and here == count
            and offset + length == pos
        ):
            return offset, length, count, size - comment
    raise ValueError("SPV 目录尾、目录位置或注释长度不符")


def _spv(stream):
    offset, length, count, comment_start = _directory(stream)
    # A short final per-member comment or extra field can also pass testzip().
    stream.seek(offset)
    for _ in range(count):
        if stream.tell() + 46 > offset + length:
            raise ValueError("SPV 目录条目截断")
        header = stream.read(46)
        if not header.startswith(b"PK\x01\x02"):
            raise ValueError("SPV 目录条目标记不符")
        stream.seek(sum(struct.unpack_from("<3H", header, 28)), os.SEEK_CUR)
    if stream.tell() != offset + length:
        raise ValueError("SPV 目录条目长度不符")
    with zipfile.ZipFile(_ZipView(stream, comment_start)) as archive:
        names = archive.namelist()
        if (
            len(names) != count
            or len(names) != len(set(names))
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
    except (
        OSError,
        ValueError,
        RuntimeError,
        zipfile.BadZipFile,
        EOFError,
        zlib.error,
        struct.error,
    ) as exc:
        raise ValueError(f"输出尚未写完或文件损坏 {path.name}，{exc}") from exc
