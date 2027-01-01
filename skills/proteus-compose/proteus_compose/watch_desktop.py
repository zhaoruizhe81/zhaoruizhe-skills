"""Run-control and CM3 pane capture on an owned Proteus desktop copy."""
import ctypes
import os
from pathlib import Path
import re
import time

from .desktop_activation import activate, guarded_click
from .engine import save
from .native import clock_us
from .pipeline import EvidenceMissing, digest
from .watch_pixels import source_row


def calibrated(pds):
    if (pds['version'] != [8, 17, 37159, 0] or pds['sha256'] !=
            '0c867df27ff9f472290ae7a0441650ce2b3608988e5f05884241e89b824e561e'):
        raise EvidenceMissing('该 PDS 版本或文件摘要未校准')


def _menu(gui, hwnd):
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
                if label != '调试':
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


def menu_item(menu, path, cmd):
    matches = [r for r in menu if r['path'] == path or r['command'] == cmd]
    if (len(matches) != 1 or matches[0]['path'] != path or matches[0]['command'] != cmd
            or matches[0]['flags'] & 11):
        raise EvidenceMissing(f'调试菜单缺少唯一可用项 {path}')
    return matches[0]


def panes(dual):
    for i in range(2 if dual else 1):
        for offset, title in ((0, '3. Registers'), (3, '6. RAM at 0x20000000')):
            yield ['调试', f'{3+i}. CM3', f'{title} - U{i+1}'], 644+38*i+offset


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


def _arrange(desktop, pid, dual):
    g, c = desktop.gui, desktop.con
    windows = _windows(desktop, pid)
    if dual:
        windows.sort(key=lambda w: 'Source Code' not in w['title'])
    for w in windows:
        if w['root'] or w['cls'] != 'QTool':
            continue
        for i in range(2 if dual else 1):
            x = 40 if i == 0 else 930
            rects = {'Variables': (x,112,870,275), 'Source Code': (x,405,870,535),
                     'Registers': (x,390,850,200) if dual else (930,108,850,470),
                     'RAM at 0x20000000': (x if dual else 930,595,850,340)}
            for name, rect in rects.items():
                if w['title'] == f'CM3\\{name} - U{i+1}':
                    g.SetWindowPos(w['hwnd'], c.HWND_TOPMOST, *rect, c.SWP_NOACTIVATE)
    time.sleep(.25)


def _click_gutter(desktop, hwnd, pid, point):
    g = desktop.gui

    def gutter(target):
        if (not g.owned(g.GetForegroundWindow()) or g.GetWindowText(hwnd) != 'CM3\\Source Code - U1'
                or g.GetClassName(hwnd) != 'QTool' or list(g.GetWindowRect(hwnd)) != [40,405,910,940]):
            raise EvidenceMissing('断点栏不在当前 U1 源码窗口')

    guarded_click(desktop, hwnd, pid, point, gutter)


def _stop(desktop, hwnd, pid, out, report):
    gui = desktop.gui
    stop = report['stop'] = dict(action='skipped', issued=False)
    if not gui.owned(hwnd) or not gui.IsWindowEnabled(hwnd):
        raise EvidenceMissing('未确认停止仿真前的主窗口归属和状态')
    item = menu_item(_menu(gui, hwnd), ['调试', '停止仿真'], 582)
    gui.PostMessage(hwnd, desktop.con.WM_COMMAND, item['command'], 0)
    stop.update(action='menu', item=item, issued=True, hostNs=time.monotonic_ns())
    time.sleep(.7)
    visible = [w for w in _windows(desktop, pid) if not w['root']]
    save(out/'after-stop.json', visible)
    stop.update(mainEnabled=bool(gui.IsWindowEnabled(hwnd)), titles=[w['title'] for w in visible])


def collect(project, out, report, *, dual, bp=None, control=False, manual_seconds=0):
    from PIL import Image
    from .desktop import Desktop
    from .verify import capture, capture_time

    if os.name != 'nt' or not os.environ.get('PROTEUS_HOME'):
        raise OSError('实采需要 Windows 交互桌面及 PROTEUS_HOME')
    exe = Path(os.environ['PROTEUS_HOME'])/'BIN/PDS.EXE'
    desktop = Desktop(exe)
    g, api, c = desktop.gui, desktop.api, desktop.con
    version = api.GetFileVersionInfo(str(exe), '\\')
    report['pds'] = dict(sha256=digest(exe), version=[n for k in ('FileVersionMS', 'FileVersionLS')
                                                     for n in divmod(version[k] & 0xffffffff, 65536)])
    calibrated(report['pds'])
    if api.GetSystemMetrics(0) != 1920 or api.GetSystemMetrics(1) < 1032:
        raise EvidenceMissing('桌面尺寸未校准，需要 1920×1032 主窗口')
    report.update(frames=[], opened=[], warnings=[], actions=[])
    entry = bp and bp['start'] == 'entry'
    with desktop.open(project) as (h, pid):
        report.update(pid=pid, title=g.GetWindowText(h), stage='desktop')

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
            rows = _windows(desktop, pid)
            save(out/f'{name}.json', rows)
            report['frames'].append(dict(name=name, hostNs=time.monotonic_ns(),
                                         titles=[w['title'] for w in rows if not w['root']]))
            capture(h, pid, out/f'{name}.png')
            capture_time(h, out/f'{name}-time.png')
            with Image.open(out/f'{name}.png') as frame:
                if frame.size != (1920, 1032):
                    raise EvidenceMissing('画面尺寸未校准')
                return frame.convert('RGB'), [w for w in rows if not w['root']]

        g.ShowWindow(h, c.SW_MAXIMIZE)
        g.SetWindowPos(h, c.HWND_TOPMOST, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE)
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
                _arrange(desktop, pid, dual)
                key('Alt+D', ord('D'), c.VK_MENU)
                time.sleep(.4)
                snapshot('debug-open')
            menu = _menu(g, h)
            save(out/'debug-menu.json', menu)
            report['menuCount'] = len(menu)
            if not control:
                key('Escape', c.VK_ESCAPE)
                time.sleep(.25)
                for path, cmd in panes(dual):
                    owned()
                    if menu_item(menu, path, cmd) != menu_item(_menu(g, h), path, cmd):
                        raise EvidenceMissing('操作前调试菜单已变化')
                    g.PostMessage(h, c.WM_COMMAND, cmd, 0)
                    time.sleep(.45)
                    report['opened'].append(path)
                    _arrange(desktop, pid, dual)
                    snapshot(f'pane-{len(report["opened"])}')
                _arrange(desktop, pid, dual)
            time.sleep(.35 + manual_seconds)
            snapshot('read-1')
            time.sleep(.8)
            frame, windows = snapshot('read-2')
            if bp:
                hwnd, point = source_row(frame, windows, bp, False)
                owned()
                mark('gutter')
                _click_gutter(desktop, hwnd, pid, point)
                time.sleep(.4)
                frame, windows = snapshot('breakpoint')
                source_row(frame, windows, bp, True)
                key('F12', c.VK_F12)
                time.sleep(1.4)
                frame, windows = snapshot('resumed')
                if not any(w['cls'] == 'QTool' for w in windows):
                    clock_us(frame)
                    key('Pause', c.VK_PAUSE)
                    time.sleep(.85)
                    _arrange(desktop, pid, False)
                    snapshot('stopped')
                else:
                    _arrange(desktop, pid, False)
                    snapshot('auto-1')
                    time.sleep(.8)
                    snapshot('auto-2')
        finally:
            # Preserve the original acquisition fault if stopping fails as well.
            try:
                _stop(desktop, h, pid, out, report)
            except Exception as exc:
                report['warnings'].append(f'停止仿真失败 {exc}')
        if report['warnings']:
            raise EvidenceMissing(report['warnings'][0])
