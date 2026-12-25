"""Review an instrument SDF or place and verify instruments on a new Proteus copy."""

import argparse
from contextlib import contextmanager
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/proteus-auto')]

from proteus_compose.instruments import keys, load_plan, read_json, require, verify_instrument_sdf
from proteus_compose.pipeline import digest
from proteus_compose.verify import wait_dialog


def load_profile(path, source, plan):
    profile = read_json(path)
    keys(profile, {'sourceSha256', 'planSha256', 'windows', 'actions'}, set(), 'desktop profile')
    for key, file in (('sourceSha256', source), ('planSha256', plan)):
        require(profile[key] == digest(file), f'desktop profile {key} mismatch')
    windows = profile['windows']
    require(isinstance(windows, dict) and 'main' in windows, 'desktop profile requires the main client size')
    for title, size in windows.items():
        require(title and isinstance(size, list) and len(size) == 2 and
                all(type(x) is int and 0 < x <= 16384 for x in size), f'invalid client size for {title!r}')
    actions = profile['actions']
    require(isinstance(actions, list) and 0 < len(actions) <= 128, 'desktop profile requires 1 to 128 actions')
    for action in actions:
        keys(action, {'window'}, {'click', 'rightClick', 'doubleClick', 'key'}, 'desktop action')
        title = action['window']
        require(isinstance(title, str) and title in windows and len(action) == 2, 'invalid desktop action')
        kind, value = next((k, v) for k, v in action.items() if k != 'window')
        if kind == 'key':
            require(isinstance(value, str) and re.fullmatch(r'[A-Z0-9]|ESC|ENTER|TAB|BACKSPACE|SPACE|HOME|END', value),
                    f'invalid desktop key {value!r}')
        else:
            require(isinstance(value, list) and len(value) == 2 and
                    all(type(n) is int and 0 <= n < limit for n, limit in zip(value, windows[title])),
                    f'click outside the calibrated {title!r} client area')
    return profile


class Desktop:
    def __init__(self, exe):
        import win32api
        import win32con
        import win32gui
        import win32process
        from core.driver import ProteusDriver

        self.api, self.con, self.gui = win32api, win32con, win32gui
        self.owner = lambda hwnd: win32process.GetWindowThreadProcessId(hwnd)[1] if hwnd else None
        self.wait_main = ProteusDriver._wait_main_window
        self.exe = exe
        ctypes.windll.shcore.SetProcessDpiAwareness(2)

    @contextmanager
    def open(self, project, *, env=None):
        proc = subprocess.Popen([str(self.exe), str(project)], cwd=project.parent, env=env)
        hwnd = None
        try:
            hwnd = self.wait_main(proc, project.stem)
            require(self.owner(hwnd) == proc.pid, 'Proteus main window PID mismatch')
            yield hwnd, proc.pid
            self.gui.PostMessage(hwnd, self.con.WM_CLOSE, 0, 0)
            require(proc.wait(timeout=8) == 0, 'Proteus failed to close the project copy')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)

    def place(self, hwnd, pid, profile):
        from core.driver import CMD_SAVE_PROJECT

        g, c = self.gui, self.con
        g.ShowWindow(hwnd, c.SW_MAXIMIZE)
        g.SetForegroundWindow(hwnd)
        time.sleep(.6)
        for action in profile['actions']:
            title = action['window']
            window = hwnd if title == 'main' else wait_dialog(pid, title, hwnd)
            require(self.owner(window) == pid and g.GetForegroundWindow() == window,
                    f'desktop target {title!r} does not own the foreground')
            if title != 'main':
                require(g.GetWindowText(window) == title, f'dialog title mismatch for {title!r}')
            require(tuple(profile['windows'][title]) == g.GetClientRect(window)[2:],
                    f'{title!r} client size differs from calibration')
            if 'key' in action:
                named = {'ESC': c.VK_ESCAPE, 'ENTER': c.VK_RETURN, 'TAB': c.VK_TAB, 'BACKSPACE': c.VK_BACK,
                         'SPACE': c.VK_SPACE, 'HOME': c.VK_HOME, 'END': c.VK_END}
                key = action['key']
                code = ord(key) if len(key) == 1 else named[key]
                self.api.keybd_event(code, 0, 0, 0)
                self.api.keybd_event(code, 0, c.KEYEVENTF_KEYUP, 0)
            else:
                kind, coords = next((k, v) for k, v in action.items() if k != 'window')
                point = g.ClientToScreen(window, tuple(coords))
                self.api.SetCursorPos(point)
                # ISIS updates the wiring cursor on hover, before button down.
                time.sleep(.15)
                clicks = 2 if kind == 'doubleClick' else 1
                for _ in range(clicks):
                    target = g.WindowFromPoint(point)
                    require(self.owner(target) == pid and g.GetAncestor(target, c.GA_ROOT) == window and
                            g.GetForegroundWindow() == window and self.api.GetCursorPos() == point,
                            f'click target {title!r} is obstructed or lost focus')
                    down, up = ((c.MOUSEEVENTF_RIGHTDOWN, c.MOUSEEVENTF_RIGHTUP) if kind == 'rightClick'
                                else (c.MOUSEEVENTF_LEFTDOWN, c.MOUSEEVENTF_LEFTUP))
                    self.api.mouse_event(down, 0, 0, 0, 0)
                    time.sleep(.055)
                    self.api.mouse_event(up, 0, 0, 0, 0)
                    time.sleep(.08)
            time.sleep(.2)
        require(self.owner(hwnd) == pid and g.GetForegroundWindow() == hwnd and g.IsWindowEnabled(hwnd),
                'Proteus main window is not ready to save the copy')
        g.SendMessageTimeout(hwnd, c.WM_COMMAND, CMD_SAVE_PROJECT, 0, c.SMTO_ABORTIFHUNG, 5000)

    def export(self, hwnd, pid, path):
        from core.driver import CMD_NETLIST_COMPILER

        g, c = self.gui, self.con
        require(not path.exists() and self.owner(hwnd) == pid, 'SDF output exists or window PID differs')
        start = time.time_ns()
        g.PostMessage(hwnd, c.WM_COMMAND, CMD_NETLIST_COMPILER, 0)
        dialog = wait_dialog(pid, 'Netlist Compiler', hwnd)
        for cid in (513, 1025, 2560):
            button = g.GetDlgItem(dialog, cid)
            require(self.owner(button) == pid and g.GetClassName(button) == 'Button', 'unknown SDF compiler control')
            g.SendMessageTimeout(button, c.BM_CLICK, 0, 0, c.SMTO_ABORTIFHUNG, 3000)
        button = g.GetDlgItem(dialog, 1)
        require(self.owner(button) == pid, 'missing SDF compiler confirmation')
        g.PostMessage(button, c.BM_CLICK, 0, 0)
        save = wait_dialog(pid, ('Complile Netlist', 'Compile Netlist'), dialog)
        field, button = (g.GetDlgItem(save, cid) for cid in (1148, 1))
        require(self.owner(field) == self.owner(button) == pid and g.GetClassName(field) == 'ComboBoxEx32' and
                g.GetClassName(button) == 'Button', 'unknown SDF save dialog')
        g.SendMessageTimeout(field, c.WM_SETTEXT, 0, str(path), c.SMTO_ABORTIFHUNG, 3000)
        g.PostMessage(button, c.BM_CLICK, 0, 0)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if path.is_file() and not g.IsWindowVisible(save) and g.IsWindowEnabled(hwnd):
                require(path.stat().st_mtime_ns >= start - 20_000_000, 'SDF predates this export')
                return
            time.sleep(.15)
        raise TimeoutError('Proteus did not export a fresh logical SDF')


def apply(args, plan, plan_hash):
    require(os.name == 'nt', 'apply requires a Windows interactive desktop')
    require(plan.base is not None, 'the standalone apply command requires base.parts and base.nets')
    exe = args.pds.resolve()
    source = args.project.resolve()
    require(exe.is_file() and exe.name.casefold() == 'pds.exe', 'invalid PDS.EXE path')
    require(source.is_file() and source.suffix.lower() == '.pdsprj', 'invalid source .pdsprj')
    profile_hash = digest(args.profile) if args.profile else None
    profile = load_profile(args.profile, source, args.plan) if args.profile else None
    files = [source, *(p.resolve() for p in args.companion)]
    require(len({p.name.casefold() for p in files}) == len(files), 'duplicate copy target names')
    reserved = {source.with_suffix('.SDF').name.casefold(), 'instrument.report.json'}
    require(all(p.is_file() and p.name.casefold() not in reserved for p in files), 'invalid companion file')
    before = {file: digest(file) for file in files}
    if profile:
        require(before[source] == profile['sourceSha256'] and plan_hash == profile['planSha256'] and
                digest(args.profile) == profile_hash, 'project, plan or desktop profile changed after calibration')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    copy = out / source.name
    report = dict(status='error', sourceSha256=before[source], planSha256=plan_hash, stage='copy')
    if profile:
        report['profileSha256'] = profile_hash
    try:
        for file in files:
            destination = out / file.name
            shutil.copyfile(file, destination)
            require(digest(destination) == before[file], f'copy digest mismatch for {file.name}')
        desktop = Desktop(exe)
        if profile:
            report['stage'] = 'place'
            with desktop.open(copy) as (hwnd, pid):
                report['placementPid'] = pid
                desktop.place(hwnd, pid, profile)
            require(digest(copy) != before[source], 'Proteus did not save a changed project copy')
        with ZipFile(copy) as project:
            require({'ROOT.DSN', 'ROOT.CDB'} <= set(project.namelist()), 'invalid saved project copy')
        report.update(stage='export', projectSha256=digest(copy))
        sdf = copy.with_suffix('.SDF')
        with desktop.open(copy) as (hwnd, pid):
            report['verificationPid'] = pid
            desktop.export(hwnd, pid, sdf)
        require(digest(copy) == report['projectSha256'], 'project copy changed while exporting SDF')
        report.update(stage='compare', sdfSha256=digest(sdf))
        result = verify_instrument_sdf(sdf, plan, design=copy.name)
        report.update(comparison=result, status='pass' if result['matched'] else 'fail')
    except Exception as exc:
        report['error'] = str(exc)
    finally:
        report['originalsUnchanged'] = all(file.is_file() and digest(file) == previous
                                          for file, previous in before.items())
        if not report['originalsUnchanged']:
            report.update(status='error', error='original file digest changed')
        (out / 'instrument.report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    review = modes.add_parser('review', help='compare a previously exported logical SDF on any OS')
    review.add_argument('plan', type=Path)
    review.add_argument('sdf', type=Path)
    review.add_argument('--design', required=True)
    run = modes.add_parser('apply', help='verify a native template copy or place instruments from a desktop profile')
    run.add_argument('plan', type=Path)
    run.add_argument('project', type=Path)
    run.add_argument('--pds', type=Path, required=True)
    run.add_argument('--profile', type=Path)
    run.add_argument('--companion', type=Path, action='append', default=[])
    run.add_argument('-o', '--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        plan_hash = digest(args.plan)
        plan = load_plan(args.plan)
        require(digest(args.plan) == plan_hash, 'instrument plan changed while loading')
        if args.mode == 'apply':
            report = apply(args, plan, plan_hash)
        else:
            before = digest(args.sdf)
            result = verify_instrument_sdf(args.sdf, plan, design=args.design)
            require(digest(args.sdf) == before, 'SDF changed during review')
            report = dict(status='pass' if result['matched'] else 'fail', stage='compare', sdfSha256=before,
                          planSha256=plan_hash, comparison=result)
    except (OSError, ValueError) as exc:
        report = dict(status='error', error=str(exc))
    print(json.dumps(report, indent=2))
    return {'pass': 0, 'fail': 1, 'error': 2}[report['status']]


if __name__ == '__main__':
    raise SystemExit(main())
