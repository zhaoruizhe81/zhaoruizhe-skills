"""Offline structural checks following GNU PSPP's SPSS Viewer File Format, ch. 2.

No extraction, rendering, HTML execution, or decoding of pivot cells.
https://www.gnu.org/software/pspp/pspp-dev/html_node/SPSS-Viewer-File-Format.html
"""

import re
import stat
import struct
import unicodedata
import zipfile
import zlib
from pathlib import Path
from xml.etree.ElementTree import TreeBuilder
from xml.parsers import expat

from .errors import AppError

_MIB = 1 << 20
_MAX_ARCHIVE = 64 * _MIB
_MAX_MEMBERS = 4096
_MAX_MEMBER = 16 * _MIB
_MAX_TOTAL = 128 * _MIB
_MAX_XML = 4 * _MIB
_MAX_NODES = 100_000
_MAX_ITEMS = 10_000
_MANIFEST = "META-INF/MANIFEST.MF"
_STRUCTURE = re.compile(r"outputViewer([0-9]{10})(?:_heading)?\.xml")
_PATHS = {"path", "dataPath", "csvPath", "pmmlContainerPath", "statsContainerPath"}


def _check(ok, reason):
    if not ok:
        raise AppError(5, f"SPV 校验失败，{reason}")


def _safe_name(name):
    _check(
        0 < len(name) <= 512
        and not re.search(r"[\\:\x00-\x1f\x7f]", name)
        and all(part and not part.endswith((" ", ".")) for part in name.split("/")),
        f"不安全的成员路径 {name[:100]!r}",
    )


def _directory(stream):
    # Bound the central directory before ZipFile allocates one ZipInfo per entry.
    size = stream.seek(0, 2)
    _check(22 <= size <= _MAX_ARCHIVE, "ZIP 文件过短或超过大小上限")
    stream.seek(max(0, size - 65557))
    tail = stream.read(65557)
    end = tail.rfind(b"PK\x05\x06")
    _check(0 <= end <= len(tail) - 22, "ZIP 目录尾缺失")
    disk, start, here, count, length, offset, comment = struct.unpack_from("<4H2IH", tail, end + 4)
    _check(
        disk == start == 0
        and here == count
        and 0 < count <= _MAX_MEMBERS
        and 46 * count <= length <= _MIB
        and end + 22 + comment == len(tail)
        and offset + length + 22 + comment == size,
        "ZIP 目录损坏、分卷或超限",
    )
    stream.seek(offset + length - 20)
    _check(stream.read(4) != b"PK\x06\x07", "不支持 ZIP64")
    with zipfile.ZipFile(stream) as archive:
        entries = archive.infolist()
    _check(len(entries) == count, "ZIP 成员数不符")
    seen = set()
    total = xml_size = 0
    for entry in entries:
        name = entry.filename.removesuffix("/")
        _safe_name(name)
        key = unicodedata.normalize("NFC", name).casefold()
        _check(key not in seen and entry.orig_filename == entry.filename, f"成员名重复或异常 {name}")
        seen.add(key)
        mode = stat.S_IFMT(entry.external_attr >> 16)
        _check(mode in (0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG), f"特殊文件 {name}")
        _check(not entry.is_dir() or entry.file_size == 0, f"目录含数据 {name}")
        _check(0 <= entry.header_offset < offset, f"ZIP 成员偏移超限 {name}")
        _check(
            entry.compress_type in (0, 8) and not entry.flag_bits & ~0x80E and not entry.volume,
            f"加密、分卷或不支持的 ZIP 格式 {name}",
        )
        total += entry.file_size
        _check(
            entry.file_size <= min(_MAX_MEMBER, 250 * entry.compress_size) and total <= _MAX_TOTAL,
            f"成员大小或压缩比超限 {name}",
        )
        if name.lower().endswith(".xml"):
            xml_size += entry.file_size
            _check(entry.file_size <= _MAX_XML and xml_size <= 16 * _MIB, f"XML 大小超限 {name}")
    return sorted(entries, key=lambda entry: entry.header_offset), offset


def _read_member(stream, entry, end):
    # ZipExtFile can truncate to the declared size. Check the actual end of the
    # deflate stream, local header and optional data descriptor as well as CRC.
    name = entry.filename
    stream.seek(entry.header_offset)
    sig, flags, method, crc, packed, size, n, extra = struct.unpack("<4s2xHH4xIIIHH", stream.read(30))
    _check(
        sig == b"PK\x03\x04" and flags == entry.flag_bits and method == entry.compress_type,
        f"ZIP 文件头不符 {name}",
    )
    _check(
        stream.read(n).decode("utf-8" if flags & 0x800 else "cp437") == name, f"ZIP 成员名不符 {name}"
    )
    stream.seek(extra, 1)
    gap = end - stream.tell() - entry.compress_size
    _check(gap in ((12, 16) if flags & 8 else (0,)), f"ZIP 成员重叠或长度错误 {name}")
    raw = stream.read(entry.compress_size)
    if flags & 8:
        _check(
            crc in (0, entry.CRC)
            and packed in (0, entry.compress_size)
            and size in (0, entry.file_size),
            f"ZIP 文件头大小或 CRC 异常 {name}",
        )
        if gap == 16:
            _check(stream.read(4) == b"PK\x07\x08", f"ZIP 数据描述符损坏 {name}")
        crc, packed, size = struct.unpack("<III", stream.read(12))
    _check(
        (crc, packed, size) == (entry.CRC, entry.compress_size, entry.file_size),
        f"ZIP 校验值或大小不符 {name}",
    )
    if method == 8:
        decoder = zlib.decompressobj(-15)
        raw = decoder.decompress(raw, size + 1)
        _check(decoder.eof and not decoder.unused_data, f"压缩流损坏 {name}")
    _check(len(raw) == size and zlib.crc32(raw) == crc, f"长度或 CRC 不符 {name}")
    return raw


class _XML:
    """Limit work across all XML members, including unreferenced details."""

    def __init__(self):
        self.remaining = _MAX_NODES

    def parse(self, name, raw):
        builder = TreeBuilder()
        depth = 0

        def start(tag, attrs):
            nonlocal depth
            depth += 1
            self.remaining -= 1 + len(attrs)
            _check(depth <= 64 and self.remaining >= 0 and len(attrs) <= 128, f"XML 结构超限 {name}")
            builder.start(tag.rsplit("}", 1)[-1], attrs)

        def end(tag):
            nonlocal depth
            depth -= 1
            builder.end(tag.rsplit("}", 1)[-1])

        def reject(*args):
            raise AppError(5, f"SPV XML 禁用 DTD 和实体声明 {name}")

        parser = expat.ParserCreate(namespace_separator="}")
        parser.XmlDeclHandler = lambda version, encoding, standalone: _check(
            not encoding or encoding.lower() in ("utf-8", "utf-16", "us-ascii"),
            f"XML 编码不支持 {name}",
        )
        parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = parser.ExternalEntityRefHandler = (
            reject
        )
        parser.StartNamespaceDeclHandler = lambda prefix, uri: _check(
            len(uri or "") <= 512, "命名空间超限"
        )
        parser.StartElementHandler = start
        parser.EndElementHandler = end
        parser.CharacterDataHandler = builder.data
        try:
            parser.Parse(raw, True)
        except expat.ExpatError as exc:
            raise AppError(5, f"SPV XML 损坏 {name}，{exc}") from exc
        return builder.close()


def _png(raw, name):
    error = f"PNG 图片损坏 {name}"
    _check(raw.startswith(b"\x89PNG\r\n\x1a\n"), error)
    offset = 8
    pixels = False
    for _ in range(8192):
        _check(offset + 12 <= len(raw), error)
        length, tag = struct.unpack_from(">I4s", raw, offset)
        stop = offset + 8 + length
        _check(
            stop + 4 <= len(raw)
            and zlib.crc32(raw[offset + 4 : stop]) == struct.unpack_from(">I", raw, stop)[0],
            error,
        )
        if offset == 8:
            _check(tag == b"IHDR" and length == 13, error)
            width, height = struct.unpack_from(">II", raw, offset + 8)
            _check(0 < width * height <= 100_000_000, f"图片尺寸异常 {name}")
        if tag == b"IDAT" and length:
            pixels = True
        offset = stop + 4
        if tag == b"IEND":
            _check(pixels and not length and offset == len(raw), error)
            return
    raise AppError(5, f"SPV PNG 块数量超限 {name}")


def _details(stream):
    entries, directory = _directory(stream)
    _check(entries[0].header_offset == 0, "ZIP 起始偏移异常")
    names = [entry.filename for entry in entries]
    _check(_MANIFEST in names, "缺少 META-INF/MANIFEST.MF")
    structures = {}
    details = {}
    xml = _XML()
    for i, entry in enumerate(entries):
        name = entry.filename
        end = entries[i + 1].header_offset if i + 1 < len(entries) else directory
        raw = _read_member(stream, entry, end)
        if name == _MANIFEST:
            _check(raw == b"allowPivoting=true", "MANIFEST.MF 标识错误")
        elif name.lower().endswith(".xml"):
            root = xml.parse(name, raw)
            match = _STRUCTURE.fullmatch(name)
            if match:
                number = int(match[1])
                _check(number not in structures and root.tag == "heading", f"查看器结构异常 {name}")
                structures[number] = (name, root)
            else:
                details[name] = (
                    "vizml" if root.tag == "visualization" and root.find("graph") is not None else "xml"
                )
        elif not entry.is_dir():
            if raw.startswith(b"\x89PNG") or name.lower().endswith(".png"):
                _png(raw, name)
                details[name] = "png"
            elif (
                len(raw) > 39
                and raw[:2] == b"\x01\x00"
                and int.from_bytes(raw[2:6], "little") in (1, 3)
                and max(raw[6:11]) <= 1
            ):
                # A light member carries the signed tableId at header bytes 31..38.
                details[name] = int.from_bytes(raw[31:39], "little", signed=True)
            elif raw[:2] in (b"\x00\xaf", b"\x00\xb0") and len(raw) >= 8:
                sources, size = struct.unpack_from("<HI", raw, 2)
                _check(size == len(raw) and 8 + sources * 40 <= size, f"旧版数据头损坏 {name}")
                details[name] = "legacy"
            else:
                details[name] = "other" if raw else "empty"
    _check(structures, "缺少 outputViewer 结构 XML")
    return names, [structures[i] for i in sorted(structures)], details


def _references(node, details):
    refs = {}
    for child in node:
        if child.tag in _PATHS:
            _check(child.tag not in refs and not len(child), f"引用重复或嵌套 {child.tag}")
            refs[child.tag] = child.text or ""
    if node.tag == "object":
        refs["uri"] = node.get("uri", "")
    for name in refs.values():
        _safe_name(name)
        _check(name in details and details[name] != "empty", f"引用缺失或为空 {name}")
    return refs


def _content(node, details, warnings):
    tag = node.tag
    if tag == "table":
        _check(len(node.findall("tableStructure")) == 1, "表格缺少唯一的 tableStructure")
        refs = _references(node.find("tableStructure"), details)
        data = refs.get("dataPath", "")
        legacy = "path" in refs
        if legacy:
            _check(details.get(data) == "legacy", f"旧版表格数据头或 dataPath 异常 {data}")
            _check(details[refs["path"]] == "vizml", f"旧版表格 XML 异常 {refs['path']}")
        else:
            _check(isinstance(details.get(data), int), f"轻量表格数据头或 dataPath 异常 {data}")
            if "tableId" in node.attrib:
                _check(node.get("tableId") == str(details[data]), f"tableId 与表头不符 {data}")
        kind = node.get("type", "table")
        subtype = node.get("subType", "").lower()
        if (
            kind == "note"
            or subtype == "notes"
            or data.endswith(("_lightNotesData.bin", "_notesData.bin"))
        ):
            kind, suffix = "note", "Notes"
        elif (
            kind == "warning"
            or subtype == "warnings"
            or data.endswith(("_lightWarningData.bin", "_warningData.bin"))
        ):
            kind, suffix = "warning", "Warning"
        else:
            kind, suffix = "pivot", "Table"
        return kind, ("legacy" if legacy else "light") + suffix, refs

    refs = _references(node, details)
    if tag == "graph":
        _check(details.get(refs.get("path")) == "vizml", "原生图缺少有效的 VizML 图形定义")
        if "dataPath" in refs:
            _check(details[refs["dataPath"]] == "legacy", f"图表数据头异常 {refs['dataPath']}")
        else:
            warnings.append(f"原生图没有独立数据引用 {refs['path']}")
        # SPSS 27 writes image/dataPath even when no preview was stored.
        for preview in node.findall("image"):
            _check(len(preview) == 1 and not len(preview[0]), "原生图预览引用异常")
            name = preview.findtext("dataPath", "")
            _safe_name(name)
            _check("preview" not in refs, "原生图预览重复")
            refs["preview"] = name
            if name not in details:
                warnings.append(f"缺少可选图表预览 {name}")
            else:
                _check(details[name] == "png", f"原生图预览异常 {name}")
        return "chart", "native", refs
    if tag in ("image", "object"):
        name = refs.get("uri" if tag == "object" else "dataPath")
        _check(details.get(name) == "png", f"缺少有效静态图片 {name}")
        return "image", "png", refs
    if tag == "text":
        kind = node.get("type", "text").lower()
        return kind if kind in ("title", "pagetitle", "log") else "text", "text", refs
    if tag == "tree":
        _check("path" in refs and "dataPath" in refs, "树模型引用不完整")
        return "treemodel", "tree", refs
    _check(
        tag == "model"
        and ("path" in refs or {"pmmlContainerPath", "statsContainerPath"} <= refs.keys()),
        f"未知输出项或模型引用不完整 {tag[:80]}",
    )
    return "model", "model", refs


def inspect_spv(path: Path) -> dict:
    """Return a JSON-ready structural inventory or raise AppError with exit code 5."""
    try:
        _check(path.is_file(), f"文件不存在或不是普通文件 {path}")
        with path.open("rb") as stream:
            members, structures, details = _details(stream)
    except (
        OSError,
        ValueError,
        EOFError,
        LookupError,
        NotImplementedError,
        struct.error,
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        zlib.error,
    ) as exc:
        raise AppError(5, f"SPV 文件读取失败，{str(exc)[:240]}") from exc

    warnings = []
    items = []
    counts = dict(
        members=len(members),
        structures=len(structures),
        tables=0,
        notes=0,
        warnings=0,
        charts=0,
        images=0,
        texts=0,
        headings=0,
        models=0,
    )
    groups = {
        "pivot": "tables",
        "note": "notes",
        "warning": "warnings",
        "chart": "charts",
        "image": "images",
        "head": "headings",
        "model": "models",
        "treemodel": "models",
    }

    def is_visible(node, source):
        state = node.get("visibility", "visible")
        visible, hidden = node.get("visible", "true"), node.get("hide", "false")
        _check(
            state in ("visible", "hidden") and {visible, hidden} <= {"true", "false"},
            f"查看器可见性标记异常 {source}",
        )
        return state == "visible" and visible == "true" and hidden == "false"

    def visit(node, source, depth, parent_visible=True):
        _check(node.tag in ("heading", "container"), f"查看器节点异常 {source}")
        _check(len(node) and node[0].tag == "label" and not len(node[0]), f"缺少输出标签 {source}")
        content = node
        visible = is_visible(node, source) and parent_visible
        kind = "head" if depth else "root"
        fmt, refs = "heading", {}
        if node.tag == "container":
            _check(len(node) == 2, f"输出容器内容数量异常 {source}")
            content = node[1]
            kind, fmt, refs = _content(content, details, warnings)
            visible = is_visible(content, source) and visible
        if kind != "root":
            counts[groups.get(kind, "texts")] += 1
        if depth or not items:
            _check(len(items) < _MAX_ITEMS, "输出项数量超限")
            items.append(
                dict(
                    index=len(items),
                    kind=kind,
                    label=node[0].text or "",
                    depth=depth,
                    subtype=content.get("subType", ""),
                    procedure=content.get("commandName", ""),
                    visible=visible,
                    format=fmt,
                    source=source,
                    references=refs,
                )
            )
        if node.tag == "heading":
            for child in node[1:]:
                if depth or child.tag != "pageSetup":
                    visit(child, source, depth + 1, visible)

    for source, root in structures:
        visit(root, source, 0)
    counts["items"] = len(items)
    return dict(
        valid=True, path=str(path), counts=counts, members=members, items=items, warnings=warnings
    )
