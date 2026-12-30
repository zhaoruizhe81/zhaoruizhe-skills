import json
import stat
import struct
import unittest
import zipfile
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spssq import spv
from spssq.errors import AppError

VIEW = "outputViewer0000000000_heading.xml"
MANIFEST = "META-INF/MANIFEST.MF"
LIGHT = struct.pack("<HI5B5Iq", 1, 3, 1, 0, 0, 0, 1, 21, 67, 96, 48, 160, -10) + bytes(100)
LEGACY = struct.pack("<BBHI", 0, 0xB0, 1, 88) + bytes(80)
VIZ = "<visualization><graph/></visualization>"


def png():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\0\0"))
        + chunk(b"IEND", b"")
    )


def viewer(body):
    return f'<heading xmlns="urn:example" xmlns:t="urn:table"><label>输出</label>{body}</heading>'


def container(content, label="项目", visibility="visible"):
    return f'<container visibility="{visibility}"><label>{label}</label>{content}</container>'


def table(name, attrs="", path=""):
    return (
        f"<t:table {attrs}><t:tableStructure>{path}<t:dataPath>{name}</t:dataPath>"
        "</t:tableStructure></t:table>"
    )


class SPVTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "一 份.spv"

    def write(self, body="", extra=None, *, compression=zipfile.ZIP_STORED):
        members = {VIEW: viewer(body), **(extra or {})}
        members.setdefault(MANIFEST, b"allowPivoting=true")
        with zipfile.ZipFile(self.path, "w", compression) as archive:
            for name, data in members.items():
                if data is not None:
                    archive.writestr(name, data)

    def invalid(self, message="SPV"):
        with self.assertRaisesRegex(AppError, message) as exc:
            spv.inspect_spv(self.path)
        self.assertEqual(exc.exception.code, 5)

    def test_structure_order_shared_root_and_notes(self):
        notes = "1_lightNotesData.bin"
        warning = "2_lightWarningData.bin"
        pivot = "3_lightTableData.bin"
        body = (
            container(table(notes), "备注", "hidden")
            + container(table(warning, 'type="warning"'), "警告")
            + container(table(pivot, 'tableId="-10" commandName="Test" subType="Results"'), "表")
        )
        self.write(
            body,
            {
                notes: LIGHT,
                warning: LIGHT,
                pivot: LIGHT,
                "4_lightTableData.bin": LIGHT,
                "outputViewer0000000002.xml": viewer(container("<text/>", "最后")),
                "outputViewer0000000001.xml": viewer(container('<text type="title"/>', "标题")),
            },
            compression=zipfile.ZIP_DEFLATED,
        )
        original = self.path.read_bytes()
        result = spv.inspect_spv(self.path)
        self.assertTrue(result["valid"])
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertEqual(result["warnings"], [])
        self.assertEqual(
            [i["kind"] for i in result["items"]], ["root", "note", "warning", "pivot", "title", "text"]
        )
        self.assertFalse(result["items"][1]["visible"])
        self.assertEqual(result["items"][1]["format"], "lightNotes")
        self.assertEqual(result["items"][3]["format"], "lightTable")
        self.assertEqual(result["items"][3]["procedure"], "Test")
        for name in ["tables", "notes", "warnings"]:
            self.assertEqual(result["counts"][name], 1)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_native_chart_static_images_and_legacy_pivot(self):
        body = container(
            "<graph><path>c.xml</path><dataPath>c.bin</dataPath>"
            "<image><dataPath>preview.bin</dataPath></image></graph>"
        )
        body += container('<object uri="p.png"/>') + container(
            "<image><dataPath>p.bin</dataPath></image>"
        )
        body += container(table("old.bin", path="<path>old.xml</path>"))
        extra = {
            "c.xml": VIZ,
            "c.bin": LEGACY,
            "old.xml": VIZ,
            "old.bin": LEGACY,
            "p.png": png(),
            "p.bin": png(),
        }
        for preview in [None, png()]:
            self.write(body, {**extra, "preview.bin": preview})
            result = spv.inspect_spv(self.path)
            self.assertEqual([result["counts"][k] for k in ("charts", "images", "tables")], [1, 2, 1])
            self.assertEqual(result["items"][1]["format"], "native")
            self.assertEqual(result["items"][-1]["format"], "legacyTable")
            self.assertEqual(bool(result["warnings"]), preview is None)

    def test_heading_visibility_is_inherited_without_hiding_siblings_or_other_documents(self):
        graph = container("<graph><path>c.xml</path><dataPath>c.bin</dataPath></graph>")
        body = (
            '<heading visibility="hidden"><label>父项</label>'
            '<heading visibility="visible"><label>子项</label>'
            + graph
            + container(table("p.bin"))
            + "</heading></heading>"
            + graph
        )
        extra = {
            "c.xml": VIZ,
            "c.bin": LEGACY,
            "p.bin": LIGHT,
            "outputViewer0000000001.xml": viewer(graph).replace(
                "<heading ", '<heading visibility="hidden" '
            ),
            "outputViewer0000000002.xml": viewer(graph),
        }
        self.write(body, extra)
        items = spv.inspect_spv(self.path)["items"]
        self.assertEqual(
            [i["visible"] for i in items], [True, False, False, False, False, True, False, True]
        )
        self.write(body.replace('visibility="hidden"', 'visibility="other"'), extra)
        self.invalid("可见性")
        for attr in ('visible="false"', 'hide="true"'):
            self.write(body.replace('visibility="hidden"', attr), extra)
            self.assertFalse(spv.inspect_spv(self.path)["items"][3]["visible"])

    def test_bad_archive_and_structure(self):
        self.invalid()
        self.path.write_bytes(b"not a zip")
        self.invalid()
        for extra in [
            {MANIFEST: None},
            {MANIFEST: "other"},
            {VIEW: None},
            {VIEW: "<wrong/>"},
            {VIEW: "<heading>"},
            {VIEW: viewer("<container/>")},
            {VIEW: viewer(container("<text/><text/>"))},
            {"outputViewer0000000000.xml": viewer("")},
        ]:
            with self.subTest(extra=extra):
                self.write(extra=extra)
                self.invalid()

    def test_invalid_references_and_payloads(self):
        cases = [
            (table("missing.bin"), {}),
            (table("bad.bin"), {"bad.bin": b"bad"}),
            (table("a.bin"), {"a.bin": LIGHT[:39]}),
            (table("a.bin", 'tableId="10"'), {"a.bin": LIGHT}),
            ("<table/>", {}),
            ("<graph><path>missing.xml</path></graph>", {}),
            ("<graph><path>c.xml</path></graph>", {"c.xml": "<wrong/>"}),
            ("<graph><path>c.xml</path><dataPath>bad.bin</dataPath></graph>", {"c.xml": VIZ}),
            (
                "<graph><path>c.xml</path><dataPath>bad.bin</dataPath></graph>",
                {"c.xml": VIZ, "bad.bin": LEGACY[:-1]},
            ),
            ("<image><dataPath>missing.bin</dataPath></image>", {}),
            ('<object uri="https://example.invalid/i.png"/>', {}),
            ('<object uri="i.png"/>', {"i.png": png()[:-1]}),
            ('<object uri="i.png"/>', {"i.png": png()[:-4] + bytes(4)}),
            ("<image><dataPath>i.bin</dataPath></image>", {"i.bin": LIGHT}),
            ("<tree><dataPath>absent.bin</dataPath><path>a.xml</path></tree>", {"a.xml": VIZ}),
        ]
        for content, extra in cases:
            with self.subTest(content=content):
                self.write(container(content), extra)
                self.invalid()

    def test_unsafe_names_and_file_types(self):
        link = zipfile.ZipInfo("link")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for name in ["../x", "a/../x", "/x", "C:/x", "x./y", "./x", "x//y", VIEW.upper(), link]:
            with self.subTest(name=name):
                self.write(extra={name: b"data"})
                self.invalid()
        # On Windows writestr normalizes backslashes before storing a member name.
        for raw in (b"abc\x00bin", b"abc\\bin"):
            with self.subTest(raw=raw):
                self.write(extra={"abc.bin": b"1"})
                data = self.path.read_bytes()
                self.assertEqual(data.count(b"abc.bin"), 2)
                self.path.write_bytes(data.replace(b"abc.bin", raw))
                self.invalid()

    def test_bad_crc_truncation_and_inconsistent_size(self):
        self.write(extra={"orphan.bin": b"sentinel"})
        data = self.path.read_bytes()
        for broken in [data.replace(b"sentinel", b"wrongcrc"), data[:-1], b"extra" + data]:
            self.path.write_bytes(broken)
            self.invalid()
        self.write(compression=zipfile.ZIP_DEFLATED)
        data = bytearray(self.path.read_bytes())
        central = data.index(b"PK\x01\x02")
        for offset in [14, central + 16]:
            struct.pack_into("<I", data, offset, zlib.crc32(b"<"))
            struct.pack_into("<I", data, offset + 8, 1)
        self.path.write_bytes(data)
        self.invalid("压缩流|长度")

    def test_reject_encryption_unsupported_methods_and_duplicate_offsets(self):
        self.write()
        original = self.path.read_bytes()
        first = original.index(b"PK\x01\x02")
        second = original.index(b"PK\x01\x02", first + 4)
        for pos, field, value in [
            (first + 8, "H", 1),
            (first + 10, "H", 14),
            (second + 42, "I", 0),
            (first + 24, "I", 0x70000000),
            (6, "H", 1),
            (8, "H", 8),
        ]:
            with self.subTest(pos=pos):
                data = bytearray(original)
                struct.pack_into("<" + field, data, pos, value)
                self.path.write_bytes(data)
                self.invalid()

    def test_dtd_entity_depth_and_limits(self):
        for xml in [
            '<!DOCTYPE heading SYSTEM "file:///absent">' + viewer(""),
            '<!DOCTYPE heading [<!ENTITY a "x">]><heading><label>&a;</label></heading>',
            "<x>" * 65 + "</x>" * 65,
            "<x>",
        ]:
            for encoding in ["utf-8", "utf-16"]:
                self.write(extra={"unused.xml": xml.encode(encoding)})
                self.invalid()
        self.write(extra={"blob": b"a" * 100000}, compression=zipfile.ZIP_DEFLATED)
        self.invalid("压缩比")
        self.write(container("<text/>"))
        for limit in [
            "_MAX_ARCHIVE",
            "_MAX_MEMBER",
            "_MAX_TOTAL",
            "_MAX_XML",
            "_MAX_MEMBERS",
            "_MAX_ITEMS",
            "_MAX_NODES",
        ]:
            with self.subTest(limit=limit), patch.object(spv, limit, 1):
                self.invalid()

    def test_demo03_when_available(self):
        root = Path(__file__).resolve().parents[1] / "runs" / "demo03"
        paths = {folder: list((root / folder).glob("*.spv")) for folder in ("charts", "edited")}
        if not any(paths.values()):
            self.skipTest("未随源码分发 demo03")
        for folder, expected in [("charts", (3, 1, 2, 0)), ("edited", (2, 1, 0, 0))]:
            for path in paths[folder]:
                with self.subTest(path=path):
                    result = spv.inspect_spv(path)
                    self.assertEqual(
                        tuple(result["counts"][k] for k in ("tables", "notes", "charts", "images")),
                        expected,
                    )
                    self.assertEqual(len(result["warnings"]), expected[2])
                    snapshot = path.with_name("items.json")
                    if folder == "edited" and snapshot.is_file():
                        items = json.loads(snapshot.read_text(encoding="utf-8-sig"))
                        fields = ("index", "kind", "label", "subtype", "procedure")
                        for item, saved in zip(result["items"], items, strict=True):
                            self.assertEqual([item[k] for k in fields], [saved[k] for k in fields])
