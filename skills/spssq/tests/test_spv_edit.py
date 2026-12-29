import json
import unittest
from base64 import b64decode
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from spssq.errors import AppError
from spssq.light_table import read_table
from spssq.spv import inspect_spv
from spssq.spv_chart import read_series
from spssq.spv_edit import edit, outline
from spssq.spv_write import write_spv

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "runs" / "stat05"
ENGINE = [
    SAMPLES / folder / "output.spv"
    for folder in ("cross-en", "crosstabs", "desc", "gpl", "graphs", "reg-en", "reg-zh")
]
EDITED = [next((SAMPLES / d).glob("edited_check*.spv"), None) for d in ("verifyline", "verifyscatter")]
HEADING = "outputViewer0000000000_heading.xml"


def objects(path):
    return [i for i in inspect_spv(path)["items"] if i["references"]]


def details(path):
    with ZipFile(path) as archive:
        return [
            {
                key: archive.read(name) if name in archive.namelist() else None
                for key, name in item["references"].items()
            }
            for item in objects(path)
        ]


class EditCase(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.out = self.folder / "新结果.spv"


class SpvEditTests(EditCase):
    def setUp(self):
        super().setUp()
        self.a = self.folder / "甲.spv"
        self.b = self.folder / "乙.spv"
        self.spec = dict(
            title="月报",
            text="说明",
            tables=[dict(title="销量", rows=["一月"], columns=["件数"], values=[[1260]])],
            charts=[dict(title="趋势", kind="line", x=[1, 2, 4], y=[1260, 1700, 1310])],
        )
        write_spv(self.spec, self.a)

    def variant(self, change, extra=None):
        with ZipFile(self.a) as src, ZipFile(self.b, "w") as dest:
            for name in src.namelist():
                raw = src.read(name)
                if name == HEADING:
                    raw = change(raw.decode()).encode()
                dest.writestr(name, raw)
            for key, data in (extra or {}).items():
                dest.writestr(key, data)

    def test_merge_remaps_only_paths_and_preserves_native_objects(self):
        self.spec["tables"][0]["values"][0][0] = 103
        write_spv(self.spec, self.b)
        original = [p.read_bytes() for p in (self.a, self.b)]
        result = edit([self.a, self.b], self.out, {})
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertTrue(result["structure_verified"])
        self.assertFalse(result["validated"])
        self.assertEqual(result["groups"], [0, 1, 2, 3])
        self.assertEqual(len(result["outputs"][0]["renamed"]), 1)
        self.assertEqual(details(self.out), details(self.a) + details(self.b))
        t1, c1, t2, c2 = objects(self.out)
        self.assertEqual(
            [read_table(self.out, t["references"]["dataPath"])["values"][0][0] for t in (t1, t2)],
            [1260, 103],
        )
        for c in (c1, c2):
            self.assertEqual(read_series(self.out, c["index"])["y"], self.spec["charts"][0]["y"])
        self.assertEqual([p.read_bytes() for p in (self.a, self.b)], original)

    def test_outline_reorder_and_literal_edits(self):
        before = outline(self.a)
        self.assertEqual(json.loads(json.dumps(before)), before)
        self.assertEqual([g["index"] for g in before["groups"]], [0, 1])
        self.assertEqual(before["groups"][0]["items"][1]["kind"], "title")
        title = "新 & <标题> ]]>"
        text = "第一行\r\n<script>&</script> ]]>"
        edit(
            [self.a],
            self.out,
            {"order": [1, 0], "labels": {"1": "图组"}, "titles": {"0": title}, "texts": {"0": text}},
        )
        groups = outline(self.out)["groups"]
        self.assertEqual([g["label"] for g in groups], ["图组", title])
        self.assertEqual(details(self.out), list(reversed(details(self.a))))
        with ZipFile(self.out) as z:
            raw = z.read(groups[1]["source"])
            self.assertEqual(raw.count(b"<![CDATA["), 2)
            title_node, body_node = ET.fromstring(raw).findall(".//{*}html")
            self.assertTrue(title_node.text.endswith("新 &amp; &lt;标题&gt; ]]&gt;"))
            self.assertTrue(
                body_node.text.endswith("第一行<BR>&lt;script&gt;&amp;&lt;/script&gt; ]]&gt;")
            )

    def test_select_delete_order_and_split(self):
        write_spv(self.spec, self.b)
        result = edit(
            [self.a, self.b],
            self.folder / "拆分",
            {"select": [3, 0, 2], "delete": [2], "order": [0, 3], "split": True},
        )
        self.assertEqual(result["groups"], [0, 3])
        files = [Path(o["path"]) for o in result["outputs"]]
        self.assertEqual([p.name for p in files], ["0000.spv", "0001.spv"])
        self.assertEqual(details(files[0]), details(self.a)[:1])
        self.assertEqual(details(files[1]), details(self.b)[1:])
        for p in files:
            self.assertEqual(outline(p)["unassigned"], [])
            self.assertEqual(outline(p)["groups"][0]["source"], HEADING)
        edit([self.a], self.out, {"select": [1, 0]})
        self.assertEqual(details(self.out), list(reversed(details(self.a))))

    def test_top_level_siblings_are_separate_groups(self):
        self.variant(
            lambda xml: xml.replace(
                "</heading></heading>",
                '</heading><container><label>独立</label><vtx:text type="text">'
                "<html><![CDATA[原文]]></html></vtx:text></container></heading>",
            )
        )
        self.assertEqual(len(outline(self.b)["groups"]), 3)
        edit([self.b], self.out, {"select": [1], "texts": {"1": "替换"}})
        inv = inspect_spv(self.out)
        self.assertEqual([item["label"] for item in inv["items"]], ["输出", "独立"])
        self.assertEqual(len(inv["members"]), 2)
        with ZipFile(self.out) as z:
            self.assertIn("替换", z.read(HEADING).decode())

    def test_conflicting_native_ids_or_unknown_references_fail_closed(self):
        for selected in ([0, 2], [1, 3]):
            with self.assertRaisesRegex(AppError, "ID 冲突"):
                edit([self.a, self.a], self.out, {"select": selected})
            self.assertFalse(self.out.exists())
        self.variant(lambda xml: xml.replace("<vtb:table ", '<vtb:table dataMapURI="x" '))
        with self.assertRaisesRegex(AppError, "引用属性"):
            edit([self.b], self.out, {})
        self.variant(lambda xml: xml, {"unmapped.bin": b"unknown"})
        self.assertEqual(outline(self.b)["unassigned"], ["unmapped.bin"])
        with self.assertRaisesRegex(AppError, "归属"):
            edit([self.b], self.out, {})
        self.variant(lambda xml: xml.replace("_lightTableData.bin", "_missing.bin"))
        with self.assertRaisesRegex(AppError, "引用缺失"):
            edit([self.b], self.out, {})
        self.assertFalse(self.out.exists())

    def test_missing_preview_cannot_bind_to_another_chart(self):
        preview = objects(self.a)[1]["references"]["preview"]
        other = self.folder / "有预览.spv"
        write_spv(self.spec, other)
        old = objects(other)[1]["references"]["preview"]
        png = b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        )
        with ZipFile(other) as src, ZipFile(self.b, "w") as dest:
            for name in src.namelist():
                dest.writestr(name, src.read(name).replace(old.encode(), preview.encode()))
            dest.writestr(preview, png)
        result = edit([self.a, self.b], self.out, {"select": [1, 3]})
        self.assertEqual(len(result["outputs"][0]["warnings"]), 1)
        self.assertEqual([item["preview"] for item in details(self.out)], [None, png])

    def test_ambiguous_text_and_invalid_xml(self):
        self.variant(lambda xml: xml.replace('type="title"', 'type="text"'))
        with self.assertRaisesRegex(AppError, "恰有一个"):
            edit([self.b], self.out, {"texts": {"0": "说明"}})
        self.variant(lambda xml: xml.replace("?>", "?><!DOCTYPE heading>"))
        with self.assertRaisesRegex(AppError, "DTD"):
            edit([self.b], self.out, {})
        self.assertFalse(self.out.exists())

    def test_strict_params_and_no_overwrite(self):
        for params in (
            None,
            {"extra": 1},
            {"select": [True]},
            {"order": [0]},
            {"select": [1, 1]},
            {"select": [2]},
            {"delete": [0, 1]},
            {"order": [-1, 0]},
            {"split": 1},
            {"titles": {"0": "a"}, "labels": {"0": "b"}},
            {"texts": {"1": "无正文"}},
            {"texts": {"0": "坏\0字符"}},
            {"delete": [1], "labels": {"1": "未选"}},
        ):
            with self.subTest(params=params), self.assertRaises(AppError) as error:
                edit([self.a], self.out, params)
            self.assertEqual(error.exception.code, 2)
            self.assertFalse(self.out.exists())
        original = self.a.read_bytes()
        with self.assertRaises(FileExistsError):
            edit([self.a], self.a, {})
        with self.assertRaises(FileExistsError):
            edit([self.a], self.folder, {"split": True})
        self.assertEqual(self.a.read_bytes(), original)

    def test_failure_cleans_only_new_outputs(self):
        with self.assertRaisesRegex(AppError, "texts"):
            edit([self.a], self.out, {"split": True, "texts": {"1": "无正文"}})
        self.assertFalse(self.out.exists())
        with (
            patch.object(ZipFile, "writestr", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            edit([self.a], self.out, {})
        self.assertFalse(self.out.exists())
        self.assertTrue(self.a.exists())


class IBMEditTests(EditCase):
    @unittest.skipUnless(all(p.is_file() for p in ENGINE), "未随源码分发的 IBM 实测样本")
    def test_stat05_engine_merge_and_split(self):
        sources = ENGINE
        originals = [p.read_bytes() for p in sources]
        expected = [obj for path in sources for obj in details(path)]
        result = edit(sources, self.out, {"titles": {"0": "核验 & 交叉表"}})
        self.assertEqual(details(self.out), expected)
        counts = result["outputs"][0]["counts"]
        self.assertEqual((counts["tables"], counts["notes"], counts["charts"]), (13, 8, 3))
        groups = outline(self.out)["groups"]
        self.assertEqual(groups[0]["label"], "核验 & 交叉表")
        self.assertEqual(len(groups), 8)
        split = edit([self.out], self.folder / "拆分", {"split": True})
        parts = [Path(o["path"]) for o in split["outputs"]]
        self.assertEqual([obj for path in parts for obj in details(path)], expected)
        for path in parts:
            for item in objects(path):
                if item["kind"] == "chart":
                    read_series(path, item["index"])
                if item["kind"] == "pivot":
                    read_table(path, item["references"]["dataPath"])
        self.assertEqual([p.read_bytes() for p in sources], originals)

    @unittest.skipUnless(all(EDITED), "缺少 IBM 另存图表样本")
    def test_stat05_edited_charts_with_identical_filenames(self):
        paths = EDITED
        result = edit(paths, self.out, {})["outputs"][0]
        self.assertEqual(len(result["warnings"]), 2)
        self.assertEqual(len(result["renamed"]), 3)
        self.assertEqual(len({r["new"][:11] for r in result["renamed"]}), 1)
        self.assertEqual(details(self.out), details(paths[0]) + details(paths[1]))
        series = [read_series(self.out, item["index"]) for item in objects(self.out)]
        self.assertEqual([s["kind"] for s in series], ["line", "scatter"])
