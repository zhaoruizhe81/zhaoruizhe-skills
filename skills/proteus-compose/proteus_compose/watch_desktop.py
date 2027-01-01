"""Run-control and CM3 pane capture on an owned Proteus desktop copy."""
import ctypes
import os
from pathlib import Path
import re
import time

from .evidence_io import EvidenceMissing, digest, save
from .desktop_activation import activate, guarded_click
from .native_pixels import clock_us
from . import watch_calibration as calibration
from . import watch_display as display
from .watch_calibration import menu_item
from .watch_pixels import default_rects, source_row


def _menu(gui, hwnd, debug):
    user = ctypes.windll.user32
    user.GetSubMenu.restype = ctypes.c_void_p
    result = []

    def descend(menu, parents):
        if not menu or len(parents) > 5:
            return
        handle = ctypes.c_void_p(menu)
        for i in range(min(user.GetMenuItemCount(handle), 150)):
            text = ctypes.create_unicode_buffer(512)
            user.GetMenuStringW(handle, i, text, len(text), 0x400)
            label = text.value.split('\t')[0].replace('&', '').strip()
            if not parents:
                label = re.sub(r'\s*\([a-zA-Z]\)$', '', label).strip()
                if label != debug:
                    continue
            child = user.GetSubMenu(handle, i)
            path = [*parents, label]
            if child:
                descend(child, path)
            elif label:
                result.append(dict(path=path, command=user.GetMenuItemID(handle, i),
                                   flags=user.GetMenuState(handle, i, 0x400)))
    descend(gui.GetMenu(hwnd), [])
    return result


def _windows(desktop, pid):
    g = desktop.gui
    rows = []

    def visit(w, parent):
        if desktop.owner(w) == pid and g.IsWindowVisible(w) and len(rows) < 512:
            rows.append(dict(hwnd=w, root=parent, title=g.GetWindowText(w)[:512],
                             rect=list(g.GetWindowRect(w)), cls=g.GetClassName(w)))
            if not parent:
                g.EnumChildWindows(w, visit, w)
        return True
    g.EnumWindows(visit, 0)
    return rows


def _arrange(desktop, pid, dual, rects, target=None):
    g, c = desktop.gui, desktop.con
    windows = _windows(desktop, pid)
    if dual:
        # Only the joint layout overlaps Variables with an observed register pane.
        if target:
            windows.sort(key=lambda w: 'Variables' not in w['title'] and
                         ('Source Code' not in w['title'] or w['title'] == 'CM3\\Source Code - '+target))
        else:
            windows.sort(key=lambda w: 'Source Code' not in w['title'])
    for w in windows:
        if w['root'] or w['cls'] != 'QTool':
            continue
        for name, (x, y, r, b) in rects.items():
            if w['title'] == 'CM3\\'+name:
                g.SetWindowPos(w['hwnd'], c.HWND_TOPMOST, x, y, r-x, b-y, c.SWP_NOACTIVATE)
    time.sleep(.25)


def _click_gutter(desktop, hwnd, pid, point, rects=None, ref='U1'):
    g = desktop.gui
    rect = (rects if rects is not None else default_rects(False))['Source Code - '+ref]

    def gutter(target):
        if (not g.owned(g.GetForegroundWindow()) or g.GetWindowText(hwnd) != 'CM3\\Source Code - '+ref
                or g.GetClassName(hwnd) != 'QTool' or list(g.GetWindowRect(hwnd)) != rect):
            raise EvidenceMissing(f'断点栏不在当前 {ref} 源码窗口')

    guarded_click(desktop, hwnd, pid, point, gutter)


def _stop(desktop, hwnd, pid, out, report, command):
    gui = desktop.gui
    stop = report['stop'] = dict(action='skipped', issued=False)
    if not gui.owned(hwnd) or not gui.IsWindowEnabled(hwnd):
        raise EvidenceMissing('未确认停止仿真前的主窗口归属和状态')
    item = menu_item(_menu(gui, hwnd, command['path'][0]), command['path'], command['command'])
    gui.PostMessage(hwnd, desktop.con.WM_COMMAND, item['command'], 0)
    stop.update(action='menu', item=item, issued=True, hostNs=time.monotonic_ns())
    # A first empty tool list can precede completion of debugger teardown.
    # Require the main window to remain alone and enabled before closing it.
    deadline = time.monotonic() + 5
    ready = None
    while True:
        time.sleep(.25)
        visible = [w for w in _windows(desktop, pid) if not w['root']]
        now = time.monotonic()
        if len(visible) == 1 and visible[0]['hwnd'] == hwnd and gui.IsWindowEnabled(hwnd):
            ready = ready or now
            if now - ready >= 1.5:
                break
        else:
            ready = None
        if now >= deadline:
            ready = None
            break
    save(out/'after-stop.json', visible)
    stop.update(mainEnabled=bool(gui.IsWindowEnabled(hwnd)), titles=[w['title'] for w in visible])
    if ready is None:
        raise EvidenceMissing('停止后调试窗口未稳定退出')


def collect(project, out, report, *, dual, bp=None, control=False, manual_seconds=0, profiles=None):
    from PIL import Image
    from .desktop import Desktop
    from .desktop_windows import capture, capture_time

    if os.name != 'nt' or not os.environ.get('PROTEUS_HOME'):
        raise OSError('实采需要 Windows 交互桌面及 PROTEUS_HOME')
    exe = Path(os.environ['PROTEUS_HOME'])/'BIN/PDS.EXE'
    desktop = Desktop(exe)
    g, api, c = desktop.gui, desktop.api, desktop.con
    version = api.GetFileVersionInfo(str(exe), '\\')
    report['pds'] = dict(sha256=digest(exe), version=[n for k in ('FileVersionMS', 'FileVersionLS')
                                                     for n in divmod(version[k] & 0xffffffff, 65536)])
    pds = report['pds']
    pds.update(display.measure())
    possible = calibration.candidates(pds, calibration.load() if profiles is None else profiles)
    report.update(frames=[], opened=[], warnings=[], actions=[])
    entry = bp and bp['start'] == 'entry'
    with desktop.open(project) as (h, pid):
        report.update(pid=pid, title=g.GetWindowText(h), stage='desktop')
        g.ShowWindow(h, c.SW_MAXIMIZE)
        size = list(g.ClientToScreen(h, g.GetClientRect(h)[2:]))
        profile = calibration.select(dict(pds, frame=size), possible, project.stem, report['title'])
        layout = calibration.layout(profile, dual, bp)
        rects = layout['rects']
        target = bp.get('node', 'U1') if bp else layout.get('breakpointNode')

        def arrange():
            _arrange(desktop, pid, dual, rects, target)
        debug = profile['stop']['path'][0]
        pds['language'] = profile['pds']['language']
        report['calibration'] = calibration.summary(profile)
        measurements = {}
        if report['command'] == 'watch':
            report.update(version=4, frame=size)
        # This collector sends run/pause by keyboard. Only the measured stop ID is a control message.
        g.commands = {profile['stop']['command']: 'stop'}

        def owned():
            if not g.owned(h) or not g.IsWindowEnabled(h) or not g.owned(g.GetForegroundWindow()):
                raise EvidenceMissing('本轮 PDS 失去前台、主窗口归属变化或存在模态对话框')
            if any(api.GetAsyncKeyState(k) & 0x8000 for k in (c.VK_SHIFT, c.VK_CONTROL, c.VK_MENU)):
                raise EvidenceMissing('检测到按下的修饰键')

        def mark(action):
            report['actions'].append(dict(action=action, hostNs=time.monotonic_ns()))
            desktop.journal.mark('dispatch', operation=action, target=h)

        def key(action, code, modifier=None):
            owned()
            mark(action)
            if modifier:
                api.keybd_event(modifier, 0, 0, 0)
            try:
                api.keybd_event(code, 0, 0, 0)
                api.keybd_event(code, 0, c.KEYEVENTF_KEYUP, 0)
            finally:
                if modifier:
                    api.keybd_event(modifier, 0, c.KEYEVENTF_KEYUP, 0)

        def snapshot(name):
            owned()
            state = display.observe(g, h, pid, pds, size)
            rows = _windows(desktop, pid)
            save(out/f'{name}.json', rows)
            report['frames'].append(dict(name=name, hostNs=time.monotonic_ns(),
                                         titles=[w['title'] for w in rows if not w['root']]))
            capture(h, pid, out/f'{name}.png')
            capture_time(h, out/f'{name}-time.png')
            if state != display.observe(g, h, pid, pds, size):
                raise EvidenceMissing('取图期间屏幕或主窗状态发生变化')
            measurements[name] = state
            save(out/'display.json', measurements)
            with Image.open(out/f'{name}.png') as frame:
                if list(frame.size) != profile['frame'] or [api.GetSystemMetrics(i) for i in (0, 1)] != pds['screen']:
                    raise EvidenceMissing('画面尺寸未校准')
                return frame.convert('RGB'), [w for w in rows if not w['root']]

        g.SetWindowPos(h, c.HWND_TOPMOST, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE)
        if list(g.ClientToScreen(h, g.GetClientRect(h)[2:])) != profile['frame'] or digest(exe) != pds['sha256']:
            raise EvidenceMissing('PDS 文件或最大化主窗口尺寸与校准不符')
        display.observe(g, h, pid, pds, size)
        activate(desktop, h, pid)
        time.sleep(.7)
        try:
            if entry:
                key('Ctrl+F12', c.VK_F12, c.VK_CONTROL)
                time.sleep(1.8)
            else:
                key('F12', c.VK_F12)
                time.sleep(1.8)
                snapshot('running')
                key('Pause', c.VK_PAUSE)
            time.sleep(.85)
            snapshot('pause')
            if not control:
                arrange()
                key('Alt+D', ord('D'), c.VK_MENU)
                time.sleep(.4)
                snapshot('debug-open')
            menu = _menu(g, h, debug)
            save(out/'debug-menu.json', menu)
            report['menuCount'] = len(menu)
            if not control:
                key('Escape', c.VK_ESCAPE)
                time.sleep(.25)
                for pane in layout['panes']:
                    path, cmd = pane['path'], pane['command']
                    owned()
                    if menu_item(menu, path, cmd) != menu_item(_menu(g, h, debug), path, cmd):
                        raise EvidenceMissing('操作前调试菜单已变化')
                    g.PostMessage(h, c.WM_COMMAND, cmd, 0)
                    time.sleep(.45)
                    report['opened'].append(path)
                    arrange()
                    snapshot(f'pane-{len(report["opened"])}')
                arrange()
            time.sleep(.35 + manual_seconds)
            snapshot('read-1')
            time.sleep(.8)
            frame, windows = snapshot('read-2')
            if bp:
                hwnd, point = source_row(frame, windows, bp, False, rects=rects)
                owned()
                mark('gutter')
                _click_gutter(desktop, hwnd, pid, point, rects, target)
                time.sleep(.4)
                frame, windows = snapshot('breakpoint')
                source_row(frame, windows, bp, True, rects=rects)
                key('F12', c.VK_F12)
                time.sleep(1.4)
                frame, windows = snapshot('resumed')
                if not any(w['cls'] == 'QTool' for w in windows):
                    clock_us(frame.crop(profile['bar']))
                    key('Pause', c.VK_PAUSE)
                    time.sleep(.85)
                    arrange()
                    snapshot('stopped')
                else:
                    arrange()
                    snapshot('auto-1')
                    time.sleep(.8)
                    snapshot('auto-2')
        finally:
            # Preserve the original acquisition fault if stopping fails as well.
            try:
                _stop(desktop, h, pid, out, report, profile['stop'])
            except Exception as exc:
                report['warnings'].append(f'停止仿真失败 {exc}')
        if report['warnings']:
            raise EvidenceMissing(report['warnings'][0])
