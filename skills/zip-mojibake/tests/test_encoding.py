import struct
import sys
import unittest
from pathlib import Path
from zlib import crc32

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from name_codec import ENCODINGS, decode_name


EFS = 0x800


def unicode_path(raw, name, version=1):
    return struct.pack("<HHBI", 0x7075, 5 + len(name), version, crc32(raw)) + name


class EncodingTests(unittest.TestCase):
    def test_valid_utf8(self):
        for stem in ("über", "niña", "garçon", "naïve", "café", "中文", "東京", "🐾"):
            with self.subTest(stem=stem):
                name = f"{stem}.txt"
                result = decode_name(EFS, name.encode())
                self.assertEqual(result.name, name)
                self.assertEqual(result.method, "utf-8")
                self.assertEqual(result.warning, "")

    def test_known_double_names(self):
        for broken, expected in (("½ªÉºÉº", "姜珊珊"), ("Ê¯¶«¾ý", "石东君"),
                                 ("Àîê×³½", "李曜辰"), ("ÖÐÎÄ", "中文")):
            with self.subTest(broken=broken):
                original = f"src/1_{broken}_code_and_report.zip"
                result = decode_name(EFS | 8, original.encode())
                self.assertEqual(result.name, f"src/1_{expected}_code_and_report.zip")
                self.assertTrue(result.method.startswith("double"))
                self.assertEqual(result.candidates, (result.name, original))

    def test_mixed_and_repeated(self):
        repeated = "½ªÉºÉº".encode().decode("latin-1")
        raw = f"中文/über\\Ä¿Â¼/作业-{repeated}_ÖÐÎÄ-café.txt".encode()
        result = decode_name(EFS, raw)
        self.assertEqual(result.name, "中文/über\\目录/作业-姜珊珊_中文-café.txt")
        self.assertEqual(decode_name(EFS, result.name.encode()).name, result.name)
        self.assertEqual(decode_name(0, "ÖÐÎÄ/".encode()).name, "中文/")

    def test_weak_evidence(self):
        result = decode_name(EFS, "ÖÐ.txt".encode())
        self.assertEqual(result.name, "ÖÐ.txt")
        self.assertIn("中.txt", result.candidates)
        self.assertEqual(result.confidence, "low")
        self.assertTrue(result.warning)
        for stem in ("éééé", "ÄÖÜß", "ÅÄÖåäö", "München½"):
            for flag in (0, EFS):
                self.assertEqual(decode_name(flag, stem.encode()).name, stem)

    def test_two_readings_of_the_same_directory_bytes(self):
        raw = "目录/".encode("gbk")
        self.assertEqual(decode_name(EFS, raw).name, "Ŀ¼/")
        result = decode_name(0, raw)
        self.assertEqual(result.name, "目录/")
        self.assertEqual(result.candidates, ("目录/", "Ŀ¼/"))
        self.assertEqual(result.confidence, "low")

    def test_no_efs(self):
        for name, codec in (("src/a.txt", "ascii"), ("测试/中文.txt", "gbk"),
                            ("扩展/𠀀.txt", "gb18030"), ("中文.txt", "utf-8")):
            with self.subTest(codec=codec):
                result = decode_name(0, name.encode(codec))
                self.assertEqual((result.name, result.method), (name, codec))
        raw = "测试.txt".encode()
        result = decode_name(0, raw)
        self.assertEqual(result.name, "测试.txt")
        self.assertIn(raw.decode("gbk"), result.candidates)
        self.assertTrue(result.warning)

    def test_bad_efs_and_decode_failure(self):
        result = decode_name(EFS, "中文".encode("gbk"))
        self.assertEqual(result.name, "中文")
        self.assertIn("EFS", result.warning)
        for flag in (0, EFS):
            result = decode_name(flag, b"\xff.txt")
            self.assertTrue(result.name.startswith("_RECOVERFAILED_"))
            self.assertEqual(result.confidence, "low")
            self.assertTrue(result.warning)

    def test_unicode_path(self):
        raw = b"legacy.txt"
        extra = b"\x34\x12\x03\0xyz" + unicode_path(raw, "文档.txt".encode())
        result = decode_name(0, raw, extra)
        self.assertEqual(result.name, "文档.txt")
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.warning, "")
        self.assertEqual(decode_name(0, raw, extra, "gbk").name, "legacy.txt")

    def test_ignore_invalid_unicode_path(self):
        raw = "正确.txt".encode("gbk")
        for field in (unicode_path(b"unrelated", b"wrong"), unicode_path(raw, b"wrong", 2),
                      unicode_path(raw, b"\xff"), unicode_path(raw, b"wrong")[:-1],
                      unicode_path(raw, b"")):
            with self.subTest(field=field):
                result = decode_name(0, raw, field)
                self.assertEqual(result.name, "正确.txt")
                self.assertTrue(result.warning)

    def test_explicit_encoding(self):
        self.assertTrue({"auto", "double", "gbk", "gb18030", "utf-8", "cp437"} <= set(ENCODINGS))
        for name, codec in (("中文", "gbk"), ("𠀀", "gb18030"), ("café", "cp437"), ("ÖÐÎÄ", "utf-8")):
            self.assertEqual(decode_name(EFS, name.encode(codec), encoding=codec).name, name)
        self.assertEqual(decode_name(0, "ÖÐ.txt".encode(), encoding="double").name, "中.txt")
        for codec in ("utf-8", "gbk", "gb18030", "double", "bogus"):
            with self.subTest(codec=codec), self.assertRaises(ValueError):
                decode_name(0, b"\xff", encoding=codec)
