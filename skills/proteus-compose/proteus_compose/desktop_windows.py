"""Owned Windows dialogs, screenshots and export operations shared by desktop collectors."""
from pathlib import Path
import re
import time

from .evidence_io import EvidenceMissing


def _owned_window(hwnd, pid):
    import win32gui as gui
    import win32process

    if not hwnd or not gui.IsWindow(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
        raise EvidenceMissing('SESSION.OWNERSHIP 窗口归属已变化')
    return hwnd


def capture(hwnd, pid, path):
    import win32gui as gui
    import win32process
    import win32api
    from PIL import ImageGrab

    x, y, r, b = gui.GetWindowRect(_owned_window(hwnd, pid))
    if gui.GetWindowPlacement(hwnd)[1] == 3:
        r, b = gui.ClientToScreen(hwnd, gui.GetClientRect(hwnd)[2:])
    x, y = max(0, x), max(0, y)
    r, b = min(r, win32api.GetSystemMetrics(0)), min(b, win32api.GetSystemMetrics(1))
    if r-x < 300 or b-y < 150:
        raise EvidenceMissing('待采样窗口不在主屏幕')
    for i in range(x+15, r-10, 80):
        for j in range(y+15, b-10, 80):
            top = gui.WindowFromPoint((i, j))
            if win32process.GetWindowThreadProcessId(top)[1] != pid:
                raise EvidenceMissing('Proteus 窗口被遮挡，未采样')
    image = ImageGrab.grab((x, y, r, b))
    _owned_window(hwnd, pid)
    image.save(path)


def wait_dialog(pid, title, previous=None):
    import win32gui as gui
    import win32process
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        windows = []

        def collect(h, _):
            if gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] == pid:
                windows.append(h)

        gui.EnumWindows(collect, None)
        for w in windows:
            if w == previous:
                continue
            name = gui.GetWindowText(w)
            if name.startswith(title):
                return w
            if gui.GetClassName(w) == '#32770':
                raise EvidenceMissing(f'遇到未知窗口 {name!r}，停止操作')
        time.sleep(.1)
    raise EvidenceMissing(f'未找到 {title} 窗口')


def capture_time(hwnd, target):
    """只读取主窗下的仿真状态栏，保留 PAUSED 数字供人工核对。"""
    import ctypes
    import win32gui as gui
    import win32ui
    from PIL import Image

    bars = []

    def visit(child, _):
        parent = gui.GetParent(child)
        if (gui.IsWindowVisible(child) and gui.GetClassName(child) == 'LX_APPLN_NoDC'
                and gui.GetClassName(parent) == 'ReBarWindow32'):
            x, y, r, b = gui.GetWindowRect(child)
            if y > gui.GetWindowRect(hwnd)[3] - 80 and r - x >= 240 and not gui.GetWindowText(child):
                bars.append((x, child, r-x, b-y))

    gui.EnumChildWindows(hwnd, visit, None)
    if not bars:
        raise EvidenceMissing('找不到 Proteus 仿真状态栏')
    _, bar, width, height = min(bars)
    handle = gui.GetWindowDC(bar)
    src = win32ui.CreateDCFromHandle(handle)
    dst = src.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    try:
        bmp.CreateCompatibleBitmap(src, width, height)
        dst.SelectObject(bmp)
        if not ctypes.windll.user32.PrintWindow(bar, dst.GetSafeHdc(), 2):
            raise EvidenceMissing('读取仿真时间失败')
        Image.frombytes('RGB', (width, height), bmp.GetBitmapBits(True), 'raw', 'BGRX').save(target)
    finally:
        dst.DeleteDC()
        src.DeleteDC()
        gui.ReleaseDC(bar, handle)
        gui.DeleteObject(bmp.GetHandle())


def export_frame(hwnd, pid, project, index):
    import win32con as c
    import win32gui as gui
    from core.driver import CMD_EXPORT_BITMAP
    from PIL import Image

    bmp = project.with_suffix('.BMP')
    target = project.parent / f'frame-{index}.png'
    gui.PostMessage(_owned_window(hwnd, pid), c.WM_COMMAND, CMD_EXPORT_BITMAP, 0)
    dialog = wait_dialog(pid, 'Export Bitmap')
    time.sleep(.2)
    # Current sheet, 200 DPI, display colours, file output (never the clipboard).
    for cid in (514, 1025, 1539, 3585):
        button = _owned_window(gui.GetDlgItem(dialog, cid), pid)
        if not gui.SendMessage(button, c.BM_GETCHECK, 0, 0):
            gui.SendMessage(_owned_window(button, pid), c.BM_CLICK, 0, 0)
        if gui.SendMessage(button, c.BM_GETCHECK, 0, 0) != 1:
            raise EvidenceMissing(f'位图输出选项 {cid} 未选中')
    label = gui.GetWindowText(button)
    prefix, ellipsis, tail = label.partition('...')
    compact = (ellipsis and len(prefix) > 12 and str(bmp).startswith(prefix)
               and tail == '\\' + bmp.name)
    if (Path(label) != bmp and not compact) or bmp.exists():
        gui.PostMessage(_owned_window(dialog, pid), c.WM_CLOSE, 0, 0)
        raise EvidenceMissing('位图输出位置与本轮目录不符')
    gui.PostMessage(_owned_window(gui.GetDlgItem(dialog, 1), pid), c.BM_CLICK, 0, 0)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if bmp.is_file() and not gui.IsWindow(dialog):
            time.sleep(.3)
            with Image.open(bmp) as im:
                im.save(target, dpi=(200, 200))
            bmp.unlink()
            return target
        time.sleep(.15)
    raise EvidenceMissing('未能取得本轮位图')


def _sdf_ready(path):
    # ISIS closes the dialog before backfilling its XXXXX section counts.
    # Leave the full part and endpoint validation to the caller.
    try:
        with path.open('rb') as stream:
            sections = [line.strip() for line in stream if line.startswith(b'*')]
    except (FileNotFoundError, PermissionError):
        return False
    return (not any(line.endswith(b',XXXXX') for line in sections)
            and all(any(re.fullmatch(header + rb',\d+', line) for line in sections)
                    for header in (rb'\*PARTLIST', rb'\*NETLIST')))
