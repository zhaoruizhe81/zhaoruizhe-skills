import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from spssq import oxml
from spssq.errors import AppError

SAV = Path(__file__).resolve().parents[1] / "examples" / "data" / "练习 01.sav"
IBM = SAV.parents[2] / "runs" / "oms04-round1" / "作业 01"
LABELLED = SAV.parents[2] / "runs" / "trial10" / "labelled"
PROBE = SAV.parents[2] / "runs" / "oms04-probe"
OMS = "http://www.ibm.com/software/analytics/spss/xml/oms"
VIZ = "http://www.ibm.com/software/analytics/spss/xml/visualization"
HEADERS = ["Frequency", "Percent", "Valid Percent", "Cumulative Percent"]
NOTES = """<pivotTable subType="Notes" text="Notes"><dimension axis="row">
  <category text="Filter"><cell text="&lt;none&gt;"/></category>
  <category text="Weight"><cell text="&lt;none&gt;"/></category>
  <category text="Split File"><cell text="&lt;none&gt;"/></category>
  <category text="N of Rows in Working Data File"><cell number="6" text="6"/></category>
  <category text="Definition of Missing"><cell text="User-defined missing values are treated as missing."/></category>
  <category text="Cases Used"><cell text="Statistics are based on all cases with valid data."/></category>
  <category text="Syntax"><cell text="FREQUENCIES VARIABLES=group."/></category>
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
BARS = f"""<chartTitle text="Bar Chart"><chart><visualization xmlns="{VIZ}">
  <extension title1="title"/>
  <embeddedSource id="source0"><names>$COUNT;V4</names><types>string;string</types>
    <row>2;1</row><row>3;2</row></embeddedSource>
  <sourceVariable id="v" source="source0" sourceName="V4" shortLabel="group" categorical="true">
    <format><relabel from="1" to="1"/><relabel from="2" to="2"/></format></sourceVariable>
  <sourceVariable id="n" source="source0" sourceName="$COUNT" shortLabel="Frequency group" categorical="false">
    <extension statistic="numberOfCases"/></sourceVariable>
  <intervalDomain id="d"><range exact="false" min="0" max="0"/></intervalDomain>
  <graph><coordinates>
    <dimension><axis><label><text>group</text></label></axis></dimension>
    <dimension domain="d"><axis><label><text>Frequency</text></label></axis></dimension>
  </coordinates><interval><x variable="v"/><y variable="n"/></interval></graph>
  <labelFrame id="title"><label><text>group</text></label></labelFrame>
</visualization></chart></chartTitle>"""


def document(content):
    return f'<outputTree xmlns="{OMS}"><command command="Frequencies">{content}</command></outputTree>'


def freqdoc(content, variables="group"):
    options = " /BARCHART FREQ" if "<chartTitle" in content else ""
    return document(NOTES.replace("VARIABLES=group.", f"VARIABLES={variables}{options}.") + content)


def row(label, count, *percents, code=None):
    attrs = f' number="{code}" varName="group"' if code is not None else ""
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
    def variant(self, source, suffix, *changes):
        target = self.path.with_suffix(".spv")
        with ZipFile(source) as original, ZipFile(target, "w") as output:
            self.assertEqual(sum(n.endswith(suffix) for n in original.namelist()), 1)
            for member in original.namelist():
                raw = original.read(member)
                if member.endswith(suffix):
                    for before, after in changes:
                        self.assertIn(before, raw)
                        raw = raw.replace(before, after, 1)
                output.writestr(member, raw)
        return target

    @unittest.skipUnless((LABELLED / "output.spv").is_file(), "本机没有 IBM 带标签频数参考文件")
    def test_ibm_labelled_pivot_requires_raw_codes_and_source_variable(self):
        xml, sav, spv = LABELLED / "output.xml", LABELLED / "input.sav", LABELLED / "output.spv"
        member = "00000000003_lightTableData.bin"
        baseline = oxml.verify_frequencies(xml, sav, ["group"], spv, True)
        self.assertEqual([r["label"] for r in baseline["group"]["categories"]], ["一组", "二组"])

        def code(value, label, variable=b"group"):
            return pack("<dI", value, len(variable)) + variable + pack("<I", 6) + label.encode()

        first, second = code(11, "一组"), code(12, "二组")
        for changes in (
            [(first, code(12, "一组"))],
            [(first, code(12, "一组")), (second, code(11, "二组"))],
            [(first, code(11, "一组", b"other"))],
        ):
            variant = self.variant(spv, member, *changes)
            for bars in (False, True):
                with (
                    self.subTest(changes=changes, bars=bars),
                    self.assertRaisesRegex(AppError, "第 1 行类别编码") as exc,
                ):
                    oxml.verify_frequencies(xml, sav, ["group"], variant, bars)
                self.assertEqual(exc.exception.code, 5)

    @unittest.skipUnless((PROBE / "trial.spv").is_file(), "本机没有 IBM 中英文频数参考文件")
    def test_ibm_bilingual_and_replacement_during_verification(self):
        for stem in ("trial", "zh"):
            xml, spv = PROBE / f"{stem}.xml", PROBE / f"{stem}.spv"
            with self.subTest(stem=stem):
                result = oxml.verify_frequencies(xml, SAV, ["GROUP"], spv, True)
                self.assertEqual([r["count"] for r in result["GROUP"]["categories"]], [2, 3])

        target = self.path.with_suffix(".spv")
        target.write_bytes((PROBE / "zh.spv").read_bytes())
        replacement = self.path.with_name("replacement.spv")
        replacement.write_bytes((PROBE / "trial.spv").read_bytes())
        compare = oxml._compare_bars

        def replace_after_read(*args):
            compare(*args)
            replacement.replace(target)

        with (
            patch.object(oxml, "_compare_bars", side_effect=replace_after_read),
            self.assertRaisesRegex(AppError, "期间输入文件"),
        ):
            oxml.verify_frequencies(PROBE / "zh.xml", SAV, ["group"], target, True)

    @unittest.skipUnless(find_spec("pandas"), "需要 pandas 生成 SAV")
    def test_input_reordering_is_invariant_but_rescaled_codes_invalidate_old_evidence(self):
        import pandas as pd
        import pyreadstat

        xml = freqdoc(SUMMARY + TABLE)
        baseline = self.verify(xml)
        for scale in (1, 100):
            sav = self.path.with_name(f"scale-{scale}.sav")
            frame = pd.DataFrame({"group": [None, 2, 2, 2, 1, 1], "id": [6, 5, 4, 3, 2, 1]})
            frame["group"] *= scale
            pyreadstat.write_sav(
                frame, str(sav), variable_value_labels={"group": {scale: "1", 2 * scale: "2"}}
            )
            if scale != 1:
                with self.assertRaisesRegex(AppError, "编码"):
                    oxml.verify_frequencies(self.write(xml), sav, ["group"])
            updated = xml
            for code in (1, 2):
                updated = updated.replace(
                    f'number="{code}" varName=', f'number="{code * scale}" varName='
                )
            self.assertEqual(
                oxml.verify_frequencies(self.write(updated), sav, ["group"])["group"], baseline
            )

    def test_avalue_rejects_swapped_categories_even_with_recomputed_cumulative_percent(self):
        swapped = TABLE.replace(
            row("1", 2, "33.333333333333", 40, 40, code=1), row("2", 3, 50, 60, 60, code=2)
        )
        swapped = swapped.replace(
            row("2", 3, 50, 60, 100, code=2), row("1", 2, "33.333333333333", 40, 100, code=1)
        )
        with self.assertRaisesRegex(AppError, "编码.*顺序"):
            self.verify(freqdoc(SUMMARY + swapped))

    @unittest.skipUnless(find_spec("pandas"), "需要 pandas 生成 SAV")
    def test_actual_codes_not_numeric_looking_labels_or_unused_dictionary_entries(self):
        import pandas as pd
        import pyreadstat

        sav = self.path.with_suffix(".sav")
        frame = pd.DataFrame({"group": [12, 11, 12, 11, 12, 99], "id": range(6)})
        pyreadstat.write_sav(
            frame,
            str(sav),
            variable_value_labels={"group": {1: "1", 2: "2", 11: "1", 12: "2", 99: "9"}},
            missing_ranges={"group": [99]},
        )
        xml = freqdoc(SUMMARY + TABLE).replace(
            row("System", 1, "16.666666666667"), row("9", 1, "16.666666666667", code=99)
        )
        for old, new in ((1, 11), (2, 12)):
            xml = xml.replace(f'number="{old}" varName=', f'number="{new}" varName=')
        self.assertTrue(oxml.verify_frequencies(self.write(xml), sav, ["group"]))
        for old, new in ((11, 1), (12, 2), (99, 9), (99, None), (11, 12)):
            replacement = f'number="{new}"' if new is not None else ""
            bad = xml.replace(f'number="{old}" varName=', f"{replacement} varName=")
            with self.subTest(old=old, new=new), self.assertRaisesRegex(AppError, "编码"):
                oxml.verify_frequencies(self.write(bad), sav, ["group"])

    @unittest.skipUnless(find_spec("pandas"), "需要 pandas 生成 SAV")
    def test_string_and_user_missing_codes_are_bound_to_observed_values(self):
        import pandas as pd
        import pyreadstat

        sav = self.path.with_suffix(".sav")
        pyreadstat.write_sav(
            pd.DataFrame({"group": ["01", "01", "02", "02", "02", "99"]}),
            str(sav),
            variable_value_labels={"group": {"01": "1", "02": "2", "99": "9", "00": "1"}},
            missing_ranges={"group": ["99"]},
        )
        xml = freqdoc(SUMMARY + TABLE).replace('text="System"', 'text="9" string="99"')
        for code in (1, 2):
            xml = xml.replace(f'number="{code}" varName=', f'string="0{code}" varName=')
        viewer = self.path.with_suffix(".spv")
        viewer.touch()
        with patch.object(oxml, "_compare_spv") as compare:
            oxml.verify_frequencies(self.write(xml), sav, ["group"], viewer)
            table = compare.call_args.args[1][-1][1]
            self.assertEqual(table["row_codes"], ["01", "02", None, "99", None])
            for old, new in [('string="01"', 'string="00"'), ('string="99"', 'string="9"')]:
                with self.subTest(old=old), self.assertRaisesRegex(AppError, "字符串类别编码"):
                    oxml.verify_frequencies(self.write(xml.replace(old, new)), sav, ["group"], viewer)

    @unittest.skipUnless((IBM / "output.spv").is_file(), "本机没有 IBM 频数参考文件")
    def test_ibm_frequency_chart_and_recoded_sav(self):
        xml, sav, spv = IBM / "output.xml", IBM / "input.sav", IBM / "output.spv"

        def verify(document=xml, sample=sav, viewer=spv):
            return oxml.verify_frequencies(document, sample, ["group"], viewer, True)

        self.assertEqual(verify()["group"]["valid"], 5)
        if find_spec("pandas"):
            import pyreadstat

            frame, _ = pyreadstat.read_sav(str(sav))
            frame["group"] += 10
            recoded = self.path.with_suffix(".sav")
            pyreadstat.write_sav(
                frame, str(recoded), variable_value_labels={"group": {11: "1", 12: "2"}}
            )
            with self.assertRaisesRegex(AppError, "编码"):
                verify(sample=recoded)
            # The graph still uses ordinal V4 codes 1,2. The pivot must carry 11,12.
            updated = xml.read_text(encoding="utf-8")
            for code in (1, 2):
                updated = updated.replace(
                    f'<category number="{code}"', f'<category number="{10 + code}"'
                )
            with self.assertRaisesRegex(AppError, "SPV.*类别编码"):
                verify(self.write(updated), recoded)
            changes = []
            for code in (1, 2):
                original = pack("<dI", code, 5) + b"group" + pack("<I", 0)
                changed = pack("<dI", code + 10, 5) + b"group" + pack("<I", 1) + str(code).encode()
                changes.append((original, changed))
            viewer = self.variant(spv, "00000000003_lightTableData.bin", *changes)
            self.assertEqual(verify(self.path, recoded, viewer), verify())
            pyreadstat.write_sav(
                frame[::-1], str(recoded), variable_value_labels={"group": {11: "1", 12: "2"}}
            )
            self.assertEqual(verify(self.path, recoded, viewer), verify())
            frame["group"] += 10
            pyreadstat.write_sav(
                frame, str(recoded), variable_value_labels={"group": {21: "1", 22: "2"}}
            )
            with self.assertRaisesRegex(AppError, "编码"):
                verify(self.path, recoded, viewer)

        for suffix, old, new in (
            ("_chart.xml", ">group</text>", ">id</text>"),
            ("_chart.xml", ">频率</text>", ">百分比</text>"),
            ("_chart.xml", 'shortLabel="group"', 'shortLabel="id"'),
            ("_chart.xml", 'shortLabel="频率 group"', 'shortLabel="频率 id"'),
            ("_chart.xml", 'statistic="numberOfCases"', 'statistic="percentOfCases"'),
            ("_chart.xml", "<axis ", '<axis visible="false" '),
            ("_chart.xml", 'id="style_43"', 'id="style_43" visible="false"'),
            ("_chart.xml", 'domain="domain5"', 'domain="unused"'),
            ("_chart.xml", "<interval ", '<interval visible="false" '),
            (
                "_chart.xml",
                'color="#1192E8" color2="black"',
                'color="transparent" color2="transparent"',
            ),
            ("_chart.xml", 'id="element_bar_1s"', 'opacity="0" id="element_bar_1s"'),
            ("_heading.xml", "<heading commandName=", '<heading visibility="hidden" commandName='),
        ):
            with self.subTest(old=old):
                variant = self.variant(spv, suffix, (old.encode(), new.encode()))
                with self.assertRaises(AppError) as exc:
                    verify(viewer=variant)
                self.assertEqual(exc.exception.code, 5)
        source = xml.read_text(encoding="utf-8")
        for old, new in (
            (">group</text>", ">id</text>"),
            (">频率</text>", ">百分比</text>"),
            ("<row>2;1</row>", "<row>3;1</row>"),
            ('color="#1192E8" color2="black"', 'color="transparent" color2="transparent"'),
        ):
            self.assertIn(old, source)
            with self.subTest(embedded=old), self.assertRaises(AppError):
                verify(document=self.write(source.replace(old, new, 1)))

    def test_spv_numeric_and_chart_disagreements(self):
        self.write(freqdoc(SUMMARY + TABLE + BARS))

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
                    codes=[dict(variable="group", value=v) for v in (1, 2)] + [None] * 3,
                    groups=[
                        dict(label="Valid", start=0, stop=3),
                        dict(label="Missing", start=3, stop=4),
                    ],
                )
            ],
        )
        bars = dict(
            title="group",
            x_label="group",
            y_label="Frequency",
            x_source="group",
            y_source="Frequency group",
            labels=["1", "2"],
            values=[2, 3],
        )
        freq["numeric_formats"] = [["F40.0", "F40.1", "F40.1", "F40.1"] for _ in range(5)]
        self.path.with_suffix(".spv").touch()

        def verify():
            oxml.verify_frequencies(self.path, SAV, ["group"], self.path.with_suffix(".spv"), True)

        with (
            patch(
                "spssq.light_table.read_table",
                side_effect=lambda _, key: {"s": summary, "f": freq}[key],
            ),
            patch("spssq.spv_chart.read_bars", return_value=bars) as read_bars,
            patch("spssq.spv.inspect_spv", return_value=dict(items=entries, counts=dict(warnings=0))),
        ):
            verify()
            axis = freq["dimensions"][0]
            first, second, *_ = axis["codes"]
            for codes in (
                [],
                [None] * 5,
                [second, second, None, None, None],
                [second, first, None, None, None],
                [dict(first, value="1"), second, None, None, None],
                [first, second, first, None, None],
                [first, second, None, first, None],
            ):
                with patch.dict(axis, codes=codes), self.assertRaisesRegex(AppError, "类别编码"):
                    verify()
            with patch.dict(axis, labels_hidden=True), self.assertRaisesRegex(AppError, "标签已隐藏"):
                verify()
            # Cross-output agreement alone cannot prove chart ownership or the statistic.
            for bad, changes, message in (
                (
                    BARS.replace("group", "id"),
                    dict(title="id", x_label="id", x_source="id", y_source="Frequency id"),
                    "横轴",
                ),
                (
                    BARS.replace("Frequency", "Percent"),
                    dict(y_label="Percent", y_source="Percent group"),
                    "纵轴",
                ),
                (BARS.replace("<row>2;1</row>", "<row>4;1</row>"), dict(values=[4, 3]), "柱高"),
            ):
                self.write(freqdoc(SUMMARY + TABLE + bad))
                with (
                    self.subTest(shared=changes),
                    patch.dict(bars, changes),
                    self.assertRaisesRegex(AppError, message),
                ):
                    verify()
            self.write(freqdoc(SUMMARY + TABLE + BARS))
            for field, bad in (
                ("x_label", "id"),
                ("y_label", "Percent"),
                ("x_source", "id"),
                ("y_source", "Frequency id"),
                ("title", "id"),
                ("labels", ["2", "1"]),
            ):
                with (
                    self.subTest(field=field),
                    patch.dict(bars, {field: bad}),
                    self.assertRaises(AppError),
                ):
                    verify()
            for bad in (
                CHART,
                BARS.replace('from="1" to="1"', 'from="1" to="2"'),
                BARS.replace(">group</text>", ">id</text>", 1),
                BARS.replace(">Frequency</text>", ">Percent</text>"),
                BARS.replace("<row>2;1</row>", "<row>3;1</row>"),
                BARS.replace("<row>2;1</row>", "<row>2;2</row>"),
                BARS.replace("<row>2;1</row>", "<row>2.01;1</row>"),
                BARS.replace("<axis>", '<axis visible="false">'),
                BARS.replace("<chart>", '<chart hide="true">'),
                BARS.replace("<chartTitle ", '<chartTitle visibility="hidden" '),
                BARS.replace("<interval>", '<interval positionModifier="stack">'),
                BARS.replace("<chart>", '<chart><visualization xmlns="' + VIZ + '"/>'),
                BARS.replace("numberOfCases", "meanOfValues"),
            ):
                self.write(freqdoc(SUMMARY + TABLE + bad))
                with self.subTest(viz=bad), self.assertRaises(AppError):
                    verify()
            self.write(freqdoc(SUMMARY + TABLE + BARS))

            # A changed SPV invalidates the result even if its decoded labels and counts agree.
            def replace_viewer(path, index, *, frequency):
                path.write_bytes(b"updated")
                return bars

            read_bars.side_effect = replace_viewer
            with self.assertRaisesRegex(AppError, "期间输入文件"):
                verify()
            read_bars.side_effect = None
            chart = entries.pop()
            for invalid in ([], [dict(chart, visible=False)], [dict(chart, procedure="Graph")]):
                entries[2:] = invalid
                with self.subTest(charts=invalid), self.assertRaisesRegex(AppError, "SPV 图表"):
                    oxml.verify_frequencies(self.path, SAV, ["group"], self.path.with_suffix(".spv"))
            entries[2:] = [chart]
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
            self.verify(freqdoc(SUMMARY + TABLE))

    def test_require_notes_and_consistent_syntax(self):
        body = SUMMARY + TABLE
        for xml in (
            document(body),
            document(NOTES + NOTES + body),
            document(NOTES + body + CHART),
            freqdoc(body).replace("VARIABLES=group.", "VARIABLES=id."),
            freqdoc(body).replace("VARIABLES=group.", "VARIABLES=group /MISSING=INCLUDE."),
            freqdoc(body).replace("VARIABLES=group.", "VARIABLES=group /BARCHART FREQ."),
            freqdoc(body).replace("VARIABLES", ""),
            freqdoc(body).replace('text="Weight"', 'text="Filter"'),
            freqdoc(body).replace('text="Syntax"', 'text="Invalid"'),
        ):
            with self.subTest(xml=xml[:700]), self.assertRaises(AppError):
                self.verify(xml)

    def test_source_syntax_checks_quoted_text_and_variable(self):
        sps = self.path.with_suffix(".sps")
        self.write(freqdoc(SUMMARY + TABLE))
        sps.write_text("FREQUENCIES\n  VARIABLES=group.\n", encoding="utf-8-sig")
        oxml.check_source_syntax(self.path, sps)
        sps.write_text("FREQUENCIES VARIABLES=id.", encoding="utf-8")
        with self.assertRaisesRegex(AppError, "语法不一致"):
            oxml.check_source_syntax(self.path, sps)
        self.write(freqdoc(SUMMARY + TABLE).replace("VARIABLES=group.", "'a  b'."))
        sps.write_text("FREQUENCIES 'a b'.", encoding="utf-8")
        with self.assertRaisesRegex(AppError, "语法不一致"):
            oxml.check_source_syntax(self.path, sps)

    def test_report_matrix_and_verified_categories(self):
        result = self.verify(freqdoc(SUMMARY + TABLE + CHART), "GROUP")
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
        self.assertEqual(result["raw"], self.verify(freqdoc(SUMMARY + TABLE))["raw"])

    def test_chinese_and_active_dataset_caption(self):
        caption = '<textBlock text="活动数据集"><line>sample.sav</line></textBlock>'
        xml = freqdoc(caption + SUMMARY + TABLE + CHART)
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
        summary = SUMMARY.replace('axis="layer"', 'axis="column"').replace(
            "</dimension>\n</pivotTable>", second + "</dimension>\n</pivotTable>"
        )
        rows = "".join(row(i, 1, 100 / 6, 100 / 6, 100 * i / 6, code=i) for i in range(1, 7))
        ids = f"""<pivotTable subType="Frequencies" text="id" varName="id">
            <dimension axis="row" varName="id" text="id"><group text="Valid">
            {rows.replace('varName="group"', 'varName="id"')}{row("Total", 6, 100, 100)}
            </group></dimension></pivotTable>"""
        xml = freqdoc(
            summary + '<heading text="Frequency Table">' + TABLE + ids + "</heading>", "group id"
        )
        result = oxml.verify_frequencies(self.write(xml), SAV, ["group", "id"])
        self.assertEqual(result["group"]["missing"], 1)
        self.assertEqual(result["id"]["missing"], 0)
        self.assertEqual(len(result["id"]["categories"]), 6)
        with self.assertRaisesRegex(AppError, "顺序"):
            oxml.verify_frequencies(
                self.write(xml.replace(TABLE + ids, ids + TABLE)), SAV, ["group", "id"]
            )
        with self.assertRaisesRegex(AppError, "顺序"):
            oxml.verify_frequencies(self.write(xml), SAV, ["id", "group"])
        with self.assertRaises(AppError):
            oxml.verify_frequencies(self.write(xml.replace(second, "")), SAV, ["group", "id"])

    def test_unsupported_and_extraneous_output(self):
        body = SUMMARY + TABLE
        for xml in (
            freqdoc(TABLE),
            freqdoc(SUMMARY),
            freqdoc(body + TABLE),
            freqdoc(SUMMARY + body),
            freqdoc(body + '<pivotTable subType="Percentiles"/>'),
            freqdoc(body + "<warning/>"),
            freqdoc(body + '<pivotTable subType="Warnings"/>'),
            freqdoc(body + '<textBlock text="Log"><line>extra</line></textBlock>'),
            freqdoc(body + "<chartTitle><chart><pivotTable/></chart></chartTitle>"),
            freqdoc(body).replace('command="Frequencies"', 'command="Descriptives"'),
            freqdoc(body).replace("</outputTree>", '<command command="Frequencies"/></outputTree>'),
            document(NOTES.replace("&lt;none&gt;", "weight") + body),
        ):
            with self.subTest(xml=xml[-90:]), self.assertRaises(AppError) as exc:
                self.verify(xml)
            self.assertEqual(exc.exception.code, 5)

    def test_inconsistent_names_values_and_structure(self):
        xml = freqdoc(SUMMARY + TABLE)
        for old, new in (
            ('<cell number="2"', '<cell hide="true" number="2"'),
            ('<cell number="2"', '<cell format="pct" number="2"'),
            ('<cell number="2"', '<cell null="true" number="2"'),
            ('<cell text="FREQUENCIES', '<cell number="0" text="FREQUENCIES'),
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
