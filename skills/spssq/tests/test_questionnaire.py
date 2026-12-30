import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd
import pyreadstat

from spssq.errors import AppError
from spssq.questionnaire import METHODS, analyze

ROOT = Path(__file__).resolve().parents[1]
SAV = ROOT / "examples/data/survey.sav"
NAMES = [f"q{i}" for i in range(1, 7)]
PARAMS = {"variables": NAMES}
OMS = "http://www.ibm.com/software/analytics/spss/xml/oms"


class QuestionnaireTests(unittest.TestCase):
    def test_reliability(self):
        result = analyze(SAV, "reliability", PARAMS)
        self.assertFalse(result["validated"])
        self.assertIn("oxml", result["unverified"])
        self.assertIn("spv", result["unverified"])
        self.assertEqual((result["n"], result["excluded"], result["statistics"]["n_items"]), (60, 0, 6))
        result = result["statistics"]
        self.assertAlmostEqual(result["alpha"], 0.838464510237769)
        self.assertAlmostEqual(result["standardized_alpha"], 0.838053875276658)
        first = result["items"]["q1"]
        self.assertAlmostEqual(first["corrected_item_total"], 0.657582241885848)
        self.assertAlmostEqual(first["squared_multiple_correlation"], 0.68433193616833)
        self.assertAlmostEqual(first["mean_if_deleted"], 15.6333333333333)
        self.assertAlmostEqual(first["variance_if_deleted"], 16.4056497175141)
        for item, values in result["items"].items():
            reduced = analyze(SAV, "reliability", {"variables": [n for n in NAMES if n != item]})
            self.assertAlmostEqual(values["alpha_if_deleted"], reduced["statistics"]["alpha"])
        json.dumps(result, allow_nan=False)

    def test_pearson_two_sided_reordered(self):
        res = analyze(SAV, "correlations", {"variables": ["Q3", "q1", "q4"]})["statistics"]
        self.assertAlmostEqual(res["correlations"][0][1], 0.81439162)
        self.assertAlmostEqual(res["p_values"][1][0] / 2.49142115361926e-15, 1)
        self.assertAlmostEqual(res["p_values"][0][2], 0.075950344940978)
        self.assertIsNone(res["p_values"][0][0])
        json.dumps(res, allow_nan=False)

    def test_kaiser_two_components(self):
        res = analyze(SAV, "factor", PARAMS)["statistics"]
        self.assertEqual(res["factors"], 2)
        self.assertAlmostEqual(res["kmo"], 0.773325684947683)
        self.assertAlmostEqual(res["kmo_per_item"][0], 0.768968017470867)
        bartlett = res["bartlett"]
        self.assertEqual(bartlett["df"], 15)
        self.assertAlmostEqual(bartlett["chi_square"], 201.031952313792)
        self.assertAlmostEqual(bartlett["p"] / 1.31093967866194e-34, 1)
        self.assertAlmostEqual(sum(res["eigenvalues"]), 6)
        self.assertAlmostEqual(res["cumulative_percent"][1], 81.161371945699)
        rotated = np.array(res["rotated_loadings"])
        np.testing.assert_array_equal(np.argmax(abs(rotated), axis=1), [0, 0, 0, 1, 1, 1])
        np.testing.assert_allclose(rotated[0], [0.9025334783, 0.1555834444])
        np.testing.assert_allclose((rotated**2).sum(axis=1), res["communalities"])
        np.testing.assert_allclose((rotated**2).sum(axis=0), res["rotated_ss_loadings"])
        self.assertAlmostEqual(res["rotated_cumulative_percent"][-1], res["cumulative_percent"][1])
        json.dumps(res, allow_nan=False)

    def test_fixed_factor_count_and_rotation(self):
        for count in (1, 2, 3):
            params = dict(PARAMS, factors=count)
            base = analyze(SAV, "factor", dict(params, rotation="none"))["statistics"]
            self.assertNotIn("rotated_loadings", base)
            res = analyze(SAV, "factor", params)["statistics"]
            if count == 1:
                self.assertEqual(res["rotation"], "none")
                continue
            transform = np.array(res["rotation_matrix"])
            np.testing.assert_allclose(transform.T @ transform, np.eye(count), atol=1e-12)
            np.testing.assert_allclose(base["loadings"] @ transform, res["rotated_loadings"])

    def test_user_and_system_missing_listwise_even_after_deletion(self):
        with TemporaryDirectory() as folder:
            sav = Path(folder) / "items.sav"
            frame = pd.DataFrame(
                dict(a=[1, 2, 3, 4, 99, 1], b=[1, 2, 4, 3, 5, None], c=[2, 1, 2, 4, 5, 1])
            )
            pyreadstat.write_sav(frame, str(sav), missing_ranges={"a": [99]})
            for method in METHODS:
                res = analyze(sav, method, {"variables": ["a", "b", "c"]})
                self.assertEqual((res["n"], res["excluded"]), (4, 2))
                res = res["statistics"]
                self.assertAlmostEqual(res["correlations"][0][1], 0.8)
                if method == "reliability":
                    self.assertAlmostEqual(res["items"]["a"]["mean_if_deleted"], 4.75)
            pair = analyze(sav, "reliability", {"variables": ["a", "b"]})
            self.assertIsNone(pair["statistics"]["items"]["b"]["alpha_if_deleted"])

    def test_item_translation_preserves_correlations_reliability_and_pca(self):
        values = dict(x=[0, 0, 1, 1, 1], y=[4, 3, 1, 0, 2], z=[1, 1, 0, 2, 0])
        params = {"variables": list(values)}
        shift = 2**52
        with TemporaryDirectory() as folder:
            sav = Path(folder) / "items.sav"

            def compute(offsets):
                frame = pd.DataFrame({k: [v + offsets[k] for v in col] for k, col in values.items()})
                pyreadstat.write_sav(frame, str(sav))
                return {method: analyze(sav, method, params)["statistics"] for method in METHODS}

            base = compute(dict(x=0, y=0, z=0))
            for offsets in (dict(x=shift, y=0, z=0), dict(x=shift, y=shift, z=-shift)):
                with self.subTest(offsets=offsets):
                    moved = compute(offsets)
                    for method in METHODS:
                        np.testing.assert_allclose(
                            moved[method]["correlations"], base[method]["correlations"]
                        )
                    self.assertAlmostEqual(moved["correlations"]["p_values"][0][1], 0.057668885622437)
                    factor = moved["factor"]
                    self.assertAlmostEqual(factor["kmo"], base["factor"]["kmo"])
                    self.assertAlmostEqual(factor["bartlett"]["p"], base["factor"]["bartlett"]["p"])
                    for key in ("eigenvalues", "rotated_loadings"):
                        np.testing.assert_allclose(factor[key], base["factor"][key])
                    rel = moved["reliability"]
                    self.assertAlmostEqual(rel["alpha"], -33 / 13)
                    self.assertAlmostEqual(
                        rel["standardized_alpha"], base["reliability"]["standardized_alpha"]
                    )
                    for name, item in rel["items"].items():
                        expected = base["reliability"]["items"][name]
                        for key, value in item.items():
                            if key == "mean_if_deleted":
                                self.assertEqual(
                                    value, sum(offsets.values()) - offsets[name] + expected[key]
                                )
                            else:
                                self.assertAlmostEqual(value, expected[key])

    def test_invalid_inputs(self):
        for params in [
            {},
            {"variables": ["q1"]},
            {"variables": ["q1", "Q1"]},
            {"variables": ["q1", "bad"]},
            dict(PARAMS, rotation="oblique"),
            dict(PARAMS, factors=True),
            dict(PARAMS, factors=7),
            dict(PARAMS, factors=0),
            dict(PARAMS, missing="pairwise"),
        ]:
            with self.subTest(params=params), self.assertRaises(AppError) as error:
                analyze(SAV, "factor", params)
            self.assertEqual(error.exception.code, 2)
        with self.assertRaises(AppError):
            analyze(SAV, "reliability", PARAMS, spv=SAV)

    def test_degenerate_inputs(self):
        with TemporaryDirectory() as folder:
            sav = Path(folder) / "items.sav"
            pyreadstat.write_sav(pd.DataFrame(dict(a=[1, 2, 3], b=[3, 2, 1], c=[1, 1, 1])), str(sav))
            for method in METHODS:
                with self.assertRaisesRegex(AppError, "零方差"):
                    analyze(sav, method, {"variables": ["a", "c"]})
            with self.assertRaisesRegex(AppError, "奇异"):
                analyze(sav, "factor", {"variables": ["a", "b"]})
            with self.assertRaisesRegex(AppError, "总分"):
                analyze(sav, "reliability", {"variables": ["a", "b"]})

    def test_pearson_oms_and_tampering(self):
        def row(x, y):
            diagonal = f'<category text="{x}" varName="{x}"><cell number="1" text="1"/></category>'
            cross = f'''<category text="{y}" varName="{y}">
            <cell decimals="3" number="0.7034503885965" text=".703"><footnote><marker text="**"/>
            <note text="Correlation is significant at the 0.01 level (2-tailed)."/>
            </footnote></cell></category>'''
            coefficients = diagonal + cross if x == "q1" else cross + diagonal
            return f'''<category text="{x}" varName="{x}"><dimension axis="row" text="Statistics">
            <category text="Pearson Correlation"><dimension axis="column" text="Variables">
            {coefficients}</dimension></category>
            <category text="Sig. (2-tailed)"><dimension axis="column" text="Variables">
            <category text="{y}" varName="{y}"><cell decimals="3" number="3.6592411294508e-10" text=".000"/>
            </category></dimension></category></dimension></category>'''

        content = f'''<outputTree xmlns="{OMS}"><command command="Correlations">
        <pivotTable subType="Notes" text="Notes"><dimension axis="row">
        <category text="Filter"><cell text="&lt;none&gt;"/></category>
        <category text="Weight"><cell text="&lt;none&gt;"/></category>
        <category text="Split File"><cell text="&lt;none&gt;"/></category>
        <category text="N of Rows in Working Data File"><cell number="60" text="60"/></category>
        <category text="Definition of Missing"><cell text="User-defined missing values are treated as missing."/></category>
        <category text="Cases Used"><cell text="Statistics are based on cases with no missing data for any variable used."/></category>
        <category text="Syntax"><cell text="CORRELATIONS VARIABLES=q1 q2 /PRINT=TWOTAIL NOSIG /MISSING=LISTWISE."/></category>
        </dimension></pivotTable><pivotTable subType="Correlations" text="Correlations">
        <footnote><note text="Listwise N=60"/></footnote><dimension axis="row" text="Variables">
        {row("q1", "q2")}{row("q2", "q1")}</dimension></pivotTable></command></outputTree>'''
        with TemporaryDirectory() as folder:
            xml = Path(folder) / "pearson.xml"
            xml.write_text(content, encoding="utf-8")
            params = {"variables": ["q1", "q2"]}
            report = analyze(SAV, "correlations", params, xml)
            self.assertTrue(report["validated"])
            self.assertFalse(report["spv_tables_verified"])
            self.assertEqual(report["oxml_checked"], {"tables": 1, "cells": 6})
            for old, new in [
                ("**", "*"),
                ("N=60", "N=61"),
                ("3.6592411294508e-10", "0"),
                ('text=".703"', 'text=".704"'),
                ('varName="q2"', 'varName="q1"'),
                ("LISTWISE.", "PAIRWISE."),
                ("&lt;none&gt;", "active"),
            ]:
                xml.write_text(content.replace(old, new, 1), encoding="utf-8")
                with self.subTest(old=old), self.assertRaises(AppError) as exc:
                    analyze(SAV, "correlations", params, xml)
                self.assertEqual(exc.exception.code, 5)

    def test_local_ibm_exports(self):
        folders = [ROOT / "runs" / run for run in ("stat06", "stat06-zh")]
        if not all((folder / "factor/output.xml").is_file() for folder in folders):
            self.skipTest("需要本机 IBM 中英文实机输出")
        for folder in folders:
            for method, counts in [
                ("reliability", (4, 75)),
                ("correlations", (1, 66)),
                ("factor", (6, 74)),
            ]:
                d = folder / method
                sav, xml, spv = d / "input.sav", d / "output.xml", d / "output.spv"
                with self.subTest(language=folder.name, method=method):
                    report = analyze(sav, method, PARAMS, xml, spv)
                    self.assertTrue(report["validated"] and report["spv_tables_verified"])
                    self.assertEqual(report["spv_checked"], dict(tables=counts[0], cells=counts[1]))
                    self.assertEqual(report["oxml_checked"], report["spv_checked"])
                    if method == "factor":
                        self.assertIn("rotation_iterations", report["unverified"])
                    with self.assertRaises(AppError):
                        analyze(
                            sav,
                            method,
                            PARAMS,
                            xml,
                            folders[1 - folders.index(folder)] / method / "output.spv",
                        )
                    tree = ET.parse(xml)
                    for table in tree.iter(f"{{{OMS}}}pivotTable"):
                        if table.get("subType") == "Notes":
                            continue
                        cell = next(table.iter(f"{{{OMS}}}cell"))
                        original = dict(cell.attrib)
                        for attr in ("number", "text"):
                            cell.set(attr, "-" + cell.get(attr))
                        with TemporaryDirectory() as work:
                            wrong = Path(work) / "modified.xml"
                            tree.write(wrong, encoding="utf-8")
                            with (
                                self.subTest(table=table.get("subType")),
                                self.assertRaises(AppError) as exc,
                            ):
                                analyze(sav, method, PARAMS, wrong)
                            self.assertEqual(exc.exception.code, 5)
                        cell.attrib.update(original)
