import json
import sys
import unittest
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from struct import calcsize, pack, unpack
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from spssq.light_table import read_table
from spssq.spv_write import write_spv

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "table.json"
NS = {
    "tree": "http://xml.spss.com/spss/viewer/viewer-tree",
    "table": "http://xml.spss.com/spss/viewer/viewer-table",
    "text": "http://xml.spss.com/spss/viewer/viewer-text",
    "h": "http://www.w3.org/1999/xhtml",
}


class SpvWriteTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "测试 目录" / "结果.spv"
        self.spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def check_table(self, data, element, expected, digits, percent_columns=()):
        # Walk the v3 grammar independently so alignment or length errors fail at the section boundary.
        stream = BytesIO(data)

        def fields(fmt):
            return unpack(fmt, stream.read(calcsize(fmt)))

        def count():
            return fields("<I")[0]

        def block():
            size = count()
            raw = stream.read(size)
            self.assertEqual(len(raw), size)
            return raw

        def label(*, cell=False):
            self.assertEqual(stream.read(1), b"\x03")
            original = block()
            self.assertEqual(stream.read(1), b"X")
            self.assertEqual(block(), b"")
            self.assertEqual(block(), original)
            self.assertIn(stream.read(1), (b"\x00",) if cell else (b"\x00", b"\x01"))
            return original.decode("utf-8")

        self.assertEqual(fields("<HI"), (1, 3))
        stream.seek(31)
        self.assertEqual(fields("<q")[0], int(element.attrib["tableId"]))
        self.assertEqual(label(), expected["title"])
        self.assertEqual(label(), element.attrib["subType"])
        self.assertEqual(stream.read(1), b"1")
        self.assertEqual(label(), expected["title"])
        self.assertEqual(stream.read(6), b"XX\0\0\0\0")
        for i in range(1, 9):
            self.assertEqual(fields("BB"), (i, 49))
            self.assertTrue(block())
            stream.read(17)
            block()
            block()
            self.assertEqual(stream.read(1), b"\0")
            block()
            block()
            stream.read(16)
        for length in (240, 18, 142):
            section = block()
            self.assertEqual(len(section), length)
            self.assertEqual(section[:4], b"\0\0\0\1")
        self.assertEqual(count(), 0)
        self.assertTrue(block().endswith(b"UTF-8"))
        stream.read(13)
        for _ in range(count()):
            block()
        formats = block()
        self.assertIn(b"spssq", formats)
        self.assertNotIn(b"Frequencies", formats)
        self.assertNotIn(b".sav", formats)
        self.assertEqual(count(), 2)
        for axis, key in enumerate(("rows", "columns")):
            self.assertTrue(label())
            self.assertEqual(fields("<BBIBBBI"), (0, axis, 2, 1, 0, 1, axis))
            self.assertEqual(count(), len(expected[key]))
            for i, name in enumerate(expected[key]):
                self.assertEqual(label(), name)
                self.assertEqual(fields("<BBBIII"), (0, 0, 0, 2, i, 0))
        self.assertEqual(fields("<5I"), (0, 1, 1, 0, 1))
        cells = {}
        values = [x for row in expected["values"] for x in row]
        for _ in range(count()):
            index = fields("<Q")[0]
            self.assertNotIn(index, cells)
            if isinstance(values[index], str):
                cells[index] = label(cell=True)
            else:
                col = index % len(digits)
                kind, modifier, decimal, width, code, value = fields("<BBBBHd")
                self.assertEqual((kind, modifier, width), (1, 88, 40))
                self.assertEqual(code, 31 if col in percent_columns else 5)
                self.assertEqual(decimal, digits[col])
                cells[index] = value
        self.assertEqual(cells, {i: x for i, x in enumerate(values) if x is not None})
        self.assertEqual(stream.read(), b"")

    def test_example(self):
        result = write_spv(self.spec, self.path)
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertEqual(result["path"], str(self.path))
        self.assertEqual(result["table_count"], 1)
        table = self.spec["tables"][0]
        self.assertEqual(result["tables"], [dict(title=table["title"], rows=2, columns=3, cells=6)])
        with ZipFile(self.path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("META-INF/MANIFEST.MF"), b"allowPivoting=true")
            root = ET.fromstring(archive.read("outputViewer0000000000_heading.xml"))
            self.assertEqual(root.attrib["creator"], "spssq")
            self.assertEqual(root.attrib["creator-version"], "27000100")
            self.assertEqual(
                root.findtext("tree:heading/tree:label", namespaces=NS), self.spec["title"]
            )
            texts = root.findall(".//text:text", NS)
            self.assertEqual([t.attrib["type"] for t in texts], ["title", "text"])
            self.assertIn(self.spec["text"], texts[1].findtext("h:html", namespaces=NS))
            element = root.find(".//table:table", NS)
            self.assertEqual(element.attrib["type"], "table")
            member = element.findtext("table:tableStructure/table:dataPath", namespaces=NS)
            self.assertTrue(member.endswith("_lightTableData.bin"))
            self.check_table(archive.read(member), element, table, [0, 2, 2])

    def test_native_header_spans_and_footnote_references(self):
        spec = json.loads((EXAMPLE.parent / "charts/grouped-table.json").read_text(encoding="utf-8"))
        table = spec["tables"][0]
        write_spv(spec, self.path)
        member = "00000000001_lightTableData.bin"
        result = read_table(self.path, member)
        self.assertEqual(result["rows"], ["一班", "二班", "一班", "合计"])
        self.assertEqual(result["columns"], ["人数", "通过率", "人数", "通过率", "备注"])
        self.assertEqual(result["values"], table["values"])
        self.assertEqual(result["numeric_formats"][3][1], "PCT40.1")
        self.assertEqual(
            result["dimensions"][0]["groups"],
            [
                dict(label="东区", start=0, stop=2),
                dict(label="西区", start=2, stop=3),
            ],
        )
        self.assertEqual(
            result["dimensions"][1]["groups"],
            [
                dict(label="初试", start=0, stop=2),
                dict(label="补考", start=2, stop=4),
            ],
        )
        notes = table["footnotes"]
        self.assertEqual(result["footnotes"], [notes[0], notes[1]["text"], notes[2]["text"]])

        # Match the IBM 27 regression table ValueMod, including the empty style block.
        def modifier(index):
            return b"1" + pack("<IHIIIII", 1, index, 0, 16, 10, 5, 0) + b"XXXX"

        with ZipFile(self.path) as archive:
            raw = archive.read(member)
        self.assertIn(table["title"].encode() + modifier(0), raw)
        self.assertIn("免补考".encode() + modifier(1), raw)
        self.assertIn(pack("<QB", 16, 1) + modifier(2), raw)

    def test_nested_and_noncontiguous_headers(self):
        rows = [["甲", "A", "1"], ["甲", "A", "2"], ["甲", "B"], "总计", ["甲", "C"]]
        table = dict(title="汇总", rows=rows, columns=["计数"], values=[[i] for i in range(5)])
        write_spv(dict(title="表", tables=[table]), self.path)
        result = read_table(self.path, "00000000001_lightTableData.bin")
        self.assertEqual(
            result["dimensions"][0]["groups"],
            [
                dict(label="A", start=0, stop=2),
                dict(label="甲", start=0, stop=3),
                dict(label="甲", start=4, stop=5),
            ],
        )
        self.assertEqual(result["values"], table["values"])

    def test_limits_apply_to_sparse_tables_and_encoded_members(self):
        table = dict(title="汇总", rows=["甲"], columns=["乙"], values=[[None]])
        for change in (
            dict(rows=["行"] * 1001, columns=["列"] * 1000, values=[[None] * 1000] * 1001),
            dict(rows=["行"] * 800, columns=["列"] * 1000, values=[[1] * 1000] * 800),
            dict(rows=[["分组", "行"]] * 100000, values=[[None]] * 100000),
            dict(values=[["数" * 2800000]]),
            dict(values=[["A" * 1000000]]),  # Repetition exceeds the reader's compression ratio.
        ):
            with self.subTest(fields=list(change)), self.assertRaisesRegex(ValueError, "上限|超限"):
                write_spv(dict(title="表", tables=[table | change]), self.path)
            self.assertFalse(self.path.exists())

    def test_invalid_paths_and_footnotes(self):
        table = dict(title="汇总", rows=["甲"], columns=["乙"], values=[[None]])
        for change in (
            dict(rows=[[]]),
            dict(columns=[["a", " "]]),
            dict(rows=[["a"] * 34]),
            dict(footnotes=[None]),
            dict(footnotes="注"),
            dict(footnotes=[" "]),
            dict(footnotes=[dict(row=1, column=1, text="空值")]),
            dict(footnotes=[dict(row=True, column=1, text="布尔")], values=[[1]]),
            dict(footnotes=[dict(row=1, column=2, text="越界")]),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                write_spv(dict(title="表", tables=[table | change]), self.path)
            self.assertFalse(self.path.exists())

    def test_mixed_example_and_chart(self):
        from spssq.light_table import read_table
        from spssq.spv import inspect_spv
        from spssq.spv_chart import read_bars

        spec = json.loads(EXAMPLE.with_name("mixed-table.json").read_text(encoding="utf-8"))
        spec["charts"] = [dict(title="实到人数", labels=["一班", "二班"], values=[21, 16])]
        table = spec["tables"][0]
        result = write_spv(spec, self.path)
        self.assertEqual(result["tables"][0]["cells"], 15)
        with ZipFile(self.path) as archive:
            root = ET.fromstring(archive.read("outputViewer0000000000_heading.xml"))
            element = root.find(".//table:table", NS)
            member = element.findtext(".//table:dataPath", namespaces=NS)
            self.check_table(
                archive.read(member), element, table, [0, 0, 0, 1, 0], percent_columns=(3,)
            )
        actual = read_table(self.path, member)
        self.assertEqual(actual["values"], table["values"])
        self.assertEqual(actual["cells"], 15)
        self.assertEqual(actual["numeric_formats"][0], [None, "F40.0", "F40.0", "PCT40.1", None])
        chart = next(i for i in inspect_spv(self.path)["items"] if i["kind"] == "chart")
        self.assertEqual(read_bars(self.path, chart["index"])["values"], [21, 16])

    def test_literal_strings_sparse_cells_and_scalar_percent(self):
        from spssq.light_table import read_table

        values = [["", " ", None, " 甲  乙 ", "0"], [0, "0%", -1.125, "<无>\n^1", "1.25"]]
        table = dict(
            title="原样保留",
            rows=["甲", "乙"],
            columns=list("abcde"),
            values=values,
            formats="percent",
            decimals=2,
        )
        empty = dict(table, values=[[None] * 5, [None] * 5])
        result = write_spv(dict(title="示例", tables=[table, empty]), self.path)
        self.assertEqual([t["cells"] for t in result["tables"]], [9, 0])
        with ZipFile(self.path) as archive:
            root = ET.fromstring(archive.read("outputViewer0000000000_heading.xml"))
            for el, expected in zip(root.findall(".//table:table", NS), (table, empty), strict=True):
                member = el.findtext(".//table:dataPath", namespaces=NS)
                self.check_table(archive.read(member), el, expected, [2] * 5, percent_columns=range(5))
                self.assertEqual(read_table(self.path, member)["values"], expected["values"])

    def test_report_round_trip(self):
        from spssq.light_table import read_table
        from spssq.spv import inspect_spv
        from spssq.spv_chart import read_bars

        spec = json.loads(
            (Path(__file__).resolve().parents[1] / "examples/report.json").read_text(encoding="utf-8")
        )
        spec["charts"] += [dict(title="新增", labels=["甲", "乙"], values=[0, 1.25])]
        result = write_spv(spec, self.path)
        self.assertEqual(result["chart_count"], 2)
        inv = inspect_spv(self.path)
        pivot, first, second = [item for item in inv["items"] if item["kind"] in ("chart", "pivot")]
        table = read_table(self.path, pivot["references"]["dataPath"])
        bars = read_bars(self.path, first["index"])
        self.assertEqual(bars["labels"], table["rows"][:-1])
        self.assertEqual(bars["values"], [r[0] for r in table["values"][:-1]])
        self.assertEqual(sum(bars["values"]), table["values"][-1][0])
        for amount, percent in table["values"]:
            self.assertAlmostEqual(percent, amount * 100 / sum(bars["values"]))
        self.assertEqual(read_bars(self.path, second["index"])["values"], [0, 1.25])

    def test_multiple_tables_and_special_text(self):
        title = "甲 & 乙 <测试> ]]>"
        table = dict(title=title, rows=["组&1"], columns=["得分"], values=[[-0.12567]])
        tables = [table, dict(table, decimals=0, values=[[0]])]
        result = write_spv(dict(title=title, tables=tables), self.path)
        self.assertEqual(result["table_count"], 2)
        with ZipFile(self.path) as archive:
            root = ET.fromstring(archive.read("outputViewer0000000000_heading.xml"))
            self.assertEqual(root.findtext("tree:heading/tree:label", namespaces=NS), title)
            self.assertEqual(len(root.findall(".//text:text", NS)), 1)
            self.assertIn("甲 &amp; 乙 &lt;测试&gt; ]]&gt;", root.findtext(".//h:html", namespaces=NS))
            elements = root.findall(".//table:table", NS)
            self.assertEqual(len({el.attrib["tableId"] for el in elements}), 2)
            for el, expected, digits in zip(elements, tables, ([2], [0]), strict=True):
                member = el.findtext(".//table:dataPath", namespaces=NS)
                self.check_table(archive.read(member), el, expected, digits)

    def test_invalid_specs(self):
        table = self.spec["tables"][0]
        invalid = [
            None,
            {},
            dict(self.spec, title=" "),
            dict(self.spec, text="\x00"),
            dict(self.spec, tables=[]),
            dict(self.spec, extra=True),
        ]
        for change in (
            dict(title="\ud800"),
            dict(rows=[]),
            dict(columns="列"),
            dict(rows=[1, "甲"]),
            dict(values=[[1, 2, 3]]),
            dict(values=[[1], [2]]),
            dict(decimals=[1]),
            dict(decimals=True),
            dict(decimals=-1),
            dict(decimals=17),
            dict(formats=["percent"]),
            dict(formats=["number", "percent", None]),
            dict(formats=["number", "percent", {}]),
            dict(formats="pct"),
            dict(formats=True),
            dict(typo=1),
        ):
            invalid.append(dict(self.spec, tables=[table, dict(table, **change)]))
        for value in (
            "a\x00b",
            "\udfff",
            {},
            [],
            True,
            float("inf"),
            float("nan"),
            -sys.float_info.max,
            10**400,
            2**53 + 1,
        ):
            invalid.append(dict(self.spec, tables=[dict(table, values=[[1, value, 3], [4, 5, 6]])]))
        for spec in invalid:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                write_spv(spec, self.path)
            self.assertFalse(self.path.exists())
        with self.assertRaises(ValueError):
            write_spv(self.spec, self.path.with_suffix(".zip"))

    def test_exclusive_create(self):
        self.path.parent.mkdir()
        self.path.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            write_spv(self.spec, self.path)
        self.assertEqual(self.path.read_bytes(), b"existing")

    def test_write_failure_removes_partial_output(self):
        with (
            patch.object(ZipFile, "writestr", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            write_spv(self.spec, self.path)
        self.assertFalse(self.path.exists())
