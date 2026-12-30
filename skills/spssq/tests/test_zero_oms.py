import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import pandas as pd
import pyreadstat

from spssq import inference, questionnaire
from spssq.errors import AppError
from tests.test_inference import anova_xml, pearson_xml


class ZeroOmsTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.sav = Path(directory.name) / "input.sav"
        self.xml = self.sav.with_suffix(".xml")

    def test_identical_groups_accept_zero_ss_only(self):
        root = ET.fromstring(anova_xml())
        root[0][0][0][3][0].attrib.update(number="6", text="6")
        rows = root[0][1][0][0][0]
        values = [[0, 1, 0, 0, 1], [4 / 3, 4, 1 / 3], [4 / 3, 5]]
        for row, stats in zip(rows, values, strict=True):
            for j, (col, v) in enumerate(zip(row[0], stats, strict=True)):
                col[0].attrib.update(number=str(v), text=str(v) if j == 1 else f"{v:.3f}")
        params = dict(variable="score", group="group")
        for second in ([1, 1, 2], [2, 1, 1]):
            frame = pd.DataFrame(dict(score=[1, 1, 2, *second], group=[1] * 3 + [2] * 3))
            pyreadstat.write_sav(frame, str(self.sav))
            rows[0][0][0][0].set("number", "0")
            ET.ElementTree(root).write(self.xml, encoding="utf-8")
            self.assertTrue(inference.analyze(self.sav, "anova", params, self.xml)["validated"])
            rows[0][0][0][0].set("number", "1e-20")
            ET.ElementTree(root).write(self.xml, encoding="utf-8")
            with self.assertRaisesRegex(AppError, "原始值"):
                inference.analyze(self.sav, "anova", params, self.xml)
        rows[0][0][0][0].set("number", "0")
        rows[0].set("text", "Within Groups")
        ET.ElementTree(root).write(self.xml, encoding="utf-8")
        with self.assertRaisesRegex(AppError, "between groups"):
            inference.analyze(self.sav, "anova", params, self.xml)

    def test_zero_matrix_in_any_case_order_and_real_small_correlation(self):
        source = pearson_xml(4, ((4, 4), (4, 4))).replace("0.6", "0.0").replace("0.4", "1.0")
        root = ET.fromstring(source)
        notes, table = root[0]
        notes[0][-2][0].set(
            "text", "Statistics are based on cases with no missing data for any variable used."
        )
        notes[0][-1][0].set(
            "text", "CORRELATIONS VARIABLES=x y /PRINT=TWOTAIL NOSIG /MISSING=LISTWISE."
        )
        for row in table[0]:
            del row[0][-1]
        footnote = ET.Element(table.tag.replace("pivotTable", "footnote"))
        ET.SubElement(footnote, table.tag.replace("pivotTable", "note"), text="Listwise N=4")
        table.insert(0, footnote)
        ET.ElementTree(root).write(self.xml, encoding="utf-8")
        params = dict(variables=["x", "y"])
        for rows in (range(4), [1, 0, 2, 3], [3, 2, 1, 0]):
            for delta in (0, 1e-20):
                frame = pd.DataFrame(
                    dict(x=[i + 1 for i in rows], y=[[0, 1, 1, delta][i] for i in rows])
                )
                pyreadstat.write_sav(frame, str(self.sav))
                if delta:
                    with self.assertRaisesRegex(AppError, "原始值"):
                        questionnaire.analyze(self.sav, "correlations", params, self.xml)
                else:
                    report = questionnaire.analyze(self.sav, "correlations", params, self.xml)
                    self.assertTrue(report["validated"])
