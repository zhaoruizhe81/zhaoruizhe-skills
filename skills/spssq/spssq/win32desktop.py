"""Win32 observations only. Importing this module does not load Windows DLLs."""

import ctypes
import os
import re
import sys
from functools import lru_cache
from pathlib import Path, PureWindowsPath

from .errors import AppError


def _spss_path(path):
    p = PureWindowsPath(path)
    return p.name.lower() in ("stats.exe", "spsswin.exe", "spss.exe", "javaw.exe") and (
        "spss" in str(p.parent).lower() or "ibm/statistics" in p.as_posix().lower()
    )


def _kind(title, cls, owner):
    if cls == "#32768":
        return "other"
    if cls == "#32770" or "dialog" in cls.lower():
        return "dialog"
    for kind, suffix in [
        ("editor", "data editor|数据编辑器"),
        ("viewer", "viewer|查看器|输出查看器"),
        ("syntax", "syntax editor|语法编辑器"),
    ]:
        if re.search(rf"(?:^|[\s-])(?:{suffix})\s*\*?$", title, re.I):
            return kind
    return "dialog" if owner or re.search(r"license|许可|授权", title, re.I) else "other"


def _installed():
    import winreg

    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\stats.exe"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ | view) as k:
                yield Path(winreg.QueryValueEx(k, None)[0].strip('"'))
        except OSError:
            pass
    for env in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        if env in os.environ:
            for folder in ("SPSS Statistics", "SPSS/Statistics", "Statistics"):
                root = Path(os.environ[env]) / "IBM" / folder
                yield root / "stats.exe"
                yield from sorted(root.glob("*/stats.exe"), reverse=True)


def resolve_exe(exe, rows):
    if exe is not None:
        p = Path(exe).expanduser().resolve()
        p = p / "stats.exe" if p.is_dir() else p
        if not p.is_file() or p.name.lower() not in ("stats.exe", "spsswin.exe", "spss.exe"):
            raise AppError(3, f"未找到 SPSS 客户端可执行文件 {p}")
        return str(p)
    for r in rows:
        if r["kind"] == "editor" and Path(r["exe"]).name.lower() != "javaw.exe":
            return r["exe"]
    return next((str(p) for p in _installed() if p.is_file() and _spss_path(p)), None)


def bitness(exe):
    with open(exe, "rb") as f:
        f.seek(0x3C)
        f.seek(int.from_bytes(f.read(4), "little"))
        if f.read(4) == b"PE\0\0":
            f.seek(20, 1)
            return {0x10B: 32, 0x20B: 64}.get(int.from_bytes(f.read(2), "little"))
    return None


class Win32:
    def __init__(self):
        import win32api
        import win32gui
        import win32process
        import win32service
        import win32ts

        self.api, self.gui, self.proc = win32api, win32gui, win32process
        self.service, self.ts = win32service, win32ts

    def check_session(self):
        ts, svc = self.ts, self.service
        # Opening the secure desktop fails for normal users. Never switch desktops.
        try:
            active = ts.WTSQuerySessionInformation(
                ts.WTS_CURRENT_SERVER_HANDLE, ts.WTS_CURRENT_SESSION, ts.WTSConnectState
            )
            if active != ts.WTSActive:
                raise AppError(3, "当前 Windows 会话未连接")
            desk = svc.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
            name = svc.GetUserObjectInformation(desk, svc.UOI_NAME)
            current = svc.GetThreadDesktop(self.api.GetCurrentThreadId())
            if name.lower() != "default" or name != svc.GetUserObjectInformation(current, svc.UOI_NAME):
                raise AppError(3, "当前线程未连接到解锁的默认输入桌面")
        except self.api.error as e:
            raise AppError(3, f"桌面锁定或无权访问输入桌面，{e}") from e

    def dpi(self, hwnd):
        user = ctypes.windll.user32
        return user.GetDpiForWindow(ctypes.c_void_p(hwnd)) if hwnd else user.GetDpiForSystem()

    def version(self, path):
        data = self.api.GetFileVersionInfo(path, "\\")
        words = (data["FileVersionMS"], data["FileVersionLS"])
        return ".".join(str(v) for word in words for v in (word >> 16, word & 65535))

    def _process_path(self, pid):
        handle = self.api.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        try:
            return self.proc.GetModuleFileNameEx(handle, 0)
        finally:
            handle.Close()

    def _image(self, pid):
        path = self._process_path(pid)
        if _spss_path(path):
            return path
        if Path(path).name.lower() in ("stats.exe", "spsswin.exe", "spss.exe"):
            # Allow custom installation folders only with matching product metadata.
            translations = self.api.GetFileVersionInfo(path, r"\VarFileInfo\Translation")
            for lang, cp in translations:
                key = rf"\StringFileInfo\{lang:04x}{cp:04x}\ProductName"
                if "spss" in self.api.GetFileVersionInfo(path, key).lower():
                    return path
        return None

    def foreground_target(self, pid, hwnd, title):
        """Observe only an explicitly named, already foreground document window."""
        self.check_session()
        gui = self.gui
        handles = set()
        gui.EnumWindows(lambda h, _: handles.add(h), None)
        if (
            hwnd not in handles
            or not gui.IsWindowVisible(hwnd)
            or not gui.IsWindowEnabled(hwnd)
            or gui.IsIconic(hwnd)
            or gui.GetWindow(hwnd, 4)  # GW_OWNER
            or gui.GetForegroundWindow() != hwnd
        ):
            raise AppError(4, "请先将目标文档主窗口还原并置于前台，关闭阻塞弹窗")
        if self.proc.GetWindowThreadProcessId(hwnd)[1] != pid or gui.GetWindowText(hwnd) != title:
            raise AppError(4, "前台窗口的 PID、HWND 或完整标题不符")
        row = dict(
            pid=pid,
            hwnd=hwnd,
            title=title,
            owner=0,
            kind="external",
            class_name=gui.GetClassName(hwnd),
            exe=self._process_path(pid),
        )
        # The taskbar may touch a maximized frame but not its client area.
        left, top = gui.ClientToScreen(hwnd, (0, 0))
        right, bottom = gui.ClientToScreen(hwnd, gui.GetClientRect(hwnd)[2:])
        current = hwnd
        while current:
            if current not in handles:
                raise AppError(4, "窗口层叠顺序发生变化")
            handles.remove(current)
            current = gui.GetWindow(current, 3)  # GW_HWNDPREV
            if current and gui.IsWindowVisible(current) and not gui.IsIconic(current):
                x1, y1, x2, y2 = gui.GetWindowRect(current)
                if max(left, x1) < min(right, x2) and max(top, y1) < min(bottom, y2):
                    raise AppError(4, "目标客户区可能被其他窗口遮挡，请移开后重试")
        if gui.GetForegroundWindow() != hwnd:
            raise AppError(4, "检查期间前台窗口发生变化")
        return row, (left, top, right, bottom)

    def windows(self):
        gui = self.gui
        handles, images, rows = [], {}, []
        gui.EnumWindows(lambda h, _: handles.append(h), None)
        for hwnd in handles:
            try:
                if not gui.IsWindowVisible(hwnd):
                    continue
                _, pid = self.proc.GetWindowThreadProcessId(hwnd)
                if pid not in images:
                    images[pid] = self._image(pid)
                if not images[pid]:
                    continue
                title, cls = gui.GetWindowText(hwnd), gui.GetClassName(hwnd)
                owner = gui.GetWindow(hwnd, 4) or 0  # GW_OWNER
                rows.append(
                    dict(
                        hwnd=hwnd,
                        pid=pid,
                        title=title,
                        owner=owner,
                        exe=images[pid],
                        kind=_kind(title, cls, owner),
                        class_name=cls,
                    )
                )
            except self.api.error:
                # A disappearing or inaccessible process cannot be a target.
                continue
        return rows


@lru_cache(maxsize=1)
def native():
    if sys.platform != "win32":
        raise AppError(3, "SPSS 桌面操作需要 Windows 交互会话")
    try:
        return Win32()
    except (ImportError, OSError) as e:
        raise AppError(3, f"加载 pywin32 失败，{e}") from e
