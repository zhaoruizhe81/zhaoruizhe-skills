"""Run a clean three-file Proteus copy on a dedicated 1920x1080 Windows desktop."""

import argparse
import ctypes
import json
import re
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.verify_instruments import Desktop
from proteus_compose.native import terminal_text
from proteus_compose.pipeline import digest

HOTSPOTS = {
    "a": {
        "K1": (457, 532),
        "K5": (1134, 532),
        "K6": (1233, 532),
        "SW1": (442, 673),
        "SW2": (1119, 673),
    },
    "b": {
        "K1": (435, 682),
        "K5": (1112, 682),
        "K6": (1210, 682),
        "SW1": (657, 684),
        "SW2": (1334, 684),
    },
}


def run(a):
    import win32gui as g, win32api as api, win32con as c
    from PIL import ImageGrab
    from core.driver import CMD_STOP_SIM, CMD_RUN_SIM

    d = Desktop(Path(os.environ["PROTEUS_HOME"]) / "BIN/PDS.EXE")
    if (api.GetSystemMetrics(0), api.GetSystemMetrics(1)) != (1920, 1080):
        raise ValueError("示例点击坐标仅适用于 1920×1080 / 100% DPI")
    folder = a.out.resolve()
    folder.mkdir(parents=True)
    work = folder / "work"
    work.mkdir()
    files = {}
    for name in ["Demo.pdsprj", "Master.hex", "Slave.hex"]:
        shutil.copyfile(a.project / name, work / name)
        files[name] = digest(work / name)
    project = work / "Demo.pdsprj"
    events = []
    with d.open(project) as (h, pid):
        initial_pid = pid

        def guard():
            if d.owner(g.GetForegroundWindow()) != pid:
                raise RuntimeError("演示窗口失焦，已停止操作")

        def event(name, **attrs):
            events.append(
                dict(name=name, ms=round((time.monotonic() - origin) * 1000), **attrs)
            )
            (folder / "desktop.json").write_text(
                json.dumps(dict(files=files, pid=initial_pid, events=events), indent=2)
            )
            print(events[-1], flush=True)

        def shot(name):
            guard()
            im = ImageGrab.grab((0, 0, 1920, 1040))
            path = folder / (name + ".png")
            im.save(path)
            event(name, sha256=digest(path))

        def cmd(code):
            g.PostMessage(h, c.WM_COMMAND, code, 0)

        def key(code):
            guard()
            api.keybd_event(code, 0, 0, 0)
            time.sleep(0.07)
            api.keybd_event(code, 0, c.KEYEVENTF_KEYUP, 0)

        def click(point, seconds=0.12, right=False):
            guard()
            api.SetCursorPos(point)
            time.sleep(0.15)
            guard()
            api.mouse_event(
                c.MOUSEEVENTF_RIGHTDOWN if right else c.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0
            )
            try:
                time.sleep(seconds)
            finally:
                api.mouse_event(
                    c.MOUSEEVENTF_RIGHTUP if right else c.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0
                )
            time.sleep(0.18)

        def press(name):
            event("press", control=name)
            click(HOTSPOTS[a.layout][name], 0.86 if name.startswith("K") else 0.15)
            api.SetCursorPos((1000, 712))

        def type_line(letter):
            click((170, 252))
            import win32process

            w = g.GetForegroundWindow()
            thread = win32process.GetWindowThreadProcessId(w)[0]
            old = api.GetKeyboardLayout(thread)
            en = next(x for x in api.GetKeyboardLayoutList() if x & 65535 == 1033)
            g.SendMessage(w, 0x50, 0, en)
            try:
                time.sleep(0.2)
                guard()
                key(ord(letter.upper()))
                time.sleep(0.85)
                key(c.VK_RETURN)
            finally:
                if g.IsWindow(w):
                    g.SendMessage(w, 0x50, 0, old)
            event("keyboard", letter=letter)

        def paste(letter):
            import pythoncom, win32clipboard

            pythoncom.OleInitialize()
            old = (
                pythoncom.OleGetClipboard()
                if api.GetSystemMetrics(0) and win32clipboard.CountClipboardFormats()
                else None
            )
            try:
                win32clipboard.OpenClipboard(h)
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardText(letter + "\r\n", c.CF_UNICODETEXT)
                finally:
                    win32clipboard.CloseClipboard()
                click((170, 252), right=True)
                time.sleep(0.5)
                shot("menu-" + letter)
                click((225, 328))
                time.sleep(0.4)
                event("paste", letter=letter)
            finally:
                if old is not None:
                    pythoncom.OleSetClipboard(old)
                    pythoncom.OleFlushClipboard()
                else:
                    ctypes.windll.ole32.OleSetClipboard(None)
                ctypes.windll.ole32.OleUninitialize()

        def expect(name, pattern):
            deadline = time.monotonic() + 32
            while time.monotonic() < deadline:
                guard()
                rows = terminal_text(ImageGrab.grab(rect)).splitlines()
                status = [
                    s
                    for s in rows
                    if re.match(r"M[+-]\d{5} S[+-]\d{5}", s) and "GRIP" in s
                ]
                if status and re.search(pattern, status[-1]):
                    event("match", pattern=pattern, row=status[-1])
                    shot(name)
                    return
                time.sleep(0.2)
            shot("timeout-" + name)
            raise ValueError((pattern, rows[-4:]))

        def windows():
            result = {}

            def collect(w, _):
                if g.IsWindowVisible(w) and d.owner(w) == pid:
                    result[w] = (g.GetWindowText(w), g.GetWindowRect(w))

            g.EnumWindows(collect, None)
            return result

        g.ShowWindow(h, c.SW_MAXIMIZE)
        api.keybd_event(c.VK_MENU, 0, 0, 0)
        api.keybd_event(c.VK_MENU, 0, c.KEYEVENTF_KEYUP, 0)
        g.SetForegroundWindow(h)
        time.sleep(0.6)
        d.export(h, pid, folder / "Demo.SDF")
        time.sleep(0.6)
        origin = time.monotonic()
        api.SetCursorPos((1035, 554))
        key(c.VK_F8)
        time.sleep(0.4)
        for _ in range(a.zoom):
            guard()
            api.mouse_event(c.MOUSEEVENTF_WHEEL, 0, 0, -120, 0)
            time.sleep(0.4)

        def scope():
            import tkinter as tk

            guard()
            w = tk.Tk()
            w.title("VCD · 测量副本回放")
            w.geometry("1600x840+150+80")
            im = tk.PhotoImage(file=str(a.record.resolve()))
            tk.Label(w, image=im, borderwidth=0).pack()
            w.attributes("-topmost", True)
            w.update()
            event("scope", source=digest(a.record))
            w.after(3400 if a.preview else 7800, w.destroy)
            w.mainloop()

        recorder = None
        if a.record:
            guard()
            recorder = subprocess.Popen(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-f",
                    "gdigrab",
                    "-framerate",
                    "10",
                    "-video_size",
                    "1920x1040",
                    "-i",
                    "desktop",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "2",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "16",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    "-n",
                    str(folder / "demo.mp4"),
                ],
                stdin=subprocess.PIPE,
            )
            origin = time.monotonic()
        try:
            shot("circuit")
            if recorder:
                time.sleep(2)
            cmd(CMD_RUN_SIM)
            time.sleep(4)
            event("windows", windows=windows())
            shot("running")
            rect = next(
                r for title, r in windows().values() if title == "Virtual Terminal"
            )
            if rect != (78, 169, 528, 419):
                raise ValueError(("recalibrate", rect))
            expect("master", "PRESS K1 MASTER")
            if a.preview:
                time.sleep(2)
                scope()
                return
            press("K1")
            expect("slave", "PRESS K5 SLAVE")
            press("K5")
            expect("zero", "SEND G OR C")
            if a.paste:
                paste("G")
            else:
                type_line("g")
            expect("close", r"CLOSE BOTH.G.\+00001")
            press("SW1")
            expect("single", r"GRIP CO F00.CLOSE BOTH")
            press("SW2")
            expect("positive", r"M\+00\d[1-9]\d S\+\d+.*GRIP CC F00.G ENDS LOOP")
            expect("negative", r"M-00\d[1-9]\d S-\d+.*GRIP CC F00.G ENDS LOOP")
            press("K6")
            expect("limit", r"GRIP CC F21")
            expect("stopped", "SEND U")
            if a.recover:
                type_line("u")
                expect("unlock", r"SEND H OR G.U.\+00002")
                type_line("o")
                expect("release", r"O.\+00003")
                press("SW1")
                press("SW2")
                expect("opened", r"GRIP OO F00.SEND H OR G.O.\+00003")
                type_line("h")
                expect("again", r"PRESS K1 MASTER.H.\+00004")
                press("K1")
                expect("second-slave", "PRESS K5 SLAVE")
                press("K5")
                expect("second-zero", "SEND G OR C")
                type_line("g")
                expect("second-close", r"CLOSE BOTH.G.\+00005")
                press("SW1")
                press("SW2")
                expect(
                    "second-motion", r"M\+00\d[1-9]\d S\+\d+.*GRIP CC F00.G ENDS LOOP"
                )
                cmd(CMD_STOP_SIM)
                time.sleep(1.8)
                shot("before-restart")
                cmd(CMD_RUN_SIM)
                time.sleep(4)
                expect("restart", r"GRIP (CC|OO) F00.(OPEN BOTH|PRESS K1 MASTER)")
                time.sleep(3)
                shot("restart-wait")
            if recorder:
                scope()
        finally:
            cmd(CMD_STOP_SIM)
            if recorder and recorder.poll() is None:
                recorder.communicate(b"q", timeout=18)
            if recorder and recorder.returncode:
                raise RuntimeError("录像编码失败")
            time.sleep(0.8)
    if files != {n: digest(work / n) for n in files}:
        raise ValueError("临时工程发生改变")
    if a.recover or a.reopen:
        # Use the same project copy, including any workspace left by Proteus.
        with d.open(project) as (h, pid):
            g.ShowWindow(h, c.SW_MAXIMIZE)
            api.keybd_event(c.VK_MENU, 0, 0, 0)
            api.keybd_event(c.VK_MENU, 0, c.KEYEVENTF_KEYUP, 0)
            g.SetForegroundWindow(h)
            time.sleep(0.6)
            api.SetCursorPos((1035, 554))
            key(c.VK_F8)
            time.sleep(0.4)
            for _ in range(a.zoom):
                guard()
                api.mouse_event(c.MOUSEEVENTF_WHEEL, 0, 0, -120, 0)
                time.sleep(0.4)
            shot("before-reopen")
            cmd(CMD_RUN_SIM)
            try:
                time.sleep(4)
                event("reopen-window", windows=windows(), pid=pid)
                rect = next(
                    r for title, r in windows().values() if title == "Virtual Terminal"
                )
                expect("reopen", r"GRIP (CC|OO) F00.(OPEN BOTH|PRESS K1 MASTER)")
                time.sleep(3)
                shot("reopen-wait")
            finally:
                cmd(CMD_STOP_SIM)
                time.sleep(0.8)
        if files != {n: digest(work / n) for n in files}:
            raise ValueError("重开后工程发生改变")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--zoom", type=int, default=2)
    parser.add_argument("--layout", choices=["a", "b"], default="a")
    parser.add_argument("--paste", action="store_true")
    parser.add_argument("--recover", action="store_true")
    parser.add_argument("--reopen", action="store_true")
    parser.add_argument("--record", type=Path, metavar="REPLAY_PNG")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("-o", "--out", required=True, type=Path)
    run(parser.parse_args())
