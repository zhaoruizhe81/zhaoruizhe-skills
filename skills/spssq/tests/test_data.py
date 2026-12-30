import json
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from spssq.data import describe, expected, load_job, resolve_input
from spssq.errors import AppError

ROOT = Path(__file__).resolve().parents[1]
JOB = ROOT / "examples" / "homework.json"
SAMPLE = JOB.parent / "data" / "练习 01.sav"


class JobTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "作业 1.json"
        self.job = json.loads(JOB.read_text(encoding="utf-8"))
        self.source = self.path.parent / self.job["input"]
        self.source.parent.mkdir()
        self.source.touch()  # --check only needs a readable path.

    def write(self, job):
        self.path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8-sig")

    def invalid(self, field):
        with self.assertRaises(AppError) as error:
            load_job(self.path)
        self.assertEqual(error.exception.code, 2)
        self.assertIn(field, str(error.exception))

    def test_check_without_site_packages(self):
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-S",
                "-c",
                (
                    "from pathlib import Path; from spssq.data import load_job; "
                    "load_job(Path('examples/homework.json'))"
                ),
            ],
            cwd=ROOT,
            check=True,
        )

    def test_input_relative_to_job_and_preserved(self):
        self.job["steps"][0]["variables"] = ["group", "组别", "@q1", "A._$@#1"]
        for source in ("data/练习 01.sav", r"data\练习 01.sav", str(self.source)):
            with self.subTest(source=source):
                self.job["input"] = source
                self.write(self.job)
                parsed = load_job(self.path)
                self.assertEqual(resolve_input(parsed, self.path), self.source.resolve())
                self.assertEqual(parsed, self.job)

    def test_invalid_json_and_duplicate_keys(self):
        self.invalid("JSON")
        for raw in (
            b"\xff",
            b"{",
            b'{"version":1,"version":1}',
            b'{"steps":[{"id":1,"id":2}]}',
        ):
            with self.subTest(raw=raw):
                self.path.write_bytes(raw)
                self.invalid("JSON")

    def test_schema(self):
        step = self.job["steps"][0]
        for field, value in [
            ("version", True),
            ("version", 1.0),
            ("version", 2),
            ("extra", False),
            ("steps", None),
            ("steps", []),
            ("steps", [1]),
            ("steps", [step, dict(step, id="Q1")]),
            ("steps", [step, dict(step, id="q2")]),
        ]:
            with self.subTest(field=field, value=value):
                self.write({**self.job, field: value})
                self.invalid(field)
        for field in self.job:
            self.write({k: v for k, v in self.job.items() if k != field})
            self.invalid(field)
        for field in step:
            self.write(dict(self.job, steps=[{k: v for k, v in step.items() if k != field}]))
            self.invalid(f"steps[0].{field}")

    def test_invalid_steps(self):
        step = self.job["steps"][0]
        for field, values in {
            "extra": [1],
            "action": ["FREQUENCIES", "means", None],
            "id": [1, "", "../q1", r"Q\1", "q:1", "NUL", "com1", "x" * 65],
            "variables": [
                [],
                "group",
                [None],
                [""],
                ["group", "Group"],
                ["1group"],
                ["_id"],
                ["$sys"],
                ["#temp"],
                ["x."],
                ["a b"],
                ["All"],
                ["组" * 22],
                ["x\n"],
            ],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    self.write(dict(self.job, steps=[{**step, field: value}]))
                    self.invalid(f"steps[0].{field}")

    def test_invalid_input(self):
        (self.path.parent / "folder.sav").mkdir()
        for source in (
            None,
            1,
            "",
            " ",
            "file\0.sav",
            "C:x.sav",
            "missing.sav",
            "folder.sav",
            self.path.name,
        ):
            with self.subTest(source=source):
                self.write(dict(self.job, input=source))
                self.invalid("input")


@unittest.skipUnless(find_spec("pyreadstat"), "SAV tests need pyreadstat")
class SavTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "练习 02.sav"

    def test_fixed_sample(self):
        import pyreadstat

        original = SAMPLE.read_bytes()
        data, _ = pyreadstat.read_sav(str(SAMPLE), output_format="dict", user_missing=True)
        self.assertEqual(list(data["id"]), [1, 2, 3, 4, 5, 6])
        self.assertEqual(list(data["group"][:5]), [1, 1, 2, 2, 2])
        info = describe(SAMPLE)
        self.assertEqual((info["rows"], info["columns"]), (6, 2))
        self.assertEqual(info["weight_index"], 0)
        self.assertEqual(info["unverified"], ["filter", "split"])
        self.assertIsNone(info["filter"])
        self.assertIsNone(info["split"])
        group = info["variables"][1]
        self.assertEqual(group["name"], "group")
        self.assertEqual(group["type"], "numeric")
        self.assertEqual(group["measure"], "nominal")
        self.assertEqual(group["missing"], [])
        self.assertEqual((group["width"], group["decimals"], group["columns"]), (8, 0, 8))
        self.assertEqual((group["align"], group["role"], group["values"]), ("right", "input", []))
        self.assertEqual(
            expected(SAMPLE, ["GROUP", "id"]),
            {
                "GROUP": {"valid": 5, "missing": 1, "counts": [2, 3]},
                "id": {"valid": 6, "missing": 0, "counts": [1] * 6},
            },
        )
        self.assertEqual(SAMPLE.read_bytes(), original)

    def test_integer_category_counts_are_opt_in(self):
        plain = expected(SAMPLE, ["GROUP"])["GROUP"]
        detailed = expected(SAMPLE, ["GROUP"], categories=True)["GROUP"]
        self.assertEqual(
            detailed.pop("categories"),
            [{"label": "1", "count": 2}, {"label": "2", "count": 3}],
        )
        self.assertEqual(detailed, plain)

    @unittest.skipUnless(find_spec("pandas"), "Fixture generation needs pandas")
    def test_user_and_system_missing_values_and_duplicate_labels(self):
        import pandas as pd
        import pyreadstat

        frame = pd.DataFrame(
            {
                "score": [0, 0, 1, 7, 8, 9, 99, None],
                "area": ["a", "b", "NA", "a", "", "", "a", "NA"],
                "absent": [99] * 8,
            }
        )
        pyreadstat.write_sav(
            frame,
            str(self.path),
            column_labels=["重复", "重复", "无有效值"],
            missing_ranges={
                "score": [{"lo": 7, "hi": 9}, 99],
                "area": ["NA"],
                "absent": [99],
            },
            variable_value_labels={"score": {0: "同一标签", 1: "同一标签"}},
        )
        info = describe(self.path)
        json.dumps(info, allow_nan=False)
        score, area, _ = info["variables"]
        self.assertEqual(score["label"], area["label"])
        self.assertEqual(score["missing"], [{"lo": 7, "hi": 9}, {"lo": 99, "hi": 99}])
        self.assertEqual(
            score["values"], [{"value": 0, "label": "同一标签"}, {"value": 1, "label": "同一标签"}]
        )
        self.assertEqual(area["type"], "string")
        self.assertEqual(area["missing"], [{"lo": "NA", "hi": "NA"}])
        self.assertEqual((area["width"], area["align"]), (2, "left"))
        self.assertEqual(
            expected(self.path, ["area", "absent", "score"]),
            {
                "area": {"valid": 6, "missing": 2, "counts": [1, 2, 3]},
                "absent": {"valid": 0, "missing": 8, "counts": []},
                "score": {"valid": 3, "missing": 5, "counts": [1, 2]},
            },
        )
        with self.assertRaisesRegex(AppError, "重复"):
            expected(self.path, ["重复"])
        with self.assertRaisesRegex(AppError, "重复类别") as err:
            expected(self.path, ["score"], categories=True)
        self.assertEqual(err.exception.code, 2)
        area = expected(self.path, ["area"], categories=True)["area"]
        self.assertEqual(
            area["categories"],
            [
                {"label": "", "count": 2, "literal": True},
                {"label": "a", "count": 3, "literal": True},
                {"label": "b", "count": 1, "literal": True},
            ],
        )
        self.assertEqual(area["missing_categories"], [{"label": "NA", "count": 2, "literal": True}])

    @unittest.skipUnless(find_spec("pandas"), "Fixture generation needs pandas")
    def test_integer_and_decimal_categories_exclude_user_missing(self):
        import pandas as pd
        import pyreadstat

        frame = pd.DataFrame({"code": [-1, -1, 0, 99], "value": [1, 1.5, 2, 3]})
        pyreadstat.write_sav(frame, str(self.path), missing_ranges={"code": [99]})
        result = expected(self.path, ["code", "value"], categories=True)
        self.assertEqual(
            result["code"]["categories"],
            [{"label": "-1", "count": 2}, {"label": "0", "count": 1}],
        )
        self.assertEqual(result["code"]["missing_categories"], [{"label": "99", "count": 1}])
        self.assertEqual([c["label"] for c in result["value"]["categories"]], ["1", "1.5", "2", "3"])

    @unittest.skipUnless(find_spec("pandas"), "Fixture generation needs pandas")
    def test_partial_value_labels_and_numeric_strings(self):
        import pandas as pd
        import pyreadstat

        frame = pd.DataFrame({"score": [1, 2.5, 1, 99, None], "area": ["1", "1.0", "1", "T", " a"]})
        pyreadstat.write_sav(
            frame,
            str(self.path),
            variable_value_labels={"score": {1: "1.00", 99: "未回答"}, "area": {"T": "总计"}},
            missing_ranges={"score": [99]},
        )
        result = expected(self.path, ["SCORE", "area"], categories=True)
        json.dumps(result, allow_nan=False)
        self.assertEqual(
            result["SCORE"]["categories"],
            [{"label": "1.00", "count": 2, "literal": True}, {"label": "2.5", "count": 1}],
        )
        self.assertEqual(result["SCORE"]["missing"], 2)
        self.assertEqual(
            result["SCORE"]["missing_categories"], [{"label": "未回答", "count": 1, "literal": True}]
        )
        coded = expected(self.path, ["SCORE"], raw_codes=True)["SCORE"]
        self.assertEqual([c["code"] for c in coded["categories"]], [1, 2.5])
        self.assertEqual([c["code"] for c in coded["missing_categories"]], [99])
        json.dumps(coded, allow_nan=False)
        self.assertEqual(
            {c["label"]: c["count"] for c in result["area"]["categories"] if c["literal"]},
            {"1": 2, "1.0": 1, "总计": 1, " a": 1},
        )

    def test_weighted_saved_file(self):
        raw = bytearray(SAMPLE.read_bytes())
        raw[76:80] = (1).to_bytes(4, "little")
        self.path.write_bytes(raw)
        self.assertEqual(describe(self.path)["weight_index"], 1)
        with self.assertRaisesRegex(AppError, "加权"):
            expected(self.path, ["group"])

    @unittest.skipUnless(find_spec("pandas"), "Fixture generation needs pandas")
    def test_extended_string_date_and_low_high_are_json_safe(self):
        import pandas as pd
        import pyreadstat

        low, high = -1.7976931348623155e308, 1.7976931348623157e308
        frame = pd.DataFrame({"text": ["中" * 110, "b"], "date": [0.0, 86400.0], "x": [0.0, 2.0]})
        pyreadstat.write_sav(
            frame,
            str(self.path),
            variable_format={"date": "DATE11"},
            missing_ranges={"x": [{"lo": low, "hi": high}]},
            variable_value_labels={"text": {"b": "乙"}},
        )
        info = describe(self.path)
        json.dumps(info, allow_nan=False)
        text, date, x = info["variables"]
        self.assertEqual(text["width"], 330)
        self.assertEqual(text["values"], [{"value": "b", "label": "乙"}])
        self.assertEqual((date["width"], date["decimals"]), (11, 0))
        self.assertEqual(x["missing"], [{"lo": low, "hi": high}])

    def test_unknown_name_and_corrupt_file(self):
        with self.assertRaisesRegex(AppError, "unknown"):
            expected(SAMPLE, ["id", "unknown"])
        self.path.write_bytes(b"invalid")
        with self.assertRaises(AppError) as error:
            describe(self.path)
        self.assertEqual(error.exception.code, 2)
