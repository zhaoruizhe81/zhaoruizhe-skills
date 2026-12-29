import json
import math
import re
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spssq import stat_checks as checks
from spssq.errors import AppError

ROOT = Path(__file__).resolve().parents[1]
SAV = ROOT / "examples/data/练习 01.sav"
OMS = "http://www.ibm.com/software/analytics/spss/xml/oms"


def document(procedure, syntax, cases, body):
    return f'''<outputTree xmlns="{OMS}"><command command="{procedure}">
    <pivotTable subType="Notes" text="Notes"><dimension axis="row">
    <category text="Filter"><cell text="&lt;none&gt;"/></category>
    <category text="Weight"><cell text="&lt;none&gt;"/></category>
    <category text="Split File"><cell text="&lt;none&gt;"/></category>
    <category text="N of Rows in Working Data File"><cell number="6" text="6"/></category>
    <category text="Definition of Missing"><cell text="User-defined missing values are treated as missing."/></category>
    <category text="Cases Used"><cell text="{cases}"/></category>
    <category text="Syntax"><cell text="{syntax}"/></category>
    </dimension></pivotTable>{body}</command></outputTree>'''


def col(label, raw, text=None, note=""):
    decimals = f' decimals="{len(text.split(".")[1])}"' if text else ""
    return (
        f'<category text="{label}"><cell number="{raw}" text="{text or raw}"{decimals}>'
        f"{note}</cell></category>"
    )


def row(name, content, variable=False):
    attr = f' varName="{name}" variable="true"' if variable else ""
    return (
        f'<category text="{name}"{attr}><dimension axis="column" text="Statistics">'
        f"{content}</dimension></category>"
    )


ID = row(
    "id",
    col("N", 6)
    + col("Minimum", 1)
    + col("Maximum", 6)
    + col("Mean", 3.5, "3.50")
    + col("Std. Deviation", "1.870828693387", "1.871"),
    True,
)
GROUP = row(
    "group",
    col("N", 5)
    + col("Minimum", 1)
    + col("Maximum", 2)
    + col("Mean", 1.6, "1.60")
    + col("Std. Deviation", "0.54772255750517", ".548"),
    True,
)
COMPLETE = row("Valid N (listwise)", col("N", 5))
DESC = document(
    "Descriptives",
    "DESCRIPTIVES VARIABLES=id group /STATISTICS=MEAN STDDEV MIN MAX.",
    "All non-missing data are used.",
    '<pivotTable subType="Descriptive Statistics" text="Descriptive Statistics">'
    f'<dimension axis="row" text="Variables">{ID}{GROUP}{COMPLETE}</dimension></pivotTable>',
)

DEP = '<footnote><note text="Dependent Variable: id"/></footnote>'
PRED = '<footnote><note text="Predictors: (Constant), group"/></footnote>'


def model(subtype, body, title=None):
    dep = "" if subtype == "Model Summary" else DEP
    return (
        f'<pivotTable subType="{subtype}" text="{title or subtype}">{dep}'
        '<dimension axis="row" text="Model"><category number="1" text="1">'
        f"{body}</category></dimension></pivotTable>"
    )


METHOD = model(
    "Variables Entered Removed",
    """<dimension axis="column" text="Details">
    <category text="Variables Entered"><cell text="group"><footnote>
    <note text="All requested variables entered."/></footnote></cell></category>
    <category text="Variables Removed"><cell null="true" text="."/></category>
    <category text="Method"><cell text="Enter"/></category></dimension>""",
    "Variables Entered/Removed",
)
SUMMARY = model(
    "Model Summary",
    '<dimension axis="column" text="Statistics">'
    + col("R", "0.86602540378444", ".866", PRED)
    + col("R Square", "0.75", ".750")
    + col("Adjusted R Square", "0.66666666666667", ".667")
    + col("Std. Error of the Estimate", "0.91287092917528", ".913")
    + "</dimension>",
)
ANOVA = model(
    "ANOVA",
    '<dimension axis="row" text="Source">'
    + row(
        "Regression",
        col("Sum of Squares", 7.5, "7.500")
        + col("df", 1)
        + col("Mean Square", 7.5, "7.500")
        + col("F", 9, "9.000")
        + col("Sig.", "0.057668885622437", ".058", PRED),
    )
    + row(
        "Residual",
        col("Sum of Squares", 2.5, "2.500")
        + col("df", 3)
        + col("Mean Square", "0.83333333333333", ".833"),
    )
    + row("Total", col("Sum of Squares", 10, "10.000") + col("df", 4))
    + "</dimension>",
)
COEFS = model(
    "Coefficients",
    '<dimension axis="row" text="Variables">'
    + row(
        "(Constant)",
        '<group text="Unstandardized Coefficients">'
        + col("B", -1, "-1.000")
        + col("Std. Error", "1.3944333775568", "1.394")
        + "</group>"
        + col("t", "-0.71713716560064", "-.717")
        + col("Sig.", "0.52508255762578", ".525"),
    )
    + row(
        "group",
        '<group text="Unstandardized Coefficients">'
        + col("B", 2.5, "2.500")
        + col("Std. Error", "0.83333333333333", ".833")
        + '</group><group text="Standardized Coefficients">'
        + col("Beta", "0.86602540378444", ".866")
        + "</group>"
        + col("t", 3, "3.000")
        + col("Sig.", "0.057668885622437", ".058"),
        True,
    )
    + "</dimension>",
)
REG = document(
    "Regression",
    "REGRESSION /DEPENDENT id /METHOD=ENTER group.",
    "Statistics are based on cases with no missing values for any variable used.",
    METHOD + SUMMARY + ANOVA + COEFS,
)


class CalculationTests(unittest.TestCase):
    def test_two_sided_probabilities_odd_even_and_zero(self):
        for df, t, p in [
            (1, 1, 0.5),
            (2, -math.sqrt(2), 1 - 1 / math.sqrt(2)),
            (3, -3, 0.057668885622437),
            (4, 2.7764451051977987, 0.05),
            (10, 0, 1),
            (30, 2.0422724563012373, 0.05),
        ]:
            with self.subTest(df=df):
                self.assertAlmostEqual(checks._two_sided_t(t, df), p, places=10)

    def test_negative_slope_positive_multiple_r(self):
        fit = checks._fit([5, 4, 3, 2, 1], [1, 1, 2, 2, 2])
        self.assertEqual(fit["coefficients"]["predictor"]["b"], -2.5)
        self.assertAlmostEqual(fit["coefficients"]["predictor"]["beta"], -math.sqrt(0.75))
        self.assertAlmostEqual(fit["model"]["r"], math.sqrt(0.75))

    def test_translation_preserves_inference_and_exact_fit(self):
        x, y = [1, 1, 2, 2, 2], [1, 2, 3, 4, 4]
        shifted = checks._fit(y, [float(2**52 + v) for v in x])
        slope = shifted["coefficients"]["predictor"]
        self.assertAlmostEqual(slope["b"], 13 / 6)
        self.assertAlmostEqual(slope["p"], 0.031874195103557)
        with self.assertRaisesRegex(AppError, "完全拟合"):
            checks._fit([1e12 + v for v in x], x)

    def test_scale_and_display_cannot_mask_wrong_values(self):
        from xml.etree import ElementTree as ET

        for key, expected, raw, shown in [
            ("b", 2.5e-13, "-2.5e-13", "-.00000000000025"),
            ("std_error", 2.5e-13, "0", ".000"),
            ("mean", 1e12 + 3.5, "1000000000102.5", "1000000000102.50"),
            ("mean", 1e12 + 3.5, "1000000000003.51", "1000000000003.51"),
        ]:
            cell = ET.Element("cell", number=raw, text=shown, decimals=str(len(shown.split(".")[1])))
            with self.subTest(key=key, raw=raw), self.assertRaises(AppError):
                checks._check_value(cell, expected, key, None)

    def test_small_probabilities_do_not_cancel_to_zero(self):
        # R: 2 * pt(-abs(t), df)
        for df, t, p in [
            (100, 12, 4.395087715604388e-21),
            (1000, 9, 1.112907717187146e-18),
            (100000, -8, 1.2573919876256359e-15),
        ]:
            with self.subTest(df=df):
                self.assertAlmostEqual(checks._two_sided_t(t, df) / p, 1.0, places=11)

    def test_small_probability_is_not_interchangeable_with_raw_zero(self):
        from xml.etree import ElementTree as ET

        expected = 4.395087715604388e-21
        cell = ET.Element("cell", number=str(expected), text=".000", decimals="3")
        checks._check_value(cell, expected, "p", None)
        for number in ("0", "1e-21", "1e-14"):
            cell.set("number", number)
            with self.subTest(number=number), self.assertRaises(AppError):
                checks._check_value(cell, expected, "p", None)

    def test_unsupported_data(self):
        for y, x in [
            ([1, 2], [1, 2]),
            ([1, 2, 3], [1, 1, 1]),
            ([1, 1, 1], [2, 3, 4]),
            ([1, 2, 3], [3, 2, 1]),
        ]:
            with self.subTest(x=x, y=y), self.assertRaises(AppError) as exc:
                checks._fit(y, x)
            self.assertEqual(exc.exception.code, 2)


@unittest.skipUnless(find_spec("pyreadstat"), "需要 pyreadstat 读取示例 SAV")
class OutputTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "out.xml"

    def verify(self, xml, sav=SAV):
        self.path.write_text(xml, encoding="utf-8")
        if 'command="Descriptives"' in xml:
            return checks.verify_descriptives(self.path, sav, ["ID", "group"])
        return checks.verify_regression(self.path, sav, "ID", "group")

    def invalid(self, xml, changes):
        for old, new in changes:
            with self.subTest(change=old[:50]):
                self.assertIn(old, xml)
                with self.assertRaises(AppError) as exc:
                    self.verify(xml.replace(old, new, 1))
                self.assertEqual(exc.exception.code, 5)

    def test_descriptives(self):
        out = self.verify(DESC)
        self.assertTrue(out["validated"])
        self.assertIn("spv", out["unverified"])
        self.assertEqual(out["valid_listwise"], 5)
        self.assertEqual(
            out["variables"]["ID"], dict(n=6, minimum=1, maximum=6, mean=3.5, stddev=math.sqrt(3.5))
        )
        self.assertAlmostEqual(out["variables"]["group"]["stddev"], math.sqrt(0.3))
        self.assertEqual(out["variables"]["group"]["n"], 5)
        json.dumps(out, allow_nan=False)

    def test_regression(self):
        out = self.verify(REG)
        self.assertTrue(out["validated"])
        self.assertEqual(out["n"], 5)
        self.assertIn("sav_filter", out["unverified"])
        self.assertEqual(out["model"]["r_squared"], 0.75)
        self.assertAlmostEqual(out["model"]["adjusted_r_squared"], 2 / 3)
        self.assertEqual(out["anova"]["regression"]["f"], 9)
        self.assertAlmostEqual(out["anova"]["regression"]["p"], 0.057668885622437)
        self.assertEqual(out["coefficients"]["intercept"]["b"], -1)
        self.assertAlmostEqual(out["coefficients"]["intercept"]["p"], 0.52508255762578)
        self.assertEqual(out["coefficients"]["predictor"]["b"], 2.5)
        json.dumps(out, allow_nan=False)

    def test_unknown_weight_and_bad_variable_selection(self):
        for names in [[], ["unknown"], ["id", "ID"]]:
            with self.assertRaises(AppError) as exc:
                checks.verify_descriptives(self.path, SAV, names)
            self.assertEqual(exc.exception.code, 2)
        for weight in [1, None]:
            with (
                patch("spssq.data._weight_index", return_value=weight),
                self.assertRaises(AppError) as exc,
            ):
                self.verify(REG)
            self.assertEqual(exc.exception.code, 2)

    def test_wrong_structure_or_settings(self):
        for xml in (REG, DESC):
            self.invalid(
                xml,
                [
                    ("&lt;none&gt;", "id"),
                    ("Split File", "Other"),
                    ("User-defined missing", "Different missing"),
                    ("Cases Used", "Other"),
                    ('number="6" text="6"', 'number="5" text="5"'),
                    ("</command>", "<warning/></command>"),
                    ("</command>", '<pivotTable subType="Other"/></command>'),
                    ("</outputTree>", '<command command="Extra"/></outputTree>'),
                ],
            )

    def test_descriptive_identity_and_counts(self):
        self.invalid(
            DESC,
            [
                (GROUP, ID),
                (ID + GROUP, GROUP + ID),
                (COMPLETE, ""),
                (COMPLETE, row("Valid N (listwise)", col("N", 6))),
                ('text="Mean"', 'text="Sum"'),
                ('varName="id"', 'varName="group"'),
                ('number="3.5"', 'number="3.5001"'),
                ('decimals="2"', 'decimals="1"'),
                ('text=".548"', 'text=".547"'),
                ("id group /", "group id /"),
            ],
        )

    def test_model_identity_and_structure(self):
        self.invalid(
            REG,
            [
                (SUMMARY, ""),
                (ANOVA, ANOVA * 2),
                (DEP, ""),
                ("Dependent Variable: id", "Dependent Variable: group"),
                ("(Constant), group", "(Constant), id"),
                ('text="Enter"', 'text="Stepwise"'),
                ("METHOD=ENTER", "ORIGIN /METHOD=ENTER"),
                ('varName="group"', 'varName="id"'),
                ('text="(Constant)"', 'text="group"'),
                ('text="Beta"', 'text="B"'),
                ('null="true"', 'null="false"'),
                ('text="Residual"', 'text="Total"'),
                ('text="-.717"', 'text=".717"'),
                ('text=".058" decimals="3"', 'text="0" decimals="0"'),
                ('number="9"', 'number="NaN"'),
            ],
        )

    def test_every_result_number_and_display_checked(self):
        for xml, count in [(DESC, 11), (REG, 23)]:
            matches = list(re.finditer(r'<cell number="([^"]+)" text="([^"]+)"', xml))[1:]
            self.assertEqual(len(matches), count)
            for i, match in enumerate(matches):
                for part in (1, 2):
                    start, end = match.span(part)
                    with self.subTest(i=i, part=part), self.assertRaises(AppError) as exc:
                        self.verify(xml[:start] + "9876" + xml[end:])
                    self.assertEqual(exc.exception.code, 5)

    @unittest.skipUnless(find_spec("pandas"), "需要 pandas 生成临时 SAV")
    def test_user_missing_and_different_pairing_same_marginal_distributions(self):
        import pandas as pd
        import pyreadstat

        sav = self.path.with_suffix(".sav")
        for group in ([1, 1, 2, 2, 2, 99], [1, 2, 2, 2, 1, 99]):
            frame = pd.DataFrame({"id": range(1, 7), "group": group})
            pyreadstat.write_sav(frame, str(sav), missing_ranges={"group": [99]})
            self.assertEqual(self.verify(DESC, sav)["valid_listwise"], 5)
            if group[1] == 1:
                self.assertEqual(self.verify(REG, sav)["n"], 5)
            else:
                with self.assertRaises(AppError) as exc:
                    self.verify(REG, sav)
                self.assertEqual(exc.exception.code, 5)
