import json
import unittest
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from spssq.crosstabs import verify_crosstabs
from spssq.errors import AppError

ROOT = Path(__file__).resolve().parents[1]
SAV = ROOT / "examples" / "data" / "练习 01.sav"
RUNS = ROOT / "runs" / "stat05"
NOTES = """<pivotTable subType="Notes" text="Notes"><dimension axis="row" text="Contents">
  <group text="Input">
    <category text="Filter"><cell text="&lt;none&gt;"/></category>
    <category text="Weight"><cell text="&lt;none&gt;"/></category>
    <category text="Split File"><cell text="&lt;none&gt;"/></category>
    <category text="N of Rows in Working Data File"><cell number="6" text="6"/></category>
  </group>
  <group text="Missing Value Handling">
    <category text="Definition of Missing"><cell text="User-defined missing values are treated as missing."/></category>
    <category text="Cases Used"><cell text="Statistics for each table are based on all the cases with valid data in the specified range(s) for all variables in each table."/></category>
  </group>
  <category text="Syntax"><cell text="CROSSTABS /TABLES=group BY id /CELLS=COUNT ROW COLUMN TOTAL."/></category>
  <group text="Resources"><category text="Dimensions Requested"><cell number="2" text="2"/></category></group>
</dimension></pivotTable>"""


def cell(n, base=None):
    if base is None:
        return f'<cell number="{n}" text="{n}"/>'
    pct = 100 * n / base
    return f'<cell decimals="1" format="pct" number="{pct:.12f}" text="{pct:.1f}%"/>'


def axis(name, side, codes, labels, entries):
    attrs = f'text="{name}" varName="{name}" variable="true"'
    items = "".join(
        f'<category number="{code}" text="{label}" varName="{name}">{value}</category>'
        for code, label, value in zip(codes, labels, entries[:-1], strict=True)
    )
    return (
        f'<dimension axis="{side}" {attrs}><group {attrs}>{items}</group>'
        f'<category text="Total">{entries[-1]}</category></dimension>'
    )


def document(matrix, codes, labels):
    # The fixture specifies the entire count table, including both margins.
    valid = matrix[-1][-1]
    groups = "".join(
        f'<category text="{label}"><dimension axis="column" text="Statistics">'
        f'<category text="N">{cell(n)}</category><category text="Percent">{cell(n, 6)}</category>'
        "</dimension></category>"
        for label, n in [("Valid", valid), ("Missing", 6 - valid), ("Total", 6)]
    )
    rows = []
    for counts in matrix:
        stats = []
        for title, bases in [
            ("Count", [None] * len(counts)),
            ("% within group", [counts[-1]] * len(counts)),
            ("% within id", matrix[-1]),
            ("% of Total", [valid] * len(counts)),
        ]:
            cells = [cell(n, base) for n, base in zip(counts, bases, strict=True)]
            cols = axis("id", "column", codes, labels, cells)
            stats.append(f'<category text="{title}">{cols}</category>')
        rows.append('<dimension axis="row" text="Statistics">' + "".join(stats) + "</dimension>")
    body = axis("group", "row", [1, 2], ["1", "2"], rows)
    return f"""<outputTree xmlns="http://www.ibm.com/software/analytics/spss/xml/oms">
      <command command="Crosstabs" displayTableVariables="label" displayTableValues="label">
      {NOTES}
      <pivotTable subType="Case Processing Summary" text="Case Processing Summary">
        <dimension axis="row" text="Crosstabulation"><category text="group * id">
        <dimension axis="column" text="Cases">{groups}</dimension></category></dimension>
      </pivotTable>
      <pivotTable subType="Crosstabulation" text="group * id Crosstabulation">{body}</pivotTable>
      </command></outputTree>"""


XML = document([[1, 1, 0, 0, 0, 2], [0, 0, 1, 1, 1, 3], [1, 1, 1, 1, 1, 5]], range(1, 6), list("12345"))


def verify(xml, row="group", column="id"):
    path = Mock(spec=Path)
    path.open.return_value = BytesIO(xml.encode())
    return verify_crosstabs(path, SAV, row, column)


@unittest.skipUnless(find_spec("pyreadstat"), "需要 pyreadstat 读取示例 SAV")
class CrosstabsTests(unittest.TestCase):
    def test_sav_pairs_matrix_and_percentages(self):
        result = verify(XML, "GROUP", "Id")
        self.assertTrue(result["validated"])
        self.assertEqual(result["procedure"], "crosstabs")
        self.assertIn("spv", result["unverified"])
        self.assertEqual((result["total"], result["valid"], result["missing"]), (6, 5, 1))
        self.assertAlmostEqual(result["valid_percent"], 500 / 6)
        self.assertAlmostEqual(result["missing_percent"], 100 / 6)
        self.assertEqual(result["row_values"], [1, 2])
        self.assertEqual(result["column_values"], [1, 2, 3, 4, 5])
        self.assertEqual(result["counts"], [[1, 1, 0, 0, 0], [0, 0, 1, 1, 1]])
        self.assertEqual(result["row_totals"], [2, 3])
        self.assertEqual(result["column_totals"], [1] * 5)
        self.assertEqual(result["row_percent"][1][2], 100 / 3)
        self.assertEqual(result["column_percent"][1], [0, 0, 100, 100, 100])
        self.assertEqual(result["total_percent"][0], [20, 20, 0, 0, 0])
        json.dumps(result, allow_nan=False)

    @unittest.skipUnless(
        all((RUNS / d / "output.xml").exists() for d in ("crosstabs", "cross-en")),
        "本地未保留 SPSS 27 中英文输出",
    )
    def test_native_zh_and_en(self):
        for name in ("crosstabs", "cross-en"):
            d = RUNS / name
            with self.subTest(name=name):
                self.assertEqual(
                    verify_crosstabs(d / "output.xml", d / "input.sav", "group", "id"), verify(XML)
                )

    def test_joint_counts_cannot_be_inferred_from_margins(self):
        switched = document(
            [[0, 1, 1, 0, 0, 2], [1, 0, 0, 1, 1, 3], [1, 1, 1, 1, 1, 5]], range(1, 6), list("12345")
        )
        with self.assertRaisesRegex(AppError, "计数"):
            verify(switched)

    def test_rejects_tampered_summary_detail_totals_and_layout(self):
        for old, new in [
            (cell(5), cell(4)),
            (cell(1, 6), cell(2, 6)),
            (cell(6, 6), cell(5, 6)),
            (cell(1, 2), cell(2, 2)),
            (cell(1, 3), cell(1, 4)),
            (cell(1, 5), cell(1, 4)),
            ('number="33.333333333333"', 'number="33.333334"'),
            ('text="33.3%"', 'text="33.4%"'),
            ('text="50.0%"', 'text="50.0"'),
            ('format="pct"', 'format="f"'),
            ('<category text="Total">' + cell(2), '<category text="Total">' + cell(3)),
            ('<category text="Total">' + cell(5, 5), '<category text="Total">' + cell(4, 5)),
            ('<category text="Total">' + cell(5), '<category text="Total">' + cell(4)),
            ('text="% within id"', 'text="% within group"'),
            ('text="% of Total"', 'text="Count"'),
            ('number="2" text="2" varName="id"', 'number="1" text="1" varName="id"'),
            ('text="group * id"', 'text="id * group"'),
            ('axis="column"', 'axis="layer"'),
            (
                'text="Dimensions Requested"><cell number="2"',
                'text="Dimensions Requested"><cell number="3"',
            ),
            ('text="Total"', 'text="Total" number="1"'),
            ('text="Total">' + cell(2), 'text="总计">' + cell(2)),
            ('displayTableValues="label"', 'displayTableValues="value"'),
            ("<command command=", "unexpected <command command="),
            ('varName="group"', 'varName="id"'),
            ('text="Count"', 'text="Count" hide="true"'),
            ('<cell number="5"', '<cell null="true" number="5"'),
            ("&lt;none&gt;", "filter_1"),
            ('text="Weight"', 'text="Other"'),
            ('text="Split File"', 'text="Weight"'),
            ("ROW COLUMN TOTAL.", "ROW COLUMN TOTAL /STATISTICS=CHISQ."),
            ("</command>", '<pivotTable subType="Chi-Square Tests"/></command>'),
            ("</command>", "<warning/></command>"),
            ("</command>", "<chart/></command>"),
            ("</command>", '</command><command command="Crosstabs"/>'),
        ]:
            with self.subTest(old=old):
                self.assertIn(old, XML)
                with self.assertRaises(AppError) as exc:
                    verify(XML.replace(old, new, 1))
                self.assertEqual(exc.exception.code, 5)

    def test_invalid_inputs(self):
        for names in [("id", "group"), ("group", "GROUP"), ("unknown", "id")]:
            with self.subTest(names=names), self.assertRaises(AppError):
                verify(XML, *names)
        with (
            patch("spssq.data._weight_index", return_value=2),
            self.assertRaisesRegex(AppError, "加权"),
        ):
            verify(XML)


class LabeledTests(unittest.TestCase):
    def test_total_label_and_ungrouped_margin_are_distinct_on_both_axes(self):
        from xml.etree.ElementTree import fromstring

        from spssq.pivot_check import _compare_table

        node = fromstring("""<pivotTable text="x * y" subType="Crosstabulation">
          <dimension axis="row" text="x"><group text="x"><category text="Total">
          <dimension axis="column" text="y"><group text="y"><category text="Total">
          <cell number="2"/></category></group><category text="Total"><cell number="5"/></category>
          </dimension></category></group><category text="Total">
          <dimension axis="column" text="y"><group text="y"><category text="Total">
          <cell number="3"/></category></group><category text="Total"><cell number="8"/></category>
          </dimension></category></dimension></pivotTable>""")
        table = dict(
            title="x * y",
            subtype="Crosstabulation",
            rows=["Total"] * 2,
            columns=["Total"] * 2,
            values=[[2, 5], [3, 8]],
            numeric_formats=[["F40.0"] * 2] * 2,
            dimensions=[
                dict(axis=a, name=n, labels=["Total"] * 2, groups=[dict(label=n, start=0, stop=1)])
                for a, n in [("row", "x"), ("column", "y")]
            ],
        )
        self.assertEqual(_compare_table(node, table), 4)
        table["dimensions"][0]["groups"][0]["label"] = "score"
        with self.assertRaises(AppError):
            _compare_table(node, table)

    def test_pairwise_deletion_and_literal_labels(self):
        xml = document([[2, 1, 3], [1, 0, 1], [3, 1, 4]], [-1, 2.5], ["甲", "02.50"])
        info = dict(
            rows=6,
            variables=[
                dict(name="group", label=None, values=[]),
                dict(
                    name="id",
                    label=None,
                    values=[dict(value=-1, label="甲"), dict(value=2.5, label="02.50")],
                ),
            ],
        )
        sample = dict(group=[1, 1, 2, 1, None, 3], id=[-1, -1, -1, 2.5, 0, None])
        with patch("spssq.crosstabs._sample", return_value=(info, sample)):
            result = verify(xml)
            self.assertEqual(result["missing"], 2)
            self.assertEqual(result["column_labels"], ["甲", "02.50"])
            self.assertAlmostEqual(result["column_percent"][0][0], 200 / 3)
            with self.assertRaisesRegex(AppError, "类别标签"):
                verify(xml.replace("02.50", "2.5", 1))
            sample["id"] = [None] * 6
            with self.assertRaisesRegex(AppError, "有效个案"):
                verify(xml)
