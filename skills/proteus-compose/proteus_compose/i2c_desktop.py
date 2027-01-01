"""Bounded read of the I2C Debugger in our own Proteus desktop process."""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from .evidence_io import EvidenceMissing


# The 8.17 tree exposes the item names through MSAA but not the UIA tree walker.
# Pass only numeric HWND/PID to the helper, never project text or user commands.
_MSAA = r'''$ErrorActionPreference='Stop'
Add-Type -AssemblyName Accessibility
Add-Type -ReferencedAssemblies Accessibility -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using Accessibility;
public static class InstrumentTree {
    [DllImport("user32.dll")]
    static extern uint GetWindowThreadProcessId(IntPtr h, out uint owner);
    [DllImport("oleacc.dll")]
    static extern int AccessibleObjectFromWindow(IntPtr h, uint kind, ref Guid iid,
        [MarshalAs(UnmanagedType.Interface)] out IAccessible obj);
    [DllImport("oleacc.dll")]
    static extern int AccessibleChildren(IAccessible obj, int start, int count,
        [Out, MarshalAs(UnmanagedType.LPArray,SizeParamIndex=2)] object[] rows, out int n);
    public static string[] Read(long handle, uint pid, int offset, int count) {
        var h = new IntPtr(handle);
        uint owner;
        if (GetWindowThreadProcessId(h, out owner) == 0 || owner != pid) throw new Exception("owner");
        Guid iid = typeof(IAccessible).GUID;
        IAccessible tree;
        Marshal.ThrowExceptionForHR(AccessibleObjectFromWindow(h, 0xFFFFFFFC, ref iid, out tree));
        object[] rows = new object[count];
        int n;
        Marshal.ThrowExceptionForHR(AccessibleChildren(tree, offset, count, rows, out n));
        string[] result = new string[n];
        for (int i = 0; i < n; i++) result[i] = tree.get_accName(rows[i]);
        return result;
    }
}
"@
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
ConvertTo-Json -Compress -InputObject ([InstrumentTree]::Read(TREEHANDLE,OWNERPID,SKIPROWS,ROWCOUNT))
'''


def _names(tree, pid, offset, count):
    command = (_MSAA.replace('TREEHANDLE', str(int(tree))).replace('OWNERPID', str(int(pid)))
               .replace('SKIPROWS', str(offset)).replace('ROWCOUNT', str(count)))
    ps = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        proc = subprocess.run([str(ps), '-NoProfile', '-NonInteractive', '-Command', command],
                              timeout=15, capture_output=True, check=False)
        if proc.returncode:
            raise EvidenceMissing('MSAA 仪表读取失败 ' + proc.stderr.decode('utf-8', 'replace')[:360])
        names = json.loads(proc.stdout.decode('utf-8-sig'))
    except (subprocess.TimeoutExpired, ValueError) as exc:
        raise EvidenceMissing('未取得仪表的 MSAA 文本') from exc
    if not isinstance(names, list) or len(names) != count or not all(isinstance(s, str) and s for s in names):
        raise EvidenceMissing('仪表文本数量与树节点数不同')
    return names


def _window(desktop, pid, ref):
    g = desktop.gui
    panes, trees = [], []

    def visit(w, _):
        if desktop.owner(w) == pid and g.IsWindowVisible(w):
            title = ' '.join(g.GetWindowText(w).upper().split())
            if title == 'I2C DEBUG - ' + ref:
                panes.append(w)

    def child(w, _):
        if desktop.owner(w) == pid and g.GetClassName(w) == 'SysTreeView32' and g.IsWindowVisible(w):
            trees.append(w)

    g.EnumWindows(visit, None)
    if len(panes) == 1:
        g.EnumChildWindows(panes[0], child, None)
    if len(trees) == 1:
        return panes[0], trees[0]


def _tree_slice(tv, index, count, *, expand):
    """Read adjacent roots of one paused tree, in preorder as exposed by MSAA."""
    def walk(item, depth, items, selected):
        if depth > 3 or len(items) >= 4096:
            return False
        items.append((item, depth))
        child = tv(0x110A, 4, item)  # TVM_GETNEXTITEM, TVGN_CHILD
        if child and selected and expand:
            tv(0x1102, 2, item)    # TVM_EXPAND, TVE_EXPAND
        while child:
            if not walk(child, depth + 1, items, selected):
                return False
            child = tv(0x110A, 1, child)
        return True

    root = tv(0x110A)
    skipped, items = [], []
    for _ in range(index):
        if not root or not walk(root, 0, skipped, False):
            raise EvidenceMissing('仪表前缀缺失或超过读取上限')
        root = tv(0x110A, 1, root)
    if not root:
        raise EvidenceMissing('暂停后事务已消失')
    first = root
    for _ in range(count):
        if not root:
            break
        if not walk(root, 0, items, True):
            return skipped, items, True
        root = tv(0x110A, 1, root)
    if expand:
        tv(0x1114, 0, first)  # TVM_ENSUREVISIBLE
    return skipped, items, False


def _packet(desktop, pid, tree, index, count=1):
    import ctypes
    send = ctypes.windll.user32.SendMessageTimeoutW
    send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t,
                     ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]

    def tv(msg, op=0, item=0):
        out = ctypes.c_size_t()
        if desktop.owner(tree) != pid or not send(tree, msg, op, item, 2, 1000, ctypes.byref(out)):
            raise EvidenceMissing('树窗口失效或超时')
        return out.value

    selection = _tree_slice(tv, index, count, expand=True)
    skipped, items, clipped = selection
    names = _names(tree, pid, len(skipped), len(items))
    if _tree_slice(tv, index, count, expand=False) != selection:
        raise EvidenceMissing('MSAA 读取期间仪表树发生变化')
    return [{'depth': d, 'text': t} for (_, d), t in zip(items, names)], clipped


def collect(desktop, project, ref, index, timeout, count=1):
    from core.driver import CMD_PAUSE_SIM, CMD_RUN_SIM, CMD_STOP_SIM

    from .desktop_windows import capture
    g, c = desktop.gui, desktop.con
    with desktop.open(project) as (h, pid):
        g.ShowWindow(h, c.SW_MAXIMIZE)
        g.SetWindowPos(h, c.HWND_TOPMOST, 0, 0, 0, 0, 3)
        time.sleep(.5)
        g.PostMessage(h, c.WM_COMMAND, CMD_RUN_SIM, 0)
        try:
            deadline = time.monotonic() + timeout
            available = None
            while time.monotonic() < deadline:
                time.sleep(.15)
                pair = _window(desktop, pid, ref)
                if pair and g.SendMessage(pair[1], 0x1105, 0, 0) > index:
                    pane, tree = pair
                    item = g.SendMessage(tree, 0x110A, 0, 0)
                    for n in range(index + count):
                        if not item:
                            break
                        if n == index:
                            available = pair
                        if n == index + count - 1:
                            break
                        item = g.SendMessage(tree, 0x110A, 1, item)
                    if item:
                        # Allow the last byte and STOP to reach the display before pausing.
                        time.sleep(.45)
                        break
            if not available:
                raise EvidenceMissing('等待指定 I²C 事务超时，请检查仪表窗口和固件')
            g.PostMessage(h, c.WM_COMMAND, CMD_PAUSE_SIM, 0)
            time.sleep(.35)
            if _window(desktop, pid, ref) != available:
                raise EvidenceMissing('暂停时仪表窗口已变化')
            pane, tree = available
            g.SetWindowPos(pane, c.HWND_TOPMOST, 48, 80, 1000, 590, c.SWP_NOACTIVATE)
            rows, clipped = _packet(desktop, pid, tree, index, count)
            time.sleep(.2)
            capture(pane, pid, project.parent / 'instrument.png')
            sample = {'pid': pid, 'rows': rows}
            if count > 1 or clipped:
                sample.update(count=count, rowLimitReached=clipped)
            return sample
        finally:
            if desktop.owner(h) == pid:
                g.PostMessage(h, c.WM_COMMAND, CMD_STOP_SIM, 0)
                time.sleep(.55)
