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
from spssq.journal import checksum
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

    def test_assignment_actions_follow_the_actual_plan_id(self):
        plan = self.save()
        snapshot = self.root / "record.json"
        self.invoke(0, "assignment", "check", plan)
        self.invoke(5, "assignment", "verify", plan, "--out", snapshot, "--assignment-id", "wrong")
        self.assertFalse(snapshot.exists())
        self.invoke(5, "assignment", "verify", plan, "--out", snapshot)
        self.invoke(5, "assignment", "diff", snapshot, snapshot, "--assignment-id", "wrong")
        self.assertEqual(self.invoke(0, "history", "--assignment-id", "wrong"), [])
        rows = self.invoke(0, "history", "--assignment-id", "survey-01")
        self.assertEqual([r["verb"] for r in rows], ["diff", "verify", "verify", "check"])

    def test_capture_preflight_needs_one_sav_for_a_manual_question(self):
        self.plan["questions"] = [
            dict(
                id="A",
                title="表",
                method="manual",
                params={},
                inputs=["t-syntax"],
                requires=["capture.table"],
            )
        ]
        self.plan["evidence"] = []
        with self.assertRaisesRegex(AppError, "唯一 SAV"):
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

    def test_common_input_named_in_both_reviews_is_not_a_product(self):
        self.plan["files"] = self.plan["files"][:1]
        self.plan["evidence"] = []
        for q in self.plan["questions"]:
            fid = "review-" + q["id"]
            q.update(inputs=["survey"], method="manual", params={}, requires=["review.data"])
            self.plan["files"].append(dict(id=fid, kind="review", origin="测试", path=fid + ".json"))
            self.plan["evidence"].append(
                dict(question=q["id"], requirement="review.data", files=[fid, "survey"])
            )
        draft = acceptance.verify(self.save())
        for q in draft["questions"]:
            self.assertEqual(q["depends_on"], [])
            rid = q["id"]
            note = dict(
                assignment_id=draft["assignment_id"],
                question=rid,
                requirement="review.data",
                question_sha256=draft["by_question"][rid]["question_sha256"],
                sha256={"survey": digest(self.root / "data/survey.sav")},
                approved=True,
                reviewer="测试",
                reason="复核共享输入",
            )
            (self.root / f"review-{rid}.json").write_text(json.dumps(note), encoding="utf-8")
        before = acceptance.verify(self.path)
        self.assertTrue(before["passed"])
        self.plan["questions"][0]["params"] = {"revision": 1}
        after = acceptance.verify(self.save())
        self.assertFalse(after["passed"])
        self.assertTrue(after["by_question"]["Q2"]["passed"])
        change = impact.compare(before, after)
        self.assertEqual(change["reusable"], ["Q2"])
        self.assertEqual(change["invalidated_artifacts"], ["review-Q1"])

    def test_review_tracks_recursive_input_and_subject_sources_but_not_its_own_bytes(self):
        files = {
            fid: dict(id=fid, kind="other", path=fid + ".csv", origin="测试", derived_from=parents)
            for fid, parents in {
                "raw": [],
                "clean": ["raw"],
                "lookup": [],
                "map": ["lookup"],
                "answer": ["map"],
                "rubric": [],
                "unrelated": [],
            }.items()
        }
        for fid, f in files.items():
            (self.root / f["path"]).write_text(f"{fid}\n1\n2\n3\n", encoding="utf-8")
        files["note"] = dict(
            id="note", kind="review", path="note.json", origin="测试", derived_from=["rubric"]
        )
        self.plan.update(
            files=list(files.values()),
            questions=[
                dict(
                    id="A",
                    title="核对",
                    method="manual",
                    params={},
                    inputs=["clean"],
                    requires=["review.text"],
                )
            ],
            evidence=[dict(question="A", requirement="review.text", files=["note", "answer"])],
        )
        draft = acceptance.verify(self.save())
        key = draft["by_question"]["A"]["question_sha256"]
        record = dict(
            assignment_id=draft["assignment_id"],
            question="A",
            requirement="review.text",
            question_sha256=key,
            sha256={i: digest(self.root / files[i]["path"]) for i in ("clean", "answer")},
            approved=True,
            reviewer="测试",
            reason="核对来源",
        )
        note = self.root / "note.json"
        note.write_text(json.dumps(record), encoding="utf-8")
        before = acceptance.verify(self.path)
        self.assertTrue(before["passed"])
        self.assertEqual(before["by_question"]["A"]["question_sha256"], key)

        def stale():
            after = acceptance.verify(self.save())
            self.assertFalse(after["passed"])
            self.assertNotEqual(after["by_question"]["A"]["question_sha256"], key)
            self.assertIn("来源", after["evidence"][0]["error"])
            change = impact.compare(before, after)
            self.assertIn("note", change["invalidated_artifacts"])
            self.assertEqual(change["reverify"], ["A"])

        for fid in ("raw", "lookup", "map", "answer", "rubric"):
            with self.subTest(replacement=fid):
                path = self.root / files[fid]["path"]
                original = path.read_bytes()
                replacement = self.root / "replacement.csv"
                header, first, second, third = original.splitlines(keepends=True)
                replacement.write_bytes(header + second + third + first)
                replacement.replace(path)
                try:
                    self.assertNotEqual(path.read_bytes(), original)
                    stale()
                finally:
                    path.write_bytes(original)
        for fid in ("clean", "map", "answer", "note"):
            with self.subTest(unlink=fid), patch.dict(files[fid], derived_from=[]):
                stale()
        for fid in ("raw", "clean", "lookup", "answer"):
            with self.subTest(origin=fid), patch.dict(files[fid], origin="另一处来源"):
                stale()
        (self.root / "unrelated.csv").write_bytes(b"other")
        (self.root / "raw.csv").rename(self.root / "moved.csv")
        files["raw"]["path"] = "moved.csv"
        moved = acceptance.verify(self.save())
        self.assertTrue(moved["passed"])
        self.assertEqual(impact.compare(before, moved)["reusable"], ["A"])
        note.write_text(json.dumps(dict(record, reason="补充说明")), encoding="utf-8")
        self.assertTrue(acceptance.verify(self.path)["passed"])
        legacy = checksum(before["questions"][0])
        note.write_text(json.dumps(dict(record, question_sha256=legacy)), encoding="utf-8")
        self.assertFalse(acceptance.verify(self.path)["passed"])
        before["by_question"]["A"]["question_sha256"] = legacy
        self.assertIn("note", impact.compare(before, before)["invalidated_artifacts"])

    def test_signing_multiple_reviews_does_not_change_their_own_question_key(self):
        q = self.plan["questions"][0]
        q.update(inputs=["survey"], requires=["review.data", "review.layout"])
        self.plan.update(questions=[q], files=self.plan["files"][:1], evidence=[])
        for req in q["requires"]:
            self.plan["files"].append(dict(id=req, path=req + ".json", kind="review", origin="测试"))
            self.plan["evidence"].append(dict(question="Q1", requirement=req, files=[req]))
        draft = acceptance.verify(self.save())
        key = draft["by_question"]["Q1"]["question_sha256"]
        for req in q["requires"]:
            note = dict(
                assignment_id=draft["assignment_id"],
                question="Q1",
                requirement=req,
                question_sha256=key,
                sha256={"survey": digest(self.root / "data/survey.sav")},
                approved=True,
                reviewer="测试",
                reason="逐项核对",
            )
            (self.root / (req + ".json")).write_text(json.dumps(note), encoding="utf-8")
            result = acceptance.verify(self.path)
            self.assertEqual(result["by_question"]["Q1"]["question_sha256"], key)
        self.assertTrue(result["passed"])
        self.assertEqual(impact.compare(result, result)["reusable"], ["Q1"])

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

    def test_assignment_identity_is_checked_before_acting_and_history_inherits_it(self):
        args = ("--question", "Q1", "--assignment-id", "survey-01")
        record = dict(
            version=1, state="running", question="Q1", assignment_id="survey-02", inputs={}, sha256={}
        )
        (self.root / "engine.json").write_text(json.dumps(record), encoding="utf-8")
        with patch("spssq.engine_jobs.cancel") as cancel:
            self.invoke(4, "engine", "cancel", "--run-dir", self.root, *args)
            cancel.assert_not_called()
        run = Run.create(
            self.root, self.root / "data/survey.sav", question="Q1", assignment_id="survey-02"
        )
        self.invoke(4, "checkpoint", "--run-dir", run.root, *args)
        self.invoke(0, "checkpoint", "--run-dir", run.root)
        self.assertEqual(self.invoke(0, "history", *args), [])
        history = self.invoke(0, "history", "--assignment-id", "survey-02", "--question", "Q1")
        self.assertEqual(
            [a["state"] for a in history], ["returned", "not_dispatched", "not_dispatched"]
        )
        with patch("spssq.engine_jobs.start") as start:
            self.invoke(
                2, "engine", "start", "trial.sps", "--out", "work", "--assignment-id", "survey-01"
            )
            start.assert_not_called()

    def test_capture_tied_to_specific_data_and_assignment(self):
        shot = self.root / "shot"
        shot.mkdir()
        (shot / "evidence.json").write_text("{}", encoding="utf-8")
        (shot / "screenshot.png").write_bytes(b"image")
        self.plan["files"] = self.plan["files"][:1] + [
            dict(id="e", kind="capture", origin="GUI", path="shot/evidence.json"),
            dict(id="p", kind="png", origin="GUI", path="shot/screenshot.png"),
        ]
        q = dict(
            id="Q7",
            title="结果",
            inputs=["survey"],
            method="manual",
            params={},
            requires=["capture.table"],
        )
        e = dict(
            question="Q7",
            requirement="capture.table",
            files=["e", "p"],
            expect=dict(view="pivot", index=5, label="group"),
        )
        self.plan.update(questions=[q], evidence=[e])
        binding = dict(
            level="assignment_sav",
            assignment_id="survey-01",
            question="Q7",
            sav_sha256=digest(self.root / "data/survey.sav"),
            output_sha256="a" * 64,
            item_sha256="b" * 64,
        )
        record = dict(
            binding=binding,
            question="Q7",
            item={"label": "group"},
            view="pivot",
            index=5,
            window={"title": "查看器"},
            action_id="image7",
            captured_at="sample",
            unverified=["visual_content"],
        )
        with patch("spssq.evidence.verify", return_value=record):
            self.assertTrue(acceptance.verify(self.save())["passed"])
            for changed in [
                dict(level="legacy"),
                dict(assignment_id="survey-02"),
                dict(question="Q1"),
                dict(sav_sha256="f" * 64),
                dict(output_sha256=None),
                dict(item_sha256=None),
            ]:
                with self.subTest(changed=changed), patch.dict(binding, changed):
                    self.assertFalse(acceptance.verify(self.path)["passed"])
            q["requires"].append("capture.again")
            self.plan["evidence"].append(dict(e, requirement="capture.again"))
            self.assertEqual(acceptance.verify(self.save())["coverage"]["requirements"]["passed"], 1)

    def trial(self):
        current = ROOT / "runs/trial11/demo"
        sample = Path(
            os.environ.get(
                "SPSSQ_ASSIGNMENT_SAMPLE", current if current.is_dir() else ROOT / "runs/accept08"
            )
        )
        if not (sample / "output/Q1/engine.json").is_file():
            self.skipTest("设置 SPSSQ_ASSIGNMENT_SAMPLE 指向已解压的 0.11 样例")
        shutil.copytree(sample / "output", self.root / "output")
        return sample

    def test_effect_size_display_only_tamper_fails_without_source_receipt(self):
        self.trial()
        xml = self.root / "output/Q1/output.xml"
        original = xml.read_bytes()
        self.assertEqual(original.count(b'text="-.477"'), 1)
        xml.write_bytes(original.replace(b'text="-.477"', b'text="9.999"'))
        result = self.invoke(5, "assignment", "verify", self.save())
        self.assertFalse(result["by_question"]["Q1"]["passed"])
        self.assertTrue(result["by_question"]["Q2"]["passed"])
        self.assertEqual(result["coverage"]["requirements"]["passed"], 2)

    def test_real_outputs_only_score_change_invalidates_one_question(self):
        self.trial()
        first = acceptance.verify(self.save())
        self.assertTrue(first["passed"], first["evidence"])
        self.assertFalse(
            any(k.startswith("effect_sizes") for k in first["by_question"]["Q1"]["unverified"])
        )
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

    def test_real_copied_outputs_fail_both_owners_not_the_unrelated_question(self):
        sample = self.trial()
        first = self.plan["questions"][0]
        self.plan["questions"].append(dict(first, id="Q3", title="同类分析"))
        for kind in ("xml", "spv"):
            original = next(f for f in self.plan["files"] if f["id"] == "t-" + kind)
            dest = self.root / ("copy." + kind)
            shutil.copyfile(self.root / original["path"], dest)
            self.assertFalse(dest.samefile(self.root / original["path"]))
            self.plan["files"].append(dict(original, id="copy-" + kind, path=dest.name))
        self.plan["evidence"].extend(
            [
                dict(question="Q3", requirement="statistics", files=["copy-xml"]),
                dict(question="Q3", requirement="tables", files=["copy-xml", "copy-spv"]),
            ]
        )
        with self.assertRaisesRegex(AppError, "跨题.*Q1.*Q3"):
            assignment.check(self.save())
        copied = self.invoke(5, "assignment", "verify", self.path)
        self.assertEqual(copied["coverage"]["requirements"]["passed"], 2)
        self.assertTrue(copied["by_question"]["Q2"]["passed"])
        self.assertEqual(set(copied["file_issues"]), {"t-xml", "t-spv", "copy-xml", "copy-spv"})
        for error in copied["file_issues"].values():
            self.assertRegex(error, "跨题.*Q1.*Q3")
        for f in copied["files"]:
            if f["id"] in copied["file_issues"]:
                self.assertTrue(f["sha256"])
        # An old successful snapshot can contain the exact same pair under two IDs.
        copied["file_issues"] = {}
        for e in copied["evidence"]:
            e.update(verified=True, status="verified")
        for q in copied["by_question"].values():
            q["passed"] = True
        diff = impact.compare(copied, copied)
        self.assertEqual(len(diff["file_changes"]["duplicate_evidence"]), 2)
        self.assertEqual(diff["reverify"], ["Q1", "Q3"])
        self.assertEqual(diff["reusable"], ["Q2"])
        self.assertEqual(diff["invalidated_artifacts"], ["copy-spv", "copy-xml", "t-spv", "t-xml"])
        english = sample / "en/independent-t"
        if english.is_dir():
            shutil.copyfile(english / "output.xml", self.root / "copy.xml")
            mixed = acceptance.verify(self.path)
            self.assertEqual(set(mixed["file_issues"]), {"t-spv", "copy-spv"})
            self.assertEqual(mixed["coverage"]["requirements"]["passed"], 4)
            shutil.copyfile(english / "output.spv", self.root / "copy.spv")
            self.assertTrue(assignment.check(self.path)["checked"])
            independent = acceptance.verify(self.path)
            self.assertTrue(independent["passed"], independent["evidence"])
            self.assertEqual(independent["coverage"]["requirements"]["passed"], 6)

    def test_real_case_only_parameter_change_keeps_the_same_analysis(self):
        self.trial()
        before = acceptance.verify(self.save())
        self.plan["questions"][0]["params"].update(variable="Score", group="BINARY")
        after = acceptance.verify(self.save())
        self.assertTrue(after["passed"])
        self.assertEqual(
            after["by_question"]["Q1"]["question_sha256"],
            before["by_question"]["Q1"]["question_sha256"],
        )
        diff = impact.compare(before, after)
        self.assertTrue(diff["plan_changed"])
        self.assertEqual(diff["reusable"], ["Q1", "Q2"])

    def test_real_sav_order_units_and_labels_change_only_affected_calculations(self):
        self.trial()
        before = acceptance.verify(self.save())
        self.assertTrue(before["passed"])
        sav = self.root / "data/survey.sav"
        frame, meta = pyreadstat.read_sav(str(sav))
        scaled = frame.copy()
        scaled["score"] *= 100
        for name, changed, options, affected in (
            ("columns", frame[list(reversed(meta.column_names))], {}, ["Q1", "Q2"]),
            ("cases", frame[::-1], {}, ["Q1", "Q2"]),
            ("permute", frame.loc[[*range(1, len(frame)), 0]], {}, ["Q1", "Q2"]),
            ("units", scaled, {}, ["Q1"]),
            ("labels", frame, {"variable_value_labels": {"binary": {1: "乙", 2: "甲"}}}, ["Q1"]),
        ):
            with self.subTest(name=name):
                pyreadstat.write_sav(
                    changed, str(sav), variable_format=meta.original_variable_types, **options
                )
                after = acceptance.verify(self.path)
                self.assertEqual(after["passed"], name in ("columns", "cases", "permute"))
                self.assertTrue(after["by_question"]["Q2"]["passed"])
                diff = impact.compare(before, after)
                self.assertEqual(diff["recompute"], affected, diff)
                self.assertEqual(diff["reusable"], sorted({"Q1", "Q2"} - set(affected)))

    def test_real_implicit_dependency_blocks_and_recomputes(self):
        self.trial()
        self.plan["questions"][1]["inputs"].append("t-spv")
        before = acceptance.verify(self.save())
        self.assertTrue(before["passed"])
        self.assertEqual(before["questions"][1]["depends_on"], ["Q1"])
        self.plan["questions"][0]["params"]["groups"].reverse()
        after = acceptance.verify(self.save())
        self.assertFalse(after["passed"])
        self.assertEqual(after["by_question"]["Q2"]["blocked_by"], ["Q1"])
        self.assertEqual({r["status"] for r in after["evidence"] if r["question"] == "Q2"}, {"blocked"})
        self.assertEqual(impact.compare(before, after)["recompute"], ["Q1", "Q2"])

    def test_review_expires_on_transitive_question_input_and_result_changes(self):
        self.trial()
        first, second = self.plan["questions"]
        second["depends_on"] = ["Q1"]
        self.plan["files"].append(dict(id="note", kind="review", path="review.json", origin="测试"))
        self.plan["questions"].append(
            dict(
                id="Q3",
                title="解释结果",
                inputs=["r-spv"],
                method="manual",
                params={},
                requires=["review.text"],
            )
        )
        self.plan["evidence"].append(
            dict(question="Q3", requirement="review.text", files=["note", "r-spv"])
        )
        draft = acceptance.verify(self.save())
        key = draft["by_question"]["Q3"]["question_sha256"]
        review = dict(
            assignment_id=draft["assignment_id"],
            question="Q3",
            requirement="review.text",
            question_sha256=key,
            sha256={"r-spv": digest(self.root / "output/Q2/output.spv")},
            approved=True,
            reviewer="测试",
            reason="结合前两题复核",
        )
        (self.root / "review.json").write_text(json.dumps(review), encoding="utf-8")
        before = acceptance.verify(self.path)
        self.assertTrue(before["passed"], before["evidence"])
        for field in ("questions", "files", "evidence"):
            self.plan[field].reverse()
        reordered = acceptance.verify(self.save())
        self.assertTrue(reordered["passed"])
        self.assertEqual(impact.compare(before, reordered)["reusable"], ["Q1", "Q2", "Q3"])

        def stale():
            report = acceptance.verify(self.save())
            self.assertTrue(report["by_question"]["Q1"]["passed"])
            self.assertTrue(report["by_question"]["Q2"]["passed"])
            self.assertFalse(report["passed"])
            self.assertNotEqual(report["by_question"]["Q3"]["question_sha256"], key)
            self.assertIn("上游", report["evidence"][-1]["error"])
            change = impact.compare(before, report)
            self.assertNotIn("Q3", change["reusable"])
            self.assertIn("note", change["invalidated_artifacts"])

        with patch.dict(first, title="新的题意"):
            stale()
        for name in ("inference/independent-t.sps", "output/Q1/output.xml"):
            with self.subTest(file=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                stale()
                path.write_bytes(original)
        self.assertTrue(acceptance.verify(self.save())["passed"])

    def test_unassigned_pinned_spv_does_not_leave_q9_reusable(self):
        sample = self.trial()
        if not (sample / "q9/assignment.json").is_file():
            self.skipTest("需要 0.9 的 Q9 清单")
        root = shutil.copytree(sample / "q9", self.root / "q9")
        path = root / "assignment.json"
        before = acceptance.verify(path)
        self.assertTrue(before["passed"])
        spv = next(f for f in before["files"] if f["id"] == "saved-spv")
        shutil.copyfile(self.root / "output/Q2/output.spv", root / spv["path"])
        after = acceptance.verify(path)
        self.assertFalse(after["passed"])
        self.assertTrue(after["by_question"]["Q9"]["passed"])
        diff = impact.compare(before, after)
        self.assertEqual(diff["reverify"], ["Q9"])
        self.assertEqual(diff["unassigned_file_issues"], ["saved-spv"])
        self.assertEqual(diff["invalidated_artifacts"], ["saved-spv"])

    def test_engine_binding_and_receipt_integrity(self):
        self.trial()
        self.plan["questions"][0]["requires"].append("source")
        self.plan["files"].append(
            dict(id="e", kind="engine", origin="IBM", path="output/Q1/engine.json")
        )
        self.plan["evidence"].append(
            dict(question="Q1", requirement="source", files=["t-xml", "t-spv", "e"])
        )
        path = self.root / "output/Q1/engine.json"
        record = assignment.read(path)
        self.assertEqual(acceptance.verify(self.save())["passed"], record["version"] == 3)
        original = path.read_bytes()
        for changed in (
            dict(question="Q2"),
            dict(job_id=assignment.read(self.root / "output/Q2/engine.json")["job_id"]),
            dict(assignment_id="other"),
            dict(language="en" if record["language"] == "zh" else "zh"),
            dict(background=not record["background"]),
            dict(inputs={**record["inputs"], "input.sav": "different.sav"}),
        ):
            with self.subTest(changed=changed):
                path.write_text(json.dumps(dict(record, **changed)), encoding="utf-8")
                self.assertFalse(acceptance.verify(self.path)["passed"])
        path.write_bytes(original)
        self.plan["assignment_id"] = "different"
        self.assertFalse(acceptance.verify(self.save())["passed"])
        self.plan["assignment_id"] = "survey-01"
        self.save()
        reply = path.with_name("receipt.json")
        reply.write_bytes(b"{}")
        self.assertFalse(acceptance.verify(self.path)["passed"])
        reply.unlink()
        record.pop("receipt_sha256", None)
        path.write_text(json.dumps(record), encoding="utf-8")
        self.assertFalse(acceptance.verify(self.path)["passed"])

    def test_real_pairwise_pearson_catches_wrong_diagonal_n(self):
        self.trial()
        root = self.root / "output/Q3"
        if not root.exists():
            self.skipTest("0.7 样例未收录单侧缺失的真实输出")
        args = (
            "stats",
            "pearson",
            "--sav",
            root / "input.sav",
            "--params",
            '{"x":"x","y":"y"}',
            "--xml",
            root / "output.xml",
        )
        report = self.invoke(0, *args, "--spv", root / "output.spv")
        self.assertEqual((report["n"], report["statistics"]["n_by_variable"]), (60, {"x": 61, "y": 60}))
        self.assertTrue(report["spv_tables_verified"])
        xml = root / "output.xml"
        before = xml.read_bytes()
        old = b'varName="x" variable="true"><cell number="61" text="61"'
        self.assertEqual(before.count(old), 1)
        xml.write_bytes(before.replace(old, old.replace(b"61", b"60")))
        self.invoke(5, *args)

    def test_table_label_index_question_and_unique_action(self):
        sample = self.trial()
        for name in ("shot-pivot", "shot-dialog", "shot-data"):
            shutil.copytree(sample / name, self.root / name)
        shutil.copyfile(sample / "data/练习 01.sav", self.root / "data/练习 01.sav")
        self.plan = assignment.read(sample / "screenshots.json")
        q = self.plan["questions"][0]
        e = self.plan["evidence"][-1]
        v = assignment.read(sample / "shot-pivot/evidence.json")["version"]
        self.assertEqual(acceptance.verify(self.save())["passed"], v == 2)
        for target, change in [
            (self.plan, dict(assignment_id="other")),
            (self.plan["files"][0], dict(path="data/survey.sav")),
        ]:
            with patch.dict(target, change):
                self.assertEqual(
                    acceptance.verify(self.save())["coverage"]["requirements"]["passed"], 0
                )
        e["expect"]["label"] = "other"
        self.assertFalse(acceptance.verify(self.save())["passed"])
        e["expect"]["label"] = "group"
        q["requires"].append("capture.again")
        self.plan["evidence"].append(dict(e, requirement="capture.again"))
        self.assertFalse(acceptance.verify(self.save())["passed"])
