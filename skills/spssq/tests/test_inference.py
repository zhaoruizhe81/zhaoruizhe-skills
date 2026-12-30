import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pandas as pd
import pyreadstat

from spssq.errors import AppError
from spssq.inference import METHODS, analyze

ROOT = Path(__file__).resolve().parents[1]
SAV = ROOT / "examples/data/survey.sav"
PARAMS = {
    "one-sample-t": dict(variable="score", test_value=50),
    "paired-t": dict(x="x", y="y"),
    "independent-t": dict(variable="score", group="binary", groups=[1, 2]),
    "anova": dict(variable="score", group="group"),
    "pearson": dict(x="x", y="y"),
    "regression": dict(dependent="score", predictors=["x", "z"]),
    "chi-square": dict(row="group", column="binary"),
}


class InferenceTests(unittest.TestCase):
    def test_example_contract(self):
        self.assertEqual(set(METHODS), set(PARAMS))
        for method, params in PARAMS.items():
            with self.subTest(method=method):
                self.assertTrue((ROOT / "examples/inference" / f"{method}.sps").is_file())
                result = analyze(SAV, method, params)
                self.assertEqual((result["total"], result["n"], result["excluded"]), (60, 60, 0))
                self.assertEqual(result["missing"], "pairwise" if method == "pearson" else "listwise")
                self.assertFalse(result["validated"])
                self.assertFalse(result["spv_tables_verified"])
                self.assertIsNone(result["oxml_checked"])
                self.assertTrue({"oxml", "spv"}.issubset(result["unverified"]))
                json.dumps(result, allow_nan=False)

    def test_t_tests_and_direction(self):
        one = analyze(SAV, "one-sample-t", PARAMS["one-sample-t"])["statistics"]
        self.assertEqual(one["df"], 59)
        self.assertAlmostEqual(one["difference"], 1.206)
        self.assertAlmostEqual(one["t"], 1.4973436257761)
        self.assertAlmostEqual(one["p"], 0.13963496607248)
        self.assertAlmostEqual(one["ci95"][0], -0.40565438876679)
        pair = analyze(SAV, "paired-t", PARAMS["paired-t"])["statistics"]
        self.assertAlmostEqual(pair["t"], -3.0229342641682)
        self.assertAlmostEqual(pair["p"], 0.0037006717859083)
        self.assertAlmostEqual(pair["sample"]["stddev"], 5.3712174208387)
        reverse = analyze(SAV, "paired-t", dict(x="Y", y="X"))["statistics"]
        self.assertAlmostEqual(reverse["ci95"][1], -pair["ci95"][0])
        two = analyze(SAV, "independent-t", PARAMS["independent-t"])["statistics"]
        self.assertAlmostEqual(two["equal_variances"]["t"], -1.845940770863)
        self.assertAlmostEqual(two["equal_variances"]["p"], 0.070006283377361)
        self.assertAlmostEqual(two["welch"]["df"], 46.866581726476)
        self.assertAlmostEqual(two["welch"]["p"], 0.071222410021861)
        self.assertAlmostEqual(two["levene"]["f"], 6.8449313386202)

    def test_anova_and_pearson(self):
        a = analyze(SAV, "anova", PARAMS["anova"])["statistics"]
        self.assertEqual([g["n"] for g in a["groups"]], [18, 20, 22])
        self.assertEqual((a["between"]["df"], a["within"]["df"]), (2, 57))
        self.assertAlmostEqual(a["between"]["f"], 4.1849824256168)
        self.assertAlmostEqual(a["between"]["p"], 0.020144348228695)
        self.assertAlmostEqual(a["within"]["ss"], 2002.4031767172)
        corr = analyze(SAV, "pearson", PARAMS["pearson"])["statistics"]
        self.assertAlmostEqual(corr["r"], 0.62630009067737)
        self.assertAlmostEqual(corr["p"] / 8.6889737048208e-8, 1)

    def test_ols_with_reordered_predictors(self):
        fit = analyze(SAV, "regression", dict(dependent="score", predictors=["z", "x"]))["statistics"]
        self.assertAlmostEqual(fit["model"]["r_squared"], 0.61872647712544)
        self.assertAlmostEqual(fit["anova"]["regression"]["f"], 46.249486366448)
        self.assertAlmostEqual(fit["anova"]["regression"]["p"] / 1.1621025269791e-12, 1)
        self.assertAlmostEqual(fit["coefficients"]["intercept"]["b"], 8.9414972012498)
        z, x = fit["coefficients"]["predictors"]
        self.assertEqual((z["variable"], x["variable"]), ("z", "x"))
        self.assertAlmostEqual(x["p"] / 2.399276791369e-13, 1)
        self.assertAlmostEqual(z["b"], 1.2438536439824)
        self.assertAlmostEqual(z["std_error"], 0.42070782010804)
        self.assertAlmostEqual(z["beta"], 0.2447233197594)

    def test_chi_square(self):
        s = analyze(SAV, "chi-square", PARAMS["chi-square"])["statistics"]
        self.assertEqual(s["counts"], [[6, 12], [11, 9], [13, 9]])
        self.assertEqual(s["expected"], [[9, 9], [10, 10], [11, 11]])
        self.assertAlmostEqual(s["chi_square"], 2.9272727272727)
        self.assertAlmostEqual(s["p"], 0.23139331277227)
        self.assertAlmostEqual(s["likelihood_ratio"]["value"], 2.9704567983226)
        self.assertAlmostEqual(s["linear_by_linear"]["value"], 2.4748322147651)

    def test_missing_groups_and_uncorrected_two_by_two(self):
        frame = pd.DataFrame(
            dict(
                a=[1, 2, 3, 4, 5, 99, None, 6], b=[1, 1, 2, 2, 2, 2, 1, 3], c=[1, 1, 1, 2, 2, 2, 2, 99]
            )
        )
        with TemporaryDirectory() as tmp:
            sav = Path(tmp) / "missing.sav"
            pyreadstat.write_sav(frame, str(sav), missing_ranges={"a": [99], "c": [99], "b": [3]})
            two = analyze(sav, "independent-t", dict(variable="a", group="b", groups=[2, 1]))
            self.assertEqual((two["n"], two["excluded"]), (5, 3))
            self.assertAlmostEqual(two["statistics"]["equal_variances"]["t"], 3)
            self.assertAlmostEqual(two["statistics"]["welch"]["t"], 3.2732683535399)
            self.assertEqual(analyze(sav, "paired-t", dict(x="a", y="b"))["n"], 5)
            cross = analyze(sav, "chi-square", dict(row="b", column="c"))
            self.assertEqual(cross["statistics"]["counts"], [[2, 1], [1, 3]])
            self.assertAlmostEqual(cross["statistics"]["chi_square"], 175 / 144)
            self.assertEqual(cross["statistics"]["expected_below_5"], 4)
        subset = analyze(SAV, "independent-t", dict(variable="score", group="group", groups=[1, 2]))
        self.assertEqual((subset["n"], subset["excluded"]), (38, 22))

    def test_degenerate(self):
        frame = pd.DataFrame(dict(a=[1, 2, 3, 4, 5], b=[2, 3, 4, 5, 6], c=[1] * 5, y=[1, 3, 7, 2, 1]))
        with TemporaryDirectory() as tmp:
            sav = Path(tmp) / "degenerate.sav"
            pyreadstat.write_sav(frame, str(sav))
            for method, params in [
                ("one-sample-t", dict(variable="c", test_value=0)),
                ("paired-t", dict(x="a", y="b")),
                ("independent-t", dict(variable="a", group="y", groups=[1, 3])),
                ("pearson", dict(x="a", y="c")),
                ("anova", dict(variable="a", group="c")),
                ("chi-square", dict(row="c", column="a")),
                ("regression", dict(dependent="y", predictors=["a", "b"])),
                ("regression", dict(dependent="a", predictors=["b"])),
            ]:
                with self.subTest(method=method), self.assertRaises(AppError) as err:
                    analyze(sav, method, params)
                self.assertEqual(err.exception.code, 2)

    def test_anova_constant_groups_with_nonexact_decimal_means(self):
        with TemporaryDirectory() as tmp:
            sav = Path(tmp) / "constant.sav"
            frame = pd.DataFrame(dict(score=[0.1] * 3 + [0.2] * 3, group=[1] * 3 + [2] * 3))
            pyreadstat.write_sav(frame, str(sav))
            with self.assertRaises(AppError) as err:
                analyze(sav, "anova", PARAMS["anova"])
            self.assertEqual(err.exception.code, 2)

    def test_bad_request(self):
        for method, params in [
            ("other", {}),
            ("anova", []),
            ("paired-t", dict(x="x", y="X")),
            ("one-sample-t", dict(variable="score", test_value=True)),
            ("one-sample-t", dict(variable="score", test_value=float("nan"))),
            ("independent-t", dict(variable="score", group="binary", groups=[1, 1])),
            ("pearson", dict(x="x", y="y", unknown=True)),
            ("regression", dict(dependent="score", predictors=[])),
        ]:
            with self.subTest(method=method), self.assertRaises(AppError) as err:
                analyze(SAV, method, params)
            self.assertEqual(err.exception.code, 2)
        with self.assertRaises(AppError):
            analyze(SAV, "anova", PARAMS["anova"], spv=SAV)
        with (
            patch("spssq.inference.digest", side_effect=["before", "after"]),
            self.assertRaises(AppError),
        ):
            analyze(SAV, "anova", PARAMS["anova"])


def oms_command(procedure, n, cases, syntax):
    root = ET.Element("outputTree", xmlns="http://www.ibm.com/software/analytics/spss/xml/oms")
    command = ET.SubElement(root, "command", command=procedure)
    notes = ET.SubElement(command, "pivotTable", subType="Notes", text="Notes")
    entries = ET.SubElement(notes, "dimension", axis="row", text="Contents")
    for name, value in [
        ("Weight", "<none>"),
        ("Filter", "<none>"),
        ("Split File", "<none>"),
        ("N of Rows in Working Data File", str(n)),
        ("Definition of Missing", "User-defined missing values are treated as missing."),
        ("Cases Used", cases),
        ("Syntax", syntax),
    ]:
        row = ET.SubElement(entries, "category", text=name)
        ET.SubElement(row, "cell", text=value, **({"number": value} if value == str(n) else {}))
    return root, command


def anova_xml():
    # Standalone fixture uses the IBM values so CI can check OMS without a local engine run.
    root, command = oms_command(
        "Oneway",
        60,
        "Statistics for each analysis are based on cases with no missing data for any variable in the analysis.",
        "ONEWAY score BY group.",
    )
    table = ET.SubElement(command, "pivotTable", subType="ANOVA", text="ANOVA")
    layer = ET.SubElement(table, "dimension", axis="layer", text="Dependent Variable")
    variable = ET.SubElement(layer, "category", text="score", varName="score", variable="true")
    rows = ET.SubElement(variable, "dimension", axis="row", text="Source")
    headings = ["Sum of Squares", "df", "Mean Square", "F", "Sig."]
    for name, values in [
        ("Between Groups", [294.03586328283, 2, 147.01793164141, 4.1849824256168, 0.020144348228695]),
        ("Within Groups", [2002.4031767172, 57, 35.129880293284]),
        ("Total", [2296.43904, 59]),
    ]:
        row = ET.SubElement(rows, "category", text=name)
        cols = ET.SubElement(row, "dimension", axis="column", text="Statistics")
        for title, number in zip(headings[: len(values)], values, strict=True):
            col = ET.SubElement(cols, "category", text=title)
            digits = 0 if title == "df" else 3
            ET.SubElement(
                col, "cell", number=str(number), text=f"{number:.{digits}f}", decimals=str(digits)
            )
    return ET.tostring(root, encoding="unicode")


def pearson_xml(total, counts):
    root, command = oms_command(
        "Correlations",
        total,
        "Statistics for each pair of variables are based on all the cases with valid data for that pair.",
        "CORRELATIONS /VARIABLES=x y /PRINT=TWOTAIL NOSIG.",
    )
    table = ET.SubElement(command, "pivotTable", subType="Correlations", text="Correlations")
    rows = ET.SubElement(table, "dimension", axis="row", text="Variables")
    # Four complete pairs have r = 3/5 and two-sided p = 2/5 (df = 2).
    for i, name in enumerate(("x", "y")):
        variable = ET.SubElement(rows, "category", text=name, varName=name, variable="true")
        stats = ET.SubElement(variable, "dimension", axis="row", text="Statistics")
        for label, values in [
            ("Pearson Correlation", (1, 0.6) if i == 0 else (0.6, 1)),
            ("Sig. (2-tailed)", (None, 0.4) if i == 0 else (0.4, None)),
            ("N", counts[i]),
        ]:
            stat = ET.SubElement(stats, "category", text=label)
            cols = ET.SubElement(stat, "dimension", axis="column", text="Variables")
            for key, value in zip(("x", "y"), values, strict=True):
                if value is None:
                    continue
                col = ET.SubElement(cols, "category", text=key, varName=key, variable="true")
                digits = 3 if isinstance(value, float) else 0
                ET.SubElement(
                    col, "cell", number=str(value), text=f"{value:.{digits}f}", decimals=str(digits)
                )
    return ET.tostring(root, encoding="unicode")


class OmsTests(unittest.TestCase):
    def test_pearson_pairwise_counts_and_notes(self):
        with TemporaryDirectory() as tmp:
            sav, xml = Path(tmp) / "missing.sav", Path(tmp) / "analysis.xml"
            frame = pd.DataFrame(dict(x=[1, 2, 3, 4, 5, 6, 99, None], y=[2, 1, 4, 3, None, 99, 42, 99]))
            for total, nx, ny in [(6, 6, 4), (8, 6, 5)]:
                with self.subTest(total=total):
                    pyreadstat.write_sav(frame[:total], str(sav), missing_ranges={"x": [99], "y": [99]})
                    original = pearson_xml(total, ((nx, 4), (4, ny)))
                    xml.write_text(original, encoding="utf-8")
                    report = analyze(sav, "pearson", PARAMS["pearson"], xml)
                    self.assertTrue(report["validated"])
                    self.assertEqual(report["oxml_checked"]["cells"], 10)
                    self.assertEqual(report["missing"], "pairwise")
                    self.assertEqual((report["n"], report["excluded"]), (4, total - 4))
                    self.assertEqual(report["statistics"]["n_by_variable"], {"x": nx, "y": ny})
                    self.assertEqual(report["statistics"]["df"], 2)

            for altered in [
                pearson_xml(8, ((4, 4), (4, 5))),
                pearson_xml(8, ((6, 4), (4, 4))),
                pearson_xml(8, ((6, 6), (4, 5))),
                pearson_xml(8, ((6, 4), (5, 5))),
                original.replace("TWOTAIL NOSIG.", "TWOTAIL NOSIG /MISSING=LISTWISE."),
                original.replace(
                    "Statistics for each pair of variables are based on all the cases with valid data for that pair.",
                    "Statistics are based on cases with no missing data for any variable used.",
                ),
            ]:
                xml.write_text(altered, encoding="utf-8")
                with self.assertRaises(AppError) as err:
                    analyze(sav, "pearson", PARAMS["pearson"], xml)
                self.assertEqual(err.exception.code, 5)

    def test_reference_and_tampering(self):
        with TemporaryDirectory() as tmp:
            xml = Path(tmp) / "analysis.xml"
            original = anova_xml()
            xml.write_text(original, encoding="utf-8")
            report = analyze(SAV, "anova", PARAMS["anova"], xml)
            self.assertTrue(report["validated"])
            self.assertEqual(report["oxml_checked"]["cells"], 10)
            self.assertIn("spv", report["unverified"])
            for before, after in [
                ("4.1849824256168", "4.18499"),
                ("4.185", "4.188"),
                ("Sig.", "df"),
                ("BY group", "BY binary"),
                ("&lt;none&gt;", "weight"),
                ('varName="score"', 'varName="x"'),
                ("Between Groups", "Within Groups"),
                ('text="Total"', 'text="Total" hide="true"'),
                ("</command>", '<pivotTable subType="Warnings"/></command>'),
            ]:
                with self.subTest(before=before):
                    self.assertIn(before, original)
                    xml.write_text(original.replace(before, after, 1), encoding="utf-8")
                    with self.assertRaises(AppError) as err:
                        analyze(SAV, "anova", PARAMS["anova"], xml)
                    self.assertEqual(err.exception.code, 5)

    def test_local_ibm_captures_when_available(self):
        captures = [ROOT / "runs" / root for root in ("stat06", "stat06-zh")]
        if not any((root / "anova/output.xml").is_file() for root in captures):
            self.skipTest("本机没有 IBM 推断分析回执")
        for root in captures:
            if not (root / "anova/output.xml").is_file():
                continue
            for method, params in PARAMS.items():
                with self.subTest(root=root.name, method=method), TemporaryDirectory() as tmp:
                    d = root / method
                    xml, sav, spv = d / "output.xml", d / "input.sav", d / "output.spv"
                    report = analyze(sav, method, params, xml, spv)
                    self.assertTrue(report["validated"] and report["spv_tables_verified"])
                    self.assertEqual(report["n"], 60)
                    self.assertEqual("effect_sizes" in report["statistics"], method.endswith("-t"))
                    self.assertFalse(any(k.startswith("effect_sizes") for k in report["unverified"]))
                    if method == "anova":
                        with self.assertRaises(AppError) as err:
                            analyze(sav, method, params, xml, root / "pearson/output.spv")
                        self.assertEqual(err.exception.code, 5)
                    tree = ET.parse(xml)
                    cells = [
                        cell
                        for table in tree.findall(".//{*}pivotTable")
                        if table.get("subType") in report["oxml_checked"]["subtypes"]
                        for cell in table.iterfind(".//{*}cell[@number]")
                    ]
                    cells[-1].set("number", "999")
                    altered = Path(tmp) / "changed.xml"
                    tree.write(altered, encoding="utf-8")
                    with self.assertRaises(AppError) as err:
                        analyze(sav, method, params, altered)
                    self.assertEqual(err.exception.code, 5)


if __name__ == "__main__":
    unittest.main()
