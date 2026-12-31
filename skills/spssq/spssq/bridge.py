"""Run the matching SPSS interpreter, isolating its native libraries."""

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from . import data
from .engine_worker import binding, parameters_sha256, request_binding
from .errors import AppError, NotDispatched

COMMAND = 'statisticspython3.bat "%SPSSQ_SCRIPT%" "%SPSSQ_REQ%" "%SPSSQ_RES%"'


def _environment(script, req, res):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env.update(
        SPSSQ_SCRIPT=str(Path(__file__).with_name(script).resolve()),
        SPSSQ_REQ=str(req),
        SPSSQ_RES=str(res),
    )
    return env


def engine_environment(exe, params):
    root = Path(params["root"])
    if params.get("version") == 3 and params["context"]["exe"] != str(exe):
        raise NotDispatched(5, "引擎启动程序与请求不符")
    if not Path(exe).with_name("statisticspython3.bat").is_file():
        raise NotDispatched(3, "找不到 SPSS Python 启动器")
    req = root / "request.json"
    try:
        # The exclusive claim also prevents a second supervisor from launching this job.
        with req.open("x", encoding="utf-8") as stream:
            json.dump(dict(params, action="engine"), stream, ensure_ascii=False)
    except FileExistsError as exc:
        raise AppError(4, "已有引擎请求，勿重复派发") from exc
    except OSError as exc:
        raise NotDispatched(5, f"写入引擎请求失败 {exc}") from exc
    env = _environment("engine_worker.py", req, root / "response.json")
    # Keep a separate copy for the worker even if the request file is replaced before startup.
    env["SPSSQ_PARAMETERS_SHA256"] = params.get("parameters_sha256", "")
    env["SPSSQ_LOG"] = str(root / "engine.log")
    return env


def diagnostic(root):
    try:
        with (root / "engine.log").open("rb") as stream:
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - 2048))
            raw = stream.read(2048)
    except OSError:
        return ""
    try:
        return raw.decode("utf-8").strip()[-600:]
    except UnicodeError:
        return raw.decode("gb18030", "replace").strip()[-600:]


def engine_json(raw):
    return data.strict_json(raw)


def _verify_dispatch(root, identity, reply, archived):
    # Only portable v1 captures omitted the dispatch marker and all runtime sidecars.
    try:
        raw = (root / "dispatch.json").read_bytes()
    except FileNotFoundError:
        if (
            archived
            and not identity
            and not any(
                (root / name).exists() for name in ("request.json", "response.json", "engine.lock")
            )
        ):
            return False
        raise
    dispatched = engine_json(raw)
    expected = dict(identity, job_id=reply["job_id"], pid=reply["pid"])
    if (
        dispatched != expected
        or type(dispatched["pid"]) is not int
        or (identity and type(dispatched["version"]) is not int)
    ):
        raise ValueError("dispatch.json 派发标记与回执不符")
    return True


def receipt(root, params, response=None, *, archived=False):
    """Check the worker's receipt against the expected job, not just its stored digest."""
    try:
        raw = (root / "receipt.json").read_bytes()
        reply = engine_json(raw)
        job_id = params["job_id"]
        expected = dict(params, action="engine")
        identity = request_binding(expected)
        if not job_id or not isinstance(reply, dict) or reply.get("job_id") != job_id:
            raise ValueError("job_id")
        if (
            binding(reply) != identity
            or (identity and type(reply["version"]) is not int)
            or reply.get("inputs") != params["sha256"]
        ):
            raise ValueError("作业、题号、运行参数或输入摘要不符")
        if type(reply.get("pid")) is not int or reply["pid"] <= 0:
            raise ValueError("worker pid")
        request = root / "request.json"
        if request.exists():
            observed = engine_json(request.read_bytes())
            if observed != expected or (
                params.get("version") == 3
                and parameters_sha256(observed) != params["parameters_sha256"]
            ):
                raise ValueError("request.json 与作业不符")
        synchronous_reply = response is not None
        if not synchronous_reply and (root / "response.json").exists():
            response = engine_json((root / "response.json").read_bytes())
            if not isinstance(response, dict):
                raise ValueError("response.json 格式异常")
        if response is not None and reply != response:
            raise ValueError("response.json 与回执不符")
        if reply.get("ok") is False and synchronous_reply:
            early = reply.get("dispatched") is False and not (root / "dispatch.json").exists()
            error = NotDispatched if early else AppError
            raise error(4, f"IBM engine 失败 {reply.get('error')} {diagnostic(root)}")
        if reply.get("ok") is not True or reply.get("dispatched") is not True:
            raise ValueError("dispatch")
        verified = _verify_dispatch(root, identity, reply, archived)
        result = reply["data"]
        if not isinstance(result, dict) or not isinstance(result.get("warnings"), list):
            raise ValueError("data")
        if not isinstance(result.get("plugin"), str) or not result["plugin"].strip():
            raise ValueError("plugin")
        if not isinstance(reply.get("outputs"), dict) or set(reply["outputs"]) != {
            "output.spv",
            "output.xml",
        }:
            raise ValueError("outputs")
        return dict(
            plugin=result["plugin"],
            warnings=result["warnings"],
            outputs=reply["outputs"],
            receipt_sha256=hashlib.sha256(raw).hexdigest(),
            receipt_verified=verified,
            parameters_verified=verified and identity.get("version") == 3,
            parameters_sha256=identity.get("parameters_sha256"),
            assignment_verified=verified
            and bool(identity.get("assignment_id") and identity.get("question")),
        )
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        raise AppError(5, f"没有匹配的完整回执 receipt.json ({exc})，勿重复派发") from exc


def engine_reply(root, params, returncode):
    try:
        reply = engine_json((root / "response.json").read_bytes())
        if not isinstance(reply, dict) or returncode:
            raise ValueError("exit/response")
        return receipt(root, params, reply)
    except (OSError, ValueError, RecursionError) as exc:
        raise AppError(
            4, f"IBM engine 未返回有效响应 (exit={returncode}) {exc} {diagnostic(root)}"
        ) from exc


def _engine_call(exe, params, timeout):
    root = Path(params["root"])
    if params.get("version") == 3 and (
        params["context"]["background"] is not False or params["context"]["timeout"] != timeout
    ):
        raise NotDispatched(5, "同步引擎启动参数与请求不符")
    env = engine_environment(exe, params)
    try:
        with (root / "engine.log").open("ab") as log:
            try:
                proc = subprocess.Popen(
                    COMMAND,
                    shell=True,
                    cwd=Path(exe).parent,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except OSError as exc:
                raise NotDispatched(3, f"IBM Python 启动失败 {exc}") from exc
            # Leave the independently running IBM session free to publish its receipt.
            code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise AppError(4, f"IBM engine 超时，状态未知，勿重复派发 {diagnostic(root)}") from exc
    return engine_reply(root, params, code)


def call(exe, action, *, timeout=75, **params):
    if action == "engine":
        return _engine_call(exe, params, timeout)
    home = Path(exe).parent
    batch = home / "statisticspython3.bat"
    if not batch.is_file():
        raise NotDispatched(3, f"找不到 SPSS Python 启动器 {batch}")
    # Keep user paths out of cmd.exe and the batch file's unquoted %*.
    with tempfile.TemporaryDirectory(prefix="spssq-") as tmp:
        tmp = Path(tmp)
        req, res = tmp / "request.json", tmp / "response.json"
        req.write_text(json.dumps(dict(params, action=action), ensure_ascii=False), encoding="utf-8")
        env = _environment("ibm_worker.py", req, res)
        try:
            result = subprocess.run(
                COMMAND,
                check=False,
                shell=True,
                cwd=home,
                env=env,
                timeout=timeout,
                # An inherited pipe can keep communicate() blocked after cmd.exe times out.
                stdout=subprocess.DEVNULL,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired as exc:
            raise AppError(4, f"IBM {action} 超时，状态未知，请核对现场和输出文件，勿重复派发") from exc
        except OSError as exc:
            raise NotDispatched(3, f"IBM Python 启动失败 {exc}") from exc
        try:
            reply = json.loads(res.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            detail = (result.stdout or b"")[-600:].decode("utf-8", "replace")
            raise AppError(
                4, f"IBM {action} 未返回有效响应 (exit={result.returncode}) {detail}"
            ) from exc
        if not reply.get("ok") or result.returncode:
            error = NotDispatched if reply.get("dispatched") is False else AppError
            raise error(4, f"IBM {action} 失败 {reply.get('error', result.returncode)}")
        return reply["data"]
