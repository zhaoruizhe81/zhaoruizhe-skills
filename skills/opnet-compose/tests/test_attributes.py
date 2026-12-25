import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import manual
from attributes import normalize, schema
from graph import plan
from test_opq import cli, example


class AttributeTests(unittest.TestCase):
    def test_declarations(self):
        m = example("attributes")
        g = plan(m)
        cells = {
            r["name"]: r["value"]
            for r in g["models"]["att_unit"]
            if r["kind"] == "attribute"
        }
        self.assertEqual(cells["Label"], "top.lan.n1")
        self.assertEqual(cells["Rows"][1]["Options"][1]["Index"], 5)
        self.assertIs(cells["Enabled"], True)
        self.assertEqual(cells["Count"], 6)
        self.assertEqual(m["processes"][0]["parameters"]["Label"], {"ref": "node:n1"})
        for key, value in [
            ("Label", {"ref": "node:ghost"}),
            ("Enabled", 1),
            ("Rows", [{"Weight": 1.5}]),
            ("Count", 2.1),
            ("name", "rename"),
        ]:
            bad = example("attributes")
            bad["node_models"][0]["modules"][0]["attributes"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                plan(bad)
        m["scenarios"][0]["arguments"]["*.*.core.Count"] = "3.5"
        with self.assertRaisesRegex(ValueError, "整数"):
            plan(m)

    def test_limits_and_units(self):
        p = {
            "flags": 7,
            "low": 0,
            "high": 2,
            "code": 1,
            "units": "seconds",
            "symbols": [{"symbol": "Infinity", "value": -1}],
        }
        self.assertEqual(normalize("T", {"symbol": "Infinity"}, p), -1.0)
        self.assertEqual(normalize("T", {"value": 2000, "unit": "ms"}, p), 2.0)
        for v in [
            True,
            0,
            3,
            float("inf"),
            {"value": 1, "unit": "bytes"},
            {"symbol": "other"},
        ]:
            with self.subTest(v=v), self.assertRaises(ValueError):
                normalize("T", v, p)
        self.assertEqual(
            normalize(
                "Size",
                {"distribution": {"name": "constant", "args": [64]}, "unit": "bytes"},
                {"code": 3, "units": "bits"},
            ),
            "constant (512)",
        )
        with self.assertRaisesRegex(ValueError, "行结构"):
            normalize("Rows", [{"A": 1}, {"A": True}])
        with self.assertRaisesRegex(ValueError, "枚举"):
            normalize("T", 1, {**p, "flags": 32})
        with self.assertRaisesRegex(ValueError, "分布"):
            normalize("T", {"distribution": {"name": "uniform", "args": [5, 1]}})

    def test_network(self):
        m = example("mesh")
        m["links"][0]["attributes"] = {"delay": {"value": 2, "unit": "ms"}, "ber": 0.2}
        self.assertEqual(plan(m)["network_attributes"][0]["value"], 0.002)
        for name, value in [
            ("ber", 1.2),
            ("model", "bad"),
            ("cost", False),
            ("delay", -1),
        ]:
            m["links"][0]["attributes"] = {name: value}
            with self.assertRaises(ValueError):
                plan(m)

    def test_inherited_schema(self):
        props = {
            "code": 1,
            "flags": 32,
            "symbols": [{"symbol": "fast", "value": 12}],
            "default_symbol": "fast",
        }
        parent = {
            "name": "parent",
            "definitions": [{"name": "Speed", "properties": props}],
        }
        child = {"name": "child", "interfaces": [{"name": "Speed", "properties": None}]}
        fields = schema([child, parent])
        self.assertEqual(fields["Speed"]["owner"], "parent")
        self.assertEqual(fields["Speed"]["resolved_default"], 12)
        self.assertTrue(fields["Speed"]["restricted"])

    def test_manual_index(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"OPQ_HOST": "invalid host"}),
        ):
            root = Path(tmp)
            out = root / "index"
            for book, title in [
                ("MFA", "Ema_Model_Attr_Add"),
                ("DES", "op_pk_send"),
                ("BasicTut", "Queue"),
            ]:
                (root / book).mkdir()
                (root / book / "page.html").write_text(
                    f'<title>{title}()</title><body><script>hidden</script><a name="wp2"></a>{title}() <p>example &amp; data</p></body>'
                )
            manual.index(root, out, [])
            for mode, q in [
                ("api", "Ema_Model_Attr_Add()"),
                ("kernel", "op_pk_send"),
                ("examples", "queue"),
                ("docs", "example & data"),
            ]:
                text = cli(mode, q, "--index", out, "--full")
                self.assertIn("#wp2", text)
                self.assertNotIn("hidden", text)
            self.assertIn("没有匹配", cli("kernel", "queue", "--index", out, code=1))
            (out / "DES.jsonl").write_text("")
            with self.assertRaisesRegex(ValueError, "不完整"):
                manual.search(out, "kernel", "op_pk_send")


@unittest.skipUnless(os.getenv("OPQ_INTEGRATION") == "1", "Windows OPNET")
class ManualNativeTests(unittest.TestCase):
    def test_help(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "manual"
            cli("docs-index", "--books", "MFA", "DES", "MdlrOnlyTut", "--out", out)
            with patch.dict(os.environ, {"OPQ_HOST": "invalid host"}):
                for mode, q, book in [
                    ("kernel", "op_pk_send", "DES"),
                    ("api", "Ema_Object_Attr_Set", "MFA"),
                    ("examples", "queue", "MdlrOnlyTut"),
                ]:
                    self.assertIn(book + "/", cli(mode, q, "--index", out))
