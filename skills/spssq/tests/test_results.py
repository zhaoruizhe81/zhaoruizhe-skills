import json
import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spssq.errors import AppError
from spssq.report import finish_pdf, headers_present
from spssq.results import _check_text, parse, snapshot, verify_pdf

META = {"rows": 6, "variables": [{"name": "group", "label": "分组"}, {"name": "id", "label": None}]}
EXPECTED = {"group": {"valid": 5, "missing": 1, "counts": [2, 3]}}
ROOT = {"kind": "root", "index": 0}
TABLE = {
    "index": 4,
    "procedure": "FREQUENCIES",
    "kind": "pivot",
    "subtype": "Frequencies",
    "label": "Frequency Table",
    "title": "group",
    "column_labels": [["Frequency", "Percent", "Valid Percent", "Cumulative Percent"]],
    "row_labels": [["Valid", "1"], ["", "2"], ["", "Total"], ["Missing", "System"], ["Total", ""]],
    "cells": [
        ["2", "33.3", "40.0", "40.0"],
        ["3", "50.0", "60.0", "100.0"],
        ["5", "83.3", "100.0", ""],
        ["1", "16.7", "", ""],
        ["6", "100.0", "", ""],
    ],
}

SPSS27 = [
    ROOT,
    {"index": 1, "kind": "head"},
    {"index": 2, "kind": "title"},
    {"index": 3, "kind": "note"},
    {
        "index": 4,
        "kind": "pivot",
        "procedure": "Frequencies",
        "subtype": "Statistics",
        "title": "统计",
        "column_labels": [],
        "row_labels": [["统计", "个案数", "有效"], ["统计", "个案数", "缺失"]],
        "cells": [["5"], ["1"]],
    },
    {
        "index": 5,
        "kind": "pivot",
        "procedure": "Frequencies",
        "subtype": "Frequencies",
        "title": "group",
        "label": "group",
        "column_labels": [["统计"] * 4, ["频率", "百分比", "有效百分比", "累积百分比"]],
        "row_labels": [
            ["group", "有效", "1"],
            ["group", "有效", "2"],
            ["group", "有效", "总计"],
            ["group", "缺失", "系统"],
            ["group", "", "总计"],
        ],
        "cells": TABLE["cells"],
    },
]
TEXT27 = (
    "groupgroupgroup\n \n5\n1\ngroupgroup\ngroup\n \n 1\n2\n \n2 33.3 40.0 40.0\n"
    "3 50.0 60.0 100.0\n5 83.3 100.0\n1 16.7\n6 100.0\n  1"
)
ARCHIVE = Path(__file__).resolve().parents[1] / "runs/acceptance/20261229-183627-7a55d1cd1774"
MAC_FONT = Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")


class SnapshotTests(unittest.TestCase):
    def test_preserves_all_items_without_claiming_verification(self):
        items = [
            *deepcopy(SPSS27),
            {"index": 6, "kind": "pivot", "subtype": "Percentiles", "cells": [[" 1,00% ", ""]]},
            {"index": 7, "kind": "chart", "label": "图表", "extra": {"unknown": None}},
            {"index": 8, "kind": "warning", "text": "注意\n不可忽略"},
            {"index": 9, "kind": "log", "text": "  LOG  "},
        ]
        original = deepcopy(items)
        captured = snapshot(items)
        self.assertEqual(items, original)
        items[5]["row_labels"][0][-1] = "changed"
        self.assertIs(captured["validated"], False)
        self.assertEqual(json.loads(json.dumps(captured, allow_nan=False))["items"], original)
        self.assertEqual(snapshot([]), {"items": [], "validated": False})
        with self.assertRaises(AppError):
            parse(original, EXPECTED, META)

    def test_rejects_lossy_or_invalid_json(self):
        for bad in (float("inf"), float("nan"), object(), {1: "x"}):
            with self.subTest(bad=bad), self.assertRaises(AppError) as error:
                snapshot([{"value": bad}])
            self.assertEqual(error.exception.code, 5)


class ParseTests(unittest.TestCase):
    def test_active_dataset_caption_must_match_bound_document(self):
        doc = dict(dataset="数据集14", path=r"C:\数据\练习 01.sav")
        item = dict(
            kind="text",
            index=4,
            procedure="Frequencies",
            label="活动数据集",
            text=f"[数据集14] {doc['path']}",
        )
        items = [*SPSS27[:4], item, dict(SPSS27[4], index=5), dict(SPSS27[5], index=6)]
        self.assertEqual(parse(items, EXPECTED, META, document=doc)["group"]["valid"], 5)
        for bad in [dict(doc, dataset="数据集1"), dict(doc, path="other.sav"), None]:
            with self.assertRaises(AppError):
                parse(items, EXPECTED, META, document=bad)
        with self.assertRaises(AppError):
            parse([ROOT, TABLE], EXPECTED, META, document=doc)

    def test_spss27_chinese_pivot(self):
        reference = deepcopy(EXPECTED)
        reference["group"]["categories"] = [{"label": "1", "count": 2}, {"label": "2", "count": 3}]
        group = parse(SPSS27, reference, META)["group"]
        self.assertEqual((group["index"], group["valid"], group["missing"]), (5, 5, 1))
        self.assertEqual(group["raw"]["row_labels"], SPSS27[5]["row_labels"])
        for index, field, row, replacement in [
            (4, "cells", 0, ["4"]),
            (5, "row_labels", 0, ["id", "有效", "1"]),
            (5, "row_labels", 4, ["group", "", "系统"]),
            (5, "cells", 4, ["5", "100.0", "", ""]),
        ]:
            items = deepcopy(SPSS27)
            items[index][field][row] = replacement
            self.invalid(*items[1:], expected=reference)
        items = deepcopy(SPSS27)
        labels = items[5]["row_labels"]
        labels[0], labels[1] = labels[1], labels[0]
        self.invalid(*items[1:], expected=reference)
        labels[0][-1], labels[1][-1] = "1.00", "2.00"
        self.assertEqual(parse(items, reference, META)["group"]["categories"][0]["label"], "1.00")

    def invalid(self, *items, expected=EXPECTED, metadata=META):
        with self.assertRaises(AppError) as error:
            parse([ROOT, *items], expected, metadata)
        self.assertEqual(error.exception.code, 5)

    def test_frequency_only_and_raw_display(self):
        summary = dict(
            TABLE,
            index=3,
            subtype="Statistics",
            title="Statistics",
            cells=[["5"], ["1"]],
            row_labels=[["N", "Valid"], ["", "Missing"]],
            column_labels=[["group"]],
        )
        self.invalid(summary)
        result = parse([ROOT, {"kind": "log", "index": 1}, summary, TABLE], EXPECTED, META)["group"]
        self.assertEqual((result["index"], result["valid"], result["missing"]), (4, 5, 1))
        self.assertEqual(
            result["categories"],
            [
                {"label": "1", "count": 2, "percent": 33.3, "valid_percent": 40.0},
                {"label": "2", "count": 3, "percent": 50.0, "valid_percent": 60.0},
            ],
        )
        self.assertEqual(result["raw"]["cells"], TABLE["cells"])
        summary["cells"][0][0] = "4"
        self.invalid(summary, TABLE)

    def test_chinese_and_precision(self):
        table = deepcopy(TABLE)
        table.update(
            title="分组",
            column_labels=[["频率", "百分比", "有效\n百分比", "累积百分比"]],
            row_labels=[
                ["有效", "1"],
                ["有效", "2"],
                ["有效", "总计"],
                ["缺失", "系统"],
                ["总计", ""],
            ],
        )
        table["cells"][0][1] = "33,33%"
        result = parse([ROOT, table], EXPECTED, META)["group"]
        self.assertEqual(result["categories"][0]["percent"], 33.33)
        table["cells"][0][1] = "33.30"
        self.invalid(table)

    def test_reject_warning_error_and_extra_tables(self):
        for extra in (
            {"kind": "warning", "index": 5},
            {"kind": "error", "index": 5},
            {"kind": "log", "index": 5, "text": ">Error # 123"},
            dict(TABLE, index=5),
            dict(TABLE, index=5, title="id"),
            dict(TABLE, index=5, subtype="Warnings"),
            dict(TABLE, index=5, procedure="MEANS"),
            dict(TABLE, index=5, subtype="Notes"),
            {"kind": "head", "index": 5, "procedure": "Frequencies"},
            {"kind": "log", "index": 5, "text": "MEANS x"},
        ):
            with self.subTest(extra=extra):
                self.invalid(TABLE, extra)

    def test_reject_foreign_output_before_tables(self):
        for kind in ("unknown", "chart", "model", "treemodel", "generic", "text", "pagetitle"):
            with self.subTest(kind=kind):
                self.invalid({"index": 1, "kind": kind, "procedure": "Frequencies"}, *SPSS27[4:])
        for change in ({"procedure": "MEANS"}, {"label": "Regression"}, {"subtype": "Chart"}):
            self.invalid(dict(SPSS27[1], **change), *SPSS27[2:])
        self.invalid({"index": 1, "kind": "log", "text": "unrelated"}, *SPSS27[4:])
        self.invalid(*SPSS27[1:4], SPSS27[5])

    def test_summary_requires_both_rows_and_unique_columns(self):
        summary = SPSS27[4]
        self.invalid(dict(summary, label="unknown"), SPSS27[5])
        for labels, cells in (
            ([], []),
            ([["Valid"]], [["5"]]),
            ([["Valid"], ["Valid"]], [["5"], ["5"]]),
            ([["Valid"], ["Missing"], ["Mean"]], [["5"], ["1"], ["2"]]),
            ([["Valid"], ["Missing"]], [["5"], []]),
        ):
            with self.subTest(labels=labels):
                self.invalid(dict(summary, row_labels=labels, cells=cells), SPSS27[5])
        wanted = {**EXPECTED, "id": EXPECTED["group"]}
        tables = [SPSS27[5], dict(TABLE, title="id", index=6)]
        summary = dict(summary, cells=[["5", "5"], ["1", "1"]], column_labels=[["group", "id"]])
        self.assertEqual(set(parse([ROOT, summary, *tables], wanted, META)), set(wanted))
        for headers in (["group", "分组"], ["group", "group"], ["group", "unknown"], ["id", "group"]):
            self.invalid(dict(summary, column_labels=[headers]), *tables, expected=wanted)
        self.invalid(summary, dict(tables[1], index=5), dict(tables[0], index=6), expected=wanted)
        self.invalid(
            dict(summary, row_labels=summary["row_labels"][::-1], cells=summary["cells"][::-1]),
            *tables,
            expected=wanted,
        )
        meta = deepcopy(META)
        meta["variables"][1]["label"] = "分组"
        self.invalid(dict(SPSS27[4], column_labels=[["分组"]]), SPSS27[5], metadata=meta)

    def test_hidden_parent_invalidates_visible_pivots_but_notes_can_be_hidden(self):
        items = deepcopy(SPSS27)
        items[3]["visible"] = False
        items[4]["visible"] = items[5]["visible"] = True
        self.assertTrue(parse(items, EXPECTED, META))
        for index in (0, 1):
            with patch.dict(items[index], visible=False), self.assertRaisesRegex(AppError, "隐藏"):
                parse(items, EXPECTED, META)

    def test_exact_unambiguous_variable(self):
        self.invalid(dict(TABLE, title="group2"))
        self.invalid(dict(TABLE, title="group2", label="group"))
        self.invalid(dict(TABLE, title="group", label="group2"))
        self.invalid(dict(TABLE, title="分组", label="[other] 分组"))
        self.invalid(dict(TABLE, label="id"))
        for label in ("", None, "频率表", "[group] 分组", "分组 [group]"):
            self.assertIn("group", parse([ROOT, dict(TABLE, label=label)], EXPECTED, META))
        meta = deepcopy(META)
        meta["variables"][1]["label"] = "分组"
        self.invalid(dict(TABLE, title="分组"), metadata=meta)
        self.assertIn("group", parse([ROOT, dict(TABLE, label="分组")], EXPECTED, meta))

    def test_temporal_formats_only_block_validation_for_requested_variables(self):
        meta = deepcopy(META)
        meta["variables"][1]["format"] = "DATE11"
        meta["variables"][0]["format"] = "F8.2"
        self.assertIn("group", parse([ROOT, TABLE], EXPECTED, meta))
        formats = (
            "DATE11 adate10 EDATE10 JDATE7 SDATE10 DATETIME20 YMDHMS19 "
            "TIME8 DTIME11.2 MTIME5 WKDAY9 MONTH9 MOYR8 QYR8 WKYR10"
        )
        for fmt in formats.split():
            meta["variables"][0]["format"] = fmt
            with self.subTest(fmt=fmt), self.assertRaisesRegex(AppError, "日期或时间") as error:
                parse([ROOT, TABLE], EXPECTED, meta)
            self.assertEqual(error.exception.code, 5)

    def test_counts_totals_missing_and_percentages(self):
        for i, j, wrong in [
            (0, 0, "2.5"),
            (0, 1, "33.4"),
            (1, 2, "60.1"),
            (0, 3, "41"),
            (0, 3, ""),
            (2, 0, "4"),
            (3, 0, "2"),
            (3, 1, "16.6"),
            (4, 0, "7"),
            (1, 1, "nan"),
        ]:
            with self.subTest(cell=(i, j), wrong=wrong):
                table = deepcopy(TABLE)
                table["cells"][i][j] = wrong
                self.invalid(table)
        self.invalid(dict(TABLE, cells=TABLE["cells"][:-1], row_labels=TABLE["row_labels"][:-1]))
        self.invalid(
            dict(
                TABLE,
                column_labels=[["Percent", "Frequency", "Valid Percent", "Cumulative Percent"]],
            )
        )
        self.invalid(TABLE, expected={"group": {"valid": 5, "missing": 1, "counts": [1, 4]}})

    def test_duplicates_and_wrong_category_assignment(self):
        table = deepcopy(TABLE)
        table["row_labels"][1][1] = "1"
        self.invalid(table)
        reference = deepcopy(EXPECTED)
        reference["group"]["categories"] = [{"label": "1", "count": 3}, {"label": "2", "count": 2}]
        self.invalid(TABLE, expected=reference)

    def test_string_and_value_labels_are_literal_including_blank_and_total(self):
        for first, second in (("", "总计"), ("Total", ""), ("1", "1.0"), (" A", "a"), ("男", "女")):
            with self.subTest(labels=(first, second)):
                ref = deepcopy(EXPECTED)
                ref["group"]["categories"] = [
                    {"label": first, "count": 2, "literal": True},
                    {"label": second, "count": 3, "literal": True},
                ]
                table = deepcopy(TABLE)
                labels = table["row_labels"]
                labels[0][1], labels[1][1] = first, second
                result = parse([ROOT, table], ref, META)["group"]
                self.assertEqual([c["label"] for c in result["categories"]], [first, second])
                labels[0][1], labels[1][1] = second, first
                self.invalid(table, expected=ref)
                labels[0][1], labels[1][1] = first, second + ".0"
                self.invalid(table, expected=ref)

    def test_decimal_equivalence_never_rounds_or_reassigns_labels(self):
        ref = deepcopy(EXPECTED)
        ref["group"]["categories"] = [{"label": "-0.5", "count": 2}, {"label": "2.25", "count": 3}]
        table = deepcopy(TABLE)
        labels = table["row_labels"]
        labels[0][1], labels[1][1] = "-,50", "2.2500"
        self.assertTrue(parse([ROOT, table], ref, META))
        for first, second in (("-0.50000000000000001", "2.25"), ("2.25", "-.5"), ("-.5", "2.3")):
            labels[0][1], labels[1][1] = first, second
            self.invalid(table, expected=ref)
        labels[0][1], labels[1][1] = "-.5", "2.25"
        labels[3][1] = "999"
        self.invalid(table, expected=ref)

    def test_blank_padding_and_ambiguous_numeric_label(self):
        table = deepcopy(TABLE)
        table["row_labels"][1][1] = "   "
        ref = deepcopy(EXPECTED)
        ref["group"]["categories"] = [
            {"label": "1", "count": 2},
            {"label": "", "count": 3, "literal": True},
        ]
        self.assertEqual(parse([ROOT, table], ref, META)["group"]["categories"][1]["label"], "")
        table["row_labels"][1][1] = "1.00"
        ref["group"]["categories"][1]["label"] = "1.00"
        self.invalid(table, expected=ref)

    def test_multiple_tables_and_no_missing(self):
        other = dict(
            TABLE,
            index=5,
            title="id",
            row_labels=[["Valid", "A"], ["", "Total"]],
            cells=[["6", "100.0", "100.0", "100.0"], ["6", "100.0", "100.0", ""]],
        )
        wanted = {**EXPECTED, "ID": {"valid": 6, "missing": 0, "counts": [6]}}
        self.invalid(TABLE, expected=wanted)
        self.assertEqual(parse([ROOT, TABLE, other], wanted, META)["ID"]["missing"], 0)

    def test_all_missing(self):
        table = dict(
            TABLE,
            column_labels=[["Frequency", "Percent"]],
            row_labels=[["Missing", "System"], ["Total", ""]],
            cells=[["6", "100.0"], ["6", "100.0"]],
        )
        wanted = {"group": {"valid": 0, "missing": 6, "counts": []}}
        self.assertEqual(parse([ROOT, table], wanted, META)["group"]["categories"], [])

    def test_missing_subtotal(self):
        table = dict(
            TABLE,
            row_labels=[
                ["Valid", "A"],
                ["", "Total"],
                ["Missing", "99"],
                ["", "System"],
                ["", "Total"],
                ["Total", ""],
            ],
            cells=[
                ["3", "50", "100", "100"],
                ["3", "50", "100", ""],
                ["2", "33.3", "", ""],
                ["1", "16.7", "", ""],
                ["3", "50", "", ""],
                ["6", "100", "", ""],
            ],
        )
        wanted = {"group": {"valid": 3, "missing": 3, "counts": [3]}}
        self.assertEqual(parse([ROOT, table], wanted, META)["group"]["missing"], 3)
        wanted["group"].update(
            categories=[{"label": "A", "count": 3, "literal": True}],
            missing_categories=[{"label": "Total", "count": 2, "literal": True}],
        )
        self.invalid(table, expected=wanted)
        table["row_labels"][2][1] = "Total"
        self.assertEqual(parse([ROOT, table], wanted, META)["group"]["missing"], 3)
        table["row_labels"][3][1] = "Total"
        self.invalid(table, expected=wanted)


PDF_TEXT = """Statistics
group
N Valid 5
Missing 1
group
Frequency Percent Valid Percent Cumulative Percent
Valid 1 2 33.3 40.0 40.0
2 3 50.0 60.0 100.0
Total 5 83.3 100.0
Missing System 1 16.7
Total 6 100.0"""

REPORT_TEXT = """SPSS / 频数分布 q1
group
有效个案 5 缺失个案 1
状态 类别 频率 百分比 有效百分比 累积百分比
有效 1 2 33.3 40.0 40.0
有效 2 3 50.0 60.0 100.0
有效 总计 5 83.3 100.0
缺失 系统 1 16.7
总计 6 100.0
数据来自 IBM SPSS Statistics 查看器，按原表显示精度排版。 1"""


@unittest.skipUnless(find_spec("pypdf"), "PDF tests need pypdf")
class PdfTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "测试.pdf"
        self.results = parse([ROOT, TABLE], EXPECTED, META)

    def write(self, text):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        writer = PdfWriter()
        page = writer.add_blank_page(600, 800)
        font = DictionaryObject(
            {
                NameObject(k): NameObject(v)
                for k, v in {
                    "/Type": "/Font",
                    "/Subtype": "/Type1",
                    "/BaseFont": "/Helvetica",
                }.items()
            }
        )
        page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
        stream = DecodedStreamObject()
        commands = " ".join(f"({line}) Tj T*" for line in text.splitlines())
        stream.set_data(f"BT /F1 12 Tf 30 700 Td 20 TL {commands} ET".encode("ascii"))
        page.replace_contents(stream)
        writer.write(str(self.path))

    def test_pdf(self):
        self.write(PDF_TEXT)
        self.assertEqual(verify_pdf(self.path, self.results, META), 1)

    def test_native_pdf_retained_if_valid(self):
        self.write(PDF_TEXT)
        original = self.path.read_bytes()
        target = self.path.with_name("output.pdf")
        self.assertEqual(finish_pdf(self.path, target, "q1", self.results, META), (1, "SPSS"))
        self.assertEqual(target.read_bytes(), original)

    def test_native_pdf_cannot_prove_whitespace_sensitive_labels(self):
        for first, second in ((" A", "A"), ("A ", "A"), ("A  B", "A B"), ("A", "")):
            table = deepcopy(TABLE)
            table["row_labels"][0][-1], table["row_labels"][1][-1] = first, second
            parsed = parse([ROOT, table], EXPECTED, META)
            text = PDF_TEXT.replace("Valid 1 2", f"Valid {second} 2").replace("\n2 3", f"\n{first} 3")
            with self.subTest(first=first, second=second), self.assertRaises(AppError):
                _check_text(text, parsed, META)
        # Column-first extraction discards the blank label and loses its row position.
        column_first = PDF_TEXT.split("\nValid 1")[0] + (
            "\nValid A\nTotal\nMissing System\nTotal\n2 33.3 40.0 40.0\n"
            "3 50.0 60.0 100.0\n5 83.3 100.0\n1 16.7\n6 100.0"
        )
        with self.assertRaises(AppError):
            _check_text(column_first, parsed, META)

    @unittest.skipUnless(MAC_FONT.is_file() and find_spec("reportlab"), "需要本地中文测试字体")
    def test_repair_distinguishes_whitespace_and_literal_escape_text(self):
        from pypdf import PdfReader

        fonts = self.path.parent / "Fonts"
        fonts.mkdir()
        (fonts / "simhei.ttf").symlink_to(MAC_FONT)
        table = deepcopy(TABLE)
        labels = table["row_labels"]
        labels[0][-1], labels[1][-1] = " A", r'"\u0020A"'
        parsed = parse([ROOT, table], EXPECTED, META)
        self.write(PDF_TEXT.replace("Valid 1 2", "Valid A 2").replace("\n2 3", '\n"\\\\u0020A" 3'))
        self.assertTrue(headers_present(self.path, parsed))
        target = self.path.with_name("output.pdf")
        with patch.dict("os.environ", WINDIR=str(self.path.parent)):
            pages, method = finish_pdf(self.path, target, "q1", parsed, META)
        self.assertEqual((pages, method), (1, "Viewer + embedded Chinese font"))
        self.assertEqual(verify_pdf(target, parsed, META, question="q1"), 1)
        text = PdfReader(target).pages[0].extract_text()
        self.assertIn(r'"\u0020A"', text)
        self.assertIn(r'"\"\\u0020A\""', text)
        with self.assertRaises(AppError):
            _check_text(text.replace(r'"\u0020A"', "A"), parsed, META, "q1")
        self.assertEqual(labels[0][-1], " A")

    def test_detect_missing_chinese_headings(self):
        self.write(TEXT27)
        self.assertFalse(headers_present(self.path, parse(SPSS27, EXPECTED, META)))

    @unittest.skipUnless(sys.platform == "win32", "需要 Windows 中文字体")
    def test_chinese_pdf_repair(self):
        self.write(TEXT27)
        target = self.path.with_name("output.pdf")
        table = parse(SPSS27, EXPECTED, META)
        pages, method = finish_pdf(self.path, target, "q1", table, META)
        self.assertEqual(pages, 1)
        self.assertIn("embedded", method)
        self.assertTrue(headers_present(target, table))
        self.assertTrue(self.path.exists())

    @unittest.skipUnless(MAC_FONT.is_file() and find_spec("reportlab"), "需要本地中文测试字体")
    def test_repaired_pdf_continuation_and_blank_category(self):
        from pypdf import PdfReader

        fonts = self.path.parent / "Fonts"
        fonts.mkdir()
        (fonts / "simhei.ttf").symlink_to(MAC_FONT)
        items = deepcopy(SPSS27)
        items[4]["cells"] = [["20"], ["1"]]
        labels = ["", "总计", *map(str, range(3, 21))]
        items[5]["row_labels"] = [["group", "有效", label] for label in labels] + items[5][
            "row_labels"
        ][2:]
        items[5]["cells"] = [["1", "4.8", "5.0", f"{5 * i}.0"] for i in range(1, 21)] + [
            ["20", "95.2", "100.0", ""],
            ["1", "4.8", "", ""],
            ["21", "100.0", "", ""],
        ]
        meta = dict(META, rows=21)
        ref = {"group": {"valid": 20, "missing": 1, "counts": [1] * 20}}
        parsed = parse(items, ref, meta)
        self.write(TEXT27)
        target = self.path.with_name("output.pdf")
        with patch.dict("os.environ", WINDIR=str(self.path.parent)):
            pages, method = finish_pdf(self.path, target, "q1", parsed, meta)
        self.assertEqual((pages, method), (2, "Viewer + embedded Chinese font"))
        self.assertTrue(self.path.exists())
        text = "\f".join(page.extract_text() for page in PdfReader(target).pages)
        _check_text(text, parsed, meta)
        self.assertIn('""', text)
        for wrong in (
            text.replace('""', ""),
            text.replace("系统", "99"),
            text.replace("续表", ""),
            text.split("\f")[0],
        ):
            with self.assertRaises(AppError):
                _check_text(wrong, parsed, meta)

    def test_spss27_pdf_label_column_before_cells(self):
        column_first = PDF_TEXT.split("\nValid 1")[0] + (
            "\nValid 1\n2\nTotal\nMissing System\nTotal\n2 33.3 40.0 40.0\n"
            "3 50.0 60.0 100.0\n5 83.3 100.0\n1 16.7\n6 100.0"
        )
        self.write(column_first)
        self.assertEqual(verify_pdf(self.path, self.results, META), 1)
        for text in (
            TEXT27,
            column_first.replace(" 1\n2\n", " 2\n1\n"),
            column_first.replace("33.3", "33.4"),
            column_first.replace("6 100.0", "5 100.0"),
            column_first.replace("group", "group2"),
            column_first.replace("Missing System", "Missing 99"),
            column_first.replace("N Valid 5", "N Valid 7"),
            column_first.replace("60.0 100.0", "60.0 99.0"),
        ):
            self.write(text)
            with self.assertRaises(AppError) as error:
                verify_pdf(self.path, self.results, META)
            self.assertEqual(error.exception.code, 5)

    def test_report_requires_every_field(self):
        parsed = parse(SPSS27, EXPECTED, META)
        _check_text(REPORT_TEXT, parsed, META, "q1")
        for field in (
            "q1",
            "group",
            "有效个案 5",
            "缺失个案 1",
            "百分比 ",
            "累积百分比",
            "有效 1",
            "33.3",
            "40.0 40.0",
            "60.0 100.0",
            "有效 总计",
            "系统",
            "总计 6",
            "16.7",
            "排版。 1",
        ):
            with self.subTest(field=field), self.assertRaises(AppError):
                _check_text(REPORT_TEXT.replace(field, field + "9", 1), parsed, META, "q1")
        with self.assertRaises(AppError):
            _check_text(REPORT_TEXT + "\f" + REPORT_TEXT, parsed, META)

    @unittest.skipUnless(ARCHIVE.is_dir() and find_spec("pyreadstat"), "需要本地 SPSS 27 验收归档")
    def test_archived_spss27_run(self):
        from spssq.data import describe, expected

        sav = ARCHIVE / "work/input_7a55d1cd1774.sav"
        meta = describe(sav)
        items = json.loads((ARCHIVE / "items.json").read_text(encoding="utf-8"))
        parsed = parse(items, expected(sav, ["group"], categories=True), meta)
        self.assertEqual(
            parsed, json.loads((ARCHIVE / "results.json").read_text(encoding="utf-8"))["q1"]
        )
        self.assertEqual(verify_pdf(ARCHIVE / "output.pdf", parsed, meta, question="q1"), 1)
        self.assertFalse(headers_present(ARCHIVE / "work/native.pdf", parsed))
        with self.assertRaises(AppError):
            verify_pdf(ARCHIVE / "work/native.pdf", parsed, meta)

    def test_invalid_pdf(self):
        for text in (
            None,
            "",
            PDF_TEXT.replace("group", "group2"),
            PDF_TEXT.replace("33.3", "133.3"),
            PDF_TEXT.replace("40.0", "41.0"),
            PDF_TEXT.replace("40.0 40.0", "40.0 41.0"),
            PDF_TEXT.replace("60.0 100.0", "60.0"),
            PDF_TEXT.replace("Valid 5", "Valid 6"),
            PDF_TEXT.replace("Missing 1\n", ""),
            PDF_TEXT.replace("Missing System", "Missing 99"),
            PDF_TEXT.replace("Total 5", "Other 5"),
            PDF_TEXT.replace("Cumulative Percent", "Other Percent"),
            PDF_TEXT + "\nOther 6 100.0",
            PDF_TEXT.replace("group", "group\nid"),
        ):
            with self.subTest(text=text):
                if text is None:
                    self.path.write_bytes(b"invalid")
                else:
                    self.write(text)
                with self.assertRaises(AppError) as error:
                    verify_pdf(self.path, self.results, META)
                self.assertEqual(error.exception.code, 5)
