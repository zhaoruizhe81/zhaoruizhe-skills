"""Read the Swing accessibility tree exposed by the SPSS 27 bundled JRE."""

import ctypes as c
import time
from contextlib import contextmanager
from ctypes import wintypes as w
from functools import lru_cache
from pathlib import Path

from .errors import AppError

Ref = c.c_int64
ShortString = c.c_wchar * 256
MAX_STRING_SIZE = 1024
MAX_BUFFER_SIZE = 10240
MAX_NODES = 20000


class Info(c.Structure):
    _fields_ = (
        [(k, c.c_wchar * MAX_STRING_SIZE) for k in ("name", "description")]
        + [(k, ShortString) for k in ("local_role", "role", "local_states", "states")]
        + [
            (k, c.c_int)
            for k in (
                "index",
                "count",
                "x",
                "y",
                "width",
                "height",
                "component",
                "action",
                "selection",
                "text",
                "interfaces",
            )
        ]
    )


class Actions(c.Structure):
    _fields_ = [("count", c.c_int), ("names", ShortString * 256)]


class Request(c.Structure):
    _fields_ = [("count", c.c_int), ("names", ShortString * 32)]


class TextInfo(c.Structure):
    _fields_ = [(k, c.c_int) for k in ("count", "caret", "index")]


def check_text(value):
    try:
        if "\0" not in value and len(value.encode("utf-16-le")) < 2 * MAX_STRING_SIZE:
            return
    except UnicodeEncodeError:
        pass
    raise AppError(2, "输入必须是无 NUL 的有效文本，最多 1023 个 UTF-16 码元")


def pump():
    msg = w.MSG()
    user = c.windll.user32
    while user.PeekMessageW(c.byref(msg), None, 0, 0, 1):
        user.TranslateMessage(c.byref(msg))
        user.DispatchMessageW(c.byref(msg))


@lru_cache(maxsize=1)
def load(exe):
    path = Path(exe).parent / "JRE/bin/WindowsAccessBridge-64.dll"
    if c.sizeof(c.c_void_p) != 8 or not path.is_file():
        raise AppError(3, f"需要 64 位 Python 和 {path}")
    lib = c.CDLL(str(path))
    for name, restype, args in (
        ("Windows_run", None, []),
        ("getAccessibleContextFromHWND", w.BOOL, [w.HWND, c.POINTER(c.c_long), c.POINTER(Ref)]),
        ("getAccessibleContextInfo", w.BOOL, [c.c_long, Ref, c.POINTER(Info)]),
        ("getAccessibleChildFromContext", Ref, [c.c_long, Ref, c.c_int]),
        ("isSameObject", w.BOOL, [c.c_long, Ref, Ref]),
        ("requestFocus", w.BOOL, [c.c_long, Ref]),
        ("getAccessibleTextInfo", w.BOOL, [c.c_long, Ref, c.POINTER(TextInfo), c.c_int, c.c_int]),
        ("getAccessibleTextRange", w.BOOL, [c.c_long, Ref, c.c_int, c.c_int, c.c_wchar_p, c.c_short]),
        ("setTextContents", w.BOOL, [c.c_long, Ref, c.c_wchar_p]),
        ("getAccessibleActions", w.BOOL, [c.c_long, Ref, c.POINTER(Actions)]),
        ("doAccessibleActions", w.BOOL, [c.c_long, Ref, c.POINTER(Request), c.POINTER(c.c_int)]),
        ("addAccessibleSelectionFromContext", None, [c.c_long, Ref, c.c_int]),
        ("isAccessibleChildSelectedFromContext", w.BOOL, [c.c_long, Ref, c.c_int]),
        ("clearAccessibleSelectionFromContext", None, [c.c_long, Ref]),
        ("releaseJavaObject", None, [c.c_long, Ref]),
    ):
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = args, restype
    lib.Windows_run()
    return lib


class Tree:
    def __init__(self, exe, hwnd):
        self.lib = load(exe)
        self.hwnd = hwnd
        self.vm = c.c_long()
        self.refs = []

    def __enter__(self):
        root = Ref()
        end = time.monotonic() + 5
        while time.monotonic() < end:
            pump()
            if self.lib.getAccessibleContextFromHWND(self.hwnd, c.byref(self.vm), c.byref(root)):
                self.root = root.value
                self.refs.append(self.root)
                return self
            time.sleep(0.05)
        raise AppError(4, f"窗口 {self.hwnd} 没有响应 Java Access Bridge")

    def __exit__(self, *_):
        self._release(0)

    def _release(self, start):
        while len(self.refs) > start:
            self.lib.releaseJavaObject(self.vm, self.refs.pop())

    @contextmanager
    def temporary_refs(self):
        """Drop only references acquired during a self-contained readback."""
        start = len(self.refs)
        try:
            yield
        finally:
            self._release(start)

    def info(self, ref):
        info = Info()
        if not self.lib.getAccessibleContextInfo(self.vm, ref, c.byref(info)):
            raise AppError(4, "Java 控件已失效")
        return info

    def child(self, parent, i):
        ref = self.lib.getAccessibleChildFromContext(self.vm, parent, i)
        if not ref:
            raise AppError(4, f"无法读取第 {i} 个子控件")
        self.refs.append(ref)
        return ref

    def walk(self, ref=None, path=(), *, menus=False, limit=None, items=True):
        # Only explicitly limited diagnostic reads may return a partial traversal.
        remaining = MAX_NODES if limit is None else limit

        def visit(node, route):
            nonlocal remaining
            remaining -= 1
            info = self.info(node)
            yield route, node, info
            if info.role in ("table", "text", "tree", "password text"):
                return
            if (info.role == "menu" and not menus) or (not items and info.role == "list"):
                return
            if info.count < 0 or (info.count and len(route) >= 30):
                raise AppError(4, f"Java 控件树层级过深或子项数异常 {route}")
            for i in range(info.count):
                if remaining <= 0:
                    if limit is None:
                        raise AppError(4, f"Java 控件树超过 {MAX_NODES} 个节点，无法确认完整性")
                    break
                yield from visit(self.child(node, i), route + (i,))

        if remaining > 0:
            yield from visit(ref or self.root, path)

    def read_text(self, ref):
        info = TextInfo()
        if not self.lib.getAccessibleTextInfo(self.vm, ref, c.byref(info), 0, 0):
            raise AppError(4, "无法读取 Java 文本长度")
        if not 0 <= info.count <= 1_000_000:
            raise AppError(4, f"Java 文本长度超出回读范围 {info.count}")
        # JAB ranges are inclusive. A UTF-16 surrogate pair can straddle two buffers.
        data = bytearray()
        for first in range(0, info.count, MAX_BUFFER_SIZE - 1):
            size = min(MAX_BUFFER_SIZE - 1, info.count - first)
            buf = c.create_unicode_buffer(size + 1)
            if not self.lib.getAccessibleTextRange(
                self.vm, ref, first, first + size - 1, buf, len(buf)
            ):
                raise AppError(4, "无法读取 Java 文本")
            chunk = buf.value.encode("utf-16-le", "surrogatepass")
            if len(chunk) != 2 * size:
                raise AppError(4, "Java 文本回读长度不符")
            data.extend(chunk)
        try:
            return data.decode("utf-16-le")
        except UnicodeDecodeError as exc:
            raise AppError(4, "Java 文本含无效 UTF-16 码元") from exc

    def set_text(self, ref, value):
        check_text(value)
        if not self.lib.setTextContents(self.vm, ref, value):
            raise AppError(4, "Java 文本写入失败")

    def actions(self, ref):
        acts = Actions()
        if not self.lib.getAccessibleActions(self.vm, ref, c.byref(acts)):
            return []
        return [a.value for a in acts.names[: acts.count]]

    def invoke(self, ref, action):
        todo = Request()
        todo.count = 1
        todo.names[0].value = action
        failure = c.c_int()
        if not self.lib.doAccessibleActions(self.vm, ref, c.byref(todo), c.byref(failure)):
            raise AppError(4, f"Java 操作失败 {action}")
