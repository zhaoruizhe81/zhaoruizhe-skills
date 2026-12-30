import math
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import numpy as np
from scipy import stats

from spssq import data, effect_sizes, inference, results
from spssq.errors import AppError
from tests.test_inference import PARAMS, SAV

ROOT = Path(__file__).resolve().parents[1]
METHODS = ("one-sample-t", "paired-t", "independent-t")


def compute(method, *columns, **params):
    summary = inference._calculate(method, params, np.asarray(columns, dtype=float))
    return effect_sizes.calculate(method, summary)


class EffectSizeTests(unittest.TestCase):
    def test_same_contrast_and_different_hedges_corrections(self):
        one = compute("one-sample-t", [2, 3, 4], test_value=1)
        paired = compute("paired-t", [3, 6, 4], [2, 4, 1])
        self.assertEqual(one["cohens_d"], paired["cohens_d"])
        for effects, j in ((one, 1 / math.sqrt(math.pi)), (paired, math.sqrt(2 / math.pi))):
            self.assertEqual(effect_sizes.unverified(effects), [])
            for key, factor in (("cohens_d", 1), ("hedges_correction", j)):
                row = effects[key]
                self.assertAlmostEqual(row["standardizer"], 1 / factor, places=13)
                self.assertAlmostEqual(row["estimate"], 2 * factor, places=13)
                for limit, p in zip(row["ci95"], (0.975, 0.025), strict=True):
                    actual = stats.nct.cdf(2 * math.sqrt(3), 2, limit * math.sqrt(3) / factor)
                    self.assertAlmostEqual(actual, p, places=11)

    def test_unequal_groups_and_control_direction(self):
        x, group = [0, 2, 1, 3, 5], [1, 1, 2, 2, 2]
        forward = compute("independent-t", x, group, groups=[1, 2])
        reverse = compute("independent-t", x, group, groups=[2, 1])
        pooled, j = math.sqrt(10 / 3), math.sqrt(math.pi / 6)
        for key, sd in (("cohens_d", pooled), ("hedges_correction", pooled / j)):
            self.assertAlmostEqual(forward[key]["standardizer"], sd, places=13)
            self.assertAlmostEqual(forward[key]["estimate"], -2 / sd, places=13)
            self.assertAlmostEqual(reverse[key]["estimate"], 2 / sd, places=13)
            self.assertEqual(reverse[key]["ci95"], [-v for v in reversed(forward[key]["ci95"])])
        for effects, sd, df, diff in ((forward, 2, 2, -2), (reverse, math.sqrt(2), 1, 2)):
            glass = effects["glass_delta"]
            self.assertAlmostEqual(glass["standardizer"], sd, places=13)
            self.assertAlmostEqual(glass["estimate"], diff / sd, places=13)
            unit = math.sqrt(1 / 2 + 1 / 3)
            for limit, p in zip(glass["ci95"], (0.975, 0.025), strict=True):
                self.assertAlmostEqual(stats.nct.cdf(diff / sd / unit, df, limit / unit), p, places=11)

    def test_pair_order_and_large_common_origin(self):
        x, y = [0, 0, 1, 1, 1], [4, 3, 1, 0, 2]
        normal = compute("paired-t", x, y)
        shifted = compute("paired-t", [2**52 + v for v in y], [2**52 + v for v in x])
        for key, row in normal.items():
            self.assertEqual(shifted[key]["standardizer"], row["standardizer"])
            self.assertEqual(shifted[key]["estimate"], -row["estimate"])
            self.assertEqual(shifted[key]["ci95"], [-v for v in reversed(row["ci95"])])

    def test_units_and_case_order(self):
        def samples(unit, order):
            x = np.array([1, 3, 4, 4, 8])[order] * unit
            y = np.array([2, 1, 3, 2, 3])[order] * unit
            group = np.array([1, 1, 2, 2, 2])[order]
            return (
                compute("one-sample-t", x, test_value=unit),
                compute("paired-t", x, y),
                compute("independent-t", x, group, groups=[1, 2]),
            )

        reference = samples(1.0, [0, 1, 2, 3, 4])
        for unit in (1.0, 1e-200, 1e200):
            altered = samples(unit, [3, 1, 2, 4, 0])
            for method, before, after in zip(METHODS, reference, altered, strict=True):
                for key, row in before.items():
                    with self.subTest(unit=unit, method=method, key=key):
                        actual = after[key]
                        self.assertAlmostEqual(actual["standardizer"] / unit, row["standardizer"])
                        self.assertAlmostEqual(actual["estimate"], row["estimate"], places=12)
                        for a, b in zip(actual["ci95"], row["ci95"], strict=True):
                            self.assertAlmostEqual(a, b, places=12)

    def test_undefined_rows_and_failed_inversion_are_explicit(self):
        single = compute("one-sample-t", [2, 4], test_value=1)
        self.assertIsNone(single["hedges_correction"])
        self.assertEqual(effect_sizes.unverified(single), ["effect_sizes.hedges_correction"])
        two = compute("independent-t", [1, 2, 3, 4, 4], [1, 1, 1, 2, 2], groups=[1, 2])
        self.assertIsNone(two["glass_delta"])
        self.assertEqual(effect_sizes.unverified(two), ["effect_sizes.glass_delta"])
        with patch("spssq.effect_sizes.stats.nct.cdf", return_value=math.nan):
            failed = compute("one-sample-t", [2, 3, 4], test_value=1)
        self.assertEqual(failed["cohens_d"]["estimate"], 2)
        self.assertEqual(
            effect_sizes.unverified(failed),
            ["effect_sizes.cohens_d.ci95", "effect_sizes.hedges_correction.ci95"],
        )


def independent_tables():
    # At t=0 the noncentrality limits are normal quantiles for any df.
    sd = math.sqrt(10 / 3)
    limit = 1.959963984540054 * math.sqrt(5 / 6)
    j = math.sqrt(math.pi / 6)
    summary = ET.fromstring(
        '<pivotTable><dimension axis="row"><category text="score">'
        '<category text="Std. Deviation"><cell decimals="5"/></category>'
        "</category></dimension></pivotTable>"
    )
    title = "Independent Samples Effect Sizes"
    table = ET.Element("pivotTable", subType=title, text=title)
    rows = ET.SubElement(table, "dimension", axis="row", text="Variables")
    group = ET.SubElement(rows, "group", text="score", varName="score", variable="true")
    for name, denominator, upper in [
        ("Cohen's d", sd, limit),
        ("Hedges' correction", sd / j, limit * j),
        ("Glass's delta", 2.0, limit),
    ]:
        row = ET.SubElement(group, "category", text=name)
        cols = ET.SubElement(row, "dimension", text="Statistics", axis="column")
        standardizer = ET.SubElement(cols, "category", text="Standardizer")
        ET.SubElement(
            ET.SubElement(standardizer, "footnote"),
            "note",
            text=(
                "The denominator used in estimating the effect sizes. \\n"
                "Cohen's d uses the pooled standard deviation. \\n"
                "Hedges' correction uses the pooled standard deviation, plus a correction factor. \\n"
                "Glass's delta uses the sample standard deviation of the control group."
            ),
        )
        ET.SubElement(
            standardizer, "cell", decimals="5", number=str(denominator), text=f"{denominator:.5f}"
        )
        point = ET.SubElement(cols, "category", text="Point Estimate")
        ET.SubElement(point, "cell", decimals="3", number="0", text=".000")
        interval = ET.SubElement(cols, "group", text="95% Confidence Interval")
        for label, value in (("Lower", -upper), ("Upper", upper)):
            col = ET.SubElement(interval, "category", text=label)
            ET.SubElement(col, "cell", decimals="3", number=str(value), text=f"{value:.3f}")
    return [summary, table]


class TableTests(unittest.TestCase):
    def setUp(self):
        effects = compute("independent-t", [-1, 1, -2, 0, 2], [1, 1, 2, 2, 2], groups=[1, 2])
        self.report = dict(
            method="independent-t",
            params=PARAMS["independent-t"],
            statistics=dict(effect_sizes=effects),
        )
        self.aliases = {"score": {"score"}, "x": {"x"}}
        self.tables = independent_tables()
        effect_sizes.verify(self.tables, self.report, self.aliases)

    def reject(self, tables):
        with self.assertRaises(AppError) as error:
            effect_sizes.verify(tables, self.report, self.aliases)
        self.assertEqual(error.exception.code, 5)

    def test_every_raw_value_and_display(self):
        for i in range(12):
            for field in ("number", "text", "decimals", "format"):
                with self.subTest(cell=i, field=field):
                    tables = deepcopy(self.tables)
                    cell = list(tables[-1].iter("cell"))[i]
                    # A raw-value change can be invisible at the displayed precision.
                    altered = str(float(cell.get("number")) + 0.000002)
                    cell.set(
                        field, dict(number=altered, text="9.999", decimals="1", format="pct")[field]
                    )
                    self.reject(tables)

    def test_interval_text_must_agree_with_both_sides_of_a_rounding_boundary(self):
        # The two limits agree within the numerical inversion tolerance but
        # round differently at three decimals. Neither display is defensible.
        self.report["statistics"]["effect_sizes"]["cohens_d"]["ci95"][1] = 1.78950001
        upper = list(self.tables[-1].iter("cell"))[3]
        upper.set("number", "1.78949999")
        for text in ("1.789", "1.790"):
            upper.set("text", text)
            self.reject(self.tables)
        upper.set("number", "1.78950002")
        effect_sizes.verify(self.tables, self.report, self.aliases)

    def test_labels_footnotes_order_shape_and_missing_calculation(self):
        for i, node in enumerate(self.tables[-1].iter()):
            if "text" in node.attrib and node.tag != "cell":
                with self.subTest(tag=node.tag, label=node.get("text")):
                    tables = deepcopy(self.tables)
                    list(tables[-1].iter())[i].set("text", "unrelated")
                    self.reject(tables)
        for change in ("hide", "variable", "swap", "duplicate", "missing", "bounds", "footnote"):
            with self.subTest(change=change):
                tables = deepcopy(self.tables)
                group = tables[-1][0][0]
                if change == "hide":
                    group[0].set("hide", "true")
                elif change == "variable":
                    group.set("varName", "x")
                elif change == "swap":
                    group[0], group[1] = group[1], group[0]
                elif change == "duplicate":
                    group.append(deepcopy(group[0]))
                elif change == "missing":
                    del group[-1]
                elif change == "bounds":
                    bounds = group[-1][0][-1]
                    bounds[0], bounds[1] = bounds[1], bounds[0]
                else:
                    del group[1][0][0][0]
                self.reject(tables)
        self.report["statistics"]["effect_sizes"]["glass_delta"] = None
        self.reject(self.tables)

    def test_stale_denominators_with_unchanged_standardized_values(self):
        self.report["statistics"]["effect_sizes"] = compute(
            "independent-t", [-10, 10, -20, 0, 20], [1, 1, 2, 2, 2], groups=[1, 2]
        )
        self.reject(self.tables)


class CaptureTests(unittest.TestCase):
    def test_survey_sav_only(self):
        for method, d in zip(
            METHODS, (0.19330623087269, -0.39025913539343, -0.47661985757584), strict=True
        ):
            with self.subTest(method=method):
                report = inference.analyze(SAV, method, PARAMS[method])
                effects = report["statistics"]["effect_sizes"]
                self.assertAlmostEqual(effects["cohens_d"]["estimate"], d, places=12)
                self.assertEqual(effect_sizes.unverified(effects), [])
                self.assertFalse(report["validated"])
                self.assertIn("oxml", report["unverified"])

    def test_sav_report_names_only_the_undefined_row(self):
        sample = {"score": [1, 2, 3, 4, 4], "binary": [1, 1, 1, 2, 2]}
        with patch("spssq.stat_checks._sample", return_value=({"rows": 5}, sample)):
            report = inference.analyze(SAV, "independent-t", PARAMS["independent-t"])
        missing = [key for key in report["unverified"] if key.startswith("effect_sizes")]
        self.assertEqual(missing, ["effect_sizes.glass_delta"])
        self.assertIsNone(report["statistics"]["effect_sizes"]["glass_delta"])

    def test_local_ibm_tables_and_pair_direction(self):
        captures = [
            (ROOT / "runs" / language / method, method)
            for language in ("stat06", "stat06-zh")
            for method in METHODS
        ]
        captures.append((ROOT / "runs/trial09/demo/output/Q1", "independent-t"))
        available = [
            (folder, method) for folder, method in captures if (folder / "output.xml").is_file()
        ]
        if not available:
            self.skipTest("本机没有 IBM t 检验输出")
        counts = {"one-sample-t": (3, 18), "paired-t": (4, 27), "independent-t": (3, 36)}
        for folder, method in available:
            with self.subTest(folder=folder):
                sav, xml = folder / "input.sav", folder / "output.xml"
                report = inference.analyze(sav, method, PARAMS[method], xml)
                self.assertTrue(report["validated"])
                self.assertFalse(any(k.startswith("effect_sizes") for k in report["unverified"]))
                checked = report["oxml_checked"]
                self.assertEqual((checked["tables"], checked["cells"]), counts[method])
                tables = inference._tables(xml, report)
                aliases = results._aliases(data.describe(sav))
                group = tables[-1][0][0]
                if method == "paired-t":
                    group[0].set("text", "y - x")
                else:
                    group.set("varName", "x")
                    group.set("text", "x")
                with self.assertRaises(AppError):
                    effect_sizes.verify(tables, report, aliases)
