import unittest
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import Element

import pandas as pd
import pyreadstat

from spssq import inference, questionnaire, stat_checks
from spssq.errors import AppError


class CaseOrderTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.sav = Path(directory.name) / "order.sav"

    def save(self, order, **columns):
        data = {name: [values[i] for i in order] for name, values in columns.items()}
        pyreadstat.write_sav(pd.DataFrame(data), str(self.sav))

    def compute(self, method, **params):
        module = questionnaire if method in questionnaire.METHODS else inference
        return module.analyze(self.sav, method, params)["statistics"]

    def test_zero_contrast_and_effect_sizes_in_any_order(self):
        zero = Element("cell", number="0", text=".000", decimals="3")
        reference = {}
        for order in permutations(range(4)):
            self.save(order, x=[0.01, -0.01, 2, -2], a=[0.01, -0.01, 3, 1], b=[0, 0, 1, 3])
            for method, params in (
                ("one-sample-t", dict(variable="x", test_value=0)),
                ("paired-t", dict(x="a", y="b")),
            ):
                result = self.compute(method, **params)
                self.assertEqual(result["sample"]["mean"], 0)
                self.assertEqual((result["difference"], result["t"], result["p"]), (0, 0, 1))
                for effect in result["effect_sizes"].values():
                    self.assertEqual(effect["estimate"], 0)
                    stat_checks._check_value(zero, effect["estimate"], "estimate", None)
                self.assertEqual(result, reference.setdefault(method, result))

    def test_nonzero_remainder_across_scales(self):
        zero = Element("cell", number="0", text=".000", decimals="3")
        for small in (1, 1e-20):
            for order in permutations(range(3)):
                self.save(order, x=[1e16, small, -1e16], a=[1e16, small, -1e16], b=[1, 0, -1])
                for result in (
                    self.compute("one-sample-t", variable="x", test_value=0),
                    self.compute("paired-t", x="a", y="b"),
                ):
                    self.assertEqual(result["difference"], small / 3)
                    self.assertEqual(result["sample"]["mean"], small / 3)
                    d = result["effect_sizes"]["cohens_d"]["estimate"]
                    self.assertAlmostEqual(d / (small / 3e16), 1, places=14)
                    with self.assertRaisesRegex(AppError, "原始值"):
                        stat_checks._check_value(zero, d, "estimate", None)

    def test_near_perfect_pearson_uses_unrounded_tail(self):
        # For four cases the exact two-sided p is 1 - |r|. This value was
        # evaluated from the integer cross-products with 60 decimal digits.
        expected = 9.566325505648756682596756501684e-16
        for sign in (1, -1):
            reference = None
            for order in permutations(range(4)):
                self.save(order, x=range(4), y=[sign * (5600000 * i + (i == 3)) for i in range(4)])
                pair = self.compute("paired-t", x="x", y="y")["correlation"]
                direct = self.compute("pearson", x="y", y="x")
                matrix = self.compute("correlations", variables=["x", "y"])
                self.assertEqual(pair["r"], sign * (1 - expected))
                self.assertAlmostEqual(pair["p"] / expected, 1, places=13)
                self.assertEqual((direct["r"], direct["p"]), (pair["r"], pair["p"]))
                self.assertEqual(matrix["correlations"][0][1], pair["r"])
                self.assertEqual(matrix["p_values"][1][0], pair["p"])
                if reference is None:
                    reference = pair
                self.assertEqual(pair, reference)

    def test_pearson_rounding_to_one_never_produces_a_spurious_probability(self):
        for order in permutations(range(3)):
            self.save(order, x=[0, 10**8, 2 * 10**8], y=[0, 10**8, 2 * 10**8 + 1])
            for method, params in (
                ("pearson", dict(x="x", y="y")),
                ("correlations", dict(variables=["y", "x"])),
            ):
                with self.assertRaisesRegex(AppError, "Pearson") as error:
                    self.compute(method, **params)
                self.assertEqual(error.exception.code, 2)
            report = inference.analyze(self.sav, "paired-t", dict(x="x", y="y"))
            self.assertNotIn("correlation", report["statistics"])
            self.assertIn("correlation", report["unverified"])
            self.assertEqual(report["statistics"]["difference"], -1 / 3)

    def test_group_means_and_questionnaire_deletion_recover_small_remainder(self):
        for order in (range(6), [1, 0, 2, 5, 3, 4], reversed(range(6))):
            self.save(
                list(order),
                x=[1e16, 1, -1e16, 2, 3, 4],
                g=[1, 1, 1, 2, 2, 2],
                y=[1, 3, 2, 5, 3, 1],
            )
            params = dict(variable="x", group="g")
            two = self.compute("independent-t", **params, groups=[1, 2])
            anova = self.compute("anova", **params)
            for result in (two, anova):
                self.assertEqual(result["groups"][0]["mean"], 1 / 3)
            self.assertEqual(two["welch"]["difference"], -8 / 3)
            self.assertAlmostEqual(anova["between"]["ss"], 32 / 3)
            items = self.compute("reliability", variables=["x", "g", "y"])["items"]
            self.assertEqual(items["y"]["mean_if_deleted"], 19 / 6)

    def test_simple_regression_distinguishes_zero_from_a_tiny_slope(self):
        for change in (0.0, 1e-20, -1e-20):
            for order in (range(4), [3, 1, 2, 0], [2, 0, 3, 1]):
                x, y = [1, 2, 3, 4], [0, 1, 1, change]
                self.save(order, x=x, y=y)
                fit = self.compute("regression", dependent="y", predictors=["x"])
                simple = stat_checks._fit([y[i] for i in order], [x[i] for i in order])
                for term in (
                    fit["coefficients"]["predictors"][0],
                    simple["coefficients"]["predictor"],
                ):
                    # Sxy = 1.5 * change, Sxx = 5.
                    self.assertEqual(term["b"], 0.3 * change)
                    self.assertEqual(term["p"], 1)
                self.assertEqual(fit["model"], simple["model"])
                self.assertEqual(fit["anova"]["regression"]["ss"] == 0, change == 0)

    def test_multivariate_results_are_invariant_to_case_order(self):
        reference = {}
        for order in (range(8), [2, 0, 3, 5, 1, 6, 4, 7], list(reversed(range(8)))):
            self.save(
                order,
                x=[0.1, 3.1, 1, 1.02, -4.1, 0.7, 1.1, -0.2],
                y=[5, 0.2, 6, -3.2, 0.1, 9, 1, 0.5],
                z=[0.5, 1, 3.1, -2.5, 0.3, 2, 3, 1],
                g=[1, 2, 1, 1, 2, 1, 2, 2],
            )
            for method, params in (
                ("regression", dict(dependent="y", predictors=["z", "x"])),
                ("independent-t", dict(variable="x", group="g", groups=[2, 1])),
                ("anova", dict(variable="x", group="g")),
                ("chi-square", dict(row="z", column="g")),
                ("factor", dict(variables=["x", "y", "z"], factors=2)),
                ("reliability", dict(variables=["x", "y", "z"])),
                ("correlations", dict(variables=["x", "y", "z"])),
            ):
                result = self.compute(method, **params)
                self.assertEqual(result, reference.setdefault(method, result), method)
