"""Activate only the current Proteus process on a calibrated desktop."""
import time

from .evidence_io import EvidenceMissing


def _check_window(desktop, hwnd, pid):
    gui = desktop.gui
    if not gui.owned(hwnd) or desktop.owner(hwnd) != pid:
        raise EvidenceMissing('SESSION.OWNERSHIP 窗口不再属于本轮进程')
    if not gui.IsWindowEnabled(hwnd):
        raise EvidenceMissing('SESSION.DIALOG 本轮窗口已禁用')


def check_startup(desktop, hwnd, pid, *, foreground=True):
    """Only the original, still idle native main window may be repositioned."""
    gui, log = desktop.gui, desktop.journal
    _check_window(desktop, hwnd, pid)
    if log.window != hwnd or log.pid != pid or gui.GetClassName(hwnd) != 'LX_APPLN_DClkNoDC':
        raise EvidenceMissing('SESSION.OWNERSHIP 启动目标不是本轮主窗口')
    if gui.running or log.segment >= 0 or log.side_effects:
        raise EvidenceMissing('SESSION.STREAM_GAP 仿真或输入已开始，禁止恢复画布')
    if foreground and (gui.GetForegroundWindow() != hwnd or not gui.IsWindowVisible(hwnd)):
        raise EvidenceMissing('SESSION.FOREGROUND 启动前主窗口丢失前台')


def restore_canvas(desktop, hwnd, pid, deadline):
    """Give the editor a redraw cycle without clicking or reactivating it."""
    gui, c = desktop.gui, desktop.con
    for action, command in (('restore', c.SW_RESTORE), ('maximize', c.SW_MAXIMIZE)):
        check_startup(desktop, hwnd, pid)
        if time.monotonic() >= deadline:
            raise EvidenceMissing('SESSION.FIRST_FRAME 画布恢复超时')
        gui.ShowWindow(hwnd, command)
        desktop.journal.mark('canvasRecovery', action=action)
        check_startup(desktop, hwnd, pid)
        if action == 'restore':
            time.sleep(min(.35, max(0, deadline - time.monotonic())))


def _window(desktop, hwnd):
    # A foreground or covering window may belong to a different application.
    # Record only identity and geometry. Never read its title or window content.
    info = dict(hwnd=hwnd)
    if hwnd:
        gui = desktop.gui
        try:
            info.update(pid=desktop.owner(hwnd), owned=gui.owned(hwnd))
            info['cls'] = gui.GetClassName(hwnd)
            info['rect'] = list(gui.GetWindowRect(hwnd))
            info['enabled'] = bool(gui.IsWindowEnabled(hwnd))
        except Exception as exc:
            info['error'] = str(exc)
    return info


def guarded_click(desktop, hwnd, pid, point, verify):
    """Check the visible target both before moving and immediately before pressing."""
    api, gui, c = desktop.api, desktop.gui, desktop.con

    def check():
        _check_window(desktop, hwnd, pid)
        if any(api.GetAsyncKeyState(k) & 0x8000 for k in (c.VK_SHIFT, c.VK_CONTROL, c.VK_MENU,
                                                         c.VK_LBUTTON, c.VK_RBUTTON)):
            raise EvidenceMissing('SESSION.FOREGROUND 点击前检测到鼠标或修饰键正被使用')
        target = gui.WindowFromPoint(point)
        if not gui.owned(target) or (target != hwnd and not gui.IsChild(hwnd, target)):
            raise EvidenceMissing('SESSION.OBSTRUCTED 点击位置不属于本轮目标窗口')
        verify(target)
        return target

    target = check()
    cursor = api.GetCursorPos()
    try:
        api.SetCursorPos(point)
        time.sleep(.1)
        if check() != target or api.GetCursorPos() != point or gui.WindowFromPoint(point) != target:
            raise EvidenceMissing('SESSION.FOREGROUND 点击前窗口或光标位置变化')
        _check_window(desktop, hwnd, pid)
        api.mouse_event(c.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        try:
            time.sleep(.05)
        finally:
            api.mouse_event(c.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    finally:
        if api.GetCursorPos() == point:
            api.SetCursorPos(cursor)


def _caption(desktop, hwnd, pid, detail):
    gui, c = desktop.gui, desktop.con
    main = detail['main']
    _check_window(desktop, hwnd, pid)
    if main.get('cls') != 'LX_APPLN_DClkNoDC' or not main.get('rect'):
        raise EvidenceMissing('SESSION.FOREGROUND 主窗口类型未校准')
    # Window rectangles include the invisible resize border. Only HTCAPTION
    # on the actual top-level handle is eligible, regardless of the border.
    left, top, right, bottom = main['rect']
    if not (left <= 0 and top <= 0 and right >= 1920 and bottom >= 1032):
        raise EvidenceMissing('SESSION.FOREGROUND 最大化主窗口未覆盖标定区域')

    def hit_test(point):
        ok, part = gui.SendMessageTimeout(hwnd, c.WM_NCHITTEST, 0, point[0] | (point[1] << 16),
                                          c.SMTO_ABORTIFHUNG, 1000)
        return part if ok else None

    for x in (960, 480, 1440, 240, 1680):
        point = (x, 11)
        target = gui.WindowFromPoint(point)
        probe = dict(point=point, window=_window(desktop, target), obstructed=target != hwnd)
        detail['probes'].append(probe)
        if target != hwnd:
            continue
        probe['hitTest'] = hit_test(point)
        if probe['hitTest'] != c.HTCAPTION:
            continue
        detail['point'] = point

        def verify(target):
            if (target != hwnd or gui.GetClassName(hwnd) != main['cls']
                    or list(gui.GetWindowRect(hwnd)) != main['rect'] or hit_test(point) != c.HTCAPTION):
                raise EvidenceMissing('SESSION.FOREGROUND 点击前主窗口或标题栏发生变化')

        guarded_click(desktop, hwnd, pid, point, verify)
        time.sleep(.25)
        return
    if all(probe['obstructed'] for probe in detail['probes']):
        raise EvidenceMissing('SESSION.OBSTRUCTED 本轮主窗口标题栏各探点均被遮挡')
    raise EvidenceMissing('SESSION.FOREGROUND 本轮主窗口未命中标题栏')


def _retry(desktop, hwnd, pid):
    gui = desktop.gui
    detail = dict(main=_window(desktop, hwnd), previous=_window(desktop, gui.GetForegroundWindow()), probes=[])
    try:
        _caption(desktop, hwnd, pid, detail)
        _check_window(desktop, hwnd, pid)
        if gui.GetForegroundWindow() != hwnd:
            raise EvidenceMissing('SESSION.FOREGROUND 点击标题栏后本轮主窗口仍未获得前台')
    except Exception as exc:
        detail['error'] = str(exc)
        if 'point' in detail:
            detail['lastWindow'] = _window(desktop, gui.WindowFromPoint(detail['point']))
        if isinstance(exc, EvidenceMissing):
            raise
        raise EvidenceMissing(f'SESSION.FOREGROUND 标题栏核验失败 {exc}') from exc
    finally:
        current = gui.GetForegroundWindow()
        desktop.journal.mark('activate', target=hwnd, foreground=current, method='caption',
                             verified='error' not in detail and current == hwnd, **detail)


def activate(desktop, hwnd, pid):
    """Retry a denied foreground request on the verified main caption only."""
    gui = desktop.gui
    _check_window(desktop, hwnd, pid)
    if gui.GetForegroundWindow() == hwnd:
        return
    try:
        gui.SetForegroundWindow(hwnd)
    except EvidenceMissing as exc:
        if not str(exc).startswith('SESSION.FOREGROUND'):
            raise
        _retry(desktop, hwnd, pid)
    _check_window(desktop, hwnd, pid)
    if gui.GetForegroundWindow() != hwnd:
        raise EvidenceMissing('SESSION.FOREGROUND 本轮主窗口仍未获得前台')
