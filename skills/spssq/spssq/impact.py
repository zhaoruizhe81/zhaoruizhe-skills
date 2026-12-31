"""Compare two assignment snapshots without opening their files or running analyses."""

import json
import re
from graphlib import CycleError, TopologicalSorter
from pathlib import PureWindowsPath

from . import assignment
from .errors import AppError


def _text(value, loc):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise AppError(2, f"{loc} 应为非空字符串，首尾不得有空白")
    return value


def _hash(value, loc):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
        raise AppError(2, f"{loc} 应为 64 位十六进制 SHA-256")
    return value.lower()


def _names(values, loc, targets=None):
    if not isinstance(values, list):
        raise AppError(2, f"{loc} 应为字符串数组")
    seen = set()
    for value in values:
        key = _text(value, loc).casefold()
        if key in seen:
            raise AppError(2, f"{loc} 重复引用 {value}")
        if targets is not None and value not in targets:
            raise AppError(2, f"{loc} 引用不存在的 {value}")
        seen.add(key)


def _rows(snapshot, field):
    rows = snapshot.get(field)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise AppError(2, f"{field} 应为对象数组")
    return rows


def _index(snapshot, field):
    rows = _rows(snapshot, field)
    _names([row.get("id") for row in rows], f"{field}.id")
    return {row["id"]: row.copy() for row in rows}


def _ordered(records, field):
    graph = {key: row[field] for key, row in records.items()}
    try:
        return {key: records[key] for key in TopologicalSorter(graph).static_order()}
    except CycleError as exc:
        raise AppError(2, f"{field} 循环 {' → '.join(exc.args[1])}") from exc


def _snapshot(data):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise AppError(2, "快照 version 仅支持整数 1")
    _text(data.get("assignment_id"), "assignment_id")
    _hash(data.get("plan_sha256"), "plan_sha256")
    files = _index(data, "files")
    paths = set()
    for fid, file in files.items():
        for key in ("path", "kind"):
            _text(file.get(key), f"{fid}.{key}")
        path = PureWindowsPath(file["path"])
        if path in paths:
            raise AppError(2, f"文件路径重复 {path}")
        paths.add(path)
        _names(file.setdefault("derived_from", []), f"{fid}.derived_from", files)
        if "sha256" not in file or file["sha256"] is not None:
            file["sha256"] = _hash(file.get("sha256"), f"{fid}.sha256")
        if file.get("expected_sha256") is not None:
            file["expected_sha256"] = _hash(file["expected_sha256"], f"{fid}.expected_sha256")
        if "common_sha256" in file:
            file["common_sha256"] = _hash(file["common_sha256"], f"{fid}.common_sha256")
        columns = file.get("variable_sha256", {})
        if not isinstance(columns, dict):
            raise AppError(2, f"{fid}.variable_sha256 应为对象")
        _names(list(columns), f"{fid}.variable_sha256")
        file["variable_sha256"] = {
            name.casefold(): _hash(value, f"{fid}.variable_sha256.{name}")
            for name, value in columns.items()
        }

    questions = _index(data, "questions")
    for qid, q in questions.items():
        _text(q.get("method"), f"{qid}.method")
        _names(q.get("inputs"), f"{qid}.inputs", files)
        _names(q.setdefault("depends_on", []), f"{qid}.depends_on", questions)
        _names(q.setdefault("requires", []), f"{qid}.requires")
        _names(q.setdefault("variables", []), f"{qid}.variables")
        if not isinstance(q.setdefault("params", {}), dict):
            raise AppError(2, f"{qid}.params 应为对象")
    evidence = {qid: {} for qid in questions}
    for row in _rows(data, "evidence"):
        qid = _text(row.get("question"), "evidence.question")
        req = _text(row.get("requirement"), "evidence.requirement")
        if qid not in questions or req not in questions[qid]["requires"]:
            raise AppError(2, f"证据引用不存在的题目或要求 {qid}/{req}")
        if req in evidence[qid]:
            raise AppError(2, f"重复证据 {qid}/{req}")
        _names(row.get("files"), f"{qid}/{req}.files", files)
        evidence[qid][req] = row.copy()
    files = _ordered(files, "derived_from")
    owners = assignment._link_questions(files, questions, evidence)
    questions = _ordered(questions, "depends_on")
    for fid, _ in assignment._evidence_conflicts(files, questions, evidence, owners):
        files[fid]["unverified"] = True
    issues, summaries = data.get("file_issues", {}), data.get("by_question", {})
    if not isinstance(issues, dict) or not isinstance(summaries, dict):
        raise AppError(2, "file_issues 和 by_question 应为对象")
    _names(list(issues), "file_issues", files)
    for fid in issues:
        files[fid]["unverified"] = True
    keys = assignment._question_hashes(files, questions, evidence)
    for qid, records in evidence.items():
        summary = summaries.get(qid, {})
        if not isinstance(summary, dict):
            raise AppError(2, f"by_question.{qid} 应为对象")
        for req, row in records.items():
            if (
                row.get("status", "verified") != "verified"
                or row.get("blocked_by")
                or summary.get("blocked_by")
                or ("by_question" in data and summary.get("passed") is not True)
            ):
                row["verified"] = False
            # A legacy approval cannot prove the origin of the local review subjects.
            if req.startswith("review.") and (
                row.get("status") in ("failed", "missing")
                or summary.get("question_sha256") != keys[qid]
            ):
                row["verified"] = False
                for fid in row["files"]:
                    if files[fid]["kind"] == "review":
                        files[fid]["unverified"] = True
    return files, questions, evidence, owners


def _canonical(value):
    # JSON booleans must not compare equal to numeric parameters such as 0 and 1.
    try:
        return json.dumps(value, sort_keys=True, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise AppError(2, f"快照包含无效 JSON 值 {exc}") from exc


def _file_changes(old, new, old_owners, new_owners):
    common = sorted(old.keys() & new.keys())
    changed = {fid for fid in common if _identity(old[fid]) != _identity(new[fid])}
    unverified = {
        fid
        for files in (old, new)
        for fid, file in files.items()
        if file["sha256"] is None
        or file.get("unverified")
        or file.get("read_error")
        or file.get("present", True) is not True
        or file.get("expected_sha256") not in (None, file["sha256"])
    }
    duplicate_messages = set()
    for files, owners in ((old, old_owners), (new, new_owners)):
        duplicates = assignment._duplicate_evidence(files, owners)
        unverified.update(duplicates)
        duplicate_messages.update(duplicates.values())
    # Only a single SAV can have a column proof. Track the sole changed file
    # or None if no such proof can clear the source issue, even on long chains.
    sources = {}
    for fid, file in new.items():
        if fid not in old:
            continue
        parents = set(file["derived_from"])
        if (
            file.get("origin") != old[fid].get("origin")
            or parents != set(old[fid]["derived_from"])
            or parents & unverified
        ):
            sources[fid] = None
            continue
        causes = parents & changed
        causes.update(sources[p] for p in parents if p in sources)
        if causes:
            sources[fid] = causes.pop() if len(causes) == 1 else None
    return {
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "changed": sorted(changed),
        "moved": [fid for fid in common if old[fid]["path"] != new[fid]["path"]],
        "unverified": sorted(unverified),
        "duplicate_evidence": sorted(duplicate_messages),
        "source_changed": sorted(sources),
    }, sources


def _identity(file):
    return file["kind"], file["sha256"]


def _input_change(old, new, variables):
    if old["sha256"] is None or new["sha256"] is None:
        return "缺少文件哈希"
    if old["kind"] != new["kind"]:
        return "文件类型变化"
    if old["sha256"] == new["sha256"]:
        return None
    if (
        new["kind"] != "sav"
        or not variables
        or not old.get("common_sha256")
        or old["common_sha256"] != new.get("common_sha256")
    ):
        return "文件内容变化，未证明公共部分和所用列均相同"
    left, right = old["variable_sha256"], new["variable_sha256"]
    affected = [
        v
        for v in variables
        if v.casefold() not in left or left[v.casefold()] != right.get(v.casefold())
    ]
    if affected:
        return f"所用列变化或缺少列哈希 {', '.join(affected)}"
    return None


def _calculation(old, new, old_files, new_files):
    reasons = []
    before, after = assignment._calculation_fields(old), assignment._calculation_fields(new)
    for key in before:
        if _canonical(before[key]) != _canonical(after[key]):
            reasons.append(f"{key} 变化")
    if set(old["depends_on"]) != set(new["depends_on"]):
        reasons.append("depends_on 变化")
    for fid in new["inputs"]:
        if fid in old["inputs"]:
            change = _input_change(old_files[fid], new_files[fid], new["variables"])
            if change:
                reasons.append(f"输入 {fid} {change}")
    return reasons


def _verification(old, new, left, right, uncertain, source_issues):
    reasons = []
    if old.get("title") != new.get("title"):
        reasons.append("title 变化")
    if set(old["requires"]) != set(new["requires"]):
        reasons.append("requires 变化")
    if not new["requires"]:
        reasons.append("未声明核验要求")
    for req in new["requires"]:
        before, after = left.get(req, {}), right.get(req, {})
        if _canonical(before.get("expect")) != _canonical(after.get("expect")):
            reasons.append(f"{req} 截图要求变化")
        if before.get("verified") is not True or after.get("verified") is not True:
            reasons.append(f"{req} 缺少两版均通过的核验记录")
        if not before.get("files") or not after.get("files"):
            reasons.append(f"{req} 缺少证据文件")
        elif set(before["files"]) != set(after["files"]):
            reasons.append(f"{req} 证据文件引用变化")
        for fid in after.get("files", []):
            if fid in source_issues:
                reasons.append(f"{req} 证据文件 {fid} 来源变化或上游文件核验未通过")
            elif fid in uncertain:
                reasons.append(f"{req} 证据文件 {fid} 变化、失效或缺少哈希")
    return reasons


def compare(before: dict, after: dict) -> dict:
    """Return mutually exclusive question lists. No file or statistical validation is performed."""
    old_files, old, left, old_owners = _snapshot(before)
    new_files, new, right, new_owners = _snapshot(after)
    if before["assignment_id"] != after["assignment_id"]:
        raise AppError(2, "assignment_id 不一致，禁止跨作业比较")
    changes, sources = _file_changes(old_files, new_files, old_owners, new_owners)
    added, removed = new.keys() - old.keys(), old.keys() - new.keys()
    reasons = {qid: ["题目删除"] for qid in sorted(removed)}
    recompute = set()
    for qid, q in new.items():
        if qid in added:
            reasons[qid] = ["新增题目"]
            continue
        why = _calculation(old[qid], q, old_files, new_files)
        for parent in q["depends_on"]:
            if parent in recompute or parent in added:
                why.append(f"依赖题 {parent} 需计算")
        reasons[qid] = why
        if why:
            recompute.add(qid)

    # A shared output can be invalidated by a later question in topological order.
    changed = set(changes["changed"])
    uncertain = changed | set(changes["unverified"] + changes["removed"])
    # A failed file outside every question (e.g. a pinned standalone SPV) has no
    # narrower owner to notify. Do not report the delivery as entirely reusable.
    unassigned = set(changes["unverified"])
    for files, questions, owners in ((old_files, old, old_owners), (new_files, new, new_owners)):
        roots = set(owners).union(*(q["inputs"] for q in questions.values()))
        unassigned.difference_update(assignment._upstream(files, roots))
    invalidated = unassigned.intersection(old_files)
    source_issues = set()
    for qid, records in left.items():
        previous = {
            fid for row in records.values() for fid in row["files"] if qid in old_owners.get(fid, ())
        }
        current = {
            fid
            for row in right.get(qid, {}).values()
            for fid in row["files"]
            if qid in new_owners.get(fid, ())
        }
        if qid in recompute or qid in removed:
            invalidated.update(previous)
        else:
            invalidated.update(previous - current, previous & uncertain)
            # Only SAVs with a column proof survive _calculation after a byte change.
            exempt = changed.intersection(new[qid]["inputs"])
            source_issues.update(fid for fid in previous & sources.keys() if sources[fid] not in exempt)
            # These records bind the entire input, even without explicit lineage.
            if exempt:
                for req in records.keys() & set(new[qid]["requires"]):
                    if req == "source" or req.startswith(("capture.", "review.")):
                        source_issues.update(previous.intersection(records[req]["files"]))
    invalidated.update(source_issues)
    uncertain.update(invalidated)

    reverify = set()
    check_inputs = invalidated.union(changes["source_changed"], changes["unverified"])
    for fid, f in new_files.items():
        if check_inputs.intersection(f["derived_from"]):
            check_inputs.add(fid)
    for qid, q in new.items():
        if qid in added or qid in recompute:
            continue
        why = _verification(old[qid], q, left[qid], right[qid], uncertain, source_issues)
        if unassigned:
            why.append(f"未归属题目的登记文件核验失败 {sorted(unassigned)}")
        for fid in q["inputs"]:
            if fid in check_inputs:
                why.append(f"输入 {fid} 来源变化或文件核验未通过")
        for parent in q["depends_on"]:
            if parent in reverify:
                why.append(f"依赖题 {parent} 需重验")
        if why:
            reverify.add(qid)
        else:
            why.append("计算条件等价，两版证据均已核验且文件一致")
            for fid in q["inputs"]:
                if old_files[fid]["sha256"] != new_files[fid]["sha256"]:
                    why.append(f"输入 {fid} 公共部分和所用列哈希一致")
        reasons[qid] = why

    return {
        "assignment_id": before["assignment_id"],
        "plan_changed": before["plan_sha256"].lower() != after["plan_sha256"].lower(),
        "file_changes": changes,
        "unassigned_file_issues": sorted(unassigned),
        "added": sorted(added),
        "removed": sorted(removed),
        "recompute": sorted(recompute),
        "reverify": sorted(reverify),
        "reusable": sorted(new.keys() - added - recompute - reverify),
        "reasons": reasons,
        "invalidated_artifacts": sorted(invalidated),
        "validated": False,
    }
