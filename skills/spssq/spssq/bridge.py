"""Run the matching SPSS interpreter, isolating its native libraries."""

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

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


def receipt(root, job_id, inputs, response=None):
    try:
        raw = (root / "receipt.json").read_bytes()
        reply = json.loads(raw)
        if not job_id or not isinstance(reply, dict) or reply.get("job_id") != job_id:
            raise ValueError("job_id")
        if reply.get("inputs") != inputs or (response is not None and reply != response):
            raise ValueError("输入摘要或响应不符")
        if reply.get("ok") is False:
            early = reply.get("dispatched") is False and not (root / "dispatch.json").exists()
            error = NotDispatched if early else AppError
            raise error(4, f"IBM engine 失败 {reply.get('error')} {diagnostic(root)}")
        if reply.get("ok") is not True or reply.get("dispatched") is not True:
            raise ValueError("dispatch")
        dispatched = json.loads((root / "dispatch.json").read_bytes())
        if dispatched != {"job_id": job_id, "pid": reply["pid"]}:
            raise ValueError("派发标记与回执不符")
        data = reply["data"]
        if not isinstance(data, dict) or not isinstance(data.get("warnings"), list):
            raise ValueError("data")
        if not isinstance(reply.get("outputs"), dict) or set(reply["outputs"]) != {
            "output.spv",
            "output.xml",
        }:
            raise ValueError("outputs")
        return dict(
            plugin=data.get("plugin"),
            warnings=data["warnings"],
            outputs=reply["outputs"],
            receipt_sha256=hashlib.sha256(raw).hexdigest(),
        )
    except (OSError, ValueError, KeyError) as exc:
        raise AppError(5, f"没有匹配的完整回执 receipt.json ({exc})，勿重复派发") from exc


def engine_reply(root, params, returncode):
    try:
        reply = json.loads((root / "response.json").read_text(encoding="utf-8"))
        if not isinstance(reply, dict) or returncode:
            raise ValueError("exit/response")
        return receipt(root, params["job_id"], params["sha256"], reply)
    except (OSError, ValueError) as exc:
        raise AppError(
            4, f"IBM engine 未返回有效响应 (exit={returncode}) {exc} {diagnostic(root)}"
        ) from exc


def _engine_call(exe, params, timeout):
    root = Path(params["root"])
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
