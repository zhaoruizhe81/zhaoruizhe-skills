import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from spssq import crosstabs, inference, pivot_check, questionnaire, stat_checks
from spssq.errors import AppError
from spssq.oxml_cells import check_cell
from tests import test_crosstabs, test_inference, test_stat_checks


def correlations_xml():
    root, command = test_inference.oms_command(
        "Correlations",
        60,
        "Statistics are based on cases with no missing data for any variable used.",
        "CORRELATIONS VARIABLES=q1 q2 /PRINT=TWOTAIL NOSIG /MISSING=LISTWISE.",
    )
    table = ET.SubElement(command, "pivotTable", subType="Correlations", text="Correlations")
    ET.SubElement(ET.SubElement(table, "footnote"), "note", text="Listwise N=60")
    rows = ET.SubElement(table, "dimension", axis="row")
    for name, other in (("q1", "q2"), ("q2", "q1")):
        row = ET.SubElement(rows, "category", text=name, varName=name)
        stats = ET.SubElement(row, "dimension", axis="row")
        corr = ET.SubElement(stats, "category", text="Pearson Correlation")
        r = ET.SubElement(corr, "dimension", axis="column")
        for var in ("q1", "q2"):
            col = ET.SubElement(r, "category", text=var, varName=var)
            if var == name:
                ET.SubElement(col, "cell", number="1", text="1")
                continue
            cell = ET.SubElement(col, "cell", number="0.7034503885965", text=".703", decimals="3")
            note = ET.SubElement(cell, "footnote")
            ET.SubElement(note, "marker", text="**")
            ET.SubElement(note, "note", text="Correlation is significant at the 0.01 level (2-tailed).")
        sig = ET.SubElement(stats, "category", text="Sig. (2-tailed)")
        cols = ET.SubElement(sig, "dimension", axis="column")
        col = ET.SubElement(cols, "category", text=other, varName=other)
        ET.SubElement(col, "cell", number="3.6592411294508e-10", text=".000", decimals="3")
    return ET.tostring(root, encoding="unicode")


class CellTests(unittest.TestCase):
    def test_plain_and_percent_formats_are_distinct(self):
        cell = ET.Element("cell", number="50", text="50.0", decimals="1")
        check_cell(cell, "number")
        cell.attrib.update(format="g", hide="false")
        check_cell(cell, "number")
        with self.assertRaises(AppError):
            check_cell(cell, "pct")
        cell.attrib.update(format="pct", text="50.0%")
        check_cell(cell, "pct")
        with self.assertRaises(AppError):
            check_cell(cell, "number")

    def test_missing_coordinate_explicit_null_and_text_in_viewer(self):
        matches = pivot_check._matches
        self.assertTrue(matches(None, None))
        self.assertTrue(matches(ET.Element("cell", null="true", text="."), None))
        self.assertTrue(matches(ET.Element("cell", text="Enter"), "Enter"))
        for attrs, value in [
            (dict(null="true", text="Enter"), None),
            (dict(null="true", text=".", number="932"), None),
            (dict(null="true", text=".", hide="true"), None),
            (dict(text="Enter", format="pct"), "Enter"),
            (dict(text="Enter", decimals="3"), "Enter"),
        ]:
            with self.subTest(attrs=attrs), self.assertRaises(AppError) as err:
                matches(ET.Element("cell", attrs), value)
            self.assertEqual(err.exception.code, 5)


class OutputTests(unittest.TestCase):
    def check_changes(self, xml, verify, changes):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "output.xml"
            path.write_text(xml, encoding="utf-8")
            self.assertTrue(verify(path)["validated"])
            for target, attribute in changes:
                with self.subTest(target=target, attribute=attribute):
                    self.assertIn(target, xml)
                    changed = xml.replace(target, f"{target} {attribute}", 1)
                    path.write_text(changed, encoding="utf-8")
                    with self.assertRaises(AppError) as err:
                        verify(path)
                    self.assertEqual(err.exception.code, 5)

    def test_regression_mixed_columns_and_numeric_significance(self):
        sav = test_stat_checks.SAV
        params = {"dependent": "id", "predictors": ["group"]}
        for verify in (
            lambda path: stat_checks.verify_regression(path, sav, "id", "group"),
            lambda path: inference.analyze(sav, "regression", params, path),
        ):
            self.check_changes(
                test_stat_checks.REG,
                verify,
                [
                    ('<cell text="Enter"', 'null="true"'),
                    ('<cell text="group"', 'number="932"'),
                    ('<cell null="true"', 'format="pct"'),
                    ('<cell null="true"', 'hide="true"'),
                    ('<cell number="0.057668885622437"', 'hide="true"'),
                    ('<cell number="0.057668885622437"', 'format="pct"'),
                ],
            )

    def test_mean_and_parent_visibility(self):
        self.check_changes(
            test_stat_checks.DESC,
            lambda p: stat_checks.verify_descriptives(p, test_stat_checks.SAV, ["id", "group"]),
            [
                ('<cell number="3.5"', 'hide="true"'),
                ('<cell number="3.5"', 'format="pct"'),
                ('<category text="Mean"', 'hide="true"'),
            ],
        )

    def test_anova_significance(self):
        self.check_changes(
            test_inference.anova_xml(),
            lambda p: inference.analyze(test_inference.SAV, "anova", test_inference.PARAMS["anova"], p),
            [
                ('<cell number="0.020144348228695"', 'format="pct"'),
                ('<cell number="0.020144348228695"', 'hide="true"'),
            ],
        )

    def test_questionnaire_p_and_annotated_coefficient(self):
        params = {"variables": ["q1", "q2"]}
        self.check_changes(
            correlations_xml(),
            lambda p: questionnaire.analyze(test_inference.SAV, "correlations", params, p),
            [
                ('<cell number="3.6592411294508e-10"', 'hide="true"'),
                ('<cell number="3.6592411294508e-10"', 'null="true"'),
                ('<cell number="3.6592411294508e-10"', 'format="pct"'),
                ('<cell number="0.7034503885965"', 'hide="true"'),
                ('<category text="Sig. (2-tailed)"', 'hide="true"'),
            ],
        )

    def test_crosstabs_percent_and_count(self):
        self.check_changes(
            test_crosstabs.XML,
            lambda p: crosstabs.verify_crosstabs(p, test_crosstabs.SAV, "group", "id"),
            [
                ('<cell decimals="1" format="pct"', 'null="true"'),
                ('<cell decimals="1" format="pct"', 'hide="true"'),
                ('<cell number="5"', 'format="pct"'),
                ('<category text="Dimensions Requested"><cell number="2"', 'format="pct"'),
            ],
        )
