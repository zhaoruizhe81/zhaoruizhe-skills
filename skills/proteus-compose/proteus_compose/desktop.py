"""Place and verify instruments on a new Proteus desktop project copy."""

from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from zipfile import ZipFile

from .evidence_io import EvidenceMissing, digest
from .runtime import ensure_bundled_core
from .validation import keys, read_json, require
from .instruments import verify_instrument_sdf
from .health_session import Journal, desktop_lock, stream_tails, wave_observation
from .verify import wait_dialog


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


def _sdf_ready(path):
    # ISIS closes the dialog before backfilling its XXXXX section counts.
    # Leave the full part and endpoint validation to the caller.
    try:
        with path.open('rb') as stream:
            sections = [line.strip() for line in stream if line.startswith(b'*')]
    except (FileNotFoundError, PermissionError):
        return False
    return (not any(line.endswith(b',XXXXX') for line in sections)
            and all(any(re.fullmatch(header + rb',\d+', line) for line in sections)
                    for header in (rb'\*PARTLIST', rb'\*NETLIST')))


class _WindowMessages:
    """Observe only this Desktop's simulation commands, including existing wave/probe callers."""
    def __init__(self, desk, gui):
        from core.driver import CMD_RUN_SIM, CMD_PAUSE_SIM, CMD_STOP_SIM

        self.desk, self.gui = desk, gui
        self.commands = {CMD_RUN_SIM: 'run', CMD_PAUSE_SIM: 'pause', CMD_STOP_SIM: 'stop'}
        self.running = False

    def __getattr__(self, name):
        return getattr(self.gui, name)

    def owned(self, hwnd):
        desk = self.desk
        try:
            return bool(hwnd and desk.proc.poll() is None and self.gui.IsWindow(hwnd)
                        and desk.owner(hwnd) == desk.proc.pid)
        except Exception:
            return False

    def checked(self, hwnd):
        if not self.owned(hwnd):
            raise EvidenceMissing('SESSION.OWNERSHIP 窗口不再属于本轮进程')
        return hwnd

    def SetWindowPos(self, hwnd, *args):
        return self.gui.SetWindowPos(self.checked(hwnd), *args)

    def ShowWindow(self, hwnd, *args):
        return self.gui.ShowWindow(self.checked(hwnd), *args)

    def SetForegroundWindow(self, hwnd):
        # Windows may deny activation without an error code. Check the actual foreground.
        gui = self.gui
        attempts = []

        def foreground():
            self.checked(hwnd)
            if not gui.IsWindowEnabled(hwnd):
                raise EvidenceMissing('SESSION.DIALOG 主窗口被禁用，未尝试激活')
            current = gui.GetForegroundWindow()
            self.checked(hwnd)
            return current

        for method in ('SetForegroundWindow', 'BringWindowToTop'):
            if foreground() == hwnd:
                break
            action = getattr(gui, method, None)
            if action is None:
                continue
            attempt = dict(method=method)
            attempts.append(attempt)
            self.checked(hwnd)
            try:
                action(hwnd)
            except Exception as exc:
                attempt['error'] = str(exc)
                attempt['errorCode'] = getattr(exc, 'winerror', None)
                if attempt['errorCode'] is None and exc.args and type(exc.args[0]) is int:
                    attempt['errorCode'] = exc.args[0]
            for _ in range(12):
                if foreground() == hwnd:
                    break
                time.sleep(.05)
        current = foreground()
        verified = current == hwnd
        self.desk.journal.mark('activate', target=hwnd, attempts=attempts, verified=verified,
                               foreground=current)
        if not verified:
            raise EvidenceMissing('SESSION.FOREGROUND 本轮窗口未获得前台，停止发送输入')

    def SendMessageTimeout(self, hwnd, *args):
        return self.gui.SendMessageTimeout(self.checked(hwnd), *args)

    def SendMessage(self, hwnd, message, *args):
        result = self.gui.SendMessage(self.checked(hwnd), message, *args)
        self.checked(hwnd)
        # TVM_GETNEXTITEM returns the first readable I2C tree item, without a simulation timestamp.
        log = self.desk.journal
        if (self.running and message == 0x110A and result and log.last_record is None
                and self.gui.GetClassName(hwnd) == 'SysTreeView32'):
            log.callback(None, 'SysTreeView32:TVM_GETNEXTITEM')
        return result

    def IsWindow(self, hwnd):
        valid = self.gui.IsWindow(hwnd)
        log = self.desk.journal
        if (valid and self.running and log.kind in ('wave', 'analog') and log.last_record is None
                and hwnd == log.window and self.owned(hwnd)):
            wave_observation(self.desk.raw, log)
        return valid

    def PostMessage(self, hwnd, msg, wparam, lparam):
        desk = self.desk
        self.checked(hwnd)
        if msg == desk.con.WM_COMMAND and wparam in self.commands:
            log = desk.journal
            if hwnd != log.window or not self.IsWindow(hwnd):
                raise EvidenceMissing('SESSION.OWNERSHIP 仿真窗口已变化')
            op = self.commands[wparam]
            if op == 'run' and not self.running:
                log.started()
                self.running = True
            elif op == 'stop' and log.kind == 'analog':
                streams = stream_tails(desk.raw, log.kind, desk.mixed)
                samples = [s for s in streams if 'lastSequence' in s]
                if samples and log.last_record is not None:
                    last = next((s for s in samples if not s['end']), samples[0])
                    log.callback(last['lastPs'], f"{last['file']}:{last['lastSequence'] + 2}")
                log.mark('stop', streams=streams)
            else:
                log.mark('resume' if op == 'run' else op)
            if op == 'stop':
                self.running = False
        return self.gui.PostMessage(self.checked(hwnd), msg, wparam, lparam)


class Desktop:
    def __init__(self, exe):
        import ctypes
        import win32api
        import win32con
        import win32gui
        import win32process

        ensure_bundled_core()
        from core.driver import ProteusDriver

        self.api, self.con, self.gui = win32api, win32con, _WindowMessages(self, win32gui)
        self.owner = lambda hwnd: win32process.GetWindowThreadProcessId(hwnd)[1] if hwnd else None
        self.wait_main = ProteusDriver._wait_main_window
        self.exe = exe
        ctypes.windll.shcore.SetProcessDpiAwareness(2)

    @contextmanager
    def open(self, project, *, env=None, kind='desktop'):
        if env and 'PRQ_RUN_DIR' in env:
            kind = 'run'
        elif env and 'PRQ_ANALOG_DIR' in env:
            # A meter's passive reference shares this DLL but keeps its own pause/screenshot protocol.
            if not (project.parent / 'instrument.report.json').is_file():
                kind = 'analog'
        elif env and 'PRQ_WAVE_DIR' in env:
            kind = 'wave'
        raw = Path(env['PRQ_RUN_DIR']) if kind == 'run' else project.parent
        journal = Journal(raw.parent if kind == 'run' else project.parent, project, kind)
        with desktop_lock():
            self.gui.running = False
            self.raw, self.journal = raw, journal
            self.mixed = kind == 'analog' and 'PRQ_WAVE_DIR' in (env or {})
            with self._owned(project, env) as window:
                yield window

    def _close_state(self, hwnd):
        # Collect only this child's windows. A dialog must never be dismissed speculatively.
        windows = []

        def observe(window, _):
            if len(windows) < 32 and self.gui.owned(window) and self.gui.IsWindowVisible(window):
                row = dict(hwnd=window, enabled=bool(self.gui.IsWindowEnabled(window)),
                           windowClass=str(self.gui.GetClassName(window)), title=str(self.gui.GetWindowText(window))[:160])
                if self.gui.owned(window):
                    windows.append(row)
            return True

        self.gui.EnumWindows(observe, None)
        return dict(mainOwned=self.gui.owned(hwnd), windows=windows)

    @contextmanager
    def _owned(self, project, env):
        log = self.journal
        proc = None
        hwnd = None
        forced = False
        stage = 'launch'
        try:
            log.mark(stage)
            proc = self.proc = subprocess.Popen([str(self.exe), str(project)], cwd=project.parent, env=env)
            log.pid = proc.pid
            log.mark('launched')
            stage = 'open'
            hwnd = self.wait_main(proc, project.stem)
            self.gui.checked(hwnd)
            log.window = hwnd
            log.mark(stage)
            stage = 'operate'
            yield hwnd, proc.pid
            stage = 'close'
            self.gui.checked(hwnd)
            if not self.gui.IsWindowEnabled(hwnd):
                raise EvidenceMissing('SESSION.DIALOG 退出时主窗口被禁用')
            log.mark(stage)
            self.gui.PostMessage(hwnd, self.con.WM_CLOSE, 0, 0)
            try:
                status = proc.wait(timeout=8)
            except subprocess.TimeoutExpired as exc:
                with suppress(Exception):
                    log.mark('closeTimeout', **self._close_state(hwnd))
                raise EvidenceMissing('SESSION.EXIT 等待自有进程退出超时') from exc
            if status != 0:
                raise EvidenceMissing(f'SESSION.EXIT 自有进程退出码 {status}')
        except BaseException as exc:
            blocked = False
            with suppress(Exception):
                blocked = bool(hwnd and self.owner(hwnd) == proc.pid and not self.gui.IsWindowEnabled(hwnd))
            with suppress(OSError):
                streams = stream_tails(self.raw, log.kind, self.mixed) if log.kind == 'analog' and log.segment >= 0 else []
                log.failure(exc, streams=streams, stage=stage, blocked=blocked)
            # A failed check can leave a healthy editor open. Do not disturb a modal or recycled window.
            if stage == 'operate' and not blocked and self.gui.owned(hwnd) and not self.gui.running:
                with suppress(Exception):
                    self.gui.PostMessage(hwnd, self.con.WM_CLOSE, 0, 0)
                    proc.wait(timeout=6)
            if isinstance(exc, KeyboardInterrupt):
                raise EvidenceMissing('SESSION.CANCELLED 操作已取消，保留本轮记录') from exc
            raise
        finally:
            try:
                if proc is not None and proc.poll() is None:
                    forced = True
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)
            finally:
                tails = stream_tails(self.raw, log.kind, self.mixed)
                log.mark('cleanup', exited=proc is None or proc.poll() is not None,
                         exitCode=proc.poll() if proc is not None else None, forced=forced, streams=tails)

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
            self.journal.side_effects = True
            self.journal.mark('dispatch', operation=next(k for k in action if k != 'window'), target=window)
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
        require(not os.path.lexists(path) and self.owner(hwnd) == pid, 'SDF output exists or window PID differs')
        self.journal.mark('export', file=path.name)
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
            if path.is_file() and not path.is_symlink() and not g.IsWindowVisible(save) and g.IsWindowEnabled(hwnd):
                require(path.stat().st_mtime_ns >= start - 20_000_000, 'SDF predates this export')
                if _sdf_ready(path):
                    require(self.owner(hwnd) == pid, 'export PID mismatch')
                    self.journal.mark('sdf', file=path.name, sha256=digest(path))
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
