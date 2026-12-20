import io
import json
import os
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts.pbip import pbix


def visual_path(page, name):
    return f"Report/definition/pages/{page}/visuals/{name}/visual.json"


def page_spec(page, name, title):
    return {"name": page, "visuals": [{"name": name, "title": title}]}


SORT = {"sort": {"sort": [{"direction": "Descending"}]}}


class PbixTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "source.pbix"
        self.out = self.root / "out.pbix"
        with zipfile.ZipFile(self.src, "w", zipfile.ZIP_DEFLATED) as z:
            z.comment = b"report"
            z.writestr("DataModel", bytes(range(256)) * 9000, compress_type=zipfile.ZIP_STORED)
            z.writestr("Other", b"\x00\xff")
            for page, name in (("p1", "card"), ("p2", "card"), ("p2", "chart")):
                visual = {
                    "visualType": "card",
                    "query": {"sortDefinition": {"old": True}, "queryState": {"Y": {}}},
                    "objects": {"labels": [
                        {"selector": {"id": 1}, "properties": {"color": "red"}},
                        {"properties": {"other": True}},
                    ]},
                    "visualContainerObjects": {"title": [{"properties": {"custom": 1}}]},
                }
                z.writestr(visual_path(page, name), json.dumps({"name": name, "visual": visual}))

    def visual(self, page, name):
        with zipfile.ZipFile(self.out) as z:
            return json.loads(z.read(visual_path(page, name)))["visual"]

    def test_title_matches_by_page_then_globally_unique_name(self):
        spec = {"pages": [page_spec("p2", "card", "乙"), page_spec("p1", "card", "甲"),
                          page_spec("renamed", "chart", "O'Brien")]}
        self.assertEqual(set(pbix.title_from_spec(spec)), {"p1/card", "p2/card", "chart"})
        self.assertEqual(pbix.patch_titles(self.src, spec, self.out), ["card", "card", "chart"])
        for page, name, expected in (("p1", "card", "'甲'"), ("p2", "card", "'乙'"),
                                     ("p2", "chart", "'O''Brien'")):
            props = self.visual(page, name)["visualContainerObjects"]["title"][0]["properties"]
            self.assertEqual(props["text"]["expr"]["Literal"]["Value"], expected)
            self.assertEqual(props["custom"], 1)

    def test_flat_title_only_changes_default_page(self):
        spec = {"visuals": [{"name": "card", "title": "甲"}]}
        self.assertEqual(pbix.patch_titles(self.src, spec, self.out), ["card"])
        self.assertNotIn("text", self.visual("p2", "card")["visualContainerObjects"]["title"][0]["properties"])

    def test_title_refuses_missing_or_ambiguous_fallback(self):
        for pages in ([page_spec("old", "card", "歧义")],
                      [page_spec("old", "chart", "甲"), page_spec("other", "chart", None)],
                      [page_spec("p1", "card", "甲"), page_spec("p2", "absent", "乙")],
                      [page_spec("p1", "card", "甲"), page_spec("p1", "card", "乙")]):
            with self.subTest(pages=pages), self.assertRaisesRegex(ValueError, "card|chart|absent"):
                pbix.patch_titles(self.src, {"pages": pages}, self.out)
            self.assertFalse(self.out.exists())

    def test_patch_preserves_untouched_entries_and_merges_format(self):
        self.out.write_bytes(b"previous")
        changes = {"chart": SORT, "p2/card": {
            "objects": {"labels": [{"properties": {"show": True}}]},
            "vco": {"border": [{"properties": {"radius": "10D"}}]},
        }}
        read = zipfile.ZipExtFile.read

        def bounded_read(stream, n=-1):
            if stream.name == "DataModel":
                self.assertGreater(n, 0)
                self.assertLessEqual(n, 1024 * 1024)
            return read(stream, n)

        with patch.object(zipfile.ZipExtFile, "read", bounded_read):
            pbix.patch_pbix(self.src, self.out, changes)
        with zipfile.ZipFile(self.src) as src, zipfile.ZipFile(self.out) as dst:
            self.assertEqual(src.comment, dst.comment)
            self.assertEqual(src.namelist(), dst.namelist())
            for key in ("DataModel", "Other", visual_path("p1", "card")):
                self.assertEqual(src.read(key), dst.read(key))
                self.assertEqual(src.getinfo(key).compress_type, dst.getinfo(key).compress_type)
        query = self.visual("p2", "chart")["query"]
        self.assertEqual(query, {"sortDefinition": SORT["sort"], "queryState": {"Y": {}}})
        card = self.visual("p2", "card")
        first, second = card["objects"]["labels"]
        self.assertEqual(first["selector"], {"id": 1})
        self.assertEqual(first["properties"], {"color": "red", "show": pbix.lit("true")})
        self.assertEqual(second, {"properties": {"other": True}})
        border = card["visualContainerObjects"]["border"][0]
        self.assertEqual(border["properties"]["radius"], pbix.lit("10D"))

    @patch("shutil.copyfileobj", side_effect=AssertionError("无效补丁不应开始复制模型"))
    def test_bad_patch_never_publishes_partial_results(self, _copy):
        self.out.write_bytes(b"previous")
        for changes, message in (({"card": SORT}, "歧义"),
                                 ({"p1/chart": SORT}, "p1/chart"),
                                 ({"chart": SORT, "missing": SORT}, "missing"),
                                 ({"chart": SORT, "p2/chart": SORT}, "重复"),
                                 ({"chart": {"unknown": True, **SORT}}, "unknown"),
                                 ({"chart": {"vco": {"border": [{}]}}}, "properties"),
                                 ({"chart": {"sort": []}}, "sort"),
                                 ({"p2/card/more": SORT}, "p2/card/more")):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, message):
                pbix.patch_pbix(self.src, self.out, changes)
            self.assertEqual(self.out.read_bytes(), b"previous")
            self.assertEqual(set(self.root.iterdir()), {self.src, self.out})

    def test_ambiguous_visual_even_with_page_key(self):
        with zipfile.ZipFile(self.src, "a") as z:
            z.writestr(visual_path("p1", "other"), json.dumps({"name": "card", "visual": {}}))
        with self.assertRaisesRegex(ValueError, "歧义"):
            pbix.patch_pbix(self.src, self.out, {"p1/card": SORT})
        with self.assertRaisesRegex(ValueError, "歧义"):
            pbix.patch_titles(self.src, {"pages": [page_spec("p1", "card", "甲")]}, self.out)
        self.assertFalse(self.out.exists())

    def test_same_file_and_aliases_are_rejected(self):
        original = self.src.read_bytes()
        hard = self.root / "hard.pbix"
        os.link(self.src, hard)
        aliases = [self.src, hard]
        link = self.root / "link.pbix"
        try:
            link.symlink_to(self.src)
        except OSError:  # Windows 可能禁用符号链接。
            pass
        else:
            aliases.append(link)
        for path in aliases:
            with self.subTest(path=path):
                with self.assertRaisesRegex(ValueError, "同一文件"):
                    pbix.patch_pbix(self.src, path, {"chart": SORT})
                with self.assertRaisesRegex(ValueError, "同一文件"):
                    pbix.patch_titles(self.src, {"pages": [page_spec("p1", "card", "甲")]}, path)
                self.assertTrue(path.samefile(self.src))
                self.assertEqual(self.src.read_bytes(), original)

    def test_write_validation_and_replace_failure_cleanup(self):
        self.out.write_bytes(b"previous")
        original = self.src.read_bytes()
        for failure, error in ((patch("shutil.copyfileobj", side_effect=OSError("disk")), OSError),
                               (patch.object(zipfile.ZipFile, "testzip", return_value="DataModel"), zipfile.BadZipFile),
                               (patch("os.replace", side_effect=OSError("busy")), OSError)):
            with self.subTest(failure=failure), failure, self.assertRaises(error):
                pbix.patch_pbix(self.src, self.out, {"chart": SORT})
            self.assertEqual(self.src.read_bytes(), original)
            self.assertEqual(self.out.read_bytes(), b"previous")
            self.assertEqual(set(self.root.iterdir()), {self.src, self.out})

    def test_inspect_closes_archive_on_success_and_parse_error(self):
        for broken in (False, True):
            if broken:
                with zipfile.ZipFile(self.src, "a") as z:
                    z.writestr(visual_path("p1", "broken"), "{")
            archive = zipfile.ZipFile(self.src)
            self.addCleanup(archive.close)
            with patch.object(pbix, "_zip_open", return_value=archive), redirect_stdout(io.StringIO()):
                if broken:
                    with self.assertRaises(ValueError):
                        pbix.inspect_pbix(self.src)
                else:
                    pbix.inspect_pbix(self.src)
            self.assertIsNone(archive.fp)
