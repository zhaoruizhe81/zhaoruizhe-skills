"""One run owns one working SAV, one Viewer and one submission."""

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import data, results
from .bridge import call
from .desktop import _one, _wait, doctor, launch, windows
from .errors import AppError, NotDispatched
from .output_files import completed_digest, read_receipt, receipt_path, write_binding
from .report import NATIVE, TYPESET, finish_pdf
from .swing import desktop
from .viewer_identity import matches_viewer, validate_output


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write(path, payload):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def check_out(root):
    parent = next(p for p in [root, *root.parents] if p.exists())
    if not parent.is_dir() or not os.access(parent, os.W_OK):
        raise AppError(5, f"输出目录不可用 {parent}")


@contextmanager
def exclusive():
    if sys.platform != "win32":
        raise AppError(3, "桌面操作需要 Windows")
    import msvcrt

    with (Path(tempfile.gettempdir()) / "spssq-desktop.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise AppError(4, "已有命令正在操作 SPSS") from exc
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def choose(rows, hwnd, kind="editor", pid=None):
    candidates = [
        r
        for r in rows
        if (hwnd is None or r["hwnd"] == hwnd)
        and (kind is None or r["kind"] == kind)
        and (pid is None or r["pid"] == pid)
    ]
    return _one(candidates, f"目标窗口，请用 windows 查看并指定 --hwnd {hwnd or ''}")


def status_labels(editor):
    if not editor["class_name"].startswith("SunAwt"):
        return []
    labels = [n for n in desktop(editor).tree() if n["role"] == "label" and n["name"].strip()]
    ready = next(
        (n for n in labels if re.search("处理程序就绪|processor is ready", n["name"], re.I)), None
    )
    if not ready:
        raise AppError(4, "数据编辑器状态栏未显示处理程序就绪")
    names = [n["name"] for n in labels if n["path"][:-1] == ready["path"][:-1]]
    if any(re.search(r"拆分|分割|加权|筛选|过滤|filter|weight|split", n, re.I) for n in names):
        raise AppError(2, f"状态栏含筛选、加权或拆分提示，频数可能改变 {names}")
    return names


class Run:
    def __init__(self, root, state):
        self.root, self.s = root, state

    @classmethod
    def create(cls, out, source, job=None, *, question=None, assignment_id=None):
        check_out(out)
        tag = uuid.uuid4().hex[:12]
        root = out / (datetime.now().strftime("%Y%m%d-%H%M%S-") + tag)
        root.mkdir(parents=True)
        (root / "work").mkdir()
        copy = root / "work" / f"input_{tag}.sav"
        run = cls(
            root,
            dict(
                run_id=root.name,
                source=str(source),
                work=str(copy),
                output="Spssq_" + tag,
                assignment_id=assignment_id,
                question=question or "q1",
                history=[],
                artifacts={},
                submission="pending",
                missing_captures=[],
            ),
        )
        if job:
            step = job["steps"][0]
            run.s.update(question=step["id"], variables=step["variables"])
            write(root / "homework.json", job)
        run.record("created")
        return run

    @classmethod
    def load(cls, root):
        try:
            state = json.loads((root / "run.json").read_text(encoding="utf-8"))
            if state["run_id"] != root.name or Path(state["work"]).parent != root / "work":
                raise ValueError("目录与运行记录不匹配")
            validate_output(state["run_id"], state["output"])
            return cls(root, state)
        except (OSError, KeyError, ValueError) as exc:
            raise AppError(2, f"运行目录无效 {root} {exc}") from exc

    def record(self, action, **detail):
        self.s["history"].append(dict(time=now(), action=action, **detail))
        self.s["status"] = action
        write(self.root / "run.json", self.s)

    def summary(self):
        return dict(
            run_dir=str(self.root),
            pending_writes=self.pending_writes(),
            **{
                k: self.s.get(k)
                for k in (
                    "assignment_id",
                    "question",
                    "status",
                    "submission",
                    "edit_state",
                    "pending_edit",
                    "editor",
                    "dialog",
                    "output",
                    "artifacts",
                    "delivery",
                    "write_ids",
                    "spv_checksums",
                    "pdf_checksums",
                    "pdf_method",
                    "archives",
                    "snapshot",
                    "missing_captures",
                )
            },
        )

    def published_files(self):
        """Recheck completed deliveries without mutating historical or pending states."""
        state = self.s
        files = {}

        def inspect(relative, expected):
            try:
                observed = completed_digest(self.root / relative)
            except ValueError as exc:
                files[relative] = dict(intact=False, error=str(exc))
            else:
                files[relative] = dict(intact=observed == expected, sha256=observed, expected=expected)

        delivery = state.get("delivery", {})
        if delivery.get("save") == "verified":
            name = state["output"] + ".spv"
            inspect(name, state.get("spv_checksums", {}).get(name))
        if delivery.get("export") == "verified":
            pins = state.get("pdf_checksums", {})
            inspect("output.pdf", pins.get("output.pdf"))
            if state.get("pdf_method") == TYPESET:
                inspect("work/native.pdf", pins.get("native.pdf"))
        for record in state.get("archives", {}).values():
            if record.get("state") == "saved":
                name = record.get("file", "")
                if not re.fullmatch(r"snapshot_[0-9a-f]{32}\.(?:pdf|spv)", name):
                    raise AppError(5, "已交付快照的文件名无效")
                inspect(name, record.get("sha256"))
        return files

    def fail(self, exc):
        self.record("failed", error=str(exc), code=exc.code)
        folder = self.root / "diagnostics"
        folder.mkdir(exist_ok=True)
        rows = windows()
        write(folder / "windows.json", rows)
        for key in ("dialog", "editor"):
            if self.s.get(key) in rows:
                target = desktop(self.s[key])
                write(folder / "target.json", target.inspect())
                if target._win.gui.GetForegroundWindow() == target.hwnd:
                    target.capture(folder / f"error-{len(self.s['history'])}.png")
                break

    def check_files(self):
        for key in ("source", "work"):
            if digest(Path(self.s[key])) != self.s.get(key + "_sha256", self.s["sha256"]):
                raise AppError(5, f"文件校验值发生变化 {self.s[key]}")

    def start(self, exe, hwnd, pid=None, new_instance=False):
        s = self.s
        source, work = Path(s["source"]), Path(s["work"])
        s["sha256"] = digest(source)
        shutil.copyfile(source, work)
        self.check_files()
        meta = s["metadata"] = data.describe(work)
        if not meta["rows"] or meta["weight_index"] != 0:
            raise AppError(2, "数据为空或未确认关闭加权，停止分析")
        if "variables" in s:
            self.expect(s["variables"])
        if pid is not None or hwnd is not None:
            target = choose(windows(), hwnd, pid=pid)
            exe = exe or target["exe"]
        env = s["environment"] = doctor(exe)
        self.record("copied", rows=meta["rows"], columns=meta["columns"])
        if not env["interactive"] or not env["exe"] or not env.get("ibm_python"):
            raise AppError(3, f"需要可交互桌面和 IBM Python，请检查 doctor {env['diagnostics']}")
        rows = env["windows"]
        if new_instance:
            from .sessions import spawn

            prior = spawn(env["exe"], work)
            p = call(prior["exe"], "probe")
        elif rows or hwnd is not None or pid is not None:
            prior = choose(rows, hwnd, pid=pid)
            if (pid is not None or hwnd is not None) and prior != target:
                raise AppError(4, "目标窗口发生变化")
            if any(r["kind"] == "dialog" and r["pid"] == prior["pid"] for r in rows) or Path(
                prior["exe"]
            ) != Path(env["exe"]):
                raise AppError(4, "已有弹窗或指定安装与窗口不匹配")
            if any(r["pid"] != prior["pid"] and r["title"] == prior["title"] for r in rows):
                raise AppError(4, "不同实例有同名编辑器，IBM 接口无法唯一定位")
            desktop(prior).focus()
            p = call(prior["exe"], "open", title=prior["title"], file=str(work))
        else:
            prior = launch(exe, source=work)
            p = call(prior["exe"], "probe")
        if (
            Path(p["path"]) != work
            or not p["dataset"]
            or (p["rows"], p["columns"]) != (meta["rows"], meta["columns"])
        ):
            raise AppError(4, f"IBM 活动数据与工作副本不符 {p}")

        def opened():
            return _one(
                [
                    r
                    for r in windows()
                    if r["kind"] == "editor"
                    and r["pid"] == prior["pid"]
                    and work.name in r["title"]
                    and f"[{p['dataset']}]" in r["title"]
                ],
                "工作副本",
                True,
            )

        s["editor"] = _wait(15, opened, "工作副本出现在目标进程")
        s["document"] = p
        s["backend"] = desktop(s["editor"]).inspect()["source"]
        s["status_labels"] = status_labels(s["editor"])
        self.record("opened", document=p, backend=s["backend"])
        self.prepare()

    def prepare(self):
        s = self.s
        if not s.get("editor") or not s.get("document") or "status_labels" not in s:
            raise AppError(4, "工作副本尚未完成绑定，请检查打开状态")
        if "baseline" in s or s["submission"] != "pending":
            raise AppError(4, "已绑定查看器")
        self.check_files()
        matches = [
            w for w in windows() if w["kind"] == "viewer" and matches_viewer(w["title"], s["output"])
        ]
        previous = next(
            (e for e in reversed(s["history"]) if e["action"] in {"preparing", "prepare_not_sent"}),
            None,
        )
        prior = previous is not None and previous["action"] == "preparing"
        marker = self.root / "work" / "viewer.json"
        if matches and (len(matches) != 1 or matches[0]["pid"] != s["editor"]["pid"] or not prior):
            raise AppError(4, "存在意外的同名查看器")
        if prior and not marker.exists() and (s.get("viewer_protocol") or not matches):
            raise AppError(4, "缺少查看器创建回执，无法确认归属，停止重复创建")
        if not matches or marker.exists():
            s["viewer_protocol"] = 1
            self.record("preparing", recovery=prior)
            try:
                self.ibm(
                    "prepare", marker=str(marker), editor_pid=s["editor"]["pid"], resume_only=prior
                )
            except NotDispatched:
                if not prior and not marker.exists():
                    self.record("prepare_not_sent")
                raise
        try:
            baseline = self.items()
        except NotDispatched as exc:
            raise AppError(4, f"查看器已准备，读取基线受阻，请核对后 resume prepare，{exc}") from exc
        if any(i["kind"] != "root" for i in baseline):
            raise AppError(4, "独立查看器非空")
        s["baseline"] = baseline
        self.record("prepared", output=s["output"])
        return self.summary()

    def expect(self, names):
        self.s["expected"] = data.expected(Path(self.s["work"]), names, categories=True)
        self.s["variables"] = names

    def ibm(self, action, **params):
        editor = self.s["editor"]
        rows = windows()
        if editor not in rows or any(
            r["pid"] == editor["pid"] and r["kind"] == "dialog" and r != self.s.get("dialog")
            for r in rows
        ):
            raise NotDispatched(4, "工作窗口已变化或出现其他弹窗")
        if self.s.get("viewer_protocol") and action not in ("prepare", "identify", "probe"):
            try:
                viewer = self.bound_viewer(rows)
            except AppError as exc:
                raise NotDispatched(4, str(exc)) from exc
            if action in ("save", "export"):
                if params.get("viewer_hwnd", viewer["hwnd"]) != viewer["hwnd"]:
                    raise NotDispatched(4, "写入前查看器句柄已变化")
                params.update(editor_pid=editor["pid"], viewer_hwnd=viewer["hwnd"])
        dirty = action == "designate" and self.s.get("edit_state") == "dirty"
        if dirty:
            params.update(dirty=True, baseline=self.s["baseline"])
        return call(
            editor["exe"],
            action,
            **self.s["document"],
            clean=not dirty,
            output=self.s["output"],
            **params,
        )

    def items(self):
        return self.ibm("list")["items"]

    def viewer(self):
        return self.bound_viewer(windows())

    def bound_viewer(self, rows):
        viewers = [
            w for w in rows if w["kind"] == "viewer" and matches_viewer(w["title"], self.s["output"])
        ]
        row = _one(viewers, "本次查看器")
        if row["pid"] != self.s["editor"]["pid"]:
            raise AppError(4, "查看器与编辑器不在同一进程")
        if self.s.get("viewer_protocol"):
            try:
                saved = json.loads((self.root / "work" / "viewer.json").read_text(encoding="utf-8"))
                if (
                    saved["stage"] != "named"
                    or saved["identity"]["output"] != self.s["output"]
                    or saved["identity"]["editor_pid"] != row["pid"]
                    or saved["hwnd"] != row["hwnd"]
                ):
                    raise ValueError("专用名称、进程或句柄不符")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise AppError(4, f"查看器与创建回执不符 {exc}") from exc
        return row

    def pending(self):
        if self.s["submission"] != "pending":
            raise AppError(4, f"禁止重复提交，当前状态 {self.s['submission']}")
        if self.s.get("edit_state") not in (None, "saved", "clean"):
            raise AppError(4, "编辑尚未保存或状态未知，请先回读并保存工作副本")
        if self.items() != self.s["baseline"]:
            raise AppError(4, "提交前本次查看器已出现其他内容")

    def open_dialog(self):
        self.pending()
        editor = self.s["editor"]
        self.s["status_labels"] = status_labels(editor)
        self.s["dialog"] = desktop(editor).open_frequencies()
        self.s.pop("selection", None)
        self.record("dialog_open", backend=self.s["backend"])
        return self.s["dialog"]

    def dialog(self):
        if not self.s.get("dialog") or self.s["editor"] not in windows():
            raise AppError(4, "请先打开本次频率对话框")
        return desktop(self.s["dialog"])

    def set_variables(self, names):
        if self.s["submission"] != "pending":
            raise AppError(4, "已尝试提交，请核对输出，保留对话框现场")
        expected = data.expected(Path(self.s["work"]), names, categories=True)
        # Reset can succeed even if filling the list subsequently fails.
        self.s.pop("selection", None)
        self.record("selecting")
        state = self.dialog().set_variables(names)
        self.s.update(selection=state, expected=expected, variables=names)
        self.record("selected", **state)
        return state

    def cancel(self):
        if self.s["submission"] != "pending":
            raise AppError(4, "已尝试提交，请核对输出，保留对话框现场")
        self.dialog().cancel()
        self.s.pop("dialog")
        self.s.pop("selection", None)
        self.pending()
        self.record("cancelled")
        return self.summary()

    def parse(self, items):
        baseline = self.s.get("baseline", [])
        if items[: len(baseline)] != baseline:
            raise AppError(5, "分析前查看器内容已改变")
        items = [i for i in baseline if i["kind"] == "root"] + items[len(baseline) :]
        return results.parse(items, self.s["expected"], self.s["metadata"], document=self.s["document"])

    def submit(self):
        self.pending()
        self.check_files()
        dlg = self.dialog()
        if not self.s.get("selection") or dlg.dialog_state() != self.s["selection"]:
            raise AppError(4, "目标选择与记录不符，请重新执行 dialog set")
        # Persist before clicking. After a crash another CLI must not click again.
        self.s["submission"] = "submission_unknown"
        self.record("submitting", selection=self.s["selection"])
        try:
            dlg.submit(self.s["variables"])
        except NotDispatched:
            self.s["submission"] = "pending"
            self.record("not_dispatched", op="submit")
            raise
        self.s.pop("dialog")

        def updated():
            items = self.items()
            pivots = [i for i in items if i["kind"] in ("pivot", "warning")]
            if any(i["kind"] == "warning" for i in pivots) or len(pivots) >= 1 + len(
                self.s["variables"]
            ):
                return items

        try:
            items = _wait(35, updated, "本次频数表，submission_unknown，请勿重复提交")
        except NotDispatched as exc:
            raise AppError(4, f"提交后读取受阻，请用 resume submission 核对，勿重放，{exc}") from exc
        return self.accept(items)

    def accept(self, items):
        parsed = self.parse(items)
        write(self.root / "items.json", items)
        self.record("received", items=len(items))
        write(self.root / "results.json", {self.s["question"]: parsed})
        self.s["submission"] = "submitted"
        self.s.pop("dialog", None)
        self.s["artifacts"]["results"] = "results.json"
        self.record("validated", method="SpssClient + pyreadstat")
        return parsed

    def pending_writes(self):
        # Older runs can have more than one pending operation. Each can still be verified.
        standard = [k for k, v in self.s.get("delivery", {}).items() if v == "writing"]
        raw = [k for k, v in self.s.get("archives", {}).items() if v["state"] == "writing"]
        return standard + raw

    def _guard_write(self, op, recover=False):
        pending = self.pending_writes()
        if recover:
            if op not in pending:
                raise AppError(4, f"没有待核验的 {op} 写入")
        elif pending:
            actions = "、".join(f"resume {key}" for key in pending)
            raise AppError(4, f"查看器仍有未决写入，请先用 {actions} 核验，禁止重复写入")

    def snapshot(self):
        """Freeze arbitrary viewer items separately from statistical validation."""
        self._guard_write("snapshot")
        self.check_files()
        items = self.items()
        base = self.s["baseline"]
        if items[: len(base)] != base or not items[len(base) :]:
            raise AppError(5, "查看器基线已变或没有新增输出")
        payload = results.snapshot(items)
        path = self.root / f"snapshot_{uuid.uuid4().hex}.json"
        write(path, payload)
        self.s["snapshot"] = dict(file=path.name, sha256=digest(path), validated=False)
        self.record("snapshot", **self.s["snapshot"])
        return self.s["snapshot"]

    def _output_write(self, op, path, items, recover):
        """Dispatch once, or recover only the digest for the original request."""
        s = self.s
        action = op.removeprefix("raw-")
        ids = s.get("write_ids", {})
        if recover and op not in ids:
            # Old SPVs can still be compared to the Viewer via an independent IBM reopen.
            if action == "save":
                return None
            raise AppError(5, "旧版 PDF 断点无独立写入回执，无法确认原件，保留文件与断点供人工复核")
        if Path(s["document"]["path"]) != Path(s["work"]):
            raise AppError(5, "写入目标关联的工作副本路径不符")
        params = dict(
            operation=op,
            write_id=ids[op] if recover else uuid.uuid4().hex,
            file=str(path),
            expected_items=items,
            editor_pid=s["editor"]["pid"],
            work_sha256=s.get("work_sha256", s["sha256"]),
        )
        if s.get("viewer_protocol"):
            params["viewer_hwnd"] = self.viewer()["hwnd"]
        if not recover:
            s["write_ids"] = ids
            ids[op] = params["write_id"]
            if op.startswith("raw-"):
                s["archives"][op] = dict(file=path.name, state="writing")
            else:
                s["delivery"][op] = "writing"
            self.record(op, path=path.name, write_id=ids[op])
            try:
                saved = self.ibm(action, **params)
            except NotDispatched:
                ids.pop(op)
                s["archives" if op.startswith("raw-") else "delivery"].pop(op)
                self.record("not_dispatched", op=op)
                raise
            except AppError as exc:
                raise AppError(5, f"{op} 状态未知，请用 resume {op} 核验，{exc}") from exc
            if (
                not isinstance(saved, dict)
                or saved.get("file") != str(path)
                or saved.get("write_id") != ids[op]
                or not isinstance(saved.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", saved["sha256"])
            ):
                raise AppError(5, f"IBM 响应无效，请用 resume {op} 核验独立回执")
            # Preserve the worker's digest even if a conflicting receipt appears later.
            self._pin_written(path, saved["sha256"])
        try:
            receipt = receipt_path(s["work"], ids[op])
            if not os.path.lexists(receipt):
                if path.exists():
                    completed_digest(path)  # Diagnose truncation without trusting unbound bytes.
                raise ValueError("未收到本次 IBM 写入回执，等待原操作完成，勿重复写入")
            binding = write_binding(dict(s["document"], output=s["output"], **params))
            checksum = read_receipt(receipt, binding)
            self._pin_written(path, checksum)
            return checksum
        except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
            raise AppError(5, f"{op} 写入回执未确认，保留断点，{exc}") from exc

    def _pin_written(self, path, checksum):
        kind = path.suffix[1:]
        checksums = self.s.setdefault(kind + "_checksums", {})
        if path.name in checksums:
            if checksums[path.name] != checksum:
                raise AppError(5, f"{kind.upper()} 写入回执与保存时的校验值不符")
            return
        checksums[path.name] = checksum
        self.record(kind + "_written", path=path.name, sha256=checksum)

    def _completed(self, path, written=None):
        # A lost response does not authorize pinning a partially written file.
        kind = path.suffix[1:].upper()
        checksums = self.s.setdefault(f"{kind.lower()}_checksums", {})
        expected = checksums.get(path.name)
        # A 0.9 recovery could pin the digest of an empty, still-growing SPV.
        # No successfully saved document (or IBM write receipt) can have this digest.
        if written is None and kind == "SPV" and expected == hashlib.sha256(b"").hexdigest():
            expected = None
        try:
            if path.is_symlink() or written not in (None, expected):
                raise AppError(5, f"{kind} 文件与保存时的校验值不符")
            checksum = completed_digest(path)
        except (ValueError, OSError) as exc:
            if expected is not None:
                raise AppError(5, f"{kind} 文件与保存时的校验值不符或文件损坏，{exc}") from exc
            raise AppError(5, f"{exc}，保留断点，待写入完成后再核验") from exc
        if expected is None:
            if kind != "SPV":
                raise AppError(5, "PDF 缺少生成摘要，保留断点供人工复核")
            checksums[path.name] = checksum
            self.record("spv_written", path=path.name, sha256=checksum, receipt_verified=False)
        elif expected != checksum:
            raise AppError(5, f"{kind} 文件与保存时的校验值不符")
        return checksum

    def _verify_spv(self, path, items, *, written=None):
        """Pin the original across an IBM round trip, including retries after interruption."""
        try:
            checksum = self._completed(path, written)
            copy = self.root / "work" / f"verify_{uuid.uuid4().hex}.spv"
            shutil.copyfile(path, copy)
            if digest(copy) != checksum or digest(path) != checksum:
                raise AppError(5, "SPV 复制期间原件或副本已改变")
            reopened = self.ibm("verify", file=str(copy))["items"]
            if reopened != items or self.items() != items:
                raise AppError(5, "重开 SPV 的输出项或当前查看器与保存前不一致")
            self.check_files()
            if digest(copy) != checksum or path.is_symlink() or digest(path) != checksum:
                raise AppError(5, "SPV 核对期间原件或副本已改变")
            copy.unlink()
            return checksum
        except NotDispatched as exc:
            raise AppError(5, f"SPV 已写入，重开核对受阻，勿重复保存，{exc}") from exc
        except OSError as exc:
            raise AppError(5, f"核对 SPV 文件失败 {exc}") from exc

    def _finish_export(self, native, path, parsed, written, recover):
        s = self.s
        pins = s.setdefault("pdf_checksums", {})
        method = s.get("pdf_method")
        if native.name in pins and pins[native.name] != written:
            raise AppError(5, "原生 PDF 与写入回执的校验值不符")

        def prepare(selected, checksum):
            if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
                raise AppError(5, "候选 PDF 缺少生成摘要")
            if method is not None and method != selected:
                raise AppError(5, "PDF 生成方式与断点不符")
            if path.name in pins:
                if pins[path.name] != checksum:
                    raise AppError(5, "候选 PDF 与发布前的校验值不符")
                return
            if selected == TYPESET:
                pins["typeset.pdf"] = checksum
            s["pdf_method"] = selected
            pins[path.name] = checksum
            self.record("pdf_prepared", method=selected, path=path.name, sha256=checksum)

        if recover and os.path.lexists(path):
            if method not in (NATIVE, TYPESET) or not {path.name, native.name} <= pins.keys():
                raise AppError(5, "已有 PDF 缺少发布前的摘要或生成方式，保留断点供人工复核")
            if method == TYPESET:
                self._completed(native, written)
            expected = written if method == NATIVE else pins.get("typeset.pdf")
            if pins[path.name] != expected:
                raise AppError(5, "PDF 发布前的摘要与候选原件不符")
            self._completed(path, expected)
            pages = results.verify_pdf(path, parsed, s["metadata"], question=s["question"])
        else:
            original = self._completed(native, written)
            if method == TYPESET and "typeset.pdf" not in pins:
                raise AppError(5, "重排 PDF 缺少候选摘要，禁止再次生成")
            pages, method = finish_pdf(
                native,
                path,
                s["question"],
                parsed,
                s["metadata"],
                native_sha256=original,
                typeset_sha256=pins.get("typeset.pdf"),
                prepare=prepare,
            )
        if method == TYPESET or os.path.lexists(native):
            self._completed(native, written)
        self.check_files()
        s["pages"] = pages
        return self._completed(path, pins[path.name])

    def archive(self, action, recover=False):
        key = "raw-" + action
        self._guard_write(key, recover)
        self.check_files()
        snap = self.s.get("snapshot")
        if not snap:
            raise AppError(4, "请先用 output snapshot 固定当前输出")
        if not re.fullmatch(r"snapshot_[0-9a-f]{32}\.json", snap["file"]):
            raise AppError(5, "快照文件名与本次运行不符")
        source = self.root / snap["file"]
        items = self.items()
        if digest(source) != snap["sha256"] or results.snapshot(items) != json.loads(
            source.read_text(encoding="utf-8")
        ):
            raise AppError(5, "快照与当前查看器不一致")
        pending = self.s.setdefault("archives", {})
        suffix = ".spv" if action == "save" else ".pdf"
        path = source.with_suffix(suffix)
        if recover:
            if pending.get(key) != dict(file=path.name, state="writing"):
                raise AppError(4, "没有与当前快照匹配的待核验写入")
        elif os.path.lexists(path) or pending.get(key, {}).get("file") == path.name:
            raise AppError(4, "已有文件或写入记录，停止覆盖")
        written = self._output_write(key, path, items, recover)
        if action == "save":
            checksum = self._verify_spv(path, items, written=written)
        else:
            from pypdf import PdfReader

            checksum = self._completed(path, written)
            try:
                with path.open("rb") as stream:
                    if not len(PdfReader(stream).pages):
                        raise ValueError("导出的 PDF 为空")
            except Exception as exc:
                raise AppError(5, f"通用 PDF 核验失败，保留断点，{exc}") from exc
            self.check_files()
            if digest(source) != snap["sha256"]:
                raise AppError(5, "核对期间快照已改变")
            self._completed(path, written)
        if path.is_symlink() or digest(path) != checksum:
            raise AppError(5, "核对期间文件已改变")
        pending[key].update(state="saved", validated=False, sha256=checksum)
        self.record("archived", **pending[key])
        return pending[key]

    def deliver(self, action, recover=False):
        self._guard_write(action, recover)
        if self.s["submission"] != "submitted" or "results" not in self.s["artifacts"]:
            raise AppError(5, "缺少已核对的本次结果")
        self.check_files()
        original = json.loads((self.root / "items.json").read_text(encoding="utf-8"))
        if self.items() != original:
            raise AppError(5, "查看器内容已改变，停止导出")
        parsed = self.parse(original)
        suffix = "spv" if action == "save" else "pdf"
        # SPSS 27 compares open Viewer documents by basename, even across directories.
        path = self.root / (f"{self.s['output']}.spv" if action == "save" else "output.pdf")
        native = self.root / "work" / "native.pdf"
        delivery = self.s.setdefault("delivery", {})
        if not recover and (
            action in delivery
            or os.path.lexists(path)
            or (action == "export" and os.path.lexists(native))
        ):
            raise AppError(5, f"已有文件，停止覆盖 {path}")
        written = self._output_write(action, path if action == "save" else native, original, recover)
        try:
            if action == "save":
                checksum = self._verify_spv(path, original, written=written)
            else:
                checksum = self._finish_export(native, path, parsed, written, recover)
        except AppError as exc:
            raise AppError(5, f"{action} 失败，文件存在={path.exists()}，{exc}") from exc
        if path.is_symlink() or digest(path) != checksum:
            raise AppError(5, f"{suffix.upper()} 在核验结束前已改变")
        self.s["artifacts"][suffix] = path.name
        delivery[action] = "verified"
        self.record(suffix + "_verified", sha256=checksum)
        return str(path)

    def capture(self, name, row, optional=False):
        if not re.fullmatch(r"[\w-]+", name):
            raise AppError(2, "截图名称只允许字母、数字、下划线及短横线")
        if name in ("results", "sav", "spv", "pdf"):
            raise AppError(2, "截图名称与交付文件标识冲突")
        path = self.root / "screenshots" / self.s["question"] / (name + ".png")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            desktop(row).capture(path)
        except (AppError, OSError) as exc:
            if not optional:
                raise
            self.s["missing_captures"].append(dict(name=name, error=str(exc)))
            self.record("capture_failed", name=name, error=str(exc))
            return
        self.s["artifacts"][name] = str(path.relative_to(self.root))
        self.record("captured", name=name)
        return str(path)

    def reconcile(self, action):
        if not self.s.get("editor") or not self.s.get("document"):
            raise AppError(4, "尚未绑定工作副本，请核对现场")
        self.check_files()
        if action in ("save", "export"):
            return self.deliver(action, recover=True)
        if action in ("raw-save", "raw-export"):
            return self.archive(action[4:], recover=True)
        if action == "prepare":
            return self.prepare()
        s = self.s
        if action == "dialog":
            if s["submission"] != "pending":
                raise AppError(4, "提交后禁止重置对话框")
            rows = windows()
            if s["editor"] not in rows:
                raise AppError(4, "工作窗口已变化")
            child = [
                r
                for r in rows
                if r["kind"] == "dialog"
                and r["owner"] == s["editor"]["hwnd"]
                and r["pid"] == s["editor"]["pid"]
            ]
            if child:
                row = _one(child, "本次对话框")
                state = desktop(row).dialog_state()
                s["dialog"] = row
                if state != s.get("selection"):
                    s.pop("selection", None)
            else:
                s.pop("dialog", None)
                s.pop("selection", None)
            self.record("dialog_reconciled")
            return self.summary()
        if (
            action != "submission"
            or s["submission"] not in ("submission_unknown", "submitted")
            or "results" in s["artifacts"]
        ):
            raise AppError(4, "没有待核验的提交")
        if s.get("dialog") in windows():
            raise AppError(4, "提交对话框仍在，保留未知状态")
        items = self.items()
        if items == s["baseline"]:
            raise AppError(4, "尚无新输出，保留未知状态，禁止再次提交")
        return self.accept(items)
