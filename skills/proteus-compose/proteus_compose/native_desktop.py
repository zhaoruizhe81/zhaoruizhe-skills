"""Collect screen evidence from a private project copy on Windows."""
from contextlib import contextmanager
from contextlib import suppress
import shutil
import subprocess
import sys
import time

from .native import clock_us, terminal_text
from .pipeline import EvidenceMissing, ROOT, digest
from .verify import capture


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
    import win32api as api
    import win32con as c
    import win32gui as gui
    import win32process
    from PIL import Image, ImageGrab
    sys.path.insert(0, str(ROOT/'vendor/proteus-auto'))
    from core.driver import ProteusDriver, CMD_RUN_SIM, CMD_STOP_SIM

    folder = project.parent
    driver = ProteusDriver()
    proc = subprocess.Popen([str(driver.pds_exe),str(project)], cwd=folder)
    trace['pid'] = proc.pid
    hwnd = None
    pressed = False
    cursor = api.GetCursorPos()
    last_point = None

    def owned(h):
        return h and gui.IsWindow(h) and win32process.GetWindowThreadProcessId(h)[1] == proc.pid

    def target(point):
        child = gui.WindowFromPoint(point)
        if (not owned(gui.GetForegroundWindow()) or not owned(child) or not gui.IsChild(hwnd, child)
                or gui.GetClassName(child) != 'LX_APPLN_OwnDC'):
            raise EvidenceMissing('操作位置不在本次工程画布中')

    def terminal(i, raw):
        matches = []
        def find(h, _):
            if owned(h) and gui.IsWindowVisible(h) and 'virtual terminal' in gui.GetWindowText(h).lower():
                matches.append(h)
        gui.EnumWindows(find,None)
        if len(matches) != 1:
            raise EvidenceMissing('需要一个打开的 Virtual Terminal')
        window, = matches
        gui.SetWindowPos(window, c.HWND_TOPMOST, w-460, 112, 450, 250, c.SWP_NOACTIVATE)
        time.sleep(.08)
        path = folder/f'uart-{i:02}.png'
        capture(window,proc.pid,path)
        raw['uartImage'] = digest(path)

    try:
        hwnd = driver._wait_main_window(proc,project.stem)
        gui.ShowWindow(hwnd, c.SW_MAXIMIZE)
        gui.SetWindowPos(hwnd,c.HWND_TOPMOST,0,0,0,0,3)
        time.sleep(1)
        w, h = gui.ClientToScreen(hwnd,gui.GetClientRect(hwnd)[2:])
        if [w,h] != plan['size']:
            raise EvidenceMissing(f'窗口尺寸为 {[w,h]}，请重新标定')
        with recording(hwnd, folder, trace, video):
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
                    if time.monotonic() >= deadline or proc.poll() is not None or not gui.IsWindowEnabled(hwnd):
                        raise EvidenceMissing('仿真时间未到达目标或主窗口不可用')
                    time.sleep(.04)
                    try:
                        now = clock_us(ImageGrab.grab((0,h-32,min(w,820),h)))
                    except EvidenceMissing:
                        if time.monotonic() > readable_until:
                            raise
                        continue
                    readable_until = time.monotonic()+5
                    if now >= step['atMs']*1000:
                        break
                path = folder/f'frame-{i:02}.png'
                capture(hwnd,proc.pid,path)
                with Image.open(path) as frame:
                    now = clock_us(frame)
                raw = dict(sha256=digest(path),atUs=now)
                if op:
                    target(point)
                    if api.GetCursorPos()!=point or now > (step['atMs']+plan['toleranceMs'])*1000:
                        raise EvidenceMissing('鼠标位置变化或已错过操作时间窗')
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
                    bar = ImageGrab.grab((0,h-32,min(w,820),h))
                    after = folder/f'after-{i:02}.png'
                    bar.save(after)
                    raw.update(afterUs=clock_us(bar), afterSha256=digest(after))
                trace['samples'].append(raw)
    except Exception:
        if owned(hwnd):
            with suppress(Exception):
                failure = folder/'failure.png'
                capture(hwnd,proc.pid,failure)
                trace['failureImage'] = digest(failure)
        raise
    finally:
        if pressed:
            api.mouse_event(c.MOUSEEVENTF_LEFTUP,0,0,0,0)
        if last_point and api.GetCursorPos()==last_point:
            api.SetCursorPos(cursor)
        if owned(hwnd):
            gui.PostMessage(hwnd,c.WM_COMMAND,CMD_STOP_SIM,0)
            time.sleep(.6)
            gui.PostMessage(hwnd,c.WM_CLOSE,0,0)
        try:
            proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=5)
    # Decode after releasing the mouse so it cannot delay subsequent steps.
    for i,raw in enumerate(trace['samples']):
        if 'uartImage' in raw:
            text = folder/f'uart-{i:02}.txt'
            with Image.open(folder/f'uart-{i:02}.png') as image:
                text.write_text(terminal_text(image), encoding='utf-8')
            raw['uartText'] = digest(text)
