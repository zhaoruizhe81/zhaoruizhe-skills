"""Win32 transport for eNSP's built-in PC. No foreground or mouse operations."""
import ctypes as ct
from ctypes import wintypes as w
from pathlib import PureWindowsPath


class Windows:
    def __init__(self):
        user = ct.WinDLL('user32', use_last_error=True)
        kernel = ct.WinDLL('kernel32', use_last_error=True)
        self.callback = ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

        def bind(lib, name, result, *args):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = result, args
            return fn

        self.enum = bind(user, 'EnumWindows', w.BOOL, self.callback, w.LPARAM)
        self.children = bind(user, 'EnumChildWindows', w.BOOL, w.HWND, self.callback, w.LPARAM)
        self.owner = bind(user, 'GetWindowThreadProcessId', w.DWORD, w.HWND, ct.POINTER(w.DWORD))
        self.title = bind(user, 'GetWindowTextW', ct.c_int, w.HWND, w.LPWSTR, ct.c_int)
        self.cls = bind(user, 'GetClassNameW', ct.c_int, w.HWND, w.LPWSTR, ct.c_int)
        self.visible = bind(user, 'IsWindowVisible', w.BOOL, w.HWND)
        self.ident = bind(user, 'GetDlgCtrlID', ct.c_int, w.HWND)
        self.message = bind(user, 'SendMessageTimeoutW', w.LPARAM, w.HWND, w.UINT, w.WPARAM,
                            w.LPARAM, w.UINT, w.UINT, ct.POINTER(w.WPARAM))
        self.open = bind(kernel, 'OpenProcess', w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
        self.close = bind(kernel, 'CloseHandle', w.BOOL, w.HANDLE)
        self.image = bind(kernel, 'QueryFullProcessImageNameW', w.BOOL, w.HANDLE, w.DWORD,
                          w.LPWSTR, ct.POINTER(w.DWORD))

    def pid(self, hwnd):
        result = w.DWORD()
        self.owner(hwnd, ct.byref(result))
        return result.value

    def client(self, pid):
        handle = self.open(0x1000, False, pid)
        if not handle:
            return False
        try:
            size = w.DWORD(32768)
            buf = ct.create_unicode_buffer(size.value)
            return bool(self.image(handle, 0, buf, ct.byref(size)) and
                        PureWindowsPath(buf.value).name.casefold() == 'ensp_client.exe')
        finally:
            self.close(handle)

    def windows(self, parent=None):
        found = []
        cb = self.callback(lambda hwnd, _: found.append(hwnd) or True)
        if parent:
            self.children(parent, cb, 0)
        elif not self.enum(cb, 0):
            raise ct.WinError(ct.get_last_error())
        return found

    def label(self, hwnd, *, cls=False):
        buf = ct.create_unicode_buffer(512)
        (self.cls if cls else self.title)(hwnd, buf, len(buf))
        return buf.value

    def send(self, hwnd, message, key=0, param=0):
        result = w.WPARAM()
        if not self.message(hwnd, message, key, param, 0x22, 1200, ct.byref(result)):
            raise OSError('eNSP 控件已关闭、无响应或权限不一致')
        return result.value

    def text(self, hwnd):
        # WM_GETTEXTLENGTH can overestimate the length for ANSI controls.
        length = self.send(hwnd, 0x000E)
        if length > 1024 * 1024:
            raise ValueError('PC 历史回显过长，请清理终端后重试')
        buf = ct.create_unicode_buffer(length + 1024)
        if self.send(hwnd, 0x000D, len(buf), ct.addressof(buf)) >= len(buf)-1:
            raise ValueError('读取期间终端回显被截断')
        return buf.value.replace('\r\n', '\n').replace('\r', '\n')

    def dialogs(self):
        clients = {}
        for parent in self.windows():
            pid = self.pid(parent)
            if pid not in clients:
                clients[pid] = self.client(pid)
            if clients[pid] and (title := self.label(parent)):
                yield pid, parent, title, self.windows(parent)

    def pcs(self):
        fields = {1004: 'ip', 1005: 'mask', 1006: 'gateway', 1087: 'dns1', 1088: 'dns2'}
        for pid, parent, title, children in self.dialogs():
            controls = {}
            for child in children:
                key = self.ident(child)
                if key not in (*fields, 1001, 1086, 1007, 1084):
                    continue
                cls = self.label(child, cls=True).lower()
                if ((key in fields and cls == 'sysipaddress32') or
                        (key in (1001, 1086) and cls == 'button') or
                        (key == 1007 and cls == 'edit') or
                        (key == 1084 and cls in ('richedit20a', 'richedit20w', 'richedit50w'))):
                    controls.setdefault(key, []).append(child)
            if not all(len(controls.get(k, [])) == 1 for k in (1001, 1086, 1007, 1084, 1004, 1005, 1006)):
                continue
            ctl = {k: handles[0] for k, handles in controls.items()}
            if any(self.pid(h) != pid for h in ctl.values()):
                continue
            # IP controls each contain four Edit children with the same ID.
            settings = {field: self.text(ctl[k]) for k, field in fields.items() if k in ctl}
            modes = (self.send(ctl[1001], 0xF0), self.send(ctl[1086], 0xF0))
            yield dict(name=title, pid=pid, visible=bool(self.visible(parent)),
                       mac=self.text(ctl[1007]), mode={(1, 0): 'static', (0, 1): 'dhcp'}.get(modes, 'unknown'),
                       settings=settings), ctl[1084]

    def type_line(self, hwnd, command, pid):
        if self.pid(hwnd) != pid or self.ident(hwnd) != 1084 or not self.client(pid):
            raise ValueError('PC 控件已变化，请重新定位')
        for char in command:
            self.send(hwnd, 0x0102, ord(char), 1)  # WM_CHAR
        self.send(hwnd, 0x0100, 13, 0x1C0001)
        self.send(hwnd, 0x0102, 13, 0x1C0001)
        self.send(hwnd, 0x0101, 13, 0xC01C0001)
