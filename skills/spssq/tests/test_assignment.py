import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pyreadstat

from spssq import acceptance, assignment, cli, impact
from spssq.errors import AppError
from spssq.workflow import Run, digest

ROOT = Path(__file__).resolve().parents[1]


class AssignmentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "assignment.json"
        self.plan = assignment.read(ROOT / "examples/assignment.json")
        for f in self.plan["files"][:3]:
            dest = self.root / f["path"]
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / "examples" / f["path"], dest)
        env = patch.dict(os.environ, LOCALAPPDATA=str(self.root))
        env.start()
        self.addCleanup(env.stop)

    def save(self):
        self.path.write_text(json.dumps(self.plan), encoding="utf-8")
        return self.path

    def invoke(self, code, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main([*map(str, args), "--json"]), code, err.getvalue())
        return json.loads(out.getvalue() or err.getvalue())

    def test_plan_needs_no_outputs_but_verification_accounts_for_missing(self):
        self.assertFalse(assignment.check(self.save())["validated"])
        snapshot = self.root / "failed.json"
        result = self.invoke(5, "assignment", "verify", self.path, "--out", snapshot)
        self.assertEqual(assignment.read(snapshot), result)
        self.assertEqual(result["coverage"]["questions"]["passed"], 0)
        self.assertEqual(result["coverage"]["requirements"]["total"], 4)
        self.assertIsNone(result["coverage"]["review"]["percent"])
        self.assertEqual({r["status"] for r in result["evidence"]}, {"missing"})
        self.assertEqual(impact.compare(result, result)["reusable"], [])
        self.invoke(5, "assignment", "verify", self.path, "--out", snapshot)
        self.assertEqual(assignment.read(snapshot), result)

    def test_invalid_plan_rejected_before_dispatch(self):
        for change in (
            lambda: self.plan["files"][0].update(path="../elsewhere.sav"),
            lambda: self.plan["files"][0].update(derived_from=["t-xml"]),
            lambda: self.plan["files"][0].update(sha256="f" * 64),
            lambda: self.plan["questions"][0].update(depends_on=["Q1"]),
            lambda: self.plan["questions"][0]["params"].update(variable="wrong"),
            lambda: self.plan["questions"][1].update(id="q1"),
            lambda: self.plan["evidence"][2].update(files=["t-xml"]),
            lambda: self.plan["evidence"][0].update(files=["r-xml"]),
            lambda: self.plan["evidence"][0].update(expect={"view": "data"}),
            lambda: self.plan["files"][3].update(path="OUTPUT/q2/output.xml"),
            lambda: self.plan["questions"][1].update(requires=["tables", "tables"]),
        ):
            with self.subTest(change=change), self.assertRaises(AppError):
                self.plan = assignment.read(ROOT / "examples/assignment.json")
                change()
                assignment.check(self.save())

    def test_corrupt_input_retains_coverage_and_error_in_snapshot(self):
        (self.root / "data/survey.sav").write_bytes(b"damaged file")
        with self.assertRaises(AppError):
            assignment.check(self.save())
        report = acceptance.verify(self.path)
        self.assertFalse(report["passed"])
        self.assertIn("survey", report["file_issues"])
        self.assertEqual(report["coverage"]["requirements"]["total"], 4)

    def test_manual_review_bound_to_subject_and_question_and_dependencies(self):
        self.plan["files"] = self.plan["files"][:1] + [
            dict(id="note", origin="核对", kind="review", path="review.json")
        ]
        q = dict(
            id="A",
            title="检查编码",
            inputs=["survey"],
            method="manual",
            params={},
            requires=["review.values"],
        )
        self.plan["questions"] = [q]
        self.plan["evidence"] = [dict(question="A", requirement="review.values", files=["note"])]
        result = acceptance.verify(self.save())
        review = dict(
            assignment_id="survey-01",
            question="A",
            requirement="review.values",
            question_sha256=result["by_question"]["A"]["question_sha256"],
            sha256={"survey": digest(self.root / "data/survey.sav")},
            approved=True,
            reviewer="测试",
            reason="逐列核对",
        )
        path = self.root / "review.json"
        for change in ({"question": "B"}, {"approved": False}, {"sha256": {}}, {}):
            path.write_text(json.dumps(dict(review, **change)), encoding="utf-8")
            result = acceptance.verify(self.path)
            self.assertEqual(result["passed"], not change)
        self.assertEqual(result["coverage"]["review"]["passed"], 1)
        q.update(title="检查缺失")
        self.assertFalse(acceptance.verify(self.save())["passed"])

    def test_wrong_run_cannot_be_cancelled_or_mislabelled(self):
        (self.root / "engine.json").write_text(
            json.dumps(dict(version=1, state="running", question="Q2", inputs={}, sha256={})),
            encoding="utf-8",
        )
        with patch("spssq.engine_jobs.cancel") as cancel:
            self.invoke(4, "engine", "cancel", "--run-dir", self.root, "--question", "Q1")
            cancel.assert_not_called()
        run = Run.create(self.root, self.root / "data/survey.sav", question="Q2")
        self.invoke(4, "checkpoint", "--run-dir", run.root, "--question", "Q1")
        self.invoke(0, "checkpoint", "--run-dir", run.root)
        actions = self.invoke(0, "history", "--question", "Q2")
        self.assertEqual(
            [a["state"] for a in actions], ["returned", "not_dispatched", "not_dispatched"]
        )

    def trial(self):
        sample = Path(os.environ.get("SPSSQ_ASSIGNMENT_SAMPLE", ROOT / "runs/trial07"))
        if not (sample / "output/Q1/engine.json").is_file():
            self.skipTest("设置 SPSSQ_ASSIGNMENT_SAMPLE 指向已解压的 0.7 样例")
        shutil.copytree(sample / "output", self.root / "output")
        return sample

    def test_real_outputs_only_score_change_invalidates_one_question(self):
        self.trial()
        first = acceptance.verify(self.save())
        self.assertTrue(first["passed"], first["evidence"])
        self.assertIn("effect_sizes", first["by_question"]["Q1"]["unverified"])
        self.assertNotIn("spv", first["unverified"])
        sav = self.root / "data/survey.sav"
        frame, meta = pyreadstat.read_sav(str(sav))
        frame.loc[0, "score"] += 10
        pyreadstat.write_sav(frame, str(sav), variable_format=meta.original_variable_types)
        second = acceptance.verify(self.path)
        self.assertEqual(second["coverage"]["questions"]["percent"], 50)
        diff = impact.compare(first, second)
        self.assertEqual(diff["recompute"], ["Q1"], diff)
        self.assertEqual(diff["reusable"], ["Q2"], diff)
        self.assertEqual(diff["invalidated_artifacts"], ["t-spv", "t-xml"])
        self.plan["questions"][1]["depends_on"] = ["Q1"]
        self.assertEqual(acceptance.verify(self.save())["evidence"][-1]["status"], "blocked")

    def test_engine_binding_and_receipt_integrity(self):
        self.trial()
        self.plan["questions"][0]["requires"].append("source")
        self.plan["files"].append(
            dict(id="e", kind="engine", origin="IBM", path="output/Q1/engine.json")
        )
        self.plan["evidence"].append(
            dict(question="Q1", requirement="source", files=["t-xml", "t-spv", "e"])
        )
        self.assertTrue(acceptance.verify(self.save())["passed"])
        path = self.root / "output/Q1/engine.json"
        record = assignment.read(path)
        path.write_text(json.dumps(dict(record, question="Q2")), encoding="utf-8")
        self.assertFalse(acceptance.verify(self.path)["passed"])
        path.write_text(json.dumps(record), encoding="utf-8")
        (self.root / "output/Q1/receipt.json").write_bytes(b"{}")
        self.assertFalse(acceptance.verify(self.path)["passed"])

    def test_table_label_index_question_and_unique_action(self):
        sample = self.trial()
        shutil.copytree(sample / "shot-pivot", self.root / "shot-pivot")
        self.plan["files"] += [
            dict(id="log", kind="capture", origin="截图", path="shot-pivot/evidence.json"),
            dict(id="picture", kind="png", origin="截图", path="shot-pivot/screenshot.png"),
        ]
        q = dict(
            id="Q7",
            title="定位表格",
            method="manual",
            params={},
            inputs=["survey"],
            requires=["capture.table"],
        )
        e = dict(
            question="Q7",
            requirement="capture.table",
            files=["log", "picture"],
            expect=dict(view="pivot", label="group", index=5),
        )
        self.plan["questions"].append(q)
        self.plan["evidence"].append(e)
        self.assertTrue(acceptance.verify(self.save())["passed"])
        e["expect"]["label"] = "other"
        self.assertFalse(acceptance.verify(self.save())["passed"])
        e["expect"]["label"] = "group"
        q["requires"].append("capture.again")
        self.plan["evidence"].append(dict(e, requirement="capture.again"))
        self.assertFalse(acceptance.verify(self.save())["passed"])
