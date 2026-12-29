import hashlib
import json
import unittest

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
        self.after["files"][1]["sha256"] = digest("edited syntax")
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

    def test_source_change_rechecks_only_consumers_of_unchanged_derived_input(self):
        for s in (self.before, self.after):
            s["files"][1]["derived_from"] = ["intermediate"]
            s["files"].append(dict(file("intermediate", "other"), derived_from=["extra"]))
        self.after["files"][2]["sha256"] = digest("new source")
        result = self.diff()
        self.assertEqual(result["file_changes"]["source_changed"], ["intermediate", "syntax"])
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
