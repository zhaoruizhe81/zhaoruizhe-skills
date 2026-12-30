import math
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import pyreadstat

from spssq.errors import AppError
from spssq.inference import analyze

SHIFT = 2**52


class TranslationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.sav = Path(directory.name) / "shift.sav"

    def compute(self, method, params, **columns):
        pyreadstat.write_sav(pd.DataFrame(columns), str(self.sav))
        return analyze(self.sav, method, params)["statistics"]

    def test_single_sample_translates_with_test_value(self):
        values = [0, 0, 1, 1, 1]
        for offset in (0, SHIFT):
            result = self.compute(
                "one-sample-t", dict(variable="x", test_value=offset), x=[offset + v for v in values]
            )
            self.assertAlmostEqual(result["difference"], 0.6)
            self.assertAlmostEqual(result["std_error"], math.sqrt(0.06))
            self.assertAlmostEqual(result["t"], math.sqrt(6))
            self.assertAlmostEqual(result["p"], 0.07048399691021992)
            self.assertAlmostEqual(result["ci95"][0], -0.08008738065825571)
        zero = self.compute(
            "one-sample-t", dict(variable="x", test_value=0), x=[SHIFT + v for v in values]
        )
        self.assertEqual(zero["difference"], SHIFT + 1)
        self.assertEqual(zero["ci95"], [SHIFT, SHIFT + 1])

    def test_independent_t_and_anova(self):
        columns = dict(x=[SHIFT + v for v in [0, 0, 1, 1, 1, 1, 2, 3, 0, 1]], g=[1] * 5 + [2] * 5)
        params = dict(variable="x", group="g")
        t = self.compute("independent-t", dict(params, groups=[1, 2]), **columns)
        for row in ("equal_variances", "welch"):
            self.assertAlmostEqual(t[row]["difference"], -0.8)
            self.assertAlmostEqual(t[row]["t"], -math.sqrt(2))
        self.assertAlmostEqual(t["levene"]["f"], 100 / 43)
        anova = self.compute("anova", params, **columns)
        self.assertAlmostEqual(anova["between"]["f"], 2)
        self.assertAlmostEqual(anova["between"]["p"], t["equal_variances"]["p"])

    def test_pearson_paired_and_linear_by_linear(self):
        columns = dict(x=[SHIFT + v for v in [0, 0, 1, 1, 1]], y=[SHIFT + v for v in [4, 3, 1, 0, 2]])
        params = dict(x="x", y="y")
        pearson = self.compute("pearson", params, **columns)
        paired = self.compute("paired-t", params, **columns)
        for stats in (pearson, paired["correlation"]):
            self.assertAlmostEqual(stats["r"], -math.sqrt(0.75))
            self.assertAlmostEqual(stats["p"], 0.057668885622437)
        self.assertAlmostEqual(paired["difference"], -1.4)
        self.assertAlmostEqual(paired["t"], -1.509658824848138)
        chi = self.compute("chi-square", dict(row="x", column="y"), **columns)
        self.assertAlmostEqual(chi["linear_by_linear"]["value"], 3)

    def test_small_paired_differences_after_one_large_pair(self):
        paired = self.compute(
            "paired-t",
            dict(x="x", y="y"),
            x=[SHIFT, 0, 1, 2, 3],
            y=[SHIFT, 0.1, 1.1, 2.2, 3.2],
        )
        self.assertAlmostEqual(paired["difference"], -0.12)
        self.assertAlmostEqual(paired["std_error"], math.sqrt(0.0014))

    def test_constant_decimal_pair_differences_are_not_significant(self):
        for unit in (1, 10, 100, 0.1, 1e-200, 1e100):
            for rows in (range(4), [3, 1, 0, 2]):
                x = [unit * (i + 1.1) for i in rows]
                y = [unit * (i + 1) for i in rows]
                for a, b in ((x, y), (y, x)):
                    with self.subTest(x=a, y=b), self.assertRaisesRegex(AppError, "标准误|差值"):
                        self.compute("paired-t", dict(x="x", y="y"), x=a, y=b)

    def test_paired_t_preserves_small_real_variation(self):
        for base, step in [(0, 1e-200), (SHIFT, 1), (0, 1e-15)]:
            paired = self.compute(
                "paired-t",
                dict(x="x", y="y"),
                x=[base + i * step for i in (1, 1, 1, 2)],
                y=[base] * 4,
            )
            self.assertAlmostEqual(paired["std_error"] / step, 0.25)
            self.assertAlmostEqual(paired["t"], 5.0)
        translated = self.compute(
            "paired-t",
            dict(x="x", y="y"),
            x=[SHIFT + i for i in (1, 2, 3, 5)],
            y=[SHIFT + i for i in (0, 1, 2, 3)],
        )
        self.assertAlmostEqual(translated["t"], 5.0)
        # Only the first pair differs from the others, by a representable small term.
        small = self.compute("paired-t", dict(x="x", y="y"), x=[1, 2, 3, 4], y=[1e-20, 1, 2, 3])
        self.assertAlmostEqual(small["std_error"] / 1e-20, 0.25)

    def test_equal_group_means_and_small_true_contrasts(self):
        for difference in (0.0, 1e-20):
            for b in ([1, 0, difference], [difference, 0, 1]):
                cols = dict(x=[0, 0, 1, *b], g=[1] * 3 + [2] * 3)
                params = dict(variable="x", group="g")
                t = self.compute("independent-t", dict(params, groups=[1, 2]), **cols)
                anova = self.compute("anova", params, **cols)
                self.assertAlmostEqual(t["welch"]["difference"] / 1e-20, -difference / 3e-20)
                self.assertAlmostEqual(anova["between"]["ss"] / 1e-40, (difference / 1e-20) ** 2 / 6)

    def test_regression_with_translated_predictor_or_response(self):
        params = dict(dependent="y", predictors=["x", "z"])
        for dx, dy in [(0, 0), (SHIFT, 0), (0, SHIFT)]:
            with self.subTest(dx=dx, dy=dy):
                result = self.compute(
                    "regression",
                    params,
                    x=[dx + v for v in range(6)],
                    z=[1, 0, 0, 1, 2, 1],
                    y=[dy + v for v in [7, 4, 2, 1, 5, 0]],
                )
                # Exact OLS coefficients are (523/112, -163/112, 41/16) at the original origin.
                coef = result["coefficients"]
                x, z = coef["predictors"]
                self.assertAlmostEqual(x["b"], -163 / 112)
                self.assertAlmostEqual(x["std_error"], 0.3650537538463054)
                self.assertAlmostEqual(z["b"], 41 / 16)
                self.assertAlmostEqual(z["p"], 0.066492444007674)
                self.assertAlmostEqual(result["model"]["r_squared"], 0.8487696514012306)
                self.assertAlmostEqual(result["anova"]["residual"]["ss"], 295 / 56)
                self.assertAlmostEqual(result["anova"]["regression"]["p"], 0.058810981830098)
                intercept = coef["intercept"]
                self.assertAlmostEqual(intercept["b"] / (dy + (523 + 163 * dx) / 112), 1, places=13)
                if dx:
                    self.assertAlmostEqual(intercept["std_error"] / dx, x["std_error"])
                    self.assertAlmostEqual(intercept["t"], -x["t"])

    def test_translated_exact_fit_and_collinearity(self):
        x = [SHIFT + v for v in range(6)]
        y = [1, 3, 5, 7, 9, 11]
        with self.assertRaisesRegex(AppError, "完全拟合"):
            self.compute("regression", dict(dependent="y", predictors=["x"]), x=x, y=y)
        with self.assertRaisesRegex(AppError, "秩不足"):
            self.compute(
                "regression", dict(dependent="z", predictors=["x", "y"]), x=x, y=y, z=[1, 0, 0, 1, 2, 1]
            )
