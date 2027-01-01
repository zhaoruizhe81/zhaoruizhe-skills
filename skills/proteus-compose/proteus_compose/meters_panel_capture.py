"""Capture DLA pages on a new standalone project copy, in a single owned desktop session."""

import shutil
import time

from .backend_registry import desktop_path
from .desktop import Desktop
from .desktop_windows import capture_time
from .evidence_io import EvidenceMissing, digest, dump
from .meters_panel_pixels import _scale, _thumb
from .meters_pixels import _visible, analyser_panel
from .validation import require


def _file(path):
    return {'file': path.name, 'sha256': digest(path)}


def _window(desk, pid):
    found = []

    def visit(hwnd, _):
        if (desk.owner(hwnd) == pid and desk.gui.IsWindowVisible(hwnd) and
                desk.gui.GetWindowText(hwnd) == 'VSM Logic Analyser'):
            found.append(hwnd)
    desk.gui.EnumWindows(visit, None)
    _visible(len(found) == 1, f'本进程可见分析仪窗口数 {len(found)}，需要唯一窗口')
    return found[0]


def _print(gui, hwnd):
    import ctypes

    import win32ui
    from PIL import Image

    handle = gui.GetWindowDC(hwnd)
    src = win32ui.CreateDCFromHandle(handle)
    dst = src.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    try:
        bitmap.CreateCompatibleBitmap(src, 1214, 903)
        dst.SelectObject(bitmap)
        _visible(ctypes.windll.user32.PrintWindow(hwnd, dst.GetSafeHdc(), 2), 'PrintWindow 未返回位图')
        return Image.frombytes('RGB', (1214, 903), bitmap.GetBitmapBits(True), 'raw', 'BGRX')
    finally:
        dst.DeleteDC()
        src.DeleteDC()
        gui.ReleaseDC(hwnd, handle)
        gui.DeleteObject(bitmap.GetHandle())


class Panel:
    def __init__(self, desk, folder, trace):
        self.desk, self.folder, self.trace = desk, folder, trace
        self.main, self.pid = trace['hwnd'], trace['pid']
        deadline = time.monotonic() + 8
        while True:
            try:
                self.hwnd = _window(desk, self.pid)
                break
            except EvidenceMissing:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.15)
        time.sleep(.5)
        self.rect = desk.gui.GetWindowRect(self.hwnd)
        left, top, right, bottom = self.rect
        _visible((right - left, bottom - top) == (1214, 903), '分析仪窗口尺寸未标定')
        trace.update(rect=list(self.rect), popup=self.hwnd, images=[])

    def shot(self, label):
        g = self.desk.gui
        require(_window(self.desk, self.pid) == self.hwnd and g.GetWindowRect(self.hwnd) == self.rect, '面板发生变化')
        image = _print(g, self.hwnd)
        require(_window(self.desk, self.pid) == self.hwnd and g.GetWindowRect(self.hwnd) == self.rect, '取图期间面板变化')
        path = self.folder / f'logic-{label}.png'
        image.save(path)
        self.trace['images'].append(dict(hwnd=self.hwnd, pid=self.pid, title='VSM Logic Analyser', method='PrintWindow',
                                         atNs=time.monotonic_ns(), **_file(path)))
        return image

    def activate_caption(self):
        desk, hwnd, rect = self.desk, self.hwnd, self.rect
        gui, c, api = desk.gui, desk.con, desk.api
        if gui.GetForegroundWindow() in (self.main, hwnd):
            return
        point = rect[0] + 1080, rect[1] + 13

        def verify():
            if (not gui.owned(hwnd) or not gui.IsWindowEnabled(hwnd) or gui.GetWindowRect(hwnd) != rect
                    or _window(desk, self.pid) != hwnd or gui.WindowFromPoint(point) != hwnd):
                raise EvidenceMissing('SESSION.OBSTRUCTED 面板右侧标题栏未命中')
            ok, part = gui.SendMessageTimeout(hwnd, c.WM_NCHITTEST, 0, (point[0] & 65535) | ((point[1] & 65535) << 16),
                                              c.SMTO_ABORTIFHUNG, 1000)
            _visible(ok and part == c.HTCAPTION, 'SESSION.FOREGROUND 当前点不在面板标题栏')
            self.idle()
            _visible(gui.WindowFromPoint(point) == hwnd and gui.owned(hwnd), 'SESSION.OBSTRUCTED 标题栏已遮挡')

        # The previous cursor position may belong to another application. Leave it on the caption.
        verify()
        api.SetCursorPos(point)
        time.sleep(.1)
        verify()
        _visible(api.GetCursorPos() == point, 'SESSION.FOREGROUND 点击前光标位置变化')
        self._click()
        time.sleep(.3)
        foreground = gui.GetForegroundWindow()
        desk.journal.mark('activate', target=hwnd, method='panelCaption', point=point,
                          foreground=foreground, verified=foreground == hwnd)
        _visible(foreground == hwnd, 'SESSION.FOREGROUND 点击自有标题栏后面板仍未取得前台')

    def idle(self):
        c, api = self.desk.con, self.desk.api
        if any(api.GetAsyncKeyState(k) & 0x8000 for k in (c.VK_SHIFT, c.VK_CONTROL, c.VK_MENU,
                                                        c.VK_LBUTTON, c.VK_RBUTTON)):
            raise EvidenceMissing('SESSION.FOREGROUND 检测到鼠标或修饰键正被使用')

    def move(self, x, y, *, activate=False):
        desk, rect, popup = self.desk, self.rect, self.hwnd
        g, api, c = desk.gui, desk.api, desk.con
        point = rect[0] + x, rect[1] + y
        for attempt in range(3):
            target = g.WindowFromPoint(point)
            root = g.GetAncestor(target, c.GA_ROOT) if target else None
            foreground = g.GetForegroundWindow()
            if (foreground == popup and root == popup and desk.owner(target) == self.pid and g.owned(popup)
                    and g.IsWindowEnabled(popup) and g.GetWindowRect(popup) == rect):
                break
            self.trace.setdefault('focus', []).append({'point': list(point), 'foreground': foreground, 'root': root,
                                                           'owner': desk.owner(target), 'rect': list(g.GetWindowRect(popup))})
            if not (activate and attempt < 2 and foreground == self.main and root in (self.main, popup) and
                    desk.owner(target) == self.pid and desk.owner(self.main) == self.pid and g.GetWindowRect(popup) == rect):
                raise EvidenceMissing('面板失焦或遮挡，见 focus')
            g.SetForegroundWindow(popup)
            time.sleep(.15 + attempt * .25)
        api.SetCursorPos(point)
        time.sleep(.035)
        if (api.GetCursorPos() != point or g.GetForegroundWindow() != popup or g.WindowFromPoint(point) != target
                or desk.owner(target) != self.pid or g.GetWindowRect(popup) != rect):
            raise EvidenceMissing('光标或目标变化')
        return point, target

    def press(self, op, x, y, end=None):
        api, c = self.desk.api, self.desk.con
        point, target = self.move(x, y, activate=True)
        self.idle()
        self.desk.journal.side_effects = True
        self.desk.journal.mark('dispatch', operation=op, target=self.hwnd, point=[x, y], end=end)
        g = self.desk.gui
        if (api.GetCursorPos() != point or g.GetForegroundWindow() != self.hwnd or not g.owned(target)
                or g.GetWindowRect(self.hwnd) != self.rect or g.WindowFromPoint(point) != target
                or g.GetAncestor(target, c.GA_ROOT) != self.hwnd):
            raise EvidenceMissing('SESSION.OBSTRUCTED 按下前目标发生变化')
        self._click(x, y, end)
        time.sleep(.12)

    def _click(self, x=None, y=None, end=None):
        api, c = self.desk.api, self.desk.con
        api.mouse_event(c.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        try:
            time.sleep(.05 if x is None else .08)
            if end is not None:
                for step in range(1, 13):
                    self.move(x + round((end - x) * step / 12), y)
        finally:
            api.mouse_event(c.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)

    def view(self, label):
        self.move(1110, 450, activate=True)
        time.sleep(.25)
        image = self.shot(label)
        for x in (257, 617, 977):
            self.move(x, 430)
            time.sleep(.2)
            self.shot(f'{label}-{x}')
        return image

    def clock(self, name):
        path = self.folder / name
        capture_time(self.desk.gui.checked(self.main), path)
        self.trace['clocks'].append(_file(path))

    def run(self, count, wait, slider, pan, *, probe=False):
        from core.driver import CMD_PAUSE_SIM, CMD_RUN_SIM
        g, c = self.desk.gui, self.desk.con
        mode, initial = _scale(self.shot('before'), 'any')
        _visible(initial['captureButton'] == 'unlit', '首次 Capture 未熄灭')
        self.activate_caption()
        if slider is not None:
            self.press('slider', 23, 78, slider)
            setting = self.shot('slider')
            if not probe:
                mode, _ = _scale(setting, None)
        for i in range(count):
            if i:
                g.PostMessage(self.main, c.WM_COMMAND, CMD_RUN_SIM, 0)
                time.sleep(.8)
            self.move(1184, 247, activate=True)
            time.sleep(.25)
            ready = self.shot(f'{i}-ready')
            panel = analyser_panel(ready) if probe else _scale(ready, mode)[1]
            _visible(panel['captureButton'] == 'unlit' and (i or panel['traceArea'] == 'emptyGrid'), 'Capture 未就绪')
            self.press('capture', 1184, 247)
            self.shot(f'{i}-armed')
            time.sleep(1)
            self.shot(f'{i}-running')
            time.sleep(wait - 1)
            g.PostMessage(self.main, c.WM_COMMAND, CMD_PAUSE_SIM, 0)
            time.sleep(.65)
            self.clock(f'time-{i}.png')
            image = self.view(f'{i}-home')
            if not i and pan:
                for label, x in [('zero', 473), ('left', 210), ('right', 1020)]:
                    self.press(label, sum(_thumb(image)) // 2, 880, x)
                    image = self.view(f'{i}-{label}')
            self.move(1110, 450)
            time.sleep(.25)
            self.shot(f'{i}-end')
            self.clock(f'after-{i}.png')


def capture(project, out, pds, plan, wiring=None, *, slider=None):
    desk = Desktop(desktop_path(pds))
    from core.driver import CMD_RUN_SIM, CMD_STOP_SIM

    folder = out.resolve()
    require(project.suffix.lower() == '.pdsprj' and not out.is_symlink(), '需要独立工程与新目录')
    folder.mkdir(parents=True, exist_ok=False)
    copy = folder / project.name
    shutil.copyfile(project, copy)
    trace = {'schemaVersion': 1, 'project': _file(copy), 'clocks': [], 'complete': False}
    try:
        require(digest(project) == trace['project']['sha256'], '副本摘要不符')
        with desk.open(copy) as (hwnd, pid):
            trace.update(hwnd=hwnd, pid=pid)
            desk.gui.ShowWindow(hwnd, desk.con.SW_MAXIMIZE)
            time.sleep(.45)
            sdf = copy.with_suffix('.SDF')
            desk.export(hwnd, pid, sdf)
            trace['sdf'] = _file(sdf)
            if wiring is not None:
                wiring(sdf, copy, plan)
                slider = 145 if 'trigger' in plan else None
            try:
                desk.gui.PostMessage(hwnd, desk.con.WM_COMMAND, CMD_RUN_SIM, 0)
                try:
                    panel = Panel(desk, folder, trace)
                except EvidenceMissing:
                    if wiring is None:
                        from .desktop_windows import capture as capture_main
                        capture_main(hwnd, pid, folder / 'no-panel.png')
                    raise
                pan = plan.get('buffer') or 'trigger' in plan
                panel.run(plan['count'], plan.get('wait', 30), slider, pan, probe=wiring is None)
            finally:
                if desk.gui.owned(hwnd):
                    desk.gui.PostMessage(hwnd, desk.con.WM_COMMAND, CMD_STOP_SIM, 0)
                    time.sleep(.7)
        trace['journal'] = _file(desk.journal.path)
        require(digest(project) == digest(copy) == trace['project']['sha256'], '原件或副本变化')
        trace['complete'] = True
    finally:
        dump(folder / 'panel.json', trace)
