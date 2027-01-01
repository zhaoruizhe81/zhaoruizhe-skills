"""Collect screen evidence from a private project copy on Windows."""
from contextlib import contextmanager
from contextlib import suppress
import shutil
import subprocess
import sys
import time

from .evidence_io import EvidenceMissing, digest
from .runtime import ensure_bundled_core
from .native_pixels import clock_us, terminal_text
from .desktop_windows import capture


@contextmanager
def recording(hwnd, folder, trace, enabled):
    if not enabled:
        yield
        return
    if shutil.disk_usage(folder).free < 20*1024**3:
        raise EvidenceMissing('录屏前磁盘空间不足 20 GiB')
    path = folder/'run.mp4'
    with (folder/'ffmpeg.log').open('xb') as log:
        rec = subprocess.Popen(['ffmpeg', '-loglevel','error','-n','-f','gdigrab','-framerate','10',
                                '-i',f'hwnd={hwnd}','-an','-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2',
                                '-t','120','-fs','60M','-vcodec','libx264',
                                '-threads','2','-preset','veryfast','-pix_fmt','yuv420p',str(path)],
                               stdin=subprocess.PIPE, stderr=log)
        try:
            time.sleep(.4)
            yield
        finally:
            early = rec.poll() is not None
            try:
                rec.communicate(b'q',timeout=8)
            except subprocess.TimeoutExpired:
                rec.kill()
                rec.wait(timeout=5)
                raise EvidenceMissing('录屏超时') from None
            if early or rec.returncode or not path.exists() or path.stat().st_size < 1024:
                raise EvidenceMissing('录屏中断，见 ffmpeg.log')
            trace['video'] = digest(path)


def collect(project, plan, trace, video):
    if sys.platform != 'win32':
        raise EvidenceMissing('实采需要 Windows 交互桌面，复判请指定 --replay')
    from .desktop import Desktop
    from PIL import Image
    ensure_bundled_core()
    from core.driver import ProteusDriver

    desk = Desktop(ProteusDriver().pds_exe)
    with desk.open(project, kind='native') as (hwnd, pid):
        trace.update(pid=pid, journal=desk.journal.path.name)
        _sample(desk, hwnd, pid, project.parent, plan, trace, video)

    # Decode after releasing the mouse so it cannot delay subsequent steps.
    for i, raw in enumerate(trace['samples']):
        if 'uartImage' in raw:
            text = project.parent / f'uart-{i:02}.txt'
            with Image.open(project.parent / f'uart-{i:02}.png') as image:
                text.write_text(terminal_text(image), encoding='utf-8')
            raw['uartText'] = digest(text)


def _visible(gui, hwnd, points):
    gui.checked(hwnd)
    for point in points:
        child = gui.WindowFromPoint(point)
        if not gui.owned(child) or not (child == hwnd or gui.IsChild(hwnd, child)):
            raise EvidenceMissing(f'SESSION.OBSTRUCTED 本轮主窗口在 {point} 被遮挡')


def _status_bar(gui, hwnd, w, h, grab):
    right = min(w, 820)
    points = [(x, h-12) for x in range(8, right, 32)]
    _visible(gui, hwnd, points)
    bar = grab((0, h-32, right, h))
    _visible(gui, hwnd, points)
    return bar


def _white_canvas(image, points):
    # Test the surrounding drawing, never the expected colour of a particular pin.
    return bool(points) and all(
        image.crop((max(0, x-24), max(0, y-24), min(image.width, x+25), min(image.height, y+25)))
        .convert('RGB').getextrema() == ((255, 255),) * 3 for x, y in points)


def _timed_image(path, grab, trace, log, earliest, latest, deadline, probes=()):
    """K1 hover text can replace the clock between reading the bar and grabbing the frame."""
    from PIL import Image

    for attempt in range(4):
        grab(path)
        with Image.open(path) as frame:
            if _white_canvas(frame, probes):
                log.mark('blankFrame', image=path.name, sha256=digest(path))
                raise EvidenceMissing('SESSION.STREAM_GAP 探点周围画布空白')
            try:
                now = clock_us(frame)
            except EvidenceMissing as exc:
                reason = str(exc)
            else:
                if not earliest <= now <= latest:
                    raise EvidenceMissing(f'SESSION.STREAM_GAP {path.name} 时钟倒退或超出原时间窗 {now} µs')
                return now
        # Keep every unclocked image. Only the read is repeated, never a mouse event.
        rejected = path.with_name(f'{path.stem}-unclocked-{attempt}.png')
        path.rename(rejected)
        record = dict(image=rejected.name, sha256=digest(rejected), reason=reason)
        trace.setdefault('unclocked', []).append(record)
        log.mark('unclocked', **record)
        if attempt == 3 or time.monotonic() >= deadline:
            raise EvidenceMissing(f'SESSION.STREAM_GAP {path.name} 时钟持续不可读，{reason}')
        time.sleep(.02)


def _sample(desk, hwnd, pid, folder, plan, trace, video):
    from PIL import ImageGrab
    from core.driver import CMD_RUN_SIM, CMD_STOP_SIM
    from .desktop_activation import activate

    gui, c, api, log = desk.gui, desk.con, desk.api, desk.journal
    pressed = False
    cursor = api.GetCursorPos()
    last_point = None

    def target(point):
        child = gui.WindowFromPoint(point)
        if (not gui.owned(hwnd) or not gui.owned(gui.GetForegroundWindow()) or not gui.owned(child) or not gui.IsChild(hwnd, child)
                or gui.GetClassName(child) != 'LX_APPLN_OwnDC'):
            raise EvidenceMissing('操作位置不在本次工程画布中')

    def terminal(i, raw):
        matches = []
        def find(h, _):
            if gui.owned(h) and gui.IsWindowVisible(h) and 'virtual terminal' in gui.GetWindowText(h).lower():
                matches.append(h)
        gui.EnumWindows(find,None)
        if len(matches) != 1:
            raise EvidenceMissing('需要一个打开的 Virtual Terminal')
        window, = matches
        gui.SetWindowPos(window, c.HWND_TOPMOST, w-460, 112, 450, 250, c.SWP_NOACTIVATE)
        time.sleep(.08)
        path = folder/f'uart-{i:02}.png'
        capture(gui.checked(window), pid, path)
        raw['uartImage'] = digest(path)

    try:
        gui.ShowWindow(hwnd, c.SW_MAXIMIZE)
        gui.SetWindowPos(hwnd,c.HWND_TOPMOST,0,0,0,0,3)
        activate(desk, hwnd, pid)
        time.sleep(1)
        w, h = gui.ClientToScreen(hwnd,gui.GetClientRect(hwnd)[2:])
        if [w,h] != plan['size']:
            raise EvidenceMissing(f'窗口尺寸为 {[w,h]}，请重新标定')
        probes = [tuple(p) for p in plan['probes'].values()]
        ready_by = time.monotonic() + 3
        attempts = 0
        while probes:
            _visible(gui, hwnd, probes)
            if not _white_canvas(ImageGrab.grab((0, 0, w, h)), probes):
                break
            attempts += 1
            if time.monotonic() >= ready_by:
                raise EvidenceMissing('SESSION.FIRST_FRAME 启动前探点周围画布持续空白')
            time.sleep(.1)
        log.mark('canvas', probes=len(probes), blankFrames=attempts)

        def full_frame(path):
            _visible(gui, hwnd, probes)
            capture(gui.checked(hwnd), pid, path)
            _visible(gui, hwnd, probes)

        def bar_frame(path):
            _status_bar(gui, hwnd, w, h, ImageGrab.grab).save(path)

        with recording(gui.checked(hwnd), folder, trace, video):
            if gui.GetForegroundWindow() != hwnd:
                raise EvidenceMissing('SESSION.FOREGROUND 启动前主窗口丢失前台')
            gui.PostMessage(hwnd,c.WM_COMMAND,CMD_RUN_SIM,0)
            deadline = time.monotonic()+110
            readable_until = time.monotonic()+12
            for i,step in enumerate(plan['steps']):
                op = next((k for k in ('click','press','release') if k in step),None)
                if op:
                    point = tuple(step[op])
                    target(point)
                    if not pressed and api.GetAsyncKeyState(c.VK_LBUTTON) & 0x8000:
                        raise EvidenceMissing('鼠标正在使用')
                    api.SetCursorPos(point)
                    last_point = point
                while True:
                    if desk.proc.poll() is not None:
                        raise EvidenceMissing('SESSION.EXIT 仿真提前退出')
                    if not gui.IsWindowEnabled(gui.checked(hwnd)):
                        raise EvidenceMissing('SESSION.DIALOG 仿真主窗口被禁用')
                    if time.monotonic() >= deadline:
                        raise EvidenceMissing('SESSION.TIMEOUT 仿真时间未到达目标')
                    time.sleep(.04)
                    bar = _status_bar(gui, hwnd, w, h, ImageGrab.grab)
                    try:
                        now = clock_us(bar)
                    except EvidenceMissing:
                        if time.monotonic() > readable_until:
                            code = 'FIRST_FRAME' if log.ps is None else 'STREAM_GAP'
                            raise EvidenceMissing(f'SESSION.{code} 仿真时钟无法判读')
                        continue
                    log.callback(now * 10**6, 'status-bar')
                    readable_until = time.monotonic()+5
                    if now >= step['atMs']*1000:
                        break
                path = folder/f'frame-{i:02}.png'
                latest = (step['atMs'] + plan['toleranceMs']) * 1000
                now = _timed_image(path, full_frame, trace, log, now, latest, deadline, probes)
                raw = dict(sha256=digest(path),atUs=now)
                log.callback(now * 10**6, path.name)
                log.mark('screenshot', image=path.name, sha256=raw['sha256'], requestedPs=step['atMs'] * 10**9,
                         sampledPs=log.ps, pausedPs=None)
                if op:
                    target(point)
                    if api.GetCursorPos()!=point or now > (step['atMs']+plan['toleranceMs'])*1000:
                        raise EvidenceMissing('鼠标位置变化或已错过操作时间窗')
                    log.side_effects = True
                    log.mark('dispatch', operation=op, step=i, point=point)
                    target(point)
                    if op != 'release':
                        api.mouse_event(c.MOUSEEVENTF_LEFTDOWN,0,0,0,0)
                        pressed = True
                    if op == 'click':
                        time.sleep(.1)
                    if op != 'press':
                        api.mouse_event(c.MOUSEEVENTF_LEFTUP,0,0,0,0)
                        pressed = False
                    raw['action'] = {op:step[op]}
                if 'uart' in step:
                    terminal(i,raw)
                if op or 'uart' in step:
                    after = folder/f'after-{i:02}.png'
                    end = _timed_image(after, bar_frame, trace, log, now, latest, deadline)
                    raw.update(afterUs=end, afterSha256=digest(after))
                trace['samples'].append(raw)
    except Exception:
        if gui.owned(hwnd):
            with suppress(Exception):
                failure = folder/'failure.png'
                capture(hwnd,pid,failure)
                trace['failureImage'] = digest(failure)
        raise
    finally:
        if pressed:
            api.mouse_event(c.MOUSEEVENTF_LEFTUP,0,0,0,0)
        if last_point and api.GetCursorPos()==last_point:
            api.SetCursorPos(cursor)
        if gui.owned(hwnd) and gui.running:
            gui.PostMessage(hwnd,c.WM_COMMAND,CMD_STOP_SIM,0)
            time.sleep(.6)
