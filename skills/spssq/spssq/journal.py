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


def _set_assignment(db, key, assignment_id):
    db.execute(
        "INSERT OR REPLACE INTO action_assignments(action_id,assignment_id) VALUES(?,?)",
        (key, assignment_id),
    )


def bind_context(args, record, *, evidence=False):
    actual = record.get("question")
    assignment_id = record.get("assignment_id")
    if _active.get() is not None:
        db, key = _active.get()
        with db:
            db.execute("UPDATE actions SET question=? WHERE id=?", (actual, key))
            _set_assignment(db, key, assignment_id)
    error = AppError if evidence else NotDispatched
    code = 5 if evidence else 4
    if args.assignment_id is not None and args.assignment_id != assignment_id:
        raise error(code, "作业编号不符或未绑定")
    if args.question is not None and args.question != actual:
        raise error(code, "题号不符或未绑定")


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
        _set_assignment(db, key, run.s.get("assignment_id"))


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
        columns = {r["name"] for r in db.execute("PRAGMA table_info(actions)")}
        if "question" not in columns:
            db.execute("ALTER TABLE actions ADD COLUMN question TEXT")
        # 0.7 inserts all 13 columns positionally. Keep its table layout intact.
        db.execute(
            "CREATE TABLE IF NOT EXISTS action_assignments(action_id TEXT PRIMARY KEY, assignment_id TEXT)"
        )
        if "assignment_id" in columns:
            db.execute(
                "INSERT OR IGNORE INTO action_assignments SELECT id, assignment_id FROM actions WHERE assignment_id IS NOT NULL"
            )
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
        ("binding.assignment_id", getattr(args, "assignment_id", None)),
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
                "SELECT binding.assignment_id,actions.* FROM actions LEFT JOIN action_assignments AS binding ON actions.id=binding.action_id"
                + where
                + " ORDER BY actions.rowid DESC LIMIT ?",
                (*values, args.limit),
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
                    "INSERT INTO actions(id,started,command,verb,run_dir,pid,hwnd,state,fingerprint,question) VALUES(?,?,?,?,?,?,?,?,?,?)",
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
                if fields.get("assignment_id"):
                    _set_assignment(db, key, fields["assignment_id"])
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
