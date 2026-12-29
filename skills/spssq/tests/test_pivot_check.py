import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from xml.etree.ElementTree import fromstring

from spssq import oxml
from spssq.cli import parser
from spssq.errors import AppError
from spssq.light_table import read_table
from spssq.pivot_check import _compare_table, compare_tables, verify_analysis
from spssq.spv import inspect_spv

RUNS = Path(__file__).resolve().parents[1] / "runs"


class NativeComparison(unittest.TestCase):
    @unittest.skipUnless(find_spec("pyreadstat"), "需要 pyreadstat 读取示例 SAV")
    def test_stat05(self):
        root = RUNS / "stat05"
        for name, action, tables, cells in [
            ("desc", "descriptives", 1, 11),
            ("reg-en", "regression", 4, 26),
            ("reg-zh", "regression", 4, 26),
            ("cross-en", "crosstabs", 2, 78),
            ("crosstabs", "crosstabs", 2, 78),
        ]:
            with self.subTest(name=name):
                folder = root / name
                if not folder.is_dir():
                    self.skipTest(f"未保留本地样例 {name}")
                args = SimpleNamespace(
                    action=action,
                    file=folder / "output.xml",
                    sav=folder / "input.sav",
                    spv=folder / "output.spv",
                    variables=["id", "group"],
                    dependent="id",
                    predictor="group",
                    row="group",
                    column="id",
                )
                report = verify_analysis(args)
                self.assertTrue(report["validated"] and report["spv_tables_verified"])
                self.assertEqual(report["spv_checked"], dict(tables=tables, cells=cells))

    def test_stat06_bilingual(self):
        for run in ("stat06", "stat06-zh"):
            for name, procedure, tables, cells in [
                ("anova", "oneway", 1, 10),
                ("chi-square", "crosstabs", 3, 28),
                ("correlations", "correlations", 1, 66),
                ("factor", "factor analysis", 6, 74),
                ("independent-t", "t-test", 3, 36),
                ("one-sample-t", "t-test", 3, 18),
                ("paired-t", "t-test", 4, 27),
                ("pearson", "correlations", 1, 10),
                ("regression", "regression", 4, 31),
                ("reliability", "reliability", 4, 75),
            ]:
                with self.subTest(run=run, name=name):
                    folder = RUNS / run / name
                    if not folder.is_dir():
                        self.skipTest(f"未保留本地样例 {run}/{name}")
                    result = compare_tables(folder / "output.xml", folder / "output.spv", procedure)
                    self.assertEqual(result, dict(tables=tables, cells=cells))

    def native_table(self, name, subtype):
        folder = RUNS / "stat06" / name
        if not folder.is_dir():
            self.skipTest(f"未保留本地样例 {name}")
        spv = folder / "output.spv"
        root = oxml._read(folder / "output.xml")
        node = next(t for t in root.iter("pivotTable") if t.get("subType") == subtype)
        item = next(i for i in inspect_spv(spv)["items"] if i["subtype"] == subtype)
        return node, read_table(spv, item["references"]["dataPath"])

    def test_stat06_wrong_layer_group_and_unnamed_axis(self):
        node, table = self.native_table("anova", "ANOVA")
        layer = next(d for d in table["dimensions"] if d["axis"] == "layer")
        for labels in (["other"], ["score", "other"]):
            layer["labels"] = labels
            with self.assertRaisesRegex(AppError, "单层"):
                _compare_table(node, table)
        node, table = self.native_table("paired-t", "Paired Samples Effect Sizes")
        row = next(d for d in table["dimensions"] if d["axis"] == "row")
        row["groups"].reverse()
        with self.assertRaisesRegex(AppError, "行分组"):
            _compare_table(node, table)
        node, table = self.native_table("factor", "KMO and Bartlett Test")
        table["columns"] = ["unexpected"]
        with self.assertRaisesRegex(AppError, "空轴"):
            _compare_table(node, table)

    def test_stat06_wrong_footnote_or_dormant_value(self):
        node, table = self.native_table("pearson", "Correlations")
        next(node.iter("note")).set("text", "Wrong significance level")
        with self.assertRaisesRegex(AppError, "脚注"):
            _compare_table(node, table)
        node, table = self.native_table("chi-square", "Chi Square Tests")
        original = table["footnotes"][0]
        for old, new in [("0 cells", "1 cells"), ("(0)", "(1)"), ("is 9.", "is 8.")]:
            with self.subTest(old=old), self.assertRaisesRegex(AppError, "脚注"):
                _compare_table(node, dict(table, footnotes=[original.replace(old, new)]))
        table["values"][1][1] = 0
        with self.assertRaisesRegex(AppError, "第 2 行第 2 列"):
            _compare_table(node, table)


class TableComparison(unittest.TestCase):
    def setUp(self):
        self.node = fromstring("""<pivotTable text="系数" subType="Coefficients">
        <dimension axis="row" text="模型"><category text="1"><dimension axis="row" text="变量">
          <category text="(常量)"><dimension axis="column" text="统计"><group text="系数">
            <category text="B"><cell number="-1" decimals="3"/></category></group>
            <category text="t"><cell number="-0.71713716560064" decimals="3"/></category>
          </dimension></category>
          <category text="x"><dimension axis="column" text="统计">
            <group text="系数"><category text="B"><cell number="2.5" decimals="3"/></category></group>
            <group text="标准化系数"><category text="Beta"><cell number="0.86602540378444" decimals="3"/></category></group>
            <category text="t"><cell number="3" decimals="3"/></category>
          </dimension></category>
        </dimension></category></dimension></pivotTable>""")
        self.table = dict(
            title="系数",
            subtype="Coefficients",
            rows=["(常量)", "x"],
            numeric_formats=[["G40.3", None, "F40.3", None], ["G40.3", "F40.3", "F40.3", None]],
            row_paths=[["1", "(常量)"], ["1", "x"]],
            columns=["B", "Beta", "t", "未选"],
            dimensions=[
                dict(axis="row", name="变量", labels=["(常量)", "x"], groups=[]),
                dict(axis="row", name="模型", labels=["1"], groups=[]),
                dict(
                    axis="column",
                    name="统计",
                    labels=["B", "Beta", "t", "未选"],
                    groups=[
                        dict(label="系数", start=0, stop=1),
                        dict(label="标准化系数", start=1, stop=2),
                    ],
                ),
            ],
            values=[[-1, None, -0.7171371656006361, None], [2.5, 0.8660254037844386, 3, None]],
        )

    def test_matches_coordinates_not_position_in_sparse_row(self):
        self.assertEqual(_compare_table(self.node, self.table), 5)

    def test_wrong_group_name_span_or_precision(self):
        for change in [dict(label="标准化系数"), dict(stop=2), dict(stop=0)]:
            table = deepcopy(self.table)
            table["dimensions"][-1]["groups"][0].update(change)
            with self.subTest(change=change), self.assertRaises(AppError):
                _compare_table(self.node, table)
        self.table["numeric_formats"][1][2] = "F40.0"
        with self.assertRaisesRegex(AppError, "精度"):
            _compare_table(self.node, self.table)

    def test_large_binary_difference_exceeds_display_precision(self):
        self.node.find(".//cell").set("number", "1000000000000")
        self.table["values"][0][0] = 1000000000000.5
        with self.assertRaisesRegex(AppError, "第 1 行第 1 列"):
            _compare_table(self.node, self.table)

    def test_wrong_footnote_and_percent_format(self):
        with self.assertRaisesRegex(AppError, "脚注"):
            _compare_table(self.node, dict(self.table, footnotes=["额外脚注"]))
        self.table["numeric_formats"][1][0] = "PCT40.3"
        with self.assertRaisesRegex(AppError, "百分比"):
            _compare_table(self.node, self.table)

    def test_spurious_hidden_value_text_number_and_sub_display_change(self):
        for r, c, value in [(0, 1, 0), (1, 3, 0), (1, 0, "2.5"), (0, 2, -0.71713715)]:
            with self.subTest(r=r, c=c, value=value):
                table = deepcopy(self.table)
                table["values"][r][c] = value
                with self.assertRaisesRegex(AppError, f"第 {r + 1} 行第 {c + 1} 列"):
                    _compare_table(self.node, table)

    def test_wrong_parent_and_duplicate_or_reordered_columns(self):
        for field, value in [
            ("row_paths", [["2", "(常量)"], ["1", "x"]]),
            ("columns", ["B", "Beta", "t", "t"]),
            ("columns", ["B", "t", "Beta", "未选"]),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(AppError):
                _compare_table(self.node, dict(self.table, **{field: value}))

    def test_cli_verifiers_accept_optional_viewer_file(self):
        for verb in (
            "regression --dependent id --predictor group",
            "descriptives --variables id group",
            "crosstabs --row group --column id",
        ):
            action, *args = verb.split()
            parsed = parser().parse_args(
                ["oxml", action, "a.xml", "--sav", "a.sav", *args, "--spv", "a.spv"]
            )
            self.assertEqual(parsed.spv.name, "a.spv")
