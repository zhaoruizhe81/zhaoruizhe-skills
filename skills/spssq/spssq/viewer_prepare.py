"""Durable checkpoints inside IBM Python, including the unnamed Viewer interval."""

import ctypes
import json
import os
import re
import time
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path


def _hwnd(pid, names):
    # IBM's temporary Viewer name alone can be reused after closing the document.
    user = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def inspect(hwnd, unused):
        owner = wintypes.DWORD()
        h = wintypes.HWND(hwnd)
        user.GetWindowThreadProcessId(h, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(h):
            title = ctypes.create_unicode_buffer(4096)
            user.GetWindowTextW(h, title, len(title))
            tokens = re.findall(r"\[([^\[\]]+)\]", title.value)
            if len(tokens) == 1 and tokens[0].casefold() in names:
                found.append(hwnd)
        return True

    until = time.monotonic() + 4
    while True:
        user.EnumWindows(inspect, 0)
        if found or time.monotonic() >= until:
            break
        time.sleep(0.05)
    if len(found) != 1:
        raise RuntimeError("未找到唯一的待绑定查看器窗口，保留创建断点")
    return found[0]


class Progress:
    def __init__(self, request):
        self.path = Path(request["marker"])
        self.identity = {k: request[k] for k in ("editor_pid", "output", "path", "dataset")}
        self.pid = self.identity["editor_pid"]
        self.target = self.identity["output"].casefold()
        self.state = {}

    def exists(self):
        return os.path.lexists(self.path)

    def _save(self, stage, **values):
        self.state.update(stage=stage, identity=self.identity, **values)
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as stream:
            json.dump(self.state, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(self.path)

    def start(self):
        self._save("creating")

    def created(self, name):
        self._save("created", temporary=name, hwnd=_hwnd(self.pid, {name}))

    def naming(self):
        self._save("naming")

    def named(self):
        if self.state["hwnd"] != _hwnd(self.pid, {self.target}):
            raise RuntimeError("命名前后查看器句柄不一致")
        self._save("named")

    def resume(self, docs, name):
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        if saved.get("identity") != self.identity or saved.get("stage") not in (
            "created",
            "naming",
            "named",
        ):
            raise RuntimeError("创建结果未知或查看器归属不符，禁止重复创建")
        # A lost response to OUTPUT NAME never authorizes dispatching it a second time.
        wanted = saved["temporary"] if saved["stage"] == "created" else self.target
        matches = [doc for doc in docs if name(doc) == wanted]
        if len(matches) != 1 or _hwnd(self.pid, {wanted}) != saved["hwnd"]:
            raise RuntimeError("原查看器尚未确认命名或句柄已变，禁止再次创建或命名")
        self.state = saved
        return matches[0]


@contextmanager
def checkpoint(request):
    progress = Progress(request)
    # A timed-out .bat may have left its child Python alive.
    with progress.path.with_suffix(".lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield progress
