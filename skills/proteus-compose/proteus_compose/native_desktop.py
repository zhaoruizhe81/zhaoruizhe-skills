"""Collect screen evidence from a private project copy on Windows."""
import shutil
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager, suppress
from hashlib import sha256

from .desktop_activation import _window, activate, check_startup, restore_canvas
from .desktop_windows import capture
from .evidence_io import EvidenceMissing, digest
from .native_pixels import clock_us, terminal_text
from .runtime import ensure_bundled_core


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
    from PIL import Image

    from .desktop import Desktop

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


def _bar_points(w, h):
    return [(x, h-12) for x in range(8, min(w, 820), 32)]


def _status_bar(gui, hwnd, w, h, grab):
    points = _bar_points(w, h)
    _visible(gui, hwnd, points)
    bar = grab((0, h-32, min(w, 820), h))
    _visible(gui, hwnd, points)
    return bar


def _patch(image, x, y):
    return image.crop((max(0, x-24), max(0, y-24), min(image.width, x+25), min(image.height, y+25))).convert('RGB')


def _white_canvas(image, points):
    # Test the surrounding drawing, never the expected colour of a particular pin.
    return bool(points) and all(_patch(image, x, y).getextrema() == ((255, 255),) * 3 for x, y in points)


def _canvas_geometry(desk, hwnd, pid, size, points, *, settling=False):
    gui = desk.gui
    check_startup(desk, hwnd, pid)
    rect = gui.GetWindowRect(hwnd)
    origin = gui.ClientToScreen(hwnd, (0, 0))
    corner = gui.ClientToScreen(hwnd, gui.GetClientRect(hwnd)[2:])
    show = gui.GetWindowPlacement(hwnd)[1]
    geometry = {'rect': rect, 'origin': origin, 'corner': corner, 'show': show}
    w, h = size
    if (show != desk.con.SW_MAXIMIZE or corner != (w, h) or origin[0] != 0 or not 0 <= origin[1] < h
            or rect[0] > 0 or rect[1] > 0 or rect[2] < w or rect[3] < h):
        return geometry  # The old window bounds may persist briefly after maximize.
    def obstructed(point, child):
        check_startup(desk, hwnd, pid)
        if not settling:
            raise EvidenceMissing(f'SESSION.OBSTRUCTED 启动位置 {point} 被窗口 {child} 遮挡')
        geometry.update(blockedPoint=point, covering=_window(desk, child))
        return geometry

    for point in _bar_points(w, h):
        child = gui.WindowFromPoint(point)
        if not gui.owned(child) or not (child == hwnd or gui.IsChild(hwnd, child)):
            return obstructed(point, child)
    canvas = None
    for point in points or [(w//2, h//2)]:
        child = gui.WindowFromPoint(point)
        if (not gui.owned(child) or not gui.IsChild(hwnd, child) or gui.GetClassName(child) != 'LX_APPLN_OwnDC'
                or (canvas is not None and child != canvas)):
            return obstructed(point, child)
        canvas = child
    geometry.update(canvas=canvas, canvasRect=gui.GetWindowRect(gui.checked(canvas)))
    check_startup(desk, hwnd, pid)
    return geometry


def _canvas_reading(desk, hwnd, pid, plan, grab, *, settling=False):
    probes = [tuple(p) for p in plan['probes'].values()]
    actions = [tuple(s[k]) for s in plan['steps'] for k in ('click', 'press', 'release') if k in s]
    points = list(dict.fromkeys(probes + actions))
    size = plan['size']
    before = _canvas_geometry(desk, hwnd, pid, size, points, settling=settling)
    if 'blockedPoint' in before:
        return {'state': 'obstructed', 'geometry': before}
    if 'canvas' not in before:
        return {'state': 'geometry', 'geometry': before}
    frame = grab((0, 0, *size))
    after = _canvas_geometry(desk, hwnd, pid, size, points)
    if before != after or list(frame.size) != size:
        return {'state': 'changing', 'geometry': before, 'after': after, 'imageSize': frame.size}
    fingerprint = sha256()
    if points:
        for x, y in points:
            fingerprint.update(_patch(frame, x, y).tobytes())
        # A visible button must not mask blank probe neighbourhoods.
        blank = _white_canvas(frame, probes or points)
    else:
        # A UART-only plan has no calibrated pin or control positions.
        drawing = frame.crop(before['canvasRect']).convert('RGB')
        fingerprint.update(drawing.tobytes())
        blank = drawing.getextrema() == ((255, 255),) * 3
    return {'state': 'blank' if blank else 'drawn', 'geometry': before, 'pixelsSha256': fingerprint.hexdigest()}


@contextmanager
def _ready_canvas(desk, hwnd, pid, plan, grab):
    """Settle before recording, then recheck after recorder startup, immediately before RUN."""
    start = time.monotonic()
    deadline = start + 8
    detail = {'probes': len(plan['probes']), 'blankFrames': 0, 'recoveries': 0, 'observations': [], 'ready': False}
    last = None
    settling = True
    try:
        for _ in range(50):
            if time.monotonic() >= deadline:
                break
            current = _canvas_reading(desk, hwnd, pid, plan, grab, settling=settling)
            # Z-order can lag activation/maximize. Only wait before the first grab of each layout.
            settling = current['state'] in ('geometry', 'obstructed') and settling
            now = time.monotonic()
            if current != last:
                since, count = now, 0
                last = current
                detail['observations'].append(dict(current, atMs=round((now-start)*1000)))
            count += 1
            detail['observations'][-1].update(frames=count, spanMs=round((now-since)*1000))
            blank = current['state'] == 'blank'
            detail['blankFrames'] += int(blank)
            if now >= deadline:
                break
            if count >= 4 and now - since >= 1:
                if current['state'] == 'drawn':
                    yield  # Recorder startup can change focus or delay the run.
                    final = _canvas_reading(desk, hwnd, pid, plan, grab)
                    if final != current or time.monotonic() >= deadline:
                        detail['final'] = final
                        raise EvidenceMissing('SESSION.FIRST_FRAME 启动前画布或几何变化，或等待超时')
                    detail['ready'] = True
                    return
                if blank and not detail['recoveries']:
                    detail['recoveries'] = 1
                    restore_canvas(desk, hwnd, pid, deadline)
                    last = None
                    settling = True
            time.sleep(min(.15, max(0, deadline - time.monotonic())))
        if last and last['state'] == 'obstructed':
            geometry = last['geometry']
            raise EvidenceMissing(f"SESSION.OBSTRUCTED 启动位置 {geometry['blockedPoint']} "
                                  f"被窗口 {geometry['covering']['hwnd']} 持续遮挡")
        reason = {'blank': '探点周围画布持续空白', 'geometry': '窗口尺寸或位置与标定不符'}.get(
            last and last['state'], '画布或窗口几何未稳定')
        raise EvidenceMissing(f'SESSION.FIRST_FRAME 启动前{reason}')
    except Exception as exc:
        detail['error'] = str(exc)
        raise
    finally:
        desk.journal.mark('canvas', **detail)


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
    from core.driver import CMD_RUN_SIM, CMD_STOP_SIM
    from PIL import ImageGrab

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
        check_startup(desk, hwnd, pid, foreground=False)
        gui.ShowWindow(hwnd, c.SW_MAXIMIZE)
        check_startup(desk, hwnd, pid, foreground=False)
        gui.SetWindowPos(hwnd,c.HWND_TOPMOST,0,0,0,0,3)
        activate(desk, hwnd, pid)
        w, h = plan['size']
        probes = [tuple(p) for p in plan['probes'].values()]

        def full_frame(path):
            _visible(gui, hwnd, probes)
            capture(gui.checked(hwnd), pid, path)
            _visible(gui, hwnd, probes)

        def bar_frame(path):
            _status_bar(gui, hwnd, w, h, ImageGrab.grab).save(path)

        with ExitStack() as stack:
            with _ready_canvas(desk, hwnd, pid, plan, ImageGrab.grab):
                stack.enter_context(recording(gui.checked(hwnd), folder, trace, video))
            check_startup(desk, hwnd, pid)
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
    except Exception as exc:
        if gui.owned(hwnd) and (gui.running or not str(exc).startswith('SESSION.OBSTRUCTED')):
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
