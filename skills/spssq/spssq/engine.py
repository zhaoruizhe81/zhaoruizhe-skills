"""External Statistics engine. One syntax submission and two OMS destinations."""

import shutil
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import bridge, data
from .assignment import identifier
from .bridge import call
from .engine_worker import parameters_sha256, publish
from .errors import AppError, NotDispatched
from .oxml import inspect_oxml
from .spv import inspect_spv
from .win32desktop import resolve_exe
from .workflow import digest, now

OUTPUTS = ("output.spv", "output.xml")


def installation(exe):
    if sys.platform != "win32":
        raise NotDispatched(3, "IBM 后台计算需要 Windows SPSS 安装，可离线读写 SPV")
    path = resolve_exe(exe, [])
    if not path or not Path(path).with_name("statisticspython3.bat").is_file():
        raise NotDispatched(3, "未找到 IBM Python，请用 --exe 指定 Statistics 安装目录")
    return path


def inventory(root):
    viewer = inspect_spv(root / "output.spv")
    xml = inspect_oxml(root / "output.xml")
    spv, oxml = viewer["counts"], xml["counts"]
    if not oxml["commands"] or not (spv["tables"] or spv["charts"] or spv["texts"]):
        raise AppError(5, "没有可交付的过程输出")
    if any(spv[k] != oxml[k] for k in ("tables", "charts")):
        raise AppError(5, f"SPV 与 OXML 的表或图数量不一致 {spv} / {oxml}")
    if spv["warnings"] or oxml["warnings"]:
        raise AppError(5, "IBM 返回警告或错误，需检查原始 SPV 和 OXML")
    return dict(
        spv=spv,
        oxml=oxml,
        notices=viewer["warnings"],
        procedures=[c["command"] for c in xml["commands"]],
    )


@contextmanager
def lock(root, *, wait=False):
    # A crash releases the OS lock, so a later recovery never needs to break a stale lock.
    with (root / "engine.lock").open("r+b") as stream:
        # A startup probe can briefly hold the lock before the supervisor gets it.
        for attempt in range(21):
            try:
                if sys.platform == "win32":
                    import msvcrt

                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if not wait or attempt == 20:
                    raise AppError(4, "作业仍由其他进程管理，稍后再核验") from exc
                time.sleep(0.05)
        yield


def load(root):
    try:
        record = bridge.engine_json((root / "engine.json").read_bytes())
        if (
            type(record["version"]) is not int
            or record["version"] not in (1, 2, 3)
            or not isinstance(record["state"], str)
            or not isinstance(record["sha256"], dict)
            or not isinstance(record["inputs"], dict)
        ):
            raise ValueError
        return record
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        raise AppError(5, f"engine.json 缺失或格式异常 ({root})") from exc


def failure(root, record, exc):
    if isinstance(exc, NotDispatched) or record["state"] == "preparing":
        state = "not_dispatched"
    elif record["state"] == "returned":
        state = "unverified"
    else:
        state = "submitted_or_unknown"
    message = str(exc) or type(exc).__name__
    record.update(state=state, error=message, ended=now(), code=getattr(exc, "code", 5))
    publish(root / "engine.json", record)
    error = NotDispatched if state == "not_dispatched" else AppError
    return error(record["code"], f"{state} {message} ({root})")


def _validate_binding(question, assignment_id):
    if question is not None:
        identifier(question)
    if assignment_id is not None:
        identifier(assignment_id)
        if question is None:
            raise AppError(2, "提供 assignment_id 时必须同时指定题号 --question")


def prepare(
    syntax, sav, out, language, exe, timeout, *, background=False, question=None, assignment_id=None
):
    if language not in ("zh", "en"):
        raise NotDispatched(2, "语言需为 zh 或 en")
    if type(timeout) is not int or not 1 <= timeout <= 86400:
        raise NotDispatched(2, "--timeout 需为 1 到 86400 秒")
    try:
        _validate_binding(question, assignment_id)
        exe = installation(exe)
    except AppError as exc:
        raise NotDispatched(exc.code, str(exc)) from exc
    syntax, out = Path(syntax), Path(out)
    if syntax.suffix.lower() != ".sps" or not syntax.is_file():
        raise NotDispatched(2, "请提供 UTF-8 的 .sps 文件")
    try:
        code = syntax.read_text(encoding="utf-8-sig")
    except UnicodeError as exc:
        raise NotDispatched(2, "语法文件需要 UTF-8 编码") from exc
    if not code.strip() or "\0" in code:
        raise NotDispatched(2, "语法为空或含空字符")
    source = data.resolve_input({"input": str(sav)}, Path.cwd() / "job.json") if sav else None
    root = out.absolute()
    try:
        root.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise NotDispatched(2, f"目录已存在，请检查已有结果或另选 --out {root}") from exc
    root = root.resolve()
    files = {"analysis.sps": syntax.resolve()}
    if source:
        files["input.sav"] = source
    status = dict(
        version=3,
        job_id=uuid.uuid4().hex,
        assignment_id=assignment_id,
        question=question,
        background=background,
        timeout=timeout,
        run_dir=str(root),
        exe=exe,
        language=language,
        started=now(),
        state="preparing",
        validated=False,
        inputs={},
        sha256={},
    )
    try:
        (root / "engine.lock").touch(exist_ok=False)
        publish(root / "engine.json", status)
        for key, src in files.items():
            status["inputs"][key] = str(src)
            status["sha256"][key] = digest(src)
            shutil.copyfile(src, root / key)
            if digest(root / key) != status["sha256"][key]:
                raise NotDispatched(5, f"输入复制不一致 {key}")
        if (root / "analysis.sps").read_text(encoding="utf-8-sig") != code:
            raise NotDispatched(5, "语法在派发之前发生变化")
        if background:
            status["starting_at"] = now()
        status["parameters_sha256"] = _request_parameters(root, status)["parameters_sha256"]
        if background:
            publish(root / "engine.json", dict(status, state="starting"))
            status["state"] = "starting"
        return root, status
    except (AppError, OSError, ValueError, KeyboardInterrupt) as exc:
        raise failure(root, status, exc) from exc


def _check_manifest(record, *, captured):
    names = set(record["inputs"])
    if names not in ({"analysis.sps"}, {"analysis.sps", "input.sav"}) or any(
        not isinstance(src, str) or not src.strip() for src in record["inputs"].values()
    ):
        raise AppError(5, "引擎输入清单异常")
    if set(record["sha256"]) != (names.union(OUTPUTS) if captured else names):
        raise AppError(5, "引擎文件清单异常")


def _request_parameters(root, record, *, captured=False):
    _check_manifest(record, captured=captured)
    job_id = record.get("job_id")
    if (
        not isinstance(job_id, str)
        or len(job_id) != 32
        or any(c not in "0123456789abcdef" for c in job_id)
    ):
        raise AppError(5, "引擎 job_id 缺失或异常")
    if type(record.get("background")) is not bool or record.get("language") not in ("zh", "en"):
        raise AppError(5, "引擎任务参数异常")
    params = dict(
        root=str(root),
        job_id=job_id,
        language=record["language"],
        has_data="input.sav" in record["inputs"],
        sha256={name: record["sha256"][name] for name in record["inputs"]},
    )
    if record["version"] in (2, 3):
        try:
            _validate_binding(record["question"], record["assignment_id"])
        except (AppError, KeyError) as exc:
            raise AppError(5, f"引擎作业或题号绑定异常 {exc}") from exc
        params.update(
            version=record["version"],
            question=record["question"],
            assignment_id=record["assignment_id"],
        )
    elif "assignment_id" in record:
        raise AppError(5, "旧版引擎回执无法绑定 assignment_id")
    if record["version"] == 3:
        if (
            record.get("run_dir") != str(root)
            or type(record.get("timeout")) is not int
            or not 1 <= record["timeout"] <= 86400
            or ("starting_at" in record) != record["background"]
        ):
            raise AppError(5, "引擎运行目录或启动参数异常")
        keys = ("exe", "started", "starting_at") if record["background"] else ("exe", "started")
        if any(not isinstance(record.get(k), str) or not record[k].strip() for k in keys):
            raise AppError(5, "引擎程序或启动时间异常")
        # Keep exe and timeout nested: bridge.call already consumes those keywords.
        params["context"] = {k: record[k] for k in (*keys, "background", "timeout")}
        params["inputs"] = dict(record["inputs"])
        params["parameters_sha256"] = parameters_sha256(dict(params, action="engine"))
    return params


def parameters(root, record, *, captured=False):
    params = _request_parameters(root, record, captured=captured)
    if record["version"] == 3:
        if params["parameters_sha256"] != record.get("parameters_sha256"):
            raise AppError(5, "engine.json 运行参数与 parameters_sha256 不符")
    elif "parameters_sha256" in record:
        raise AppError(5, "旧版引擎记录不支持 parameters_sha256")
    return params


def capture(root, record, reply):
    record["state"] = "returned"
    if not isinstance(reply, dict) or not isinstance(reply.get("warnings"), list):
        raise AppError(5, "IBM 回执格式异常")
    record["warnings"] = reply["warnings"]
    if reply["warnings"]:
        raise AppError(5, f"IBM 执行产生警告 {reply['warnings']}")
    for key, src in record["inputs"].items():
        if not digest(root / key) == record["sha256"][key] == digest(Path(src)):
            raise AppError(5, f"数据源、语法或副本发生变化 {key}")
    outputs = {key: digest(root / key) for key in OUTPUTS}
    if reply.get("receipt_verified") is not True or not reply.get("receipt_sha256"):
        raise AppError(5, "缺少已核对派发标记的 receipt.json")
    if record["version"] == 3 and (
        reply.get("parameters_verified") is not True
        or reply.get("parameters_sha256") != record["parameters_sha256"]
    ):
        raise AppError(5, "引擎运行参数与派发记录或回执不符")
    if outputs != reply.get("outputs"):
        raise AppError(5, "output.spv 或 output.xml 与引擎回执不符")
    record.update(plugin=reply["plugin"], receipt_sha256=reply["receipt_sha256"])
    record["inventory"] = inventory(root)
    captured = dict(
        record, sha256={**record["sha256"], **outputs}, state="captured", ended=now(), validated=False
    )
    publish(root / "engine.json", captured)
    return captured


def submit(syntax, sav, out, language, exe, timeout, *, question=None, assignment_id=None):
    root, record = prepare(
        syntax, sav, out, language, exe, timeout, question=question, assignment_id=assignment_id
    )
    with lock(root):
        try:
            publish(root / "engine.json", dict(record, state="submitted_or_unknown"))
            record["state"] = "submitted_or_unknown"
            reply = call(record["exe"], "engine", timeout=timeout, **parameters(root, record))
            return capture(root, record, reply)
        except (AppError, OSError, ValueError, KeyboardInterrupt) as exc:
            raise failure(root, record, exc) from exc


def _pre_receipt(root, record):
    # Pre-0.6 captures only carried the input/output inventory, never a job identity.
    return (
        record["version"] == 1
        and record.keys()
        <= {
            "version",
            "run_dir",
            "exe",
            "language",
            "started",
            "state",
            "validated",
            "inputs",
            "sha256",
            "plugin",
            "warnings",
            "inventory",
            "ended",
        }
        and not any(
            (root / name).exists()
            for name in (
                "engine.lock",
                "request.json",
                "dispatch.json",
                "receipt.json",
                "response.json",
            )
        )
    )


def check(directory):
    root = Path(directory).resolve()
    record = load(root)
    try:
        if record["state"] != "captured":
            raise AppError(5, f"引擎没有完整成功回执，状态 {record['state']}，请分别检查已有产物")
        receipt_verified = assignment_verified = parameters_verified = False
        if _pre_receipt(root, record):
            _check_manifest(record, captured=True)
        else:
            # Portable archives retain the original request path, even on a different OS.
            params = parameters(record["run_dir"], record, captured=True)
            reply = bridge.receipt(root, params, archived=True)
            if record.get("receipt_sha256") != reply["receipt_sha256"]:
                raise AppError(5, "摘要缺失或文件内容已改变 receipt.json")
            if reply["outputs"] != {name: record["sha256"][name] for name in OUTPUTS}:
                raise AppError(5, "output.spv 或 output.xml 与 receipt.json 不符")
            if (
                reply["warnings"]
                or record.get("warnings") != []
                or record.get("plugin") != reply["plugin"]
            ):
                raise AppError(5, "IBM 警告或插件与 receipt.json 不符")
            receipt_verified = reply["receipt_verified"]
            assignment_verified = reply["assignment_verified"]
            parameters_verified = reply["parameters_verified"]
        for key, expected in record["sha256"].items():
            if digest(root / key) != expected:
                raise AppError(5, f"文件内容已改变 {key}")
        observed = inventory(root)
        if observed != record["inventory"]:
            raise AppError(5, "输出结构与首次读取不符")
    except OSError as exc:
        raise AppError(5, f"读取引擎产物失败 {exc}") from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError(5, "engine.json 格式异常") from exc
    return dict(
        run_dir=str(root),
        intact=True,
        validated=False,
        inventory=observed,
        receipt_verified=receipt_verified,
        assignment_verified=assignment_verified,
        parameters_verified=parameters_verified,
        parameters_sha256=record.get("parameters_sha256"),
        job_id=record.get("job_id"),
        question=record.get("question"),
        assignment_id=record.get("assignment_id"),
        sha256=record["sha256"],
    )
