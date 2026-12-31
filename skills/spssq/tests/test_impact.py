import hashlib
import json
import unittest
from copy import deepcopy
from pathlib import Path

from spssq.errors import AppError
from spssq.impact import compare


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def file(fid, kind="spv"):
    return dict(id=fid, path=f"missing/{fid}.{kind}", kind=kind, sha256=digest(fid))


def snapshot():
    files = [file("data", "sav"), file("syntax", "sps"), file("extra", "sav")]
    questions, evidence = [], []
    for qid, inputs, deps, variables in (
        ("Q1", ["data", "syntax"], [], ["x"]),
        ("Q2", [], ["Q1"], []),
        ("Q3", [], ["Q2"], []),
        ("Q4", ["data"], [], ["Y"]),
    ):
        files.append(file(qid + "-out"))
        questions.append(
            dict(
                id=qid,
                method="frequencies",
                inputs=inputs,
                depends_on=deps,
                variables=variables,
                params={"option": 1},
                requires=["table"],
            )
        )
        evidence.append(dict(question=qid, requirement="table", files=[qid + "-out"], verified=True))
    return dict(
        version=1,
        assignment_id="作业",
        plan_sha256=digest("plan"),
        files=files,
        questions=questions,
        evidence=evidence,
    )


class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.before, self.after = snapshot(), snapshot()

    def diff(self):
        result = compare(self.before, self.after)
        ids = [
            qid
            for key in ("added", "removed", "recompute", "reverify", "reusable")
            for qid in result[key]
        ]
        self.assertCountEqual(ids, {q["id"] for s in (self.before, self.after) for q in s["questions"]})
        self.assertEqual(set(result["reasons"]), set(ids))
        self.assertFalse(result["validated"])
        return result

    def test_read_only_ignores_order_timestamps_notes_and_unused_files(self):
        self.after.update(plan_sha256=digest("rearranged"), created_at="later", validated=False)
        self.after["questions"][0]["checked_at"] = "later"
        self.after["evidence"][0]["note"] = "later"
        self.after["files"][2]["sha256"] = digest("other")
        self.after["files"][0].update(path="elsewhere", sha256=digest("data").upper())
        for key in ("files", "questions", "evidence"):
            self.after[key].reverse()
        original = json.dumps([self.before, self.after])
        result = self.diff()
        self.assertEqual(original, json.dumps([self.before, self.after]))
        self.assertTrue(result["plan_changed"])
        self.assertEqual(result["file_changes"]["changed"], ["extra"])
        self.assertEqual(result["file_changes"]["moved"], ["data"])
        self.assertEqual(result["reusable"], ["Q1", "Q2", "Q3", "Q4"])

    def test_changed_data_without_proof_affects_every_consumer(self):
        self.after["files"][0]["sha256"] = digest("new")
        result = self.diff()
        self.assertEqual(result["recompute"], ["Q1", "Q2", "Q3", "Q4"])
        self.assertEqual(result["invalidated_artifacts"], [f"Q{i}-out" for i in range(1, 5)])

    def test_column_proof_and_transitive_recalculation(self):
        for s in (self.before, self.after):
            s["files"][0].update(
                common_sha256=digest("rows"), variable_sha256={"x": digest("x"), "y": digest("y")}
            )
        data = self.after["files"][0]
        data["sha256"] = digest("new")
        data["variable_sha256"]["x"] = digest("new x")
        self.after["questions"].reverse()
        result = self.diff()
        self.assertEqual(result["recompute"], ["Q1", "Q2", "Q3"])
        self.assertEqual(result["reusable"], ["Q4"])
        self.assertIn("Q2", result["reasons"]["Q3"][0])
        self.assertIn("data", result["reasons"]["Q4"][-1])
        data["variable_sha256"].pop("y")
        self.assertIn("Q4", self.diff()["recompute"])
        data["variable_sha256"]["y"] = digest("y")
        data["common_sha256"] = digest("different rows")
        self.assertIn("Q4", self.diff()["recompute"])
        data.pop("common_sha256")
        self.assertIn("Q4", self.diff()["recompute"])

    def test_compute_fields_and_syntax(self):
        for change in (
            dict(method="mean"),
            dict(inputs=["data"]),
            dict(params={"option": True}),
            dict(variables=["y"]),
            dict(depends_on=["Q4"]),
        ):
            with self.subTest(change=change):
                self.after = snapshot()
                self.after["questions"][0].update(change)
                self.assertEqual(self.diff()["recompute"], ["Q1", "Q2", "Q3"])
        self.after = snapshot()
        for s in (self.before, self.after):
            s["files"][1].update(common_sha256=digest("rows"), variable_sha256={"x": digest("x")})
        self.after["files"][1]["sha256"] = digest("edited syntax")
        self.assertEqual(self.diff()["recompute"], ["Q1", "Q2", "Q3"])

    def test_case_folding_is_limited_to_variable_references_and_preserves_order(self):
        for s in (self.before, self.after):
            s["questions"][0].update(
                method="regression",
                variables=["score", "x", "y"],
                params=dict(dependent="score", predictors=["x", "y"]),
            )
        q = self.after["questions"][0]
        q.update(variables=["Score", "X", "Y"], params=dict(dependent="Score", predictors=["X", "Y"]))
        self.assertEqual(self.diff()["recompute"], [])
        q["params"]["predictors"].reverse()
        self.assertEqual(self.diff()["recompute"], ["Q1", "Q2", "Q3"])
        for s, text in ((self.before, "Score"), (self.after, "score")):
            s["questions"][0].update(method="manual", variables=[], params={"variable": text})
        self.assertEqual(self.diff()["recompute"], ["Q1", "Q2", "Q3"])

    def test_title_requirements_and_output_only_propagate_reverification(self):
        self.after["questions"][0]["title"] = "修改标题"
        self.after["questions"][3]["requires"].append("chart")
        self.assertEqual(self.diff()["reverify"], ["Q1", "Q2", "Q3", "Q4"])
        self.after = snapshot()
        self.after["files"][4]["sha256"] = digest("new output")
        result = self.diff()
        self.assertEqual(result["reverify"], ["Q2", "Q3"])
        self.assertEqual(result["invalidated_artifacts"], ["Q2-out"])
        self.assertEqual(result["reusable"], ["Q1", "Q4"])

    def test_evidence_must_be_explicit_complete_and_stable_on_both_sides(self):
        for side in (self.before, self.after):
            for change in (
                dict(verified=False),
                dict(verified=1),
                dict(files=[]),
                dict(files=["Q3-out"]),
            ):
                with self.subTest(change=change):
                    side["evidence"][3].update(change)
                    self.assertIn("Q4", self.diff()["reverify"])
                    side["evidence"][3] = snapshot()["evidence"][3]
            row = side["evidence"].pop()
            self.assertIn("Q4", self.diff()["reverify"])
            side["evidence"].append(row)
            row.pop("verified")
            self.assertIn("Q4", self.diff()["reverify"])
            row["verified"] = True
        for s in (self.before, self.after):
            s["evidence"].pop()
            s["questions"][3]["requires"] = []
        self.assertIn("Q4", self.diff()["reverify"])

    def test_null_hash_is_never_identity_proof(self):
        for s in (self.before, self.after):
            s["files"][1]["sha256"] = None
            s["files"][-1]["sha256"] = None
        result = self.diff()
        self.assertEqual(result["recompute"], ["Q1", "Q2", "Q3"])
        self.assertEqual(result["reverify"], ["Q4"])
        self.assertEqual(result["file_changes"]["unverified"], ["Q4-out", "syntax"])

    def test_shared_artifact_rechecked_even_if_its_other_owner_comes_later(self):
        for s in (self.before, self.after):
            s["files"][3].update(kind="pdf", path="shared.pdf")
            s["evidence"][3]["files"] = ["Q1-out"]
        self.after["questions"][3]["params"] = {}
        result = self.diff()
        self.assertEqual(result["recompute"], ["Q4"])
        self.assertEqual(result["reverify"], ["Q1", "Q2", "Q3"])
        self.assertEqual(result["invalidated_artifacts"], ["Q1-out"])

    def test_infer_output_dependencies_in_older_snapshots_without_mutation(self):
        for fid in ("Q1-out", "summary"):
            self.before = snapshot()
            self.before["files"].append(dict(file("summary", "other"), derived_from=["Q1-out"]))
            self.before["questions"][3]["inputs"].append(fid)
            self.before["questions"].reverse()
            self.after = deepcopy(self.before)
            self.after["questions"][-1]["params"] = {"option": 2}
            with self.subTest(input=fid):
                self.assertEqual(self.diff()["recompute"], ["Q1", "Q2", "Q3", "Q4"])
                self.assertEqual(self.after["questions"][0]["depends_on"], [])
                self.assertEqual(self.before["questions"][0]["depends_on"], [])
                self.after = deepcopy(self.before)
                self.after["questions"][-1]["title"] = "修改题意"
                self.assertEqual(self.diff()["reverify"], ["Q1", "Q2", "Q3", "Q4"])
                self.after["questions"][-1]["depends_on"] = ["Q4"]
                with self.assertRaisesRegex(AppError, "循环"):
                    self.diff()

    def test_stale_success_flags_or_legacy_approvals_are_not_reused(self):
        self.after["evidence"][0]["status"] = "failed"
        self.assertEqual(self.diff()["reverify"], ["Q1", "Q2", "Q3"])
        self.after = snapshot()
        self.after["by_question"] = {
            q["id"]: {"passed": q["id"] != "Q4"} for q in self.after["questions"]
        }
        self.assertEqual(self.diff()["reverify"], ["Q4"])
        self.after = snapshot()
        for s in (self.after, self.before):
            s["files"][4].update(kind="review", path="note.json")
            s["questions"][1]["requires"] = ["review.note"]
            s["evidence"][1]["requirement"] = "review.note"
        diff = self.diff()
        self.assertEqual(diff["reverify"], ["Q2", "Q3"])
        self.assertEqual(diff["invalidated_artifacts"], ["Q2-out"])

    def test_unchanged_legacy_cross_question_output_is_not_proof(self):
        for s in (self.before, self.after):
            s["questions"][0]["requires"] = ["tables"]
            s["evidence"][0]["requirement"] = "tables"
            s["questions"][0]["inputs"].append("Q4-out")
            s["files"][3]["derived_from"] = ["Q4-out"]
        result = self.diff()
        self.assertEqual(result["reverify"], ["Q1", "Q2", "Q3"])
        self.assertEqual(result["reusable"], ["Q4"])
        self.assertIn("Q1-out", result["invalidated_artifacts"])

    def test_source_change_rechecks_only_consumers_of_unchanged_derived_input(self):
        for s in (self.before, self.after):
            s["files"][1]["derived_from"] = ["intermediate"]
            s["files"].append(dict(file("intermediate", "other"), derived_from=["extra"]))
        self.after["files"][2]["sha256"] = digest("new source")
        result = self.diff()
        self.assertEqual(result["file_changes"]["source_changed"], ["intermediate", "syntax"])
        self.assertEqual(result["reverify"], ["Q1", "Q2", "Q3"])
        self.assertEqual(result["reusable"], ["Q4"])

    def test_example_evidence_reassigned_to_another_questions_syntax(self):
        plan = Path(__file__).resolve().parents[1] / "examples/assignment.json"
        self.before = json.loads(plan.read_text(encoding="utf-8"))
        self.before["plan_sha256"] = digest("before")
        for f in self.before["files"]:
            f["sha256"] = digest(f["id"])
        for e in self.before["evidence"]:
            e["verified"] = True
        self.after = deepcopy(self.before)
        self.after["plan_sha256"] = digest("after")
        target = next(f for f in self.after["files"] if f["id"] == "t-spv")
        target["derived_from"] = ["survey", "r-syntax"]
        result = self.diff()
        self.assertEqual(result["file_changes"]["source_changed"], ["t-spv"])
        self.assertEqual(result["reverify"], ["Q1"])
        self.assertEqual(result["reusable"], ["Q2"])
        self.assertEqual(result["invalidated_artifacts"], ["t-spv"])
        self.assertTrue(
            any("t-spv" in reason and "来源" in reason for reason in result["reasons"]["Q1"])
        )

    def test_direct_and_indirect_evidence_sources_require_reverification(self):
        for fid, change in (
            ("Q1-out", dict(origin="重新导出")),
            ("intermediate", dict(origin="另一处来源")),
            ("intermediate", dict(derived_from=[])),
            ("extra", dict(sha256=digest("modified"))),
            ("extra", dict(present=False)),
            ("extra", dict(expected_sha256=digest("mismatch"))),
        ):
            with self.subTest(fid=fid, change=change):
                self.before, self.after = snapshot(), snapshot()
                for s in (self.before, self.after):
                    s["files"][3]["derived_from"] = ["intermediate"]
                    s["files"].append(dict(file("intermediate", "other"), derived_from=["extra"]))
                next(f for f in self.after["files"] if f["id"] == fid).update(change)
                result = self.diff()
                self.assertEqual(result["reverify"], ["Q1", "Q2", "Q3"])
                self.assertEqual(result["invalidated_artifacts"], ["Q1-out"])
                self.assertEqual(result["reusable"], ["Q4"])

    def test_column_proof_exempts_only_the_direct_sav_content_change(self):
        for s in (self.before, self.after):
            s["files"][0].update(common_sha256=digest("rows"), variable_sha256={"y": digest("y")})
            s["files"][-1]["derived_from"] = ["intermediate"]
            s["files"].append(dict(file("intermediate", "other"), derived_from=["data", "extra"]))
        self.after["files"][0]["sha256"] = digest("new x")
        result = self.diff()
        self.assertEqual(result["recompute"], ["Q1", "Q2", "Q3"])
        self.assertIn("Q4-out", result["file_changes"]["source_changed"])
        self.assertEqual(result["reusable"], ["Q4"])
        self.assertNotIn("Q4-out", result["invalidated_artifacts"])
        baseline = self.after
        for fid, change in (
            ("Q4-out", dict(origin="重新导出")),
            ("intermediate", dict(derived_from=["data"])),
            ("extra", dict(sha256=digest("new source"))),
            ("data", dict(origin="来源更正")),
            ("data", dict(present=False)),
        ):
            with self.subTest(fid=fid, change=change):
                self.after = deepcopy(baseline)
                next(f for f in self.after["files"] if f["id"] == fid).update(change)
                self.assertEqual(self.diff()["reverify"], ["Q4"])

    def test_source_requires_whole_sav_even_without_optional_lineage(self):
        for s in (self.before, self.after):
            s["files"][0].update(
                common_sha256=digest("rows"), variable_sha256={"x": digest("x"), "y": digest("y")}
            )
            s["questions"][0]["requires"] = ["source"]
            s["files"].extend([file("receipt", "engine"), file("table", "xml")])
            s["evidence"][0].update(requirement="source", files=["receipt", "table", "Q1-out"])
        self.after["files"][0]["sha256"] = digest("other columns")
        result = self.diff()
        self.assertEqual(result["reverify"], ["Q1", "Q2", "Q3"])
        self.assertEqual(result["reusable"], ["Q4"])

    def test_present_and_expected_hash_do_not_override_actual_hash(self):
        self.after["files"][1]["expected_sha256"] = digest("different")
        self.after["files"][6]["present"] = False
        result = self.diff()
        self.assertEqual(result["file_changes"]["changed"], [])
        self.assertEqual(result["file_changes"]["unverified"], ["Q4-out", "syntax"])
        self.assertEqual(result["reverify"], ["Q1", "Q2", "Q3", "Q4"])

    def test_requirement_removal_preserves_still_referenced_artifact(self):
        self.before["questions"][3]["requires"].append("bars")
        self.before["evidence"].append(dict(self.before["evidence"][3], requirement="bars"))
        result = self.diff()
        self.assertEqual(result["reverify"], ["Q4"])
        self.assertEqual(result["invalidated_artifacts"], [])

    def test_add_remove_and_change_dependencies(self):
        self.after["questions"][0]["id"] = "Q5"
        self.after["questions"][1]["depends_on"] = ["Q5"]
        self.after["evidence"][0].update(question="Q5", files=["Q5-out"])
        self.after["files"][3] = file("Q5-out")
        result = self.diff()
        self.assertEqual(result["added"], ["Q5"])
        self.assertEqual(result["removed"], ["Q1"])
        self.assertEqual(result["recompute"], ["Q2", "Q3"])
        self.assertEqual(result["file_changes"]["added"], ["Q5-out"])
        self.assertEqual(result["file_changes"]["removed"], ["Q1-out"])
        self.assertEqual(result["invalidated_artifacts"], ["Q1-out", "Q2-out", "Q3-out"])

    def test_invalid_snapshots_on_either_side(self):
        for corrupt in (
            lambda s: s.update(version=True),
            lambda s: s.update(assignment_id="other"),
            lambda s: s.update(plan_sha256="bad"),
            lambda s: s["questions"].append(s["questions"][0]),
            lambda s: s["files"].append(s["files"][0]),
            lambda s: s["evidence"].append(s["evidence"][0]),
            lambda s: s["questions"][0].update(inputs=["data", "data"]),
            lambda s: s["questions"][0].update(variables=["x", "X"]),
            lambda s: s["questions"][0].update(depends_on=["Q3"]),
            lambda s: s["questions"][0].update(depends_on=["unknown"]),
            lambda s: s["questions"][0].update(inputs=["unknown"]),
            lambda s: s["evidence"][0].update(files=["unknown"]),
            lambda s: s["evidence"][0].update(requirement="unknown"),
            lambda s: s["files"][0].update(sha256="bad"),
            lambda s: s["files"][0].update(variable_sha256={"x": "bad"}),
            lambda s: s["files"][0].update(derived_from=["data"]),
            lambda s: s["files"][0].update(derived_from=["unknown"]),
            lambda s: s["files"][0].update(path="MISSING/EXTRA.sav"),
        ):
            bad = snapshot()
            corrupt(bad)
            for pair in ((bad, self.after), (self.before, bad)):
                with (
                    self.subTest(line=corrupt.__code__.co_firstlineno),
                    self.assertRaises(AppError) as exc,
                ):
                    compare(*pair)
                self.assertEqual(exc.exception.code, 2)
