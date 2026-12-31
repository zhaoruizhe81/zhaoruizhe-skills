import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from spssq import assignment
from spssq.errors import AppError
from spssq.workflow import digest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class PlanPreflightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "assignment.json"
        self.plan = assignment.read(EXAMPLES / "assignment.json")
        self.files = {f["id"]: f for f in self.plan["files"]}
        for fid in {fid for q in self.plan["questions"] for fid in q["inputs"]}:
            name = self.files[fid]["path"]
            target = self.path.parent / name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(EXAMPLES / name, target)

    def save(self):
        self.path.write_text(json.dumps(self.plan), encoding="utf-8")
        return self.path

    def invalid(self, pattern):
        with self.assertRaisesRegex(AppError, pattern) as exc:
            assignment.check(self.save())
        self.assertEqual(exc.exception.code, 2)

    def test_source_needs_one_sav_and_sps_even_without_evidence(self):
        self.plan.pop("evidence")
        self.plan["files"].append(
            dict(id="alternate", kind="sav", path="other.sav", origin="另一份数据")
        )
        q = self.plan["questions"][0]
        q["requires"] = ["source"]
        for method, inputs in (
            ("independent-t", ["survey"]),
            ("independent-t", ["survey", "t-syntax", "r-syntax"]),
            ("manual", ["t-syntax"]),
            ("manual", ["survey"]),
            ("manual", ["survey", "alternate", "t-syntax"]),
        ):
            with self.subTest(method=method, inputs=inputs):
                q.update(method=method, inputs=inputs)
                self.invalid("Q1.*SAV.*SPS")
        q.update(inputs=["survey", "t-syntax"])
        self.assertTrue(assignment.check(self.save())["checked"])

    def test_input_materials_must_exist_and_match_pins_at_every_level(self):
        self.files["survey"]["derived_from"] = ["clean"]
        raw = dict(id="raw", kind="other", path="raw.csv", origin="原始问卷")
        clean = dict(id="clean", kind="other", path="clean.csv", origin="清洗", derived_from=["raw"])
        self.plan["files"].extend([clean, raw])
        self.invalid("clean.*raw")
        (self.path.parent / "clean.csv").write_text("x,y\n1,2", encoding="utf-8")
        source = self.path.parent / "raw.csv"
        source.write_bytes(b"")
        self.invalid("raw")
        source.write_bytes(b"x,y\n1,2")
        raw["sha256"] = "0" * 64
        self.invalid("raw.*摘要")
        raw["sha256"] = digest(source)
        self.assertTrue(assignment.check(self.save())["checked"])

    def test_evidence_may_await_generation_and_inputs_can_have_their_own_sources(self):
        self.files["t-spv"].update(derived_from=["t-xml"], sha256="0" * 64)
        self.files["survey"]["derived_from"] = ["raw"]
        self.plan["files"].append(dict(id="raw", kind="sav", path="raw.sav", origin="清洗前"))
        shutil.copyfile(EXAMPLES / "data/survey.sav", self.path.parent / "raw.sav")
        result = assignment.check(self.save())
        self.assertTrue(result["checked"])
        self.assertFalse(any(f["present"] for f in result["files"] if f["kind"] in ("xml", "spv")))

    def test_auto_evidence_cannot_claim_another_questions_sources(self):
        self.plan["files"].append(
            dict(id="bridge", kind="other", path="bridge.txt", origin="导出", derived_from=["r-syntax"])
        )
        for parent in ("r-syntax", "bridge", "r-xml"):
            self.files["t-spv"]["derived_from"] = ["survey", parent]
            for hashes in (False, True):
                with (
                    self.subTest(parent=parent, hashes=hashes),
                    self.assertRaisesRegex(AppError, "Q1.*t-spv.*r-(syntax|xml)") as exc,
                ):
                    assignment.load(self.save(), hashes=hashes)
                self.assertEqual(exc.exception.code, 2)

    def test_foreign_proof_cannot_be_hidden_by_listing_it_or_a_bridge_as_input(self):
        self.plan["files"].append(
            dict(id="bridge", kind="other", path="bridge.txt", origin="导出", derived_from=["r-spv"])
        )
        for parent in ("r-spv", "bridge"):
            self.plan["questions"][0]["inputs"] = ["survey", "t-syntax", parent]
            self.files["t-spv"]["derived_from"] = [parent]
            for hashes in (False, True):
                with (
                    self.subTest(parent=parent, hashes=hashes),
                    self.assertRaisesRegex(AppError, "Q1.*t-spv.*r-spv"),
                ):
                    assignment.load(self.save(), hashes=hashes)

    def test_review_may_interpret_another_result_only_as_declared_input(self):
        self.plan["files"].append(
            dict(id="note", kind="review", path="review.json", origin="解读", derived_from=["r-xml"])
        )
        q = self.plan["questions"][0]
        q["requires"].append("review.text")
        self.plan["evidence"].append(dict(question="Q1", requirement="review.text", files=["note"]))
        self.invalid("Q1.*note.*r-xml")
        q["inputs"].append("r-xml")
        result, _ = assignment.load(self.save(), hashes=False)
        self.assertEqual(result["question_order"], ["Q2", "Q1"])

    def test_a_reviewed_subject_cannot_be_derived_from_its_own_approval(self):
        self.plan["files"].extend(
            [
                dict(id="note", kind="review", path="note.json", origin="复核"),
                dict(
                    id="bridge", kind="other", path="bridge.txt", origin="中间件", derived_from=["note"]
                ),
                dict(
                    id="subject",
                    kind="other",
                    path="answer.txt",
                    origin="解读",
                    derived_from=["bridge"],
                ),
            ]
        )
        self.plan["questions"][0]["requires"].append("review.text")
        self.plan["evidence"].append(
            dict(question="Q1", requirement="review.text", files=["note", "subject"])
        )
        self.invalid("Q1.*subject.*note")

    def test_consumers_are_ordered_after_producers_and_mixed_cycles_fail(self):
        source = self.root / self.files["t-spv"]["path"]
        source.parent.mkdir(parents=True)
        source.write_bytes(b"output")
        self.plan["files"].append(
            dict(id="note", kind="other", path="note.txt", origin="摘要", derived_from=["t-spv"])
        )
        (self.root / "note.txt").write_bytes(b"summary")
        first, second = self.plan["questions"]
        self.plan["questions"].reverse()
        for fid in ("t-spv", "note"):
            second["inputs"] = ["survey", "r-syntax", fid]
            result = assignment.check(self.save())
            self.assertEqual(result["question_order"], ["Q1", "Q2"])
            self.assertEqual(result["questions"][0]["depends_on"], ["Q1"])
        second["depends_on"] = ["Q1"]
        self.assertEqual(assignment.check(self.save())["questions"][0]["depends_on"], ["Q1"])
        first["depends_on"] = ["Q2"]
        self.invalid("成环")
        first.pop("depends_on")
        second.pop("depends_on")
        for fid in ("r-xml", "t-spv"):
            first["inputs"] = ["survey", "t-syntax", fid]
            self.invalid("成环")

    def test_hard_links_cannot_duplicate_evidence_or_alias_the_plan(self):
        a, b = (self.root / self.files[fid]["path"] for fid in ("t-xml", "r-xml"))
        for path in (a, b):
            path.parent.mkdir(parents=True)
        a.write_bytes(b"xml")
        os.link(a, b)
        for hashes in (False, True):
            with self.assertRaisesRegex(AppError, "硬链接"):
                assignment.load(self.save(), hashes=hashes)
        b.unlink()
        shutil.copyfile(a, b)
        self.invalid("跨题.*Q1.*Q2")
        b.write_bytes(b"different xml")
        self.assertTrue(assignment.check(self.save())["checked"])
        os.link(self.path, self.root / "alias.json")
        self.plan["files"].append(dict(id="alias", kind="other", path="alias.json", origin="副本"))
        self.invalid("清单.*硬链接")
