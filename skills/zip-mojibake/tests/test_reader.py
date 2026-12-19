import io
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from zlib import crc32

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zip_reader import open_archive


def sample(comment=b""):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("abcd.txt")
        info.extra = b"\xfe\xca\x02\x00hi"
        info.comment = b"entry"
        zf.writestr(info, b"one")
        zf.writestr("中文.txt", b"two")
        zf.comment = comment
    return buf.getvalue().replace(b"abcd.txt", "测试.txt".encode("gbk"))


def changed(data, pos, fmt, *values):
    buf = bytearray(data)
    struct.pack_into("<" + fmt, buf, pos, *values)
    return bytes(buf)


def wrong_efs(data):
    data = changed(data, 6, "H", 0x800)
    return changed(data, data.index(b"PK\x01\x02") + 8, "H", 0x800)


class ReaderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sample.zip"

    def assert_rejected(self, data, **kwargs):
        self.path.write_bytes(data)
        with self.assertRaises(zipfile.BadZipFile):
            with open_archive(self.path, **kwargs):
                self.fail("Invalid archive accepted")

    def test_raw_names_and_comments(self):
        fake = b"PK\x05\x06" + bytes(18)
        for comment in (b"", b"notice" + fake, fake + b"tail", b"x" * 65513 + fake):
            with self.subTest(length=len(comment)):
                data = sample(comment)
                self.path.write_bytes(data)
                with open_archive(self.path, max_entries=2) as (zf, entries):
                    self.assertEqual(zf.comment, comment)
                    self.assertEqual([i for i, _ in entries], zf.infolist())
                    self.assertEqual([n for _, n in entries],
                                     ["测试.txt".encode("gbk"), "中文.txt".encode()])
                    self.assertEqual(entries[0][0].extra, b"\xfe\xca\x02\x00hi")
                    for (info, _), expected in zip(entries, (b"one", b"two")):
                        with zf.open(info) as stream:
                            self.assertEqual(stream.read(), expected)
                self.assertIsNone(zf.fp)
                self.assertEqual(self.path.read_bytes(), data)

    def test_empty_archive(self):
        with zipfile.ZipFile(self.path, "w"):
            pass
        with open_archive(self.path, max_entries=0) as (_, entries):
            self.assertEqual(entries, [])

    def test_invalid_efs_preserves_flags_and_payload(self):
        data = wrong_efs(sample(b"PK\x05\x06" + bytes(18)))
        self.path.write_bytes(data)
        with open_archive(self.path) as (zf, entries):
            info, raw = entries[0]
            self.assertEqual(raw, "测试.txt".encode("gbk"))
            self.assertEqual(info.flag_bits, 0x800)
            self.assertEqual(entries[1][0].filename, "中文.txt")
            for index in (1, 0, 0):
                with zf.open(entries[index][0]) as stream:
                    self.assertEqual(stream.read(), (b"one", b"two")[index])
        self.assertEqual(self.path.read_bytes(), data)

    def test_unicode_path_extra_preserved(self):
        raw = "测试.txt".encode("gbk")
        for path in (b"\xff", "正确.txt".encode()):
            for efs in (False, True):
                with self.subTest(path=path, efs=efs):
                    field = struct.pack("<HHBI", 0x7075, 5 + len(path), 1, crc32(raw)) + path
                    info = zipfile.ZipInfo("abcd.txt")
                    info.extra = b"\xfe\xca\x04\x00up\x00\x00" + field
                    with zipfile.ZipFile(self.path, "w") as zf:
                        zf.writestr(info, b"payload", compress_type=zipfile.ZIP_DEFLATED)
                    data = self.path.read_bytes().replace(b"abcd.txt", raw)
                    self.path.write_bytes(wrong_efs(data) if efs else data)
                    with open_archive(self.path) as (zf, entries):
                        member, name = entries[0]
                        self.assertEqual(name, raw)
                        self.assertEqual(member.extra, info.extra)
                        self.assertEqual(member.flag_bits, 0x800 if efs else 0)
                        self.assertEqual(zf.read(member), b"payload")

    def test_invalid_efs_does_not_bypass_local_checks(self):
        data = wrong_efs(sample())
        second = data.index(b"PK\x03\x04", 1)
        for pos, fmt, value in ((0, "I", 0), (30, "B", 65), (28, "H", 65535),
                                (second + 30, "B", 66), (data.index(b"PK\x01\x02") + 42, "I", 45)):
            with self.subTest(pos=pos):
                self.assert_rejected(changed(data, pos, fmt, value))

    def test_forged_local_header_inside_payload(self):
        # The embedded header has the correct signature, flags, name and data.
        embedded = wrong_efs(sample()).split(b"PK\x03\x04")[1]
        with zipfile.ZipFile(self.path, "w") as zf:
            zf.writestr("outer", b"PK\x03\x04" + embedded)
            zf.writestr("abcd.txt", b"one")
        data = self.path.read_bytes().replace(b"abcd.txt", "测试.txt".encode("gbk"))
        last = data.rindex(b"PK\x01\x02")
        data = changed(data, last + 8, "H", 0x800)
        data = changed(data, last + 42, "I", data.index(b"PK\x03\x04", 1))
        self.assert_rejected(data)

    def test_zip64(self):
        # Exercise actual ZIP64 end records and extra fields with small data.
        with patch.object(zipfile, "ZIP64_LIMIT", 8):
            with zipfile.ZipFile(self.path, "w") as zf:
                zf.writestr("first", b"a" * 20)
                zf.writestr("second", b"b" * 20)
                zf.comment = b"PK\x05\x06" + bytes(18)
        data = self.path.read_bytes()
        record = data.index(b"PK\x06\x06")
        # Some writers always use sentinel values for legacy counts and offsets.
        self.path.write_bytes(changed(data, record + 76 + 8, "12s", b"\xff" * 12))
        with open_archive(self.path) as (zf, entries):
            self.assertEqual([n for _, n in entries], [b"first", b"second"])
            self.assertEqual(zf.read(entries[1][0]), b"b" * 20)
        for pos, fmt, value in ((record, "I", 0), (record + 4, "Q", 45),
                                (record + 32, "Q", 1), (record + 64, "Q", 0),
                                (record + 72, "I", 2), (record + 76 + 12, "I", 7)):
            with self.subTest(pos=pos):
                self.assert_rejected(changed(data, pos, fmt, value))

    def test_bad_end_records(self):
        data = sample()
        for invalid in (b"", data[:-1], data + b"extra", sample(b"comment")[:-1],
                        changed(data, -22, "I", 0), changed(data, -18, "H", 1),
                        changed(data, -14, "H", 1), changed(data, -6, "I", 0),
                        changed(data, -10, "I", 0), data + b"PK\x05\x06" + bytes(18)):
            with self.subTest(tail=invalid[-22:]):
                self.assert_rejected(invalid)

    def test_bad_central_records(self):
        data = sample()
        first = data.index(b"PK\x01\x02")
        last = data.rindex(b"PK\x01\x02")
        for pos, fmt, value in ((first, "I", 0), (last, "I", 0), (first + 34, "H", 1),
                                (last + 28, "H", 0), (last + 30, "H", 1),
                                (last + 32, "H", 1), (first + 46, "B", 0),
                                (last + 46, "B", 255), (last + 42, "I", first)):
            with self.subTest(pos=pos):
                self.assert_rejected(changed(data, pos, fmt, value))

    def test_limits_before_zipfile(self):
        data = sample()
        with patch("zip_reader.ZipFile", side_effect=AssertionError("opened too early")):
            self.assert_rejected(data, max_entries=1)
            self.assert_rejected(changed(data, -14, "HH", 1, 1), max_entries=1)
            self.assert_rejected(changed(data, -14, "HH", 3, 3))
            with patch("zip_reader.MAX_CENTRAL_SIZE", 64):
                self.assert_rejected(data)
