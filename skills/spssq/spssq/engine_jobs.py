"""Detached engine supervisor. Only the creator holds the unnamed Windows job handle."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import bridge, engine
from .engine_worker import publish
from .errors import AppError, NotDispatched
from .workflow import now

START_TIMEOUT = 10
WORKER_FILES = (
    "request.json",
    "dispatch.json",
    "receipt.json",
    "response.json",
    "output.spv",
    "output.xml",
)


def _identity(root, record):
    if (
        record.get("background") is not True
        or record.get("run_dir") != str(root)
        or not record.get("job_id")
        or not record.get("supervisor_pid")
        or not record.get("pid")
    ):
        raise AppError(4, "没有可确认的后台作业身份")
    return {key: record[key] for key in ("run_dir", "job_id", "supervisor_pid", "pid")}


def _has_worker_files(root):
    return any((root / name).exists() for name in WORKER_FILES)


def _starting_pending(root, record):
    # A dead launcher may never have written a timeout marker. Older jobs have only started.
    if _has_worker_files(root):
        return False
    try:
        marker = root / "startup_timeout.json"
        if marker.exists() and bridge.engine_json(marker.read_bytes())["job_id"] == record["job_id"]:
            return False
        stamp = datetime.fromisoformat(record.get("starting_at") or record["started"])
        return time.time() - stamp.timestamp() < START_TIMEOUT
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return False


def status(directory):
    root = Path(directory).resolve()
    record = engine.load(root)
    active = False
    if record.get("background") and record["state"] in ("starting", "running", "submitted_or_unknown"):
        try:
            with engine.lock(root):
                # Keep the state and lock observations in the same startup interval.
                record = engine.load(root)
                if record["state"] == "running":
                    record.update(state="submitted_or_unknown", error="监护进程已失联，请核验回执")
                elif record["state"] == "starting" and not _starting_pending(root, record):
                    record.update(
                        state="submitted_or_unknown", error="后台启动未确认，请核验回执，勿重复派发"
                    )
        except AppError as exc:
            if exc.code != 4:
                raise
            active = True
        except OSError:
            record.update(state="submitted_or_unknown", error="作业锁无法核实，勿重复派发")
    files = [
        name
        for name in (*WORKER_FILES, "engine.log", "startup_timeout.json")
        if (root / name).is_file()
    ]
    return dict(
        record,
        validated=False,
        supervisor_active=active,
        files=files,
        diagnostic=bridge.diagnostic(root),
    )


def recover(directory):
    """Never launch a worker or infer execution success from an SPV/XML pair alone."""
    root = Path(directory).resolve()
    record = engine.load(root)
    if record["state"] == "captured":
        return dict(record, **engine.check(root))
    recoverable = ("starting", "submitted_or_unknown", "running")
    if record["state"] not in recoverable:
        raise AppError(4, f"状态 {record['state']} 不接受恢复")
    job_id = record.get("job_id")
    if not job_id or not (root / "engine.lock").is_file():
        raise AppError(5, "缺少作业标识或锁文件，保留原状态，勿重复派发")
    with engine.lock(root):
        record = engine.load(root)
        if record.get("job_id") != job_id:
            raise AppError(4, "作业标识已变化，请检查运行目录")
        if record["state"] not in recoverable:
            raise AppError(4, f"状态 {record['state']} 不接受恢复")
        if record["state"] == "starting" and (
            record.get("background") is not True or _starting_pending(root, record)
        ):
            raise AppError(4, "后台仍在等待启动确认，勿重复派发")
        try:
            params = engine.parameters(root, record)
            reply = bridge.receipt(root, params)
            record["recovered"] = now()
            if "error" in record:
                record["previous_error"] = record.pop("error")
                record.pop("code", None)
            return engine.capture(root, record, reply)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise AppError(5, f"作业核验失败 {exc}") from exc


def start(syntax, sav, out, language, exe, timeout, *, question=None, assignment_id=None):
    root, record = engine.prepare(
        syntax,
        sav,
        out,
        language,
        exe,
        timeout,
        background=True,
        question=question,
        assignment_id=assignment_id,
    )
    proc = None
    try:
        with (root / "engine.log").open("ab") as log:
            proc = subprocess.Popen(
                [sys.executable, "-m", "spssq.engine_jobs", str(root), record["job_id"]],
                cwd=Path(__file__).resolve().parent.parent,
                env=dict(os.environ, SPSSQ_PARAMETERS_SHA256=record["parameters_sha256"]),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
            )
    except OSError as exc:
        if proc is not None:
            raise AppError(4, f"后台启动后发生错误，勿重复派发 {exc} ({root})") from exc
        raise engine.failure(root, record, NotDispatched(3, f"后台监护进程启动失败 {exc}")) from exc

    # The Windows venv launcher may have a different PID from the real interpreter.
    # Wait for its own acknowledgement. Never overwrite a live supervisor's state.
    deadline = time.monotonic() + START_TIMEOUT
    while True:
        code = proc.poll()
        current = engine.load(root)
        if any(current.get(k) != record[k] for k in ("job_id", "parameters_sha256")):
            raise AppError(4, "作业标识或启动参数已变化，请检查运行目录")
        if current["state"] in ("running", "captured"):
            if current["state"] == "running" and code is not None:
                raise AppError(4, f"后台进程意外退出，勿重复派发 ({root})")
            return current
        if current.get("error"):
            error = NotDispatched if current["state"] == "not_dispatched" else AppError
            raise error(current.get("code", 4), f"{current['state']} {current['error']} ({root})")
        if code is not None and current["state"] == "starting":
            with engine.lock(root):
                if engine.load(root) == record and not _has_worker_files(root):
                    detail = f"监护进程在派发前退出 (exit={code}) {bridge.diagnostic(root)}"
                    raise engine.failure(root, record, NotDispatched(3, detail))
        if code is not None or time.monotonic() >= deadline:
            if current["state"] == "starting" and code is None:
                # Never replace engine.json here: the supervisor may be acknowledging concurrently.
                try:
                    publish(
                        root / "startup_timeout.json", dict(job_id=record["job_id"], observed=now())
                    )
                except OSError as exc:
                    raise AppError(
                        4, f"后台启动未确认，记录超时失败，勿重复派发 {exc} ({root})"
                    ) from exc
            raise AppError(
                4, f"后台启动未确认 (exit={code})，勿重复派发 {bridge.diagnostic(root)} ({root})"
            )
        time.sleep(0.05)


def cancel(directory):
    root = Path(directory).resolve()
    record = status(root)
    identity = _identity(root, record)
    if not record["supervisor_active"] or (root / "receipt.json").exists():
        raise AppError(4, "作业已返回或监护身份未确认，未取消")
    # No process is ever opened by PID. Only a live owner can acknowledge this request.
    publish(root / "cancel.json", identity)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        current = engine.load(root)
        if _identity(root, current) != identity:
            raise AppError(4, "作业身份已变化，取消未确认")
        if current["state"] == "cancelled":
            return current
        if current["state"] != "running" and not current.get("timed_out"):
            break
        time.sleep(0.05)
    raise AppError(4, "已请求取消，未确认终止，请检查作业状态和回执")


def _private_job():
    # Some pywin32 builds reject a null name. The Win32 API accepts anonymous jobs.
    import ctypes

    import pywintypes

    create = ctypes.WinDLL("kernel32", use_last_error=True).CreateJobObjectW
    create.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    create.restype = ctypes.c_void_p
    handle = create(None, None)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    return pywintypes.HANDLE(handle)


def _suspended(exe, env):
    import msvcrt

    import win32con
    import win32job
    import win32process

    job = _private_job()
    shell = os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe")
    cmd = f'"{shell}" /d /v:off /s /c "{bridge.COMMAND}"'
    flags = (
        win32con.CREATE_SUSPENDED | win32con.CREATE_UNICODE_ENVIRONMENT | subprocess.CREATE_NO_WINDOW
    )
    # The supervisor has one child. Pass open streams so cmd never has to reopen the log.
    with open(os.devnull, "rb") as stdin, open(env["SPSSQ_LOG"], "ab") as log:
        startup = win32process.STARTUPINFO()
        startup.dwFlags = win32con.STARTF_USESTDHANDLES
        startup.hStdInput = msvcrt.get_osfhandle(stdin.fileno())
        startup.hStdOutput = startup.hStdError = msvcrt.get_osfhandle(log.fileno())
        os.set_inheritable(stdin.fileno(), True)
        os.set_inheritable(log.fileno(), True)
        proc, thread, pid, _ = win32process.CreateProcess(
            shell, cmd, None, None, True, flags, env, str(Path(exe).parent), startup
        )
    try:
        # No child may start before its complete tree is contained in our private job.
        try:
            win32job.AssignProcessToJobObject(job, proc)
            if not win32job.IsProcessInJob(proc, job):
                raise RuntimeError("作业绑定未确认")
        except Exception:
            win32process.TerminateProcess(proc, 1)
            raise
        return job, proc, thread, pid
    except Exception:
        thread.Close()
        proc.Close()
        job.Close()
        raise


def _resume(proc, thread):
    import win32process

    try:
        count = win32process.ResumeThread(thread)
    except Exception as exc:
        # A failed ResumeThread leaves our own primary thread suspended.
        win32process.TerminateProcess(proc, 1)
        raise AppError(4, f"引擎启动状态未知 {exc}") from exc
    finally:
        thread.Close()
    if count != 1:
        if count > 1:
            win32process.TerminateProcess(proc, 1)
        raise AppError(4, "引擎启动线程状态异常，勿重复派发")


def _requested(root, record):
    try:
        request = json.loads((root / "cancel.json").read_text(encoding="utf-8"))
        return (
            request == _identity(root, record) == _identity(root, engine.load(root))
            and not (root / "receipt.json").exists()
        )
    except (OSError, ValueError, AppError):
        return False


def _monitor(root, record, job, proc):
    import win32event
    import win32job
    import win32process

    deadline = time.monotonic() + record["timeout"]
    while win32event.WaitForSingleObject(proc, 100) == win32event.WAIT_TIMEOUT:
        if _requested(root, record):
            if not win32job.IsProcessInJob(proc, job):
                raise AppError(4, "作业归属已变化，未终止进程")
            win32job.TerminateJobObject(job, 1)
            until = time.monotonic() + 4
            while time.monotonic() < until:
                info = win32job.QueryInformationJobObject(
                    job, win32job.JobObjectBasicAccountingInformation
                )
                if info["ActiveProcesses"] == 0:
                    if (root / "receipt.json").exists():
                        raise AppError(4, "取消期间收到回执，需核验")
                    record.pop("error", None)
                    record.pop("code", None)
                    record.update(state="cancelled", ended=now())
                    publish(root / "engine.json", record)
                    return
                time.sleep(0.05)
            raise AppError(4, "进程树终止未确认")
        if not record.get("timed_out") and time.monotonic() >= deadline:
            record.update(
                state="submitted_or_unknown",
                timed_out=True,
                code=4,
                error="IBM engine 超时，仍在监护，结束后请核验，勿重复派发",
            )
            publish(root / "engine.json", record)
    record["returncode"] = win32process.GetExitCodeProcess(proc)
    if record.get("timed_out"):
        raise AppError(4, "IBM engine 超时后退出，请核验回执，勿重复派发")
    reply = bridge.engine_reply(root, engine.parameters(root, record), record["returncode"])
    engine.capture(root, record, reply)


def _supervise(root, job_id):
    with engine.lock(root, wait=True):
        record = engine.load(root)
        expected = os.environ.get("SPSSQ_PARAMETERS_SHA256")
        if (
            record.get("job_id") != job_id
            or (expected and record.get("parameters_sha256") != expected)
            or record.get("background") is not True
            or record.get("run_dir") != str(root)
            or record["state"] != "starting"
            or _has_worker_files(root)
        ):
            raise AppError(4, "作业身份或启动状态不符")
        try:
            env = bridge.engine_environment(record["exe"], engine.parameters(root, record))
            record.update(state="submitted_or_unknown", supervisor_pid=os.getpid())
            publish(root / "engine.json", record)
            try:
                job, proc, thread, pid = _suspended(record["exe"], env)
            except Exception as exc:
                raise NotDispatched(3, f"引擎启动失败 {exc}") from exc
            try:
                _resume(proc, thread)
                record.update(state="running", pid=pid)
                publish(root / "engine.json", record)
                _monitor(root, record, job, proc)
            finally:
                proc.Close()
                job.Close()
        except (Exception, KeyboardInterrupt) as exc:
            raise engine.failure(root, record, exc) from exc


if __name__ == "__main__":
    try:
        _supervise(Path(sys.argv[1]).resolve(), sys.argv[2])
    except AppError as exc:
        print(exc, file=sys.stderr)
        sys.exit(exc.code)
