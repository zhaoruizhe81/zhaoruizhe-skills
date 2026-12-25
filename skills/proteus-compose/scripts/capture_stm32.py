"""Sample the unmodified STM32 example in its own interactive Proteus 8.17 window."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/proteus-auto')]

from proteus_compose.pipeline import digest, dump
from proteus_compose.verify import capture, capture_time, export_frame


def record(args):
    import win32api as api
    import win32con as c
    import win32gui as g
    import win32process
    from PIL import Image
    from core.driver import ProteusDriver, CMD_RUN_SIM, CMD_PAUSE_SIM, CMD_STOP_SIM

    src = args.project.resolve()
    folder = args.out.resolve()
    source = json.loads(src.with_suffix('.report.json').read_text(encoding='utf-8'))
    images = [src.parent / name for name in source['artifacts'] if Path(name).suffix.lower() in ('.hex', '.elf', '.axf')]
    if len(images) != 1 or src.stem not in ('bare', 'board', 'bare_blink', 'board_blink', 'hse',
                                            'button', 'blink', 'pll', 'pll25'):
        raise ValueError('需要完整的 STM32 示例工程')
    folder.mkdir(parents=True)
    inputs = {p.name: digest(p) for p in (src, images[0])}
    for name, sha in inputs.items():
        if sha != source['artifacts'][name]:
            raise ValueError(f'成品与发布记录不符 {name}')
        shutil.copyfile(src.parent / name, folder / name)
        if digest(folder / name) != sha:
            raise ValueError(f'副本不符 {name}')
    project = folder / src.name
    driver = ProteusDriver()
    proc = subprocess.Popen([str(driver.pds_exe), str(project)], cwd=folder)
    hwnd = driver._wait_main_window(proc, src.stem)
    report = dict(inputs=inputs, samples=[], button=args.button, pid=proc.pid)
    pressed = False
    previous = None

    def target():
        x, y = args.button
        child = g.WindowFromPoint((x, y))
        if (win32process.GetWindowThreadProcessId(child)[1] != proc.pid or not g.IsChild(hwnd, child)
                or g.GetClassName(child) != 'LX_APPLN_OwnDC'):
            raise RuntimeError('按键坐标不在本次工程的画布上')
        a, b = g.ScreenToClient(child, (x, y))
        return child, a | (b << 16)

    try:
        g.ShowWindow(hwnd, c.SW_MAXIMIZE)
        g.SetWindowPos(hwnd, c.HWND_TOPMOST, 0, 0, 0, 0, 3)
        time.sleep(1.2)
        g.PostMessage(hwnd, c.WM_COMMAND, CMD_RUN_SIM, 0)
        time.sleep(args.warmup)
        for i in range(args.samples):
            if not g.IsWindowEnabled(hwnd) or proc.poll() is not None:
                raise RuntimeError('仿真主窗口不可用')
            if args.button and i in (2, 5):
                if i == 2:
                    target()
                    if api.GetAsyncKeyState(c.VK_LBUTTON) & 0x8000:
                        raise RuntimeError('鼠标正在使用')
                    previous = api.GetCursorPos()
                    api.SetCursorPos(tuple(args.button))
                    time.sleep(.15)
                    target()
                    if api.GetCursorPos() != tuple(args.button):
                        raise RuntimeError('鼠标位置变化')
                    api.mouse_event(c.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
                    pressed = True
                else:
                    api.mouse_event(c.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
                    pressed = False
                time.sleep(.17)
            frame = folder / f'screen-{i:02}.png'
            capture(hwnd, proc.pid, frame)
            if args.crop:
                with Image.open(frame) as im:
                    region = im.crop(args.crop)
                    region.paste(im.crop((0, im.height-24, region.width, im.height)), (0, region.height-24))
                region.save(frame)
            report['samples'].append(dict(index=i, file=frame.name, sha256=digest(frame), down=pressed))
            time.sleep(args.interval)
        if args.export:
            g.PostMessage(hwnd, c.WM_COMMAND, CMD_PAUSE_SIM, 0)
            time.sleep(.5)
            capture_time(hwnd, folder / 'paused.png')
            export_frame(hwnd, proc.pid, project, 0)
    finally:
        if pressed:
            api.mouse_event(c.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        if previous and api.GetCursorPos() == tuple(args.button):
            api.SetCursorPos(previous)
        if g.IsWindow(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == proc.pid:
            g.PostMessage(hwnd, c.WM_COMMAND, CMD_STOP_SIM, 0)
            time.sleep(.6)
            g.SetWindowPos(hwnd, c.HWND_NOTOPMOST, 0, 0, 0, 0, 3)
            if g.IsWindowEnabled(hwnd):
                g.PostMessage(hwnd, c.WM_CLOSE, 0, 0)
        report['originalsUnchanged'] = all(digest(src.parent / name) == sha for name, sha in inputs.items())
        dump(folder / 'samples.json', report)
    if not report['originalsUnchanged']:
        raise RuntimeError('原件发生变化')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('-o', '--out', type=Path, required=True)
    parser.add_argument('--warmup', type=float, default=3)
    parser.add_argument('--samples', type=int, default=8)
    parser.add_argument('--interval', type=float, default=.08)
    parser.add_argument('--button', type=int, nargs=2, help='确认当前 K1 位置后指定物理屏幕 X Y')
    parser.add_argument('--crop', type=int, nargs=4, help='保存指定区域，底部 24 像素显示同期状态栏')
    parser.add_argument('--export', action='store_true')
    record(parser.parse_args())
