"""Read-only verification of a published project on a Proteus 8.17 desktop."""
from contextlib import ExitStack
from pathlib import Path
import shutil
import subprocess
import time

from .evidence_io import EvidenceMissing, digest
from .pipeline import check, readback
from .verify_review import _erc_pixels as _erc_pixels, inspect_sdf, parse_erc as parse_erc, review_erc


# Existing scripts import these helpers from verify, including during offline review.
def _owned_window(hwnd, pid):
    from .desktop_windows import _owned_window as owned
    return owned(hwnd, pid)


def capture(hwnd, pid, path):
    from .desktop_windows import capture as grab
    return grab(hwnd, pid, path)


def capture_time(hwnd, target):
    from .desktop_windows import capture_time as grab_time
    return grab_time(hwnd, target)


def export_frame(hwnd, pid, project, index):
    from .desktop_windows import export_frame as export
    return export(hwnd, pid, project, index)


def wait_dialog(pid, title, previous=None):
    from .desktop_windows import wait_dialog as wait
    return wait(pid, title, previous)


def ocr(image):
    # Windows PowerShell 5 hosts WinRT. The image path is passed as data, not script.
    script = r'''
    $ErrorActionPreference='Stop'
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
    $null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime]
    $null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
    $method=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1
    function Wait-WinRT($op, $type) {
        $method.MakeGenericMethod($type).Invoke($null,@($op)).GetAwaiter().GetResult()
    }
    $f=Wait-WinRT ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:PRQ_IMAGE)) ([Windows.Storage.StorageFile])
    $s=Wait-WinRT ($f.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
    $d=Wait-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $b=Wait-WinRT ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    $result=Wait-WinRT ($engine.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult])
    [Console]::OutputEncoding=[System.Text.Encoding]::UTF8
    $result.Lines | ForEach-Object Text
    '''
    import os
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                            env=dict(os.environ, PRQ_IMAGE=str(image)), capture_output=True, timeout=45)
    if result.returncode:
        raise EvidenceMissing('Windows OCR 读取失败 ' + result.stderr.decode('utf-8', 'replace')[:400])
    return result.stdout.decode('utf-8-sig')


def export_sdf(hwnd, pid, project, sch, report, *, desk=None):
    path = project.with_suffix('.SDF')
    if path.exists() or path.is_symlink():
        raise EvidenceMissing('目录中已有 SDF，未使用旧证据')
    start = time.time_ns()
    if desk is not None:
        desk.export(hwnd, pid, path)
        return inspect_sdf(project, sch, report, start)
    from .desktop_windows import _sdf_ready
    import win32con as c
    import win32gui as gui
    from core.driver import CMD_NETLIST_COMPILER
    gui.PostMessage(_owned_window(hwnd, pid), c.WM_COMMAND, CMD_NETLIST_COMPILER, 0)
    dialog = wait_dialog(pid, 'Netlist Compiler')
    for cid in (513, 1025, 2560):
        gui.SendMessage(_owned_window(gui.GetDlgItem(dialog, cid), pid), c.BM_CLICK, 0, 0)
    gui.PostMessage(_owned_window(gui.GetDlgItem(dialog, 1), pid), c.BM_CLICK, 0, 0)
    # The misspelling is the actual file dialog title on Proteus 8.17.
    save = wait_dialog(pid, ('Complile Netlist', 'Compile Netlist'), dialog)
    field = gui.GetDlgItem(save, 1148)
    button = gui.GetDlgItem(save, 1)
    if gui.GetClassName(field) != 'ComboBoxEx32' or gui.GetClassName(button) != 'Button':
        raise EvidenceMissing('无法识别网表另存窗口')
    time.sleep(.25)
    gui.SendMessage(_owned_window(field, pid), c.WM_SETTEXT, 0, str(path))
    gui.PostMessage(_owned_window(button, pid), c.BM_CLICK, 0, 0)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if path.is_file() and not path.is_symlink() and _sdf_ready(path):
            _owned_window(hwnd, pid)
            return inspect_sdf(project, sch, report, start)
        time.sleep(.15)
    raise EvidenceMissing('未找到本轮完整 SDF')


def desktop(project, sch, report, frames=False):
    from .desktop import Desktop
    from .health_session import paused_clock
    from core.driver import ProteusDriver, CMD_ERC_CHECK, CMD_RUN_SIM, CMD_PAUSE_SIM, CMD_STOP_SIM
    desk = Desktop(ProteusDriver().pds_exe)
    gui, c = desk.gui, desk.con
    folder = project.parent
    with ExitStack() as stack:
        hwnd, pid = check(report, 'open', lambda: stack.enter_context(desk.open(project, kind='verify')))
        report['window'] = dict(pid=pid, title=gui.GetWindowText(hwnd), journal=desk.journal.path.name)
        gui.ShowWindow(hwnd, c.SW_MAXIMIZE)
        gui.SetWindowPos(hwnd, c.HWND_TOPMOST, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE)
        time.sleep(1)
        check(report, 'sdf', lambda: export_sdf(hwnd, pid, project, sch, report, desk=desk))
        report['checks']['erc']['reason'] = '未取得可判读的 ERC 结果'
        gui.PostMessage(hwnd, c.WM_COMMAND, CMD_ERC_CHECK, 0)
        dlg = wait_dialog(pid, 'ELECTRICAL RULES CHECK')
        gui.SetWindowPos(dlg, c.HWND_TOPMOST, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE)
        time.sleep(.6)
        image = folder / 'erc.png'
        try:
            capture(dlg, pid, image)
        finally:
            gui.PostMessage(gui.GetDlgItem(gui.checked(dlg), 145), c.BM_CLICK, 0, 0)
        time.sleep(.5)
        if gui.IsWindowVisible(dlg) or not gui.IsWindowEnabled(hwnd):
            raise EvidenceMissing('ERC 窗口尚未关闭')
        desk.journal.mark('erc', image=image.name, sha256=digest(image))
        check(report, 'erc', lambda: inspect_erc(image, report))
        if not frames:
            return
        report['frames'] = []
        try:
            for i in range(4):
                start = time.monotonic()
                gui.PostMessage(hwnd, c.WM_COMMAND, CMD_RUN_SIM, 0)
                delay = .53 if i == 0 else .30
                time.sleep(frames if i == 3 and type(frames) is float else delay)
                gui.PostMessage(hwnd, c.WM_COMMAND, CMD_PAUSE_SIM, 0)
                elapsed = time.monotonic() - start
                time.sleep(.4)
                stamp = folder / f'time-{i}.png'
                capture_time(gui.checked(hwnd), stamp)
                frame = export_frame(gui.checked(hwnd), pid, project, i)
                try:
                    timing = paused_clock(stamp)
                except EvidenceMissing as exc:
                    timing = dict(pausedPs=None, reason=str(exc))
                if timing['pausedPs'] is not None:
                    desk.journal.callback(timing['pausedPs'], stamp.name)
                desk.journal.mark('screenshot', image=frame.name, clockSha256=digest(stamp),
                                  requestedPs=None, **timing)
                report['frames'].append(dict(file=frame.name, sha256=digest(frame),
                                             timeImage=stamp.name, timeSha256=digest(stamp),
                                             runWallSeconds=round(elapsed, 3), **timing))
        finally:
            if gui.owned(hwnd) and gui.running:
                gui.PostMessage(hwnd, c.WM_COMMAND, CMD_STOP_SIM, 0)
                time.sleep(.6)
        report['checks']['execution']['reason'] = '已采集原始帧，待复核仿真时间和引脚电平'


def inspect_erc(image, report):
    from PIL import Image
    from .diagnostics import write_new
    folder = image.parent
    enlarged = folder / 'erc-ocr.png'
    with Image.open(image) as original:
        area = original.crop((14, 34, min(600, original.width), original.height-40)).convert('L')
        with enlarged.open('xb') as stream:
            area.resize((area.width*2, area.height*2)).save(stream, format='PNG')
    text = ocr(enlarged)
    original_text = folder / 'erc.txt'
    with original_text.open('x', encoding='utf-8', newline='') as stream:
        stream.write(text)
    review = review_erc(image, original_text)
    target = folder / 'erc-review.json'
    write_new(target, review)
    report['erc'] = dict(image=image.name, text=original_text.name, method='Windows OCR',
                         review=target.name, reviewSha256=digest(target), numericCount=review['numericCount'])
    if review['status'] != 'pass':
        raise (ValueError if review['status'] == 'fail' else EvidenceMissing)(review['reason'])
    report['erc']['errors'] = review['errors']


def verify(project: Path, fw: Path | None, sch, run, report, frames=False):
    files = [project] if fw is None else [project, project.parent / fw.name]
    if project.suffix.lower() != '.pdsprj' or not project.is_file():
        raise ValueError('缺少 .pdsprj')
    if fw is not None and (not files[1].is_file() or digest(files[1]) != report['inputs']['firmware']):
        reason = '缺少同目录固件或与清单指定固件不同'
        report['checks']['firmware'] = dict(status='fail', reason=reason)
        raise ValueError(reason)
    before = {p.name: digest(p) for p in files}
    report['inputs']['project'] = before[project.name]
    if fw is not None and before[fw.name] != report['inputs']['firmware']:
        raise ValueError('复制前固件已变化')
    for p in files:
        shutil.copyfile(p, run / p.name)
        if digest(run / p.name) != before[p.name]:
            raise ValueError(f'副本摘要不符 {p.name}')
    copy = run / project.name
    report['readback'] = check(report, 'readback', lambda: readback(copy, sch))
    try:
        desktop(copy, sch, report, frames)
    finally:
        report['originalsUnchanged'] = all(digest(p) == before[p.name] for p in files)
        if not report['originalsUnchanged']:
            raise ValueError('验证期间原件发生变化')
