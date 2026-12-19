"""Read bounded, single-volume ZIP directories without losing filename bytes."""
import struct
from contextlib import contextmanager
from zipfile import BadZipFile, ZipFile


MAX_CENTRAL_SIZE = 64 * 1024 * 1024
_EOCD = struct.Struct("<4s4H2IH")
_LOCATOR = struct.Struct("<4sIQI")
_ZIP64 = struct.Struct("<4sQ2H2I4Q")
_CENTRAL = struct.Struct("<4s4xH18x4H10x")
_LOCAL = struct.Struct("<4s22xHH")
_EFS = 0x800


def _read(fp, size):
    data = fp.read(size)
    if len(data) != size:
        raise BadZipFile("Truncated ZIP directory")
    return data


def _directory(fp):
    end = fp.seek(0, 2)
    base = max(0, end - _EOCD.size - 0xFFFF)
    fp.seek(base)
    tail = _read(fp, end - base)
    # The first matching record owns the entire comment, including any
    # apparent empty EOCD at its end. Never fall back to that empty record.
    pos = tail.find(b"PK\x05\x06")
    while 0 <= pos <= len(tail) - _EOCD.size:
        _, disk, first, here, count, size, offset, length = _EOCD.unpack_from(tail, pos)
        if pos + _EOCD.size + length == len(tail):
            break
        pos = tail.find(b"PK\x05\x06", pos + 1)
    else:
        raise BadZipFile("Missing EOCD or invalid ZIP comment length")

    boundary = base + pos
    locator = boundary - _LOCATOR.size
    if locator >= 0:
        fp.seek(locator)
        sig, volume, record, disks = _LOCATOR.unpack(_read(fp, _LOCATOR.size))
        if sig == b"PK\x06\x07":
            if volume or disks != 1 or record + _ZIP64.size != locator:
                raise BadZipFile("Invalid or unsupported ZIP64 locator")
            fp.seek(record)
            sig, n, _, _, *values = _ZIP64.unpack(_read(fp, _ZIP64.size))
            if sig != b"PK\x06\x06" or n != 44:
                raise BadZipFile("Invalid or unsupported ZIP64 EOCD")
            legacy = (disk, first, here, count, size, offset)
            limits = (0xFFFF,) * 4 + (0xFFFFFFFF,) * 2
            if any(a not in (b, limit) for a, b, limit in zip(legacy, values, limits)):
                raise BadZipFile("Inconsistent ZIP64 and EOCD fields")
            disk, first, here, count, size, offset = values
            boundary = record

    if disk or first or here != count:
        raise BadZipFile("Multi-disk ZIP or inconsistent EOCD entry counts")
    if size > MAX_CENTRAL_SIZE:
        raise BadZipFile(f"Central directory exceeds {MAX_CENTRAL_SIZE} bytes")
    if offset + size != boundary:
        raise BadZipFile("Invalid central directory offset or size")
    return offset, boundary, count, tail[pos + _EOCD.size:]


def _names(fp, offset, boundary, count):
    fp.seek(offset)
    names = []
    masks = {}
    for index in range(count):
        start = fp.tell()
        if start + _CENTRAL.size > boundary:
            raise BadZipFile("Truncated central directory or incorrect entry count")
        sig, flags, length, extra, comment, disk = _CENTRAL.unpack(_read(fp, _CENTRAL.size))
        if sig != b"PK\x01\x02" or disk:
            raise BadZipFile("Invalid central directory signature or disk number")
        if fp.tell() + length + extra + comment > boundary:
            raise BadZipFile("Truncated central directory entry")
        name = _read(fp, length)
        if not name or b"\0" in name:
            raise BadZipFile("Empty ZIP filename or embedded NUL")
        bad_efs = False
        if flags & _EFS:
            try:
                name.decode("utf-8")
            except UnicodeDecodeError:
                bad_efs = True
        fields = _read(fp, extra)
        if bad_efs or b"up" in fields:  # 0x7075, little endian
            masks[index] = (start - offset, length, bad_efs, fields)
        names.append(name)
        fp.seek(comment, 1)
    if fp.tell() != boundary:
        raise BadZipFile("Central directory size or entry count mismatch")
    return names, masks


class _ZipView:
    """Hide comments and defer filename decoding without changing member data."""

    def __init__(self, fp, length, offset, size, masks):
        self.fp = fp
        self.end = fp.seek(-length, 2)
        self.tell = fp.tell
        self.seekable = fp.seekable
        self.directory = (offset, size)
        self.masks = masks
        self.local = set()

    def seek(self, offset, whence=0):
        if whence == 2:
            return self.fp.seek(self.end + offset)
        return self.fp.seek(offset, whence)

    def read(self, size=-1):
        start = self.tell()
        if self.masks and (start, size) == self.directory:
            # ZipFile reads the validated directory in one block. Mask only
            # actual field tags, never matching bytes inside another field.
            data = bytearray(size)
            if self.fp.readinto(data) != size:
                raise BadZipFile("Truncated central directory")
            for pos, name_length, bad_efs, fields in self.masks.values():
                if bad_efs:
                    data[pos + 9] &= ~(_EFS >> 8)
                base = pos + _CENTRAL.size + name_length
                i = 0
                while i + 4 <= len(fields):
                    tag, length = struct.unpack_from("<HH", fields, i)
                    if tag == 0x7075:
                        data[base + i:base + i + 2] = b"\xff\xff"
                    i += 4 + length
            return data
        left = max(0, self.end - start)
        data = self.fp.read(left if size < 0 else min(size, left))
        if len(data) == _LOCAL.size and start in self.local:
            return data[:7] + bytes([data[7] & ~(_EFS >> 8)]) + data[8:]
        if data and self.tell() > self.end - 2:
            n = min(len(data), self.tell() - (self.end - 2))
            return data[:-n] + bytes(n)
        return data


def _check_local_headers(fp, entries, boundary):
    # A forged header inside another member must never become a patch site.
    end = 0
    for info, name in sorted(entries, key=lambda pair: pair[0].header_offset):
        if info.header_offset < end:
            raise BadZipFile("Overlapping ZIP members")
        fp.seek(info.header_offset)
        sig, length, extra = _LOCAL.unpack(_read(fp, _LOCAL.size))
        end = fp.tell() + length + extra + info.compress_size
        if (sig != b"PK\x03\x04" or length != len(name) or end > boundary
                or _read(fp, length) != name):
            raise BadZipFile("Invalid local header or mismatched filename")


@contextmanager
def open_archive(path, max_entries=100000):
    """Yield (ZipFile, [(ZipInfo, raw_name), ...]) in central directory order."""
    with open(path, "rb") as fp:
        offset, boundary, count, comment = _directory(fp)
        if count > max_entries:
            raise BadZipFile(f"ZIP entry count {count} exceeds limit {max_entries}")
        # ZipFile buffers the whole directory and iterates by size, ignoring
        # the declared count. Check both limits and actual records first.
        names, masks = _names(fp, offset, boundary, count)
        view = _ZipView(fp, len(comment), offset, boundary - offset, masks)
        try:
            archive = ZipFile(view if comment or masks else fp)
        except (UnicodeDecodeError, struct.error) as exc:
            raise BadZipFile(f"Invalid ZIP metadata: {exc}") from exc
        with archive as zf:
            if len(zf.infolist()) != count or zf.start_dir != offset:
                raise BadZipFile("ZipFile disagrees with validated central directory")
            entries = list(zip(zf.infolist(), names))
            for info, name in entries:
                if info.header_offset + _LOCAL.size + len(name) + info.compress_size > offset:
                    raise BadZipFile("ZIP member extends beyond the file data area")
            for index, (_, _, bad_efs, fields) in masks.items():
                info = entries[index][0]
                info.extra = fields
                if bad_efs:
                    info.flag_bits |= _EFS
                    view.local.add(info.header_offset)
            masks.clear()
            if view.local:
                _check_local_headers(fp, entries, offset)
            zf.comment = comment
            yield zf, entries
