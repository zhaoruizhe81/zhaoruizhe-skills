import math
import unittest
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import pyreadstat

from spssq import inference, questionnaire, stat_checks
from spssq.errors import AppError


class NumericStabilityTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.sav = Path(directory.name) / "sample.sav"

    def save(self, **columns):
        pyreadstat.write_sav(pd.DataFrame(columns), str(self.sav))

    def compute(self, method, **params):
        module = questionnaire if method in questionnaire.METHODS else inference
        return module.analyze(self.sav, method, params)["statistics"]

    def test_near_collinearity_is_rejected_in_both_orders(self):
        x = list(range(6))
        z = [1, 0, 0, 1, 2, 1]
        w = [2**46 * i + j for i, j in zip(x, z, strict=True)]
        self.save(x=x, z=z, w=w, y=[1, 4, 4, 3, 0, 1])
        for names in (["x", "w"], ["w", "x"]):
            with self.subTest(names=names), self.assertRaisesRegex(AppError, "共线|秩不足"):
                self.compute("regression", dependent="y", predictors=names)
        for names in (["x", "z"], ["z", "x"]):
            fit = self.compute("regression", dependent="y", predictors=names)
            term = fit["coefficients"]["predictors"][names.index("z")]
            self.assertAlmostEqual(term["b"], -17 / 8)
            self.assertAlmostEqual(term["p"], 0.04855002638608286)
            self.assertAlmostEqual(fit["anova"]["residual"]["ss"], 39 / 14)

    def test_predictor_units_do_not_change_ols(self):
        y = [1, 2, 3, 4, 4]
        for unit in (1.0, 1e-200, 1e200):
            x = [unit * i for i in [1, 1, 2, 2, 2]]
            self.save(x=x, y=y)
            fit = self.compute("regression", dependent="y", predictors=["x"])
            simple = stat_checks._fit(y, x)
            for term in (fit["coefficients"]["predictors"][0], simple["coefficients"]["predictor"]):
                self.assertAlmostEqual(term["b"] * unit, 13 / 6)
                self.assertAlmostEqual(term["p"], 0.031874195103557)

    def test_levene_balanced_two_point_samples(self):
        for unit in (1, 10, 1e-200):
            values = [0] * 3 + [0.1] * 3 + [0] * 3 + [1] * 3
            self.save(x=[v * unit for v in values], g=[1] * 6 + [2] * 6)
            result = self.compute("independent-t", variable="x", group="g", groups=[1, 2])
            self.assertIsNone(result["levene"])
            self.assertAlmostEqual(result["welch"]["p"], 0.1005013008972518)
            self.assertAlmostEqual(result["equal_variances"]["p"], 0.07308610736197194)

    def test_t_tests_are_invariant_to_units(self):
        for unit in (1, 1e-162, 1e-200, 1e-300, 1e200):
            self.save(
                x=[v * unit for v in [0, 1, 3, 4, 4]],
                y=[0.0] * 5,
                g=[1, 1, 1, 2, 2],
            )
            for result in (
                self.compute("one-sample-t", variable="x", test_value=0),
                self.compute("paired-t", x="x", y="y"),
            ):
                self.assertAlmostEqual(result["p"], 0.04179468045604528)
                self.assertAlmostEqual(result["ci95"][0] / unit, 0.14440533370095965)
                self.assertAlmostEqual(result["sample"]["stddev"] / unit, math.sqrt(3.3))
            two = self.compute("independent-t", variable="x", group="g", groups=[1, 2])
            self.assertAlmostEqual(two["welch"]["df"], 2)
            self.assertAlmostEqual(two["levene"]["f"], 60 / 13)

    def test_unrepresentable_dispersion_is_not_silently_rounded(self):
        self.save(x=[v * 1e-323 for v in [0, 1, 3, 4, 4]])
        with self.assertRaisesRegex(AppError, "标准差|标准误"):
            self.compute("one-sample-t", variable="x", test_value=0)
        self.save(x=[1, 2, 3, 4], y=[v * 1e-200 for v in [2, 1, 4, 3]])
        with self.assertRaisesRegex(AppError, "平方和"):
            self.compute("regression", dependent="y", predictors=["x"])
        with self.assertRaises(AppError):
            self.compute("reliability", variables=["x", "y"])

    def test_tiny_nonconstant_descriptive_does_not_validate_zero_sd(self):
        from tests.test_stat_checks import col, document, row

        self.save(x=[i * 1e-200 for i in range(6)])
        xml = self.sav.with_suffix(".xml")
        for raw in ("1.87082869338697e-200", "0"):
            fields = (
                col("N", 6)
                + col("Minimum", 0)
                + col("Maximum", "5e-200", "0.000")
                + col("Mean", "2.5e-200", "0.000")
                + col("Std. Deviation", raw, "0.000")
            )
            body = (
                '<pivotTable subType="Descriptive Statistics" text="Descriptive Statistics">'
                '<dimension axis="row" text="Variables">'
                + row("x", fields, True)
                + row("Valid N (listwise)", col("N", 6))
                + "</dimension></pivotTable>"
            )
            xml.write_text(
                document(
                    "Descriptives", "DESCRIPTIVES VARIABLES=x.", "All non-missing data are used.", body
                ),
                encoding="utf-8",
            )
            if raw == "0":
                with self.assertRaises(AppError):
                    stat_checks.verify_descriptives(xml, self.sav, ["x"])
            else:
                report = stat_checks.verify_descriptives(xml, self.sav, ["x"])
                self.assertAlmostEqual(report["variables"]["x"]["stddev"] / 1e-200, math.sqrt(3.5))

    def test_item_deletion_agrees_with_reduced_scale(self):
        for unit in (10**8, 10**9, 2**60):
            self.save(a=[0, unit, unit, 0], b=[1, 1, 2, 2], c=[1, 2, 1, 2])
            reduced = self.compute("reliability", variables=["b", "c"])
            self.assertAlmostEqual(reduced["alpha"], 0)
            for names in (["a", "b", "c"], ["c", "a", "b"]):
                item = self.compute("reliability", variables=names)["items"]["a"]
                self.assertAlmostEqual(item["alpha_if_deleted"], reduced["alpha"])
                self.assertAlmostEqual(item["variance_if_deleted"], 2 / 3)
                self.assertAlmostEqual(item["corrected_item_total"], 0)

    def test_constant_totals_and_item_deletion_in_any_order(self):
        # Every row is a permutation of the same three scores.
        for unit in (1, 10, 1e-80):
            rows = [(1, 4, 1.2), (1, 1.2, 4), (4, 1, 1.2), (4, 1.2, 1)]
            if unit == 10:
                rows.reverse()
            self.save(
                **{name: [row[i] * unit for row in rows] for i, name in enumerate("abc")},
                d=[i * unit for i in range(1, 5)],
            )
            for order in permutations("abc"):
                with self.subTest(unit=unit, order=order):
                    with self.assertRaisesRegex(AppError, "总分"):
                        self.compute("reliability", variables=list(order))
                    result = self.compute("reliability", variables=[*order, "d"])
                    item = result["items"]["d"]
                    self.assertEqual(item["variance_if_deleted"], 0)
                    self.assertIsNone(item["alpha_if_deleted"])
                    self.assertIsNone(item["corrected_item_total"])

    def test_small_real_total_variation_survives_cancellation(self):
        self.save(a=[1, 2, 3, 4], b=[4, 3, 2, 1], c=[0, 1e-20, 0, 1e-20], d=[1, 2, 3, 4])
        for order in ("abcd", "cabd"):
            item = self.compute("reliability", variables=list(order))["items"]["d"]
            self.assertAlmostEqual(item["variance_if_deleted"] / 1e-40, 1 / 3)
            self.assertAlmostEqual(item["corrected_item_total"], 1 / math.sqrt(5))
            self.assertIsNotNone(item["alpha_if_deleted"])

    def test_distinct_decimal_items_with_the_same_total(self):
        self.save(a=[1.1, 2.1, 3.1, 4.1], b=[1, 2, 1, 1], c=[4.9, 2.9, 2.9, 1.9], d=[2, 2, 3, 4])
        with self.assertRaisesRegex(AppError, "总分"):
            self.compute("reliability", variables=list("abc"))
        item = self.compute("reliability", variables=list("abcd"))["items"]["d"]
        self.assertEqual(item["variance_if_deleted"], 0.0)
        self.assertIsNone(item["corrected_item_total"])
        self.assertIsNone(item["alpha_if_deleted"])

    def test_kaiser_boundary_is_order_independent(self):
        self.save(a=[1, 1, 1, 1, 2, 2], b=[1, 1, 2, 2, 1, 2], c=[1, 1, 1, 1, 1, 2])
        for names in permutations("abc"):
            result = self.compute("factor", variables=list(names))
            self.assertEqual(result["factors"], 1)
            self.assertAlmostEqual(result["cumulative_percent"][0], 100 * (1 + math.sqrt(0.6)) / 3)
        self.assertEqual(self.compute("factor", variables=list("bca"), factors=2)["factors"], 2)

    def test_orthogonal_items_have_no_kmo(self):
        pairs = list(product(range(5), repeat=2))
        self.save(
            a=[1 + (i == 0) for i, j in pairs],
            b=[1 + (j == 0) for i, j in pairs],
            c=[1 + ((i + j) % 5 == 0) for i, j in pairs],
        )
        for options in ({}, {"factors": 2}):
            with self.assertRaisesRegex(AppError, "KMO"):
                self.compute("factor", variables=list("abc"), **options)

    def test_varimax_orthogonal_item_does_not_rotate_other_loadings(self):
        columns = dict(
            a=[1, 1, 2, 1, 1, 2], b=[1, 1, 3, 2, 2, 1], c=[1, 3, 2, 1, 2, 3], d=[1] * 3 + [2] * 3
        )
        for rows in (range(6), [5, 0, 2, 3, 4, 1]):
            self.save(**{name: [col[i] for i in rows] for name, col in columns.items()})
            for order in permutations("abcd"):
                with self.subTest(order=order, rows=rows):
                    out = self.compute("factor", variables=list(order))
                    self.assertEqual(out["factors"], 2)
                    self.assertIsNone(out["kmo_per_item"][order.index("d")])
                    self.assertEqual(out["communalities"][order.index("d")], 0)
                    first, second = out["rotated_loadings"][order.index("c")]
                    self.assertAlmostEqual(first, 0.8712758230372559, places=12)
                    self.assertAlmostEqual(second, -0.36094506107195085, places=12)

    def test_zero_pearson_probability_is_one_in_all_three_methods(self):
        for rows in (range(5), [1, 3, 0, 4, 2]):
            self.save(x=[i + 1 for i in rows], y=[[1, 2, 3, 2, 1][i] for i in rows])
            pair = self.compute("paired-t", x="x", y="y")["correlation"]
            pearson = self.compute("pearson", x="x", y="y")
            matrix = self.compute("correlations", variables=["y", "x"])
            self.assertEqual(pair, {"r": 0.0, "p": 1.0})
            self.assertEqual((pearson["r"], pearson["p"]), (0, 1))
            self.assertEqual((matrix["correlations"][0][1], matrix["p_values"][0][1]), (0, 1))

    def test_nonzero_correlations_smaller_than_roundoff_are_not_clipped(self):
        for rows in (range(4), [1, 3, 2, 0]):
            self.save(x=[i + 1 for i in rows], y=[[0, 1, 1, 1e-20][i] for i in rows])
            pair = self.compute("paired-t", x="x", y="y")["correlation"]
            pearson = self.compute("pearson", x="y", y="x")
            matrix = self.compute("correlations", variables=["x", "y"])
            for r in (pair["r"], pearson["r"], matrix["correlations"][0][1]):
                self.assertAlmostEqual(r / 1e-20, 1.5 / math.sqrt(5), places=12)

    def test_matrix_pearson_is_symmetric_across_units(self):
        for unit in (1.0, 1e-200, 1e200):
            self.save(x=[v * unit for v in [1, 2, 3, 4]], y=[2, 1, 4, 3])
            matrix = self.compute("correlations", variables=["x", "y"])
            for key, value in [("correlations", 0.6), ("p_values", 0.4)]:
                self.assertEqual(matrix[key][0][1], matrix[key][1][0])
                self.assertAlmostEqual(matrix[key][0][1], value)
            self.assertIsNone(matrix["p_values"][0][0])

    def test_unreliable_pearson_significance_is_rejected(self):
        for x, y in [
            ([1, 1, 2], [2, 2, 5]),
            ([0, 10**8, 2 * 10**8], [0, 10**8, 2 * 10**8 + 1]),
            (list(range(500)), [i + i % 2 for i in range(500)]),
        ]:
            self.save(x=x, y=y)
            with self.assertRaisesRegex(AppError, "Pearson"):
                self.compute("correlations", variables=["x", "y"])
            with self.assertRaisesRegex(AppError, "Pearson"):
                self.compute("pearson", x="x", y="y")
