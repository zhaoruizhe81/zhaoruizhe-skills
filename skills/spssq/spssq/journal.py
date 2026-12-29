"""Local action receipts. An interrupted operation is never replayed implicitly."""

import hashlib
import json
import os
import re
import sqlite3
import uuid
from contextlib import closing
from contextvars import ContextVar
from pathlib import Path

from .errors import AppError, NotDispatched
from .workflow import now

_active = ContextVar("receipt", default=None)


def bind_question(requested, actual):
    if _active.get() is not None:
        db, key = _active.get()
        with db:
            db.execute("UPDATE actions SET question=? WHERE id=?", (actual, key))
    if requested is not None and requested != actual:
        raise NotDispatched(4, "题号与已有运行目录不匹配")


def bind(run):
    if _active.get() is None:
        return
    db, key = _active.get()
    row = run.s.get("editor", {})
    with db:
        db.execute(
            "UPDATE actions SET run_dir=?,pid=COALESCE(pid,?),hwnd=COALESCE(hwnd,?),question=? WHERE id=?",
            (str(run.root), row.get("pid"), row.get("hwnd"), run.s.get("question"), key),
        )


def connect():
    home = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share")) / "spssq"
    home.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(home / "actions.sqlite3", timeout=5)
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE IF NOT EXISTS actions(id TEXT PRIMARY KEY, started TEXT, ended TEXT, command TEXT, verb TEXT, run_dir TEXT, pid INTEGER, hwnd INTEGER, state TEXT, fingerprint TEXT, code INTEGER, result_hash TEXT)"
    )
    with db:
        db.execute("BEGIN IMMEDIATE")
        if "question" not in {r["name"] for r in db.execute("PRAGMA table_info(actions)")}:
            db.execute("ALTER TABLE actions ADD COLUMN question TEXT")
    return db


def checksum(value):
    return hashlib.sha256(
        json.dumps(value, default=str, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def history(args):
    clauses, values = [], []
    for key, val in [
        ("id", args.id),
        ("run_dir", str(args.run_dir.resolve()) if args.run_dir else None),
        ("pid", args.pid),
        ("question", getattr(args, "question", None)),
    ]:
        if val is not None:
            clauses.append(key + "=?")
            values.append(val)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    if not 1 <= args.limit <= 1000:
        raise AppError(2, "limit 范围为 1 至 1000")
    with closing(connect()) as db:
        return [
            dict(row)
            for row in db.execute(
                "SELECT * FROM actions" + where + " ORDER BY rowid DESC LIMIT ?", (*values, args.limit)
            )
        ]


def perform(args, fn):
    if args.cmd == "history":
        return history(args)
    if args.cmd == "run":
        return fn(args)
    key = args.action_id or uuid.uuid4().hex
    if not re.fullmatch("[a-zA-Z0-9_-]{1,80}", key):
        raise AppError(2, "action-id 仅允许 1 至 80 位字母、数字、短横线和下划线")
    fields = vars(args)
    root = str(args.run_dir.resolve()) if fields.get("run_dir") else None
    if args.cmd == "engine" and fields.get("action") in ("submit", "start"):
        root = str(args.out.resolve())
    with closing(connect()) as db:
        try:
            with db:
                db.execute(
                    "INSERT INTO actions VALUES(?,?,NULL,?,?,?,?,?,?,?,NULL,NULL,?)",
                    (
                        key,
                        now(),
                        args.cmd,
                        fields.get("action"),
                        root,
                        fields.get("pid"),
                        fields.get("hwnd"),
                        "started",
                        checksum(fields),
                        fields.get("question"),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise AppError(4, f"已有同名动作，勿重放，请查 history --id {key}") from exc
        token = _active.set((db, key))
        try:
            result = fn(args)
        except (Exception, KeyboardInterrupt) as exc:
            # A failure of a subsequent read is never proof that the write did not run.
            state = "not_dispatched" if isinstance(exc, NotDispatched) else "failed"
            with db:
                db.execute(
                    "UPDATE actions SET ended=?,state=?,code=? WHERE id=?",
                    (now(), state, getattr(exc, "code", 5 if isinstance(exc, OSError) else 4), key),
                )
            raise
        finally:
            _active.reset(token)
        if isinstance(result, dict):
            root = result.get("run_dir", root)
        row = (result.get("editor") or result) if isinstance(result, dict) else {}
        code = exit_code(args, result)
        with db:
            db.execute(
                "UPDATE actions SET ended=?,state=?,code=?,result_hash=?,run_dir=COALESCE(?,run_dir),pid=COALESCE(pid,?),hwnd=COALESCE(hwnd,?),question=COALESCE(question,?) WHERE id=?",
                (
                    now(),
                    "returned" if not code else "failed",
                    code,
                    checksum(result),
                    root,
                    row.get("pid"),
                    row.get("hwnd"),
                    result.get("question") if isinstance(result, dict) else None,
                    key,
                ),
            )
        return result


def exit_code(args, result):
    if args.cmd == "assignment" and args.action == "verify" and not result["passed"]:
        return 5
    if args.cmd == "doctor" and (not result["interactive"] or not result["exe"]):
        return 3
    if args.cmd == "probe" and not result["matched"]:
        return 4
    return 0
