"""Read-only homework inventory. No engine, GUI or execution of submitted syntax."""

import re
from graphlib import CycleError, TopologicalSorter
from pathlib import Path, PureWindowsPath

from . import data
from .errors import AppError
from .journal import checksum
from .workflow import digest, now

KINDS = {"sav", "sps", "xml", "spv", "png", "pdf", "engine", "capture", "review", "other"}
AUTO = {"statistics", "tables", "bars", "source"}
EXCLUSIVE_EVIDENCE = {"xml", "spv", "engine", "capture", "png", "review"}
QUESTIONNAIRE = {"factor", "reliability", "correlations"}
OXML = {"frequencies", "descriptives", "crosstabs", "simple-regression"}


def require(ok, message):
    if not ok:
        raise AppError(2, message)


def read(path):
    try:
        obj = data.strict_json(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as exc:
        raise AppError(2, f"读取清单失败 {path} {exc}") from exc
    require(isinstance(obj, dict), f"{path} 应为 JSON 对象")
    return obj


def identifier(value):
    require(
        isinstance(value, str)
        and re.fullmatch(r"[\w-][\w.-]{0,63}", value)
        and not value.endswith(".")
        and not data._DEVICE.fullmatch(value.split(".")[0]),
        f"无效标识 {value!r}",
    )
    return value


def _fields(obj, required, optional=()):
    require(
        isinstance(obj, dict) and set(required) <= obj.keys() <= set(required) | set(optional),
        f"必需字段 {required}，可选字段 {optional}",
    )


def _ids(items, label, empty=False):
    require(isinstance(items, list) and (empty or items), f"{label} 应为数组且不能为空")
    names = [identifier(i).casefold() for i in items]
    require(len(names) == len(set(names)), f"{label} 有重复标识")
    return items


def _records(rows, label):
    require(
        isinstance(rows, list) and all(isinstance(row, dict) for row in rows), f"{label} 应为对象数组"
    )
    ids = _ids([row.get("id") for row in rows], label)
    return dict(zip(ids, rows, strict=True))


def _variables(method, p):
    require(isinstance(p, dict), "params 必须是对象")
    if method == "manual":
        # Unknown analyses never qualify for column-based automatic reuse.
        return []
    if method in QUESTIONNAIRE | {"frequencies", "descriptives"}:
        _fields(p, ("variables",), ("factors", "rotation") if method == "factor" else ())
        names = p["variables"]
    elif method in {"simple-regression", "crosstabs"}:
        keys = ("row", "column") if method == "crosstabs" else ("dependent", "predictor")
        _fields(p, keys)
        names = [p[k] for k in keys]
    else:
        from .inference import _variables as inference_variables

        names = inference_variables(method, p)
    data._validate_names(names, "params")
    require(method not in QUESTIONNAIRE or len(names) >= 2, "问卷分析至少需要两个题项")
    if method == "factor":
        require(
            type(p.get("factors", 2)) is int and 1 <= p.get("factors", 2) <= len(names),
            "成分数超出题项范围",
        )
        require(p.get("rotation", "varimax") in ("varimax", "none"), "旋转方法无效")
    return names


def _calculation_fields(q):
    """Compare SPSS variable references without changing submitted parameters."""
    fields = {k: q[k] for k in ("method", "params", "variables", "inputs")}
    if q["method"] != "manual":
        fields["variables"] = [v.casefold() for v in q["variables"]]
        params = q["params"].copy()
        for key, value in params.items():
            if key in ("variables", "predictors") and isinstance(value, list):
                params[key] = [v.casefold() if isinstance(v, str) else v for v in value]
            elif key in ("variable", "group", "x", "y", "dependent", "predictor", "row", "column"):
                if isinstance(value, str):
                    params[key] = value.casefold()
        fields["params"] = params
    return fields


def _inventory(path, f, hashes):
    name = f["path"]
    require(
        isinstance(name, str)
        and name.strip()
        and not PureWindowsPath(name).anchor
        and "\\" not in name
        and ":" not in name
        and ".." not in Path(name).parts,
        f"请用作业目录内的相对路径 {name!r}",
    )
    target = (path.parent / name).resolve()
    require(target.is_relative_to(path.parent) and target != path, f"路径超出作业目录或指向清单 {name}")
    kind = f["kind"]
    require(isinstance(kind, str) and kind in KINDS, f"不认识的文件类型 {kind}")
    if kind != "other":
        ext = "json" if kind in {"engine", "capture", "review"} else kind
        require(target.suffix.casefold() == "." + ext, f"文件扩展名不符 {name}")
    if "sha256" in f:
        require(
            isinstance(f["sha256"], str) and re.fullmatch("[0-9a-f]{64}", f["sha256"]),
            f"摘要格式错误 {name}",
        )
    f["expected_sha256"] = f.pop("sha256", None)
    f["sha256"] = digest(target) if hashes and target.is_file() else None
    f["present"] = target.is_file() and target.stat().st_size > 0
    if kind == "sav" and f["present"]:
        try:
            info = data.describe(target)
            variables = info.pop("variables")
            f["columns"] = [v["name"] for v in variables]
            if hashes:
                content, _ = data._read_sav(target, user_missing=True)
                f["common_sha256"] = checksum([info, f["columns"]])
                f["variable_sha256"] = {v["name"]: checksum([v, content[v["name"]]]) for v in variables}
        except AppError as exc:
            if not hashes or exc.code == 3:
                raise
            f["read_error"] = str(exc)
    return target


def _upstream(files, roots, *, stop=()):
    seen = set(stop)
    pending = list(roots)
    while pending:
        fid = pending.pop()
        if fid not in seen:
            seen.add(fid)
            yield fid
            pending.extend(files[fid]["derived_from"])


def _link_questions(files, questions, evidence):
    """Merge file producers into the dependency graph, including on old snapshots."""
    owners = {}
    for qid, records in evidence.items():
        inputs = set(_upstream(files, questions[qid]["inputs"]))
        for req, row in records.items():
            for fid in row["files"]:
                # A review may cite its own inputs again as subjects of the review.
                if req.startswith("review.") and files[fid]["kind"] != "review" and fid in inputs:
                    continue
                owners.setdefault(fid, set()).add(qid)
    for q in questions.values():
        deps = set(q["depends_on"])
        for fid in _upstream(files, q["inputs"]):
            deps.update(owners.get(fid, ()))
        q["depends_on"] = sorted(deps)
    return owners


def _evidence_conflicts(files, questions, evidence, owners):
    for fid, producers in owners.items():
        if len(producers) > 1 and files[fid]["kind"] in EXCLUSIVE_EVIDENCE:
            yield fid, f"{fid} 不可重复绑定到不同题号 {sorted(producers)}"
    for qid, records in evidence.items():
        # Only primary analysis inputs may have their own cleaning history. A foreign
        # output listed as another input still cannot establish this proof's origin.
        inputs = questions[qid]["inputs"]
        primary = {i for i in inputs if files[i]["kind"] in ("sav", "sps")}
        proofs = {
            fid
            for req, row in records.items()
            if req in AUTO or req.startswith("capture.")
            for fid in row["files"]
        }
        reviewed = {
            fid
            for req, row in records.items()
            if req.startswith("review.")
            for fid in row["files"]
            if qid in owners.get(fid, ())
        }
        for fid in sorted(proofs | reviewed):
            stop = primary if fid in proofs else inputs
            for parent in _upstream(files, files[fid]["derived_from"], stop=stop):
                if (
                    fid in reviewed
                    and files[parent]["kind"] == "review"
                    and qid in owners.get(parent, ())
                ):
                    yield fid, f"{qid} 的 {fid} 追溯到本题复核记录 {parent}，复核摘要会自引用"
                if owners.get(parent, set()) - {qid} or (
                    fid in proofs and files[parent]["kind"] in ("sav", "sps")
                ):
                    yield fid, f"{qid} 的 {fid} 来源 {parent} 与本题输入或输出归属不符"


def _duplicate_evidence(files, owners, paths=None):
    """Compare actual bytes of independent outputs, never shared analysis inputs or pins."""
    groups = {}
    for fid in owners:
        f = files[fid]
        if f["kind"] not in EXCLUSIVE_EVIDENCE or not f.get("present", True):
            continue
        actual = digest(paths[fid]) if paths is not None else f["sha256"]
        if actual is not None:
            groups.setdefault((f["kind"], actual), []).append(fid)
    issues = {}
    for (kind, _), ids in groups.items():
        if len(ids) < 2 or len(set().union(*(owners[i] for i in ids))) < 2:
            continue
        claims = sorted(f"{qid}/{i}" for i in ids for qid in owners[i])
        message = f"跨题重复证据，{kind} 内容完全相同（{'、'.join(claims)}）"
        for fid in ids:
            issues[fid] = message
    return issues


def _question_hashes(files, questions, evidence):
    """Both mappings are in topological order. Never include a review in its own key."""
    lineage, review_sources = {}, {}
    for fid, f in files.items():
        parents = {p: lineage[p] for p in f["derived_from"]}
        lineage[fid] = checksum([f["kind"], f.get("origin"), f["sha256"], parents])
        if f["kind"] == "review":
            # The approval binds its declared sources. Only downstream questions bind its bytes.
            review_sources[fid] = checksum([f["kind"], f.get("origin"), parents])
    keys, results = {}, {}
    for qid, q in questions.items():
        upstream = {p: results[p] for p in q["depends_on"]}
        definition = _calculation_fields(q)
        definition.update({k: q[k] for k in ("id", "title", "requires", "depends_on") if k in q})
        inputs = {i: lineage[i] for i in q["inputs"]}
        reviews = {
            req: {i: review_sources.get(i, lineage[i]) for i in row["files"]}
            for req, row in evidence[qid].items()
            if req.startswith("review.") and row["files"]
        }
        if reviews:
            keys[qid] = checksum([definition, upstream, inputs, reviews])
        else:
            keys[qid] = checksum([definition, upstream]) if upstream else checksum(definition)
        outputs = {
            req: [row.get("expect"), {i: lineage[i] for i in row["files"]}]
            for req, row in evidence[qid].items()
            if row["files"]
        }
        results[qid] = checksum([keys[qid], inputs, outputs])
    return keys


def _check_paths(path, paths):
    require(len({str(p).casefold() for p in paths.values()}) == len(paths), "文件路径重复")
    identities = {}
    for fid, target in [(None, path), *paths.items()]:
        if target.is_file():
            stat = target.stat()
            if stat.st_ino:
                other = identities.setdefault((stat.st_dev, stat.st_ino), fid)
                require(other == fid, f"{fid} 与 {other or '清单'} 是同一文件或硬链接，请只登记一次")


def load(path, *, hashes):
    path = path.resolve()
    original = digest(path)
    plan = read(path)
    _fields(plan, ("version", "assignment_id", "files", "questions"), ("evidence",))
    require(type(plan["version"]) is int and plan["version"] == 1, "仅支持清单版本 1")
    identifier(plan["assignment_id"])
    files = _records(plan["files"], "文件")
    questions = _records(plan["questions"], "题号")
    paths = {}
    for fid, f in files.items():
        _fields(f, ("id", "path", "kind", "origin"), ("sha256", "derived_from"))
        require(isinstance(f["origin"], str) and f["origin"].strip(), f"{fid} 缺少文件来源")
        parents = _ids(f.setdefault("derived_from", []), "derived_from", True)
        require(set(parents) <= files.keys(), f"{fid} 引用了未知来源")
        paths[fid] = _inventory(path, f, hashes)
    _check_paths(path, paths)
    for qid, q in questions.items():
        _fields(q, ("id", "title", "method", "params", "inputs", "requires"), ("depends_on",))
        require(isinstance(q["title"], str) and q["title"].strip(), f"{qid} 缺少题意")
        inputs = _ids(q["inputs"], "inputs")
        deps = _ids(q.setdefault("depends_on", []), "depends_on", True)
        require(
            set(inputs) <= files.keys() and set(deps) <= questions.keys(), f"{qid} 引用了未知文件或题号"
        )
        require(isinstance(q["method"], str), f"{qid} 方法名无效")
        q["variables"] = _variables(q["method"], q["params"])
        reqs = _ids(q["requires"], "requires")
        for req in reqs:
            require(
                req in AUTO or re.fullmatch(r"(capture|review)\.[\w-]+", req), f"{qid} 未知验收项 {req}"
            )
        require("bars" not in reqs or q["method"] == "frequencies", f"{qid} bars 仅核验频数柱高")
        if any(req.startswith("capture.") for req in reqs):
            require(
                sum(files[i]["kind"] == "sav" for i in inputs) == 1,
                f"{qid} 自动截图验收需唯一 SAV 输入",
            )
        if "source" in reqs:
            kinds = [files[i]["kind"] for i in inputs]
            require(kinds.count("sav") == kinds.count("sps") == 1, f"{qid} source 需唯一 SAV、SPS 输入")
        if q["method"] == "manual":
            require(not (set(reqs) & (AUTO - {"source"})), f"{qid} 人工分析需使用 review.项目名")
        else:
            sav = [files[i] for i in inputs if files[i]["kind"] == "sav"]
            require(len(sav) == 1, f"{qid} 需唯一 SAV 输入")
            if "columns" in sav[0]:
                lookup = {n.casefold(): n for n in sav[0]["columns"]}
                for name in q["variables"]:
                    if name.casefold() not in lookup:
                        require(hashes, f"{qid} 缺少变量 {name}")
                        q.setdefault("missing_variables", []).append(name)
                q["variables"] = [lookup.get(n.casefold(), n) for n in q["variables"]]
    evidence = plan.setdefault("evidence", [])
    require(isinstance(evidence, list), "evidence 应为数组")
    bound = {qid: {} for qid in questions}
    objects = {}
    for e in evidence:
        _fields(e, ("question", "requirement", "files"), ("expect",))
        key = (identifier(e["question"]), identifier(e["requirement"]))
        qid, req = key
        require(
            qid in questions and req in questions[qid]["requires"] and req not in bound[qid],
            f"重复或未声明的证据 {key}",
        )
        bound[qid][req] = e
        ids = _ids(e["files"], "证据文件")
        require(set(ids) <= files.keys(), f"{key} 引用了未知文件")
        kinds = sorted(files[i]["kind"] for i in ids)
        if req in AUTO:
            expected = {"source": ["engine", "spv", "xml"], "statistics": ["xml"]}.get(
                req, ["spv", "xml"]
            )
            require(kinds == expected, f"{key} 需要 {expected}")
            for fid in ids:
                kind = files[fid]["kind"]
                require(objects.setdefault((qid, kind), fid) == fid, f"{qid} 的 {kind} 输出不一致")
        elif req.startswith("capture."):
            require(kinds == ["capture", "png"], f"{key} 需要一对截图文件与元数据")
        else:
            require(kinds.count("review") == 1, f"{key} 需要一条独立复核记录")
        if "expect" in e:
            require(req.startswith("capture."), "expect 仅用于截图")
            expect = e["expect"]
            _fields(expect, ("view",), ("index", "label", "title"))
            require(
                expect["view"]
                in (
                    "data",
                    "variables",
                    "dialog",
                    "subdialog",
                    "viewer",
                    "pivot",
                    "syntax",
                    "other",
                    "external",
                ),
                "未知截图视图",
            )
            if "index" in expect or "label" in expect:
                require(expect["view"] == "pivot", "仅统计表支持 index 和 label")
            if "index" in expect:
                require(type(expect["index"]) is int and expect["index"] >= 0, "index 必须为非负整数")
            for name in ("title", "label"):
                if name in expect:
                    require(isinstance(expect[name], str) and expect[name].strip(), f"{name} 不能为空")
    owners = _link_questions(files, questions, bound)
    for _, error in _evidence_conflicts(files, questions, bound, owners):
        raise AppError(2, error)
    try:
        lineage = list(
            TopologicalSorter({k: f["derived_from"] for k, f in files.items()}).static_order()
        )
        order = list(
            TopologicalSorter({k: q["depends_on"] for k, q in questions.items()}).static_order()
        )
    except CycleError as exc:
        raise AppError(2, f"题目依赖或文件来源成环 {exc.args[-1]}") from exc
    duplicates = _duplicate_evidence(files, owners, None if hashes else paths)
    if duplicates:
        if not hashes:
            raise AppError(2, "。".join(dict.fromkeys(duplicates.values())))
        plan["file_issues"] = duplicates
    plan.update(plan_sha256=original, checked_at=now(), question_order=order, lineage_order=lineage)
    return plan, paths


def check(path):
    plan, paths = load(path, hashes=False)
    files = {f["id"]: f for f in plan["files"]}
    direct = {fid for q in plan["questions"] for fid in q["inputs"]}
    inputs = sorted(_upstream(files, direct))
    missing = [fid for fid in inputs if not files[fid]["present"]]
    require(not missing, f"缺少输入文件 {missing}")
    for fid in inputs:
        expected = files[fid]["expected_sha256"]
        if expected:
            require(digest(paths[fid]) == expected, f"{fid} 输入与固定摘要不符")
    return dict(plan, checked=True, validated=False)
