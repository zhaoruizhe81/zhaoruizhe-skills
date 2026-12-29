"""Regression coverage for the pbipgen script and its importable facade."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "pbipgen.py"
EXAMPLES = ROOT / "examples"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class GeneratorCompatibility(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name)
        self.out = self.cwd / "output"

    def run_cli(self, *args):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", CLI, *args, "--out", self.out.name],
            cwd=self.cwd, capture_output=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def assert_csv_source(self, tmdl, expected):
        source = re.search(r'File\.Contents\("([^"]+)"\)', tmdl)
        self.assertIsNotNone(source)
        self.assertEqual(Path(source.group(1)), expected.resolve())

    def test_module_import(self):
        from scripts import pbipgen

        self.assertEqual(Path(pbipgen.__file__).resolve(), CLI)
        for entry in (pbipgen.main, pbipgen.validate, pbipgen.build):
            self.assertTrue(callable(entry))

    def test_validate_only_writes_nothing(self):
        self.run_cli("gen", EXAMPLES / "finance/spec.json", "--validate-only", "--strict")
        self.assertEqual(list(self.cwd.iterdir()), [])

    def test_implicit_gen_flat_spec(self):
        example = EXAMPLES / "sales"
        self.run_cli(example / "spec.json")
        project = read_json(self.out / "SalesDemo.pbip")
        self.assertEqual(project["artifacts"][0]["report"]["path"], "SalesDemo.Report")
        report = self.out / "SalesDemo.Report"
        dataset = read_json(report / "definition.pbir")["datasetReference"]
        self.assertEqual(dataset["byPath"]["path"], "../SalesDemo.SemanticModel")
        page = report / "definition/pages/p1"
        self.assertEqual(read_json(page / "page.json")["displayName"], "销售看板")
        card = read_json(page / "visuals/c1/visual.json")["visual"]
        values = card["query"]["queryState"]["Values"]["projections"]
        self.assertEqual(values[0]["queryRef"], "Sales.销售额合计")
        table = self.out / "SalesDemo.SemanticModel/definition/tables/Sales.tmdl"
        tmdl = table.read_text(encoding="utf-8")
        self.assertIn("measure 销售额合计 = SUM(Sales[销售额])", tmdl)
        self.assert_csv_source(tmdl, example / "data/sales.csv")

    def test_explicit_gen_multitable(self):
        example = EXAMPLES / "multitable"
        self.run_cli("gen", example / "spec.json", "--strict")
        model = self.out / "MultiTableDemo.SemanticModel/definition"
        relationships = (model / "model.tmdl").read_text(encoding="utf-8")
        self.assertIn("fromColumn: '销售订单表'.'客户ID'", relationships)
        self.assertIn("toColumn: '客户表'.'客户ID'", relationships)
        orders = (model / "tables/销售订单表.tmdl").read_text(encoding="utf-8")
        self.assertIn("column 销售额 = '销售订单表'[数量] * '销售订单表'[单价]", orders)
        self.assert_csv_source(orders, example / "data/orders.csv")
        page = self.out / "MultiTableDemo.Report/definition/pages/p1"
        matrix = read_json(page / "visuals/mx_region/visual.json")["visual"]
        self.assertEqual(matrix["visualType"], "pivotTable")
        state = matrix["query"]["queryState"]
        self.assertEqual(state["Columns"]["projections"][0]["queryRef"], "客户表.地区")
        self.assertEqual(state["Values"]["projections"][0]["queryRef"], "销售订单表.总销售额")
        self.assertIn("text", matrix["visualContainerObjects"]["title"][0]["properties"])
