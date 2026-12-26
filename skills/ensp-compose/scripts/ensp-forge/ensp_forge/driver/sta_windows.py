"""Windows controls used by the classic 32-bit eNSP STA simulator."""
import ctypes as ct
from ctypes import wintypes as w
from contextlib import contextmanager
import re
import struct
import time

from .pc_windows import Windows


class Stations(Windows):
    def __init__(self):
        super().__init__()
        user = ct.WinDLL('user32', use_last_error=True)
        self.post = user.PostMessageW
        self.post.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        self.get_owner = user.GetWindow
        self.get_owner.argtypes = [w.HWND, w.UINT]
        self.get_owner.restype = w.HWND
        self.enabled = user.IsWindowEnabled
        self.enabled.argtypes = [w.HWND]
        self.style = user.GetWindowLongW
        self.style.argtypes = [w.HWND, ct.c_int]

    def stations(self):
        required = {3005: 'syslistview32', 3006: 'button', 3007: 'button', 3008: 'button',
                    3009: 'edit', 3029: 'button', 3030: 'button', 1084: 'richedit'}
        for pid, parent, name, children in self.dialogs():
            controls = {}
            for child in children:
                key = self.ident(child)
                if key not in required:
                    continue
                cls = self.label(child, cls=True).lower()
                if cls == required[key] or (key == 1084 and cls in ('richedit20a','richedit20w','richedit50w')):
                    controls.setdefault(key, []).append(child)
            if not all(len(controls.get(k, [])) == 1 for k in required):
                continue
            ctl = {k: v[0] for k, v in controls.items()}
            if any(self.pid(c) != pid for c in ctl.values()):
                continue
            mac = self.text(ctl[3009]).upper()
            if not re.fullmatch(r'(?:[0-9A-F]{2}-){5}[0-9A-F]{2}', mac):
                continue
            modes = self.send(ctl[3029], 0xF0), self.send(ctl[3030], 0xF0)
            info = dict(pid=pid, name=name, mac=mac, visible=bool(self.visible(parent)),
                        mode={(1, 0): 'static', (0, 1): 'dhcp'}.get(modes, 'unknown'),
                        ready=self.text(ctl[1084]).endswith('STA>'))
            yield info, dict(ctl, parent=parent)

    @contextmanager
    def _list(self, hwnd):
        # LVM_GETITEMTEXTW requires an LVITEM and text buffer in the list owner's
        # address space. Only marshal list data to a private, non-executable page.
        pid = self.pid(hwnd)
        if not self.client(pid) or self.ident(hwnd) != 3005 or self.label(hwnd, cls=True) != 'SysListView32':
            raise ValueError('STA 无线列表已变化')
        k = ct.WinDLL('kernel32', use_last_error=True)
        ptr, size = ct.c_void_p, ct.c_size_t
        k.IsWow64Process2.argtypes = [w.HANDLE, ct.POINTER(w.WORD), ct.POINTER(w.WORD)]
        k.VirtualAllocEx.argtypes = [w.HANDLE, ptr, size, w.DWORD, w.DWORD]
        k.VirtualAllocEx.restype = ptr
        k.VirtualFreeEx.argtypes = [w.HANDLE, ptr, size, w.DWORD]
        for fn in (k.ReadProcessMemory, k.WriteProcessMemory):
            fn.argtypes = [w.HANDLE, ptr, ptr, size, ct.POINTER(size)]
        handle = self.open(0x1000 | 0x38, False, pid)
        if not handle:
            raise OSError('请在与 eNSP 相同的用户及权限级别运行')
        base = None
        try:
            machine, native = w.WORD(), w.WORD()
            if not k.IsWow64Process2(handle, ct.byref(machine), ct.byref(native)) or (machine.value or native.value) != 0x14c:
                raise ValueError('目前仅核实经典版 x86 eNSP 的 STA 列表')
            base = k.VirtualAllocEx(handle, None, 4096, 0x3000, 0x04)
            if not base or base > 0xffffefff:
                raise OSError('STA 列表缓冲区不可用')

            def item(row, column, select=False):
                # LVITEMW (x86): mask, iItem, iSubItem, state, stateMask, pszText, cchTextMax.
                data = struct.pack('<7I', 8 if select else 1, row, column, 3, 3, base+128, 512).ljust(128, b'\0')
                if self.pid(hwnd) != pid or not k.WriteProcessMemory(handle, base, data, len(data), None):
                    raise OSError('STA 列表已关闭或不可读')
                if select:
                    if not self.send(hwnd, 0x102b, row, base):
                        raise ValueError('无法选中指定的无线网络')
                    return
                length = self.send(hwnd, 0x1073, row, base)
                if length >= 511:
                    raise ValueError('无线列表返回了截断的文字')
                buf = ct.create_unicode_buffer(512)
                if not k.ReadProcessMemory(handle, base+128, buf, (length+1)*2, None):
                    raise OSError('无法读取 STA 列表字段')
                return buf[:length]

            yield item
        finally:
            if base:
                k.VirtualFreeEx(handle, base, 0, 0x8000)
            self.close(handle)

    def rows(self, ctl):
        hwnd = ctl[3005]
        count = self.send(hwnd, 0x1004)
        if count > 512 or self.send(self.send(hwnd, 0x101f), 0x1200) != 7:
            raise ValueError('无法识别 STA 列表结构')
        with self._list(hwnd) as item:
            return [[item(i, col) for col in range(1, 7)] for i in range(count)]

    def refresh(self, ctl):
        self.send(ctl[3008], 0xf5)

    def _account(self, parent):
        # The localized window title varies. Only accept an owned modal dialog.
        return [hw for hw in self.windows() if self.get_owner(hw, 4) == parent
                and self.pid(hw) == self.pid(parent) and self.visible(hw)
                and self.label(hw, cls=True) == '#32770']

    def join(self, ctl, row, expected, key):
        parent, hwnd, button = ctl['parent'], ctl[3005], ctl[3006]
        if self._account(parent) or not self.enabled(button) or not self.enabled(parent):
            raise ValueError('STA 已有对话框或连接按钮不可用')
        # A refresh can clear the selection. Retry only before clicking Connect,
        # and only if the same BSSID is still in the same row.
        for _ in range(2):
            if self.rows(ctl)[row:row+1] != [expected]:
                raise ValueError('无线列表发生变化，请重新扫描')
            with self._list(hwnd) as item:
                item(row, 0, True)
            if (self.rows(ctl)[row:row+1] == [expected] and self.send(hwnd, 0x1032) == 1
                    and self.send(hwnd, 0x102c, row, 2) == 2):
                break
        else:
            raise ValueError('无线列表或选中项发生变化，请重新扫描')
        if not self.post(button, 0xf5, 0, 0):
            raise OSError('连接按钮无响应')
        deadline = time.monotonic() + 4
        while not (dialogs := self._account(parent)) and time.monotonic() < deadline:
            time.sleep(.1)
        if len(dialogs) != 1:
            raise ValueError('未找到该 STA 的唯一认证对话框')
        dialog, = dialogs
        children = [x for x in self.windows(dialog) if self.visible(x) and self.enabled(x)]
        def field(ident, cls):
            found = [x for x in children if self.ident(x) == ident and self.label(x, cls=True) == cls]
            if len(found) != 1:
                raise ValueError('认证对话框与已知的 WPA2 密码框不匹配')
            return found[0]
        edit, ok = field(3013, 'Edit'), field(1, 'Button')
        message = self.text(field(3018, 'Static'))
        if (not self.style(edit, -16) & 0x20 or f'"{expected[0]}"' not in message or
                self.send(edit, 0x000e) or self._account(parent) != dialogs or
                self.rows(ctl)[row:row+1] != [expected]):
            raise ValueError('密码框属性、SSID 或选中网络变化，未提交密码')
        secret = ct.create_unicode_buffer(key)
        try:
            if (not self.send(edit, 0x000c, 0, ct.addressof(secret)) or
                    self.send(edit, 0x000e) != len(key) or self._account(parent) != dialogs or
                    not self.post(ok, 0xf5, 0, 0)):
                raise OSError('STA 认证提交失败')
        finally:
            ct.memset(ct.addressof(secret), 0, ct.sizeof(secret))
