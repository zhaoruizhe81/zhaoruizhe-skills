"""Evaluate only declared checks. No command strings, callbacks or SPSS sessions."""

from types import SimpleNamespace

from . import assignment, engine
from .errors import AppError
from .journal import checksum
from .workflow import digest


def _expect(ok, message):
    if not ok:
        raise AppError(5, message)


def _analysis(q, sav, xml, spv, bars):
    method, p = q["method"], q["params"]
    if method == "frequencies":
        from .oxml import verify_frequencies

        result = verify_frequencies(xml, sav, p["variables"], spv, bars)
        return dict(
            validated=True,
            spv_tables_verified=bool(spv),
            bar_data_verified=bars,
            variables={k: {"valid": v["valid"], "missing": v["missing"]} for k, v in result.items()},
            unverified=["sav_filter", "sav_split", "source_identity", "rendering"],
        )
    if method in assignment.OXML:
        from .pivot_check import verify_analysis

        return verify_analysis(
            SimpleNamespace(action=method.removeprefix("simple-"), file=xml, sav=sav, spv=spv, **p)
        )
    if method in assignment.QUESTIONNAIRE:
        from .questionnaire import analyze
    else:
        from .inference import analyze
    return analyze(sav, method, p, xml, spv)


def _source(q, record_path, sav, syntax, xml, spv):
    _expect(record_path.name == "engine.json", "请选择原始 engine.json")
    root = record_path.parent
    engine.check(root)
    record = engine.load(root)
    _expect(record.get("question") == q["id"], "后台回执题号不符或未绑定")
    for name, path in [
        ("input.sav", sav),
        ("analysis.sps", syntax),
        ("output.xml", xml),
        ("output.spv", spv),
    ]:
        _expect(record["sha256"].get(name) == digest(path), f"引擎来源摘要不一致 {name}")
    return {"job_id": record["job_id"], "unverified": ["syntax_semantics"]}


def _check(plan, q, e, files, paths, captures):
    req = e["requirement"]
    ids = e["files"]

    def one(kind, *, inputs=False):
        matches = [i for i in (q["inputs"] if inputs else ids) if files[i]["kind"] == kind]
        _expect(len(matches) == 1, f"需唯一的 {kind} 文件")
        return paths[matches[0]]

    if req.startswith("review."):
        target = one("review")
        record = assignment.read(target)
        subject = {i: files[i]["sha256"] for i in q["inputs"] + ids if paths[i] != target}
        binding = dict(
            assignment_id=plan["assignment_id"],
            question=q["id"],
            requirement=req,
            question_sha256=checksum(q),
            sha256=subject,
        )
        _expect(
            subject and all(record.get(k) == v for k, v in binding.items()),
            "复核记录的题号、题意或文件摘要不匹配",
        )
        _expect(
            record.get("approved") is True
            and all(
                isinstance(record.get(k), str) and record[k].strip() for k in ("reviewer", "reason")
            ),
            "需明确复核人、结论依据及通过标记",
        )
        return dict(
            reviewer=record["reviewer"], reason=record["reason"], unverified=["reviewer_identity"]
        )
    if req.startswith("capture."):
        from .evidence import verify as verify_capture

        record = one("capture")
        _expect(
            len(ids) == 2
            and record.name == "evidence.json"
            and one("png") == record.with_name("screenshot.png"),
            "截图与元数据必须成对",
        )
        info = verify_capture(record.parent)
        _expect(info["question"] == q["id"], "截图题号不符")
        actual = dict(
            view=info["view"],
            index=info["index"],
            label=(info["item"] or {}).get("label"),
            title=info["window"]["title"],
        )
        for name, value in e.get("expect", {}).items():
            _expect(actual[name] == value, f"截图 {name} 不符，实际为 {actual[name]!r}")
        _expect(info["action_id"] not in captures, "截图动作已被其他验收项使用")
        captures.add(info["action_id"])
        return dict(actual, **{k: info[k] for k in ("action_id", "captured_at", "unverified")})
    sav = one("sav", inputs=True)
    xml = one("xml")
    spv = one("spv") if req != "statistics" else None
    if req == "source":
        _expect(len(ids) == 3, "source 需要 engine、xml 和 spv")
        return _source(q, one("engine"), sav, one("sps", inputs=True), xml, spv)
    _expect(len(ids) == (1 if spv is None else 2), "statistics 只需 xml，tables 和 bars 需要 xml、spv")
    report = _analysis(q, sav, xml, spv, req == "bars")
    _expect(
        report.get("validated") is True and (spv is None or report.get("spv_tables_verified") is True),
        "核验结果不完整",
    )
    return {
        k: report[k]
        for k in (
            "variables",
            "n",
            "total",
            "oxml_checked",
            "spv_checked",
            "bar_data_verified",
            "spv_tables_verified",
            "unverified",
        )
        if k in report
    }


def _ratio(count, total):
    return dict(passed=count, total=total, percent=round(count * 100 / total, 2) if total else None)


def verify(path):
    plan, paths = assignment.load(path, hashes=True)
    files = {f["id"]: f for f in plan["files"]}
    questions = {q["id"]: q for q in plan["questions"]}
    bound = {(e["question"], e["requirement"]): e for e in plan["evidence"]}
    issues = {}
    for fid in plan["lineage_order"]:
        f = files[fid]
        if not f["present"]:
            issues[fid] = "缺失或空文件"
        elif f.get("read_error"):
            issues[fid] = f["read_error"]
        elif f["expected_sha256"] and f["sha256"] != f["expected_sha256"]:
            issues[fid] = "文件与固定摘要不符"
        elif any(parent in issues for parent in f["derived_from"]):
            issues[fid] = "上游文件不完整"
    checks = []
    captures = set()
    by_question = {}
    for qid in plan["question_order"]:
        q = questions[qid]
        blocked = [dep for dep in q["depends_on"] if not by_question[dep]["passed"]]
        accepted = 0
        for req in q["requires"]:
            e = bound.get((qid, req), dict(question=qid, requirement=req, files=[]))
            row = dict(e, verified=False, mode="review" if req.startswith("review.") else "automatic")
            checks.append(row)
            if q.get("missing_variables"):
                row.update(status="failed", error=f"缺少变量 {q['missing_variables']}")
                continue
            bad = [i for i in q["inputs"] + e["files"] if i in issues]
            if not e["files"] or bad:
                row.update(
                    status="missing"
                    if not e["files"] or any(not files[i]["present"] for i in bad)
                    else "failed",
                    error=f"文件未通过检查 {bad}" if bad else "未绑定证据",
                )
                continue
            try:
                detail = _check(plan, q, e, files, paths, captures)
            except (AppError, OSError, KeyError, TypeError, ValueError) as exc:
                row.update(status="failed", error=str(exc))
            else:
                if blocked:
                    row.update(status="blocked", blocked_by=blocked, detail=detail)
                else:
                    row.update(status="verified", verified=True, detail=detail)
                    accepted += 1
        by_question[qid] = dict(
            passed=accepted == len(q["requires"]),
            question_sha256=checksum(q),
            coverage=_ratio(accepted, len(q["requires"])),
            blocked_by=blocked,
        )
    for fid, target in paths.items():
        _expect(
            (digest(target) if target.is_file() else None) == files[fid]["sha256"],
            f"核验期间文件变化 {fid}",
        )
    _expect(plan["plan_sha256"] == digest(path), "核验期间清单已变更")
    completed = sum(q["passed"] for q in by_question.values())
    coverage = {
        "questions": _ratio(completed, len(questions)),
        "requirements": _ratio(sum(e["verified"] for e in checks), len(checks)),
    }
    for mode in ("automatic", "review"):
        rows = [e for e in checks if e["mode"] == mode]
        coverage[mode] = _ratio(sum(e["verified"] for e in rows), len(rows))
    excluded = set()
    for qid, question in by_question.items():
        rows = [row for row in checks if row["question"] == qid]
        pending = {v for row in rows for v in row.get("detail", {}).get("unverified", [])}
        if any(row["verified"] and row.get("detail", {}).get("spv_tables_verified") for row in rows):
            pending.discard("spv")
        question["unverified"] = sorted(pending)
        excluded.update(pending)
    return dict(
        plan,
        evidence=checks,
        by_question=by_question,
        coverage=coverage,
        file_issues=issues,
        passed=completed == len(questions) and not issues,
        scope="declared_requirements_only",
        unverified=sorted(excluded),
    )
