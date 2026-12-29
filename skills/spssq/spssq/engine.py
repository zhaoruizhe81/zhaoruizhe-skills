"""External Statistics engine. One syntax submission and two OMS destinations."""

import json
import shutil
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import data
from .bridge import call
from .engine_worker import publish
from .errors import AppError, NotDispatched
from .oxml import inspect_oxml
from .spv import inspect_spv
from .win32desktop import resolve_exe
from .workflow import digest, now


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
def lock(root):
    # A crash releases the OS lock, so a later recovery never needs to break a stale lock.
    with (root / "engine.lock").open("r+b") as stream:
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise AppError(4, "作业仍由其他进程管理，稍后再核验") from exc
        yield


def load(root):
    try:
        record = json.loads((root / "engine.json").read_text(encoding="utf-8"))
        if (
            record["version"] != 1
            or not isinstance(record["state"], str)
            or not isinstance(record["sha256"], dict)
            or not isinstance(record["inputs"], dict)
        ):
            raise ValueError
        return record
    except (OSError, ValueError, KeyError, TypeError) as exc:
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


def prepare(syntax, sav, out, language, exe, timeout, *, background=False, question=None):
    if language not in ("zh", "en"):
        raise NotDispatched(2, "语言需为 zh 或 en")
    if not 1 <= timeout <= 86400:
        raise NotDispatched(2, "--timeout 需为 1 到 86400 秒")
    try:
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
        version=1,
        job_id=uuid.uuid4().hex,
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
            publish(root / "engine.json", dict(status, state="starting"))
            status["state"] = "starting"
        return root, status
    except (AppError, OSError, ValueError, KeyboardInterrupt) as exc:
        raise failure(root, status, exc) from exc


def parameters(root, record):
    names = set(record["inputs"])
    if names not in ({"analysis.sps"}, {"analysis.sps", "input.sav"}) or set(record["sha256"]) != names:
        raise AppError(5, "引擎输入清单异常")
    return dict(
        root=str(root),
        job_id=record["job_id"],
        language=record["language"],
        has_data="input.sav" in names,
        sha256=dict(record["sha256"]),
    )


def capture(root, record, reply):
    record["state"] = "returned"
    if not isinstance(reply, dict) or not isinstance(reply.get("warnings"), list):
        raise AppError(5, "IBM 回执格式异常")
    record["warnings"] = reply["warnings"]
    if "plugin" in reply:
        record["plugin"] = reply["plugin"]
    if reply["warnings"]:
        raise AppError(5, f"IBM 执行产生警告 {reply['warnings']}")
    for key, src in record["inputs"].items():
        if not digest(root / key) == record["sha256"][key] == digest(Path(src)):
            raise AppError(5, f"数据源、语法或副本发生变化 {key}")
    outputs = {key: digest(root / key) for key in ("output.spv", "output.xml")}
    if "outputs" in reply and outputs != reply["outputs"]:
        raise AppError(5, "output.spv 或 output.xml 与引擎回执不符")
    if "receipt_sha256" in reply:
        record["receipt_sha256"] = reply["receipt_sha256"]
    record["inventory"] = inventory(root)
    captured = dict(
        record, sha256={**record["sha256"], **outputs}, state="captured", ended=now(), validated=False
    )
    publish(root / "engine.json", captured)
    return captured


def submit(syntax, sav, out, language, exe, timeout, *, question=None):
    root, record = prepare(syntax, sav, out, language, exe, timeout, question=question)
    with lock(root):
        try:
            publish(root / "engine.json", dict(record, state="submitted_or_unknown"))
            record["state"] = "submitted_or_unknown"
            reply = call(record["exe"], "engine", timeout=timeout, **parameters(root, record))
            return capture(root, record, reply)
        except (AppError, OSError, ValueError, KeyboardInterrupt) as exc:
            raise failure(root, record, exc) from exc


def check(directory):
    root = Path(directory).resolve()
    record = load(root)
    try:
        if record["state"] != "captured":
            raise AppError(5, f"引擎没有完整成功回执，状态 {record['state']}，请分别检查已有产物")
        expected = {"analysis.sps", "output.spv", "output.xml"}
        if "input.sav" in record["inputs"]:
            expected.add("input.sav")
        if set(record["sha256"]) != expected:
            raise AppError(5, "引擎文件清单异常")
        if "receipt_sha256" in record and digest(root / "receipt.json") != record["receipt_sha256"]:
            raise AppError(5, "文件内容已改变 receipt.json")
        for key in expected:
            if digest(root / key) != record["sha256"][key]:
                raise AppError(5, f"文件内容已改变 {key}")
        observed = inventory(root)
        if observed != record["inventory"]:
            raise AppError(5, "输出结构与首次读取不符")
    except OSError as exc:
        raise AppError(5, f"读取引擎产物失败 {exc}") from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError(5, "engine.json 格式异常") from exc
    return dict(run_dir=str(root), intact=True, validated=False, inventory=observed)
