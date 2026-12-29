import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spssq import oxml
from spssq.errors import AppError

SAV = Path(__file__).resolve().parents[1] / "examples" / "data" / "练习 01.sav"
OMS = "http://www.ibm.com/software/analytics/spss/xml/oms"
VIZ = "http://www.ibm.com/software/analytics/spss/xml/visualization"
HEADERS = ["Frequency", "Percent", "Valid Percent", "Cumulative Percent"]
NOTES = """<pivotTable subType="Notes" text="Notes"><dimension axis="row">
  <category text="Weight"><cell text="&lt;none&gt;"/></category>
  <category text="N of Rows in Working Data File"><cell number="6" text="6"/></category>
</dimension></pivotTable>"""
SUMMARY = """<pivotTable subType="Statistics" text="Statistics">
  <dimension axis="layer"><category varName="group" text="group">
    <dimension axis="row"><group text="N">
      <category text="Valid"><cell number="5" text="5"/></category>
      <category text="Missing"><cell number="1" text="1"/></category>
    </group></dimension>
  </category></dimension>
</pivotTable>"""
CHART = f"""<chartTitle text="Bar Chart"><chart><visualization xmlns="{VIZ}">
  <embeddedSource><row>omitted</row></embeddedSource><dimension><warning/></dimension>
</visualization></chart></chartTitle>"""


def document(content):
    return f'<outputTree xmlns="{OMS}"><command command="Frequencies">{content}</command></outputTree>'


def row(label, count, *percents, code=None):
    attrs = f' number="{code}" varName="group"' if code else ""
    cells = f'<category text="Frequency"><cell number="{count}" text="{count}"/></category>'
    for i, number in enumerate(percents, 1):
        cells += (
            f'<category text="{HEADERS[i]}"><cell decimals="1" number="{number}" '
            f'text="{float(number):.1f}"/></category>'
        )
    return f'<category text="{label}"{attrs}><dimension axis="column">{cells}</dimension></category>'


TABLE = f"""<pivotTable subType="Frequencies" text="group" varName="group">
  <dimension axis="row" text="group" varName="group">
    <group text="Valid"><group hide="true" text="0"><group hide="true" text="-1">
      {row("1", 2, "33.333333333333", 40, 40, code=1)}
      {row("2", 3, 50, 60, 100, code=2)}
    </group></group>{row("Total", 5, "83.333333333333", 100)}</group>
    <group text="Missing">{row("System", 1, "16.666666666667")}</group>
    {row("Total", 6, 100)}
  </dimension>
</pivotTable>"""


class OxmlCase(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "output.xml"

    def write(self, xml):
        self.path.write_text(xml, encoding="utf-8")
        return self.path


class InspectTests(OxmlCase):
    def test_preserves_structure_and_precision_but_discards_vizml(self):
        result = oxml.inspect_oxml(self.write(document(NOTES + SUMMARY + TABLE + CHART)))
        self.assertFalse(result["validated"])
        self.assertEqual(result["counts"], dict(commands=1, tables=2, charts=1, notes=1, warnings=0))
        (command,) = result["commands"]
        self.assertEqual(command["command"], "Frequencies")
        self.assertEqual(command["charts"][0]["title"], "Bar Chart")
        summary, table = command["tables"]
        self.assertEqual(summary["subtype"], "Statistics")
        self.assertEqual(table["varName"], "group")
        self.assertEqual(table["children"][0]["attrs"]["axis"], "row")
        encoded = json.dumps(result, allow_nan=False)
        self.assertIn('"number": "33.333333333333"', encoded)
        self.assertIn('"text": "33.3"', encoded)
        self.assertNotIn("omitted", encoded)

    def test_other_procedures_and_warnings_are_visible(self):
        xml = document('<pivotTable subType="Warnings" text="警告"/>').replace(
            "</outputTree>",
            '<command command="Descriptives"><heading text="Data">'
            '<pivotTable subType="Descriptive Statistics"/></heading>'
            '<textBlock text="Errors"><line>details</line></textBlock></command></outputTree>',
        )
        result = oxml.inspect_oxml(self.write(xml))
        self.assertEqual(result["counts"], dict(commands=2, tables=2, charts=0, notes=0, warnings=2))
        self.assertIn("details", json.dumps(result["commands"][1]["warnings"]))

    def test_nested_warning_and_literal_category_are_distinct(self):
        body = '<pivotTable subType="Custom"><category text="Warning"/></pivotTable>'
        body += '<heading text="Other"><message><warning>check</warning></message></heading>'
        result = oxml.inspect_oxml(self.write(document(body)))
        self.assertEqual(result["counts"]["warnings"], 1)
        self.assertEqual(result["commands"][0]["warnings"][0]["content"], "check")

    def test_bad_xml_and_dtd_fail_closed(self):
        with self.assertRaises(AppError):
            oxml.inspect_oxml(self.path)
        for xml in (
            "",
            "<bad/>",
            document(TABLE)[:-2],
            document(TABLE).replace(OMS, "other"),
            document('<pivotTable xmlns="other"/>'),
            f'<outputTree xmlns="{OMS}"/>',
            '<!DOCTYPE outputTree [<!ENTITY x "text">]>' + document("&x;"),
            '<?xml version="1.0" encoding="unknown"?>' + document(TABLE),
            document(CHART.replace("<warning/>", f'<warning xmlns="{OMS}"/>')),
        ):
            with self.subTest(xml=xml[:60]), self.assertRaises(AppError) as exc:
                oxml.inspect_oxml(self.write(xml))
            self.assertEqual(exc.exception.code, 5)
        self.path.write_bytes(("<!DOCTYPE outputTree>" + document(TABLE)).encode("utf-16"))
        with self.assertRaisesRegex(AppError, "DTD"):
            oxml.inspect_oxml(self.path)

    def test_limits_also_cover_stream_and_chart_depth(self):
        path = self.write(document(CHART))
        for limit, value in [
            ("_MAX_BYTES", path.stat().st_size - 1),
            ("_MAX_NODES", 3),
            ("_MAX_DEPTH", 6),
        ]:
            with (
                self.subTest(limit=limit),
                patch.object(oxml, limit, value),
                self.assertRaises(AppError),
            ):
                oxml.inspect_oxml(path)
        with patch.object(oxml, "_MAX_NODES", 4):
            self.assertEqual(oxml.inspect_oxml(path)["counts"]["charts"], 1)


@unittest.skipUnless(find_spec("pyreadstat"), "需要 pyreadstat 读取示例 SAV")
class FrequencyTests(OxmlCase):
    def test_spv_numeric_and_chart_disagreements(self):
        self.write(document(SUMMARY + TABLE + CHART))

        def pivot(title, subtype, member):
            return dict(
                kind="pivot",
                label=title,
                subtype=subtype,
                format="lightTable",
                visible=True,
                procedure="Frequencies",
                references={"dataPath": member},
            )

        entries = [
            pivot("Statistics", "Statistics", "s"),
            pivot("group", "Frequencies", "f"),
            dict(kind="chart", visible=True, procedure="Frequencies", index=3),
        ]
        summary = dict(
            title="Statistics",
            subtype="Statistics",
            rows=["Valid", "Missing"],
            columns=[None],
            values=[[5], [1]],
            numeric_formats=[["F40.0"], ["F40.0"]],
            dimensions=[
                dict(axis="layer", labels=["group"]),
                dict(axis="row", groups=[dict(label="N", start=0, stop=2)]),
            ],
        )
        freq = dict(
            title="group",
            subtype="Frequencies",
            rows=["1", "2", "Total", "System", "Total"],
            columns=HEADERS,
            values=[
                [2, 100 / 3, 40, 40],
                [3, 50, 60, 100],
                [5, 500 / 6, 100, None],
                [1, 100 / 6, None, None],
                [6, 100, None, None],
            ],
            dimensions=[
                dict(
                    axis="row",
                    groups=[
                        dict(label="Valid", start=0, stop=3),
                        dict(label="Missing", start=3, stop=4),
                    ],
                )
            ],
        )
        bars = dict(x_label="group", labels=["1", "2"], values=[2, 3])
        freq["numeric_formats"] = [["F40.0", "F40.1", "F40.1", "F40.1"] for _ in range(5)]
        self.path.with_suffix(".spv").touch()

        def verify():
            oxml.verify_frequencies(self.path, SAV, ["group"], self.path.with_suffix(".spv"), True)

        with (
            patch("spssq.spv.inspect_spv", return_value=dict(items=entries, counts=dict(warnings=0))),
            patch(
                "spssq.light_table.read_table",
                side_effect=lambda _, key: {"s": summary, "f": freq}[key],
            ),
            patch("spssq.spv_chart.read_bars", return_value=bars),
        ):
            verify()
            for wrong in ("PCT40.0", "F40.2", None):
                freq["numeric_formats"][0][0] = wrong
                with self.assertRaisesRegex(AppError, "数值格式"):
                    verify()
            freq["numeric_formats"][0][0] = "F40.0"
            bars["values"] = [3, 2]
            with self.assertRaisesRegex(AppError, "柱高"):
                verify()
            bars["values"] = [2, 3]
            for text in ("2", "无", "NaN"):
                freq["values"][0][0] = text
                with self.assertRaisesRegex(AppError, "第 1 行第 1 列"):
                    verify()
            freq["values"][0][0] = 2
            freq["values"][0][1] = 33.33339
            with self.assertRaisesRegex(AppError, "第 1 行第 2 列"):
                verify()
            freq["values"][0][1] = 100 / 3
            summary["dimensions"][0]["labels"] = ["id"]
            with self.assertRaisesRegex(AppError, "行列标签"):
                verify()

    def verify(self, xml, name="group"):
        return oxml.verify_frequencies(self.write(xml), SAV, [name])[name]

    def test_changed_input_invalidates_check(self):
        with (
            patch.object(oxml, "digest", side_effect=["a", "b", "a", "c"]),
            self.assertRaisesRegex(AppError, "期间输入文件"),
        ):
            self.verify(document(SUMMARY + TABLE))

    def test_report_matrix_and_verified_categories(self):
        result = self.verify(document(NOTES + SUMMARY + TABLE + CHART), "GROUP")
        self.assertEqual((result["valid"], result["missing"]), (5, 1))
        self.assertEqual(
            result["categories"],
            [
                dict(label="1", count=2, percent=33.3, valid_percent=40.0),
                dict(label="2", count=3, percent=50.0, valid_percent=60.0),
            ],
        )
        self.assertEqual(
            result["raw"],
            dict(
                column_labels=[HEADERS],
                row_labels=[
                    ["Valid", "1"],
                    ["Valid", "2"],
                    ["Valid", "Total"],
                    ["Missing", "System"],
                    ["", "Total"],
                ],
                cells=[
                    ["2", "33.3", "40.0", "40.0"],
                    ["3", "50.0", "60.0", "100.0"],
                    ["5", "83.3", "100.0", ""],
                    ["1", "16.7", "", ""],
                    ["6", "100.0", "", ""],
                ],
            ),
        )
        self.assertEqual(result["raw"], self.verify(document(SUMMARY + TABLE))["raw"])

    def test_chinese_and_active_dataset_caption(self):
        caption = '<textBlock text="活动数据集"><line>sample.sav</line></textBlock>'
        xml = document(caption + SUMMARY + TABLE + CHART)
        for key, value in {
            "Statistics": "统计",
            "N": "个案数",
            "Valid": "有效",
            "Missing": "缺失",
            "System": "系统",
            "Total": "总计",
            "Frequency": "频率",
            "Percent": "百分比",
            "Valid Percent": "有效百分比",
            "Cumulative Percent": "累积百分比",
        }.items():
            xml = xml.replace(f'text="{key}"', f'text="{value}"')
        raw = self.verify(xml)["raw"]
        self.assertEqual(raw["column_labels"][-1][-1], "累积百分比")
        self.assertEqual(raw["row_labels"][-2], ["缺失", "系统"])

    def test_multiple_variables_and_no_missing_subtotal(self):
        second = """<category varName="id" text="id"><dimension axis="row"><group text="N">
            <category text="Valid"><cell number="6" text="6"/></category>
            <category text="Missing"><cell number="0" text="0"/></category>
        </group></dimension></category>"""
        summary = SUMMARY.replace('axis="layer">', 'axis="column">' + second)
        rows = "".join(row(i, 1, 100 / 6, 100 / 6, 100 * i / 6, code=i) for i in range(1, 7))
        ids = f"""<pivotTable subType="Frequencies" text="id" varName="id">
            <dimension axis="row" varName="id" text="id"><group text="Valid">
            {rows.replace('varName="group"', 'varName="id"')}{row("Total", 6, 100, 100)}
            </group></dimension></pivotTable>"""
        xml = document(summary + '<heading text="Frequency Table">' + TABLE + ids + "</heading>")
        result = oxml.verify_frequencies(self.write(xml), SAV, ["group", "id"])
        self.assertEqual(result["group"]["missing"], 1)
        self.assertEqual(result["id"]["missing"], 0)
        self.assertEqual(len(result["id"]["categories"]), 6)
        with self.assertRaises(AppError):
            oxml.verify_frequencies(self.write(xml.replace(second, "")), SAV, ["group", "id"])

    def test_unsupported_and_extraneous_output(self):
        body = SUMMARY + TABLE
        for xml in (
            document(TABLE),
            document(SUMMARY),
            document(body + TABLE),
            document(SUMMARY + body),
            document(body + '<pivotTable subType="Percentiles"/>'),
            document(body + "<warning/>"),
            document(body + '<pivotTable subType="Warnings"/>'),
            document(body + '<textBlock text="Log"><line>extra</line></textBlock>'),
            document(body + "<chartTitle><chart><pivotTable/></chart></chartTitle>"),
            document(body).replace('command="Frequencies"', 'command="Descriptives"'),
            document(body).replace("</outputTree>", '<command command="Frequencies"/></outputTree>'),
            document(NOTES.replace("&lt;none&gt;", "weight") + body),
        ):
            with self.subTest(xml=xml[-90:]), self.assertRaises(AppError) as exc:
                self.verify(xml)
            self.assertEqual(exc.exception.code, 5)

    def test_inconsistent_names_values_and_structure(self):
        xml = document(SUMMARY + TABLE)
        for old, new in (
            ('number="5" text="5"', 'number="4" text="4"'),
            ('number="2" text="2"', 'number="3" text="2"'),
            ('varName="group"', 'varName="id"'),
            ('number="1" varName="group"', 'number="8" varName="group"'),
            ('text="1" number="1"', 'text="7" number="7"'),
            ('text="33.3"', 'text="33.4"'),
            ('number="33.333333333333"', 'number="33.31"'),
            ('number="40"', 'number="NaN"'),
            ('decimals="1"', 'decimals="3"'),
            ('axis="column"', 'axis="row"'),
            (row("Total", 6, 100), ""),
            (row("Total", 5, "83.333333333333", 100), ""),
            ('text="System"', 'text="Other"'),
            ('text="Valid Percent"', 'text="Percent"'),
            ('<cell number="5" text="5"/>', ""),
        ):
            self.assertIn(old, xml)
            with self.subTest(change=(old, new)), self.assertRaises(AppError) as exc:
                self.verify(xml.replace(old, new, 1))
            self.assertEqual(exc.exception.code, 5)
        with self.assertRaises(AppError):
            self.verify(xml, "id")
