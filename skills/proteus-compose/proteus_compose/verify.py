"""Read-only verification of a published project on a Proteus 8.17 desktop."""
from pathlib import Path
import re
import shutil
import subprocess
import time

from .pipeline import EvidenceMissing, check, digest, readback


def parse_erc(text):
    counts = set()
    for line in text.splitlines():
        compact = re.sub(r'\s+', '', line.casefold())
        if re.match(r'[uü]ndriven[:：]', compact):
            raise ValueError('ERC 报告未驱动的引脚，请核对 erc.png')
        if re.fullmatch(r'ercerrors?found[.。，·]?', compact):
            raise ValueError('ERC 报告错误，未给出数量，请核对 erc.png')
        m = re.fullmatch(r'(no|[0-9]+)ercerrors?found[.。，·]?', compact)
        if m:
            counts.add(0 if m[1] == 'no' else int(m[1]))
    if len(counts) != 1:
        raise EvidenceMissing('ERC 未读到明确的错误数，请检查 erc.png')
    count = counts.pop()
    if count:
        raise ValueError(f'ERC 报告 {count} 个错误')
    return count


def capture(hwnd, pid, path):
    import win32gui as gui
    import win32process
    import win32api
    from PIL import ImageGrab

    x, y, r, b = gui.GetWindowRect(hwnd)
    if gui.GetWindowPlacement(hwnd)[1] == 3:
        r, b = gui.ClientToScreen(hwnd, gui.GetClientRect(hwnd)[2:])
    x, y = max(0, x), max(0, y)
    r, b = min(r, win32api.GetSystemMetrics(0)), min(b, win32api.GetSystemMetrics(1))
    if r-x < 300 or b-y < 150:
        raise EvidenceMissing('待采样窗口不在主屏幕')
    for i in range(x+15, r-10, 80):
        for j in range(y+15, b-10, 80):
            top = gui.WindowFromPoint((i, j))
            if win32process.GetWindowThreadProcessId(top)[1] != pid:
                raise EvidenceMissing('Proteus 窗口被遮挡，未采样')
    ImageGrab.grab((x, y, r, b)).save(path)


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


def wait_dialog(pid, title, previous=None):
    import win32gui as gui
    import win32process
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        windows = []

        def collect(h, _):
            if gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] == pid:
                windows.append(h)

        gui.EnumWindows(collect, None)
        for w in windows:
            if w == previous:
                continue
            name = gui.GetWindowText(w)
            if name.startswith(title):
                return w
            if gui.GetClassName(w) == '#32770':
                raise EvidenceMissing(f'遇到未知窗口 {name!r}，停止操作')
        time.sleep(.1)
    raise EvidenceMissing(f'未找到 {title} 窗口')


def export_sdf(hwnd, pid, project, sch, report):
    path = project.with_suffix('.SDF')
    if path.exists():
        raise EvidenceMissing('目录中已有 SDF，未使用旧证据')
    import win32con as c
    import win32gui as gui
    from core.driver import CMD_NETLIST_COMPILER
    start = time.time_ns()
    gui.PostMessage(hwnd, c.WM_COMMAND, CMD_NETLIST_COMPILER, 0)
    dialog = wait_dialog(pid, 'Netlist Compiler')
    for cid in (513, 1025, 2560):
        gui.SendMessage(gui.GetDlgItem(dialog, cid), c.BM_CLICK, 0, 0)
    gui.PostMessage(gui.GetDlgItem(dialog, 1), c.BM_CLICK, 0, 0)
    # The misspelling is the actual file dialog title on Proteus 8.17.
    save = wait_dialog(pid, ('Complile Netlist', 'Compile Netlist'), dialog)
    field = gui.GetDlgItem(save, 1148)
    button = gui.GetDlgItem(save, 1)
    if gui.GetClassName(field) != 'ComboBoxEx32' or gui.GetClassName(button) != 'Button':
        raise EvidenceMissing('无法识别网表另存窗口')
    time.sleep(.25)
    gui.SendMessage(field, c.WM_SETTEXT, 0, str(path))
    gui.PostMessage(button, c.BM_CLICK, 0, 0)
    deadline = time.monotonic() + 8
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(.15)
    time.sleep(.3)
    inspect_sdf(project, sch, report, start)


def inspect_sdf(project, sch, report, start):
    from .stm32 import arm_device
    from core.sdf_verifier import parse_sdf_file, verify_sdf_against_schematic
    path = project.with_suffix('.SDF')
    if not path.is_file() or path.stat().st_mtime_ns < start - 20_000_000:
        raise EvidenceMissing('未找到本轮导出的新 SDF')
    sdf = parse_sdf_file(path)
    if sdf.design.casefold() != project.name.casefold():
        raise EvidenceMissing(f'SDF Design 不匹配 {sdf.design!r}')
    result = verify_sdf_against_schematic(sch, path, strict=False)
    supplies = {}
    singles = {}
    unresolved = []
    unbonded = []
    # A package can contain multiple gates. Comparing only the base ref hides a swapped unit.
    for raw in sdf.parts:
        ref, _, unit = raw.partition(':')
        inst = sch.components.get(ref)
        if inst and (unit or 'A') != inst.part:
            raise ValueError(f'SDF 子件不符 {raw}，预期 {ref}:{inst.part}')
        if inst and arm_device(inst.device):
            if sdf.parts[raw] != inst.device:
                raise ValueError(f'SDF 型号不符 {raw}')
            for key in ('PROGRAM', 'PACKAGE', 'OSC', 'CLOCK_SCALE'):
                if key in inst.properties and inst.properties[key] != sdf.properties[raw].get(key):
                    raise ValueError(f'SDF {raw}.{key} 不符')
    for net, entries in sdf.nets.items():
        if any(kind in ('PT', 'PR') for _, kind, _ in entries):
            supplies[net] = entries
        elif len(entries) == 1:
            singles[net] = entries[0]
        for raw, kind, pin in entries:
            if kind in ('PR', 'PT', 'GT', 'IT', 'OT'):
                continue
            ref, _, unit = raw.partition(':')
            if ref not in sch.components or not pin or raw not in sdf.parts:
                unresolved.append([net, raw, kind, pin])
                continue
            fp = sch.components[ref].footprint
            if pin in getattr(fp, 'unavailable_pins', ()) and len(entries) == 1:
                unbonded.append(f'{raw}.{pin}')
                singles.pop(net, None)
                continue
            if pin in fp.hidden_power_pins or pin in fp.hidden_power_pins.values():
                continue
            try:
                fp.get_pin(pin, part=unit or 'A')
            except KeyError:
                unresolved.append([net, raw, kind, pin])
    report['sdf'] = dict(file=path.name, sha256=digest(path), design=sdf.design,
                         summary=result.summary_line, missing=[sorted(x) for x in result.missing_nets],
                         supplies=supplies, singlePins=singles, unresolved=unresolved, unbonded=sorted(unbonded),
                         hiddenPowerPins={r: c.footprint.hidden_power_pins for r, c in sch.components.items()
                                          if c.footprint.hidden_power_pins},
                         extra=[sorted(x) for x in result.extra_nets], exportedAtNs=path.stat().st_mtime_ns)
    if not result.matched:
        raise ValueError(result.summary_line)
    if unresolved:
        raise EvidenceMissing(f'SDF 含未解析端点 {unresolved}')


def capture_time(hwnd, target):
    """只读取主窗下的仿真状态栏，保留 PAUSED 数字供人工核对。"""
    import ctypes
    import win32gui as gui
    import win32ui
    from PIL import Image

    bars = []

    def visit(child, _):
        parent = gui.GetParent(child)
        if (gui.IsWindowVisible(child) and gui.GetClassName(child) == 'LX_APPLN_NoDC'
                and gui.GetClassName(parent) == 'ReBarWindow32'):
            x, y, r, b = gui.GetWindowRect(child)
            if y > gui.GetWindowRect(hwnd)[3] - 80 and r - x >= 240 and not gui.GetWindowText(child):
                bars.append((x, child, r-x, b-y))

    gui.EnumChildWindows(hwnd, visit, None)
    if not bars:
        raise EvidenceMissing('找不到 Proteus 仿真状态栏')
    _, bar, width, height = min(bars)
    handle = gui.GetWindowDC(bar)
    src = win32ui.CreateDCFromHandle(handle)
    dst = src.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    try:
        bmp.CreateCompatibleBitmap(src, width, height)
        dst.SelectObject(bmp)
        if not ctypes.windll.user32.PrintWindow(bar, dst.GetSafeHdc(), 2):
            raise EvidenceMissing('读取仿真时间失败')
        Image.frombytes('RGB', (width, height), bmp.GetBitmapBits(True), 'raw', 'BGRX').save(target)
    finally:
        dst.DeleteDC()
        src.DeleteDC()
        gui.ReleaseDC(bar, handle)
        gui.DeleteObject(bmp.GetHandle())


def export_frame(hwnd, pid, project, index):
    import win32con as c
    import win32gui as gui
    from core.driver import CMD_EXPORT_BITMAP
    from PIL import Image

    bmp = project.with_suffix('.BMP')
    target = project.parent / f'frame-{index}.png'
    gui.PostMessage(hwnd, c.WM_COMMAND, CMD_EXPORT_BITMAP, 0)
    dialog = wait_dialog(pid, 'Export Bitmap')
    time.sleep(.2)
    # Current sheet, 200 DPI, display colours, file output (never the clipboard).
    for cid in (514, 1025, 1539, 3585):
        button = gui.GetDlgItem(dialog, cid)
        if not gui.SendMessage(button, c.BM_GETCHECK, 0, 0):
            gui.SendMessage(button, c.BM_CLICK, 0, 0)
        if gui.SendMessage(button, c.BM_GETCHECK, 0, 0) != 1:
            raise EvidenceMissing(f'位图输出选项 {cid} 未选中')
    label = gui.GetWindowText(button)
    prefix, ellipsis, tail = label.partition('...')
    compact = (ellipsis and len(prefix) > 12 and str(bmp).startswith(prefix)
               and tail == '\\' + bmp.name)
    if (Path(label) != bmp and not compact) or bmp.exists():
        gui.PostMessage(dialog, c.WM_CLOSE, 0, 0)
        raise EvidenceMissing('位图输出位置与本轮目录不符')
    gui.PostMessage(gui.GetDlgItem(dialog, 1), c.BM_CLICK, 0, 0)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if bmp.is_file() and not gui.IsWindow(dialog):
            time.sleep(.3)
            with Image.open(bmp) as im:
                im.save(target, dpi=(200, 200))
            bmp.unlink()
            return target
        time.sleep(.15)
    raise EvidenceMissing('未能取得本轮位图')


def desktop(project, sch, report, frames=False):
    import win32con as c
    import win32gui as gui
    from core.driver import ProteusDriver, CMD_ERC_CHECK, CMD_RUN_SIM, CMD_PAUSE_SIM, CMD_STOP_SIM
    drv = ProteusDriver()
    proc = subprocess.Popen([str(drv.pds_exe), str(project)], cwd=project.parent)
    hwnd = None
    folder = project.parent
    try:
        hwnd = check(report, 'open', lambda: drv._wait_main_window(proc, project.stem))
        report['window'] = dict(pid=proc.pid, title=gui.GetWindowText(hwnd))
        gui.ShowWindow(hwnd, c.SW_MAXIMIZE)
        gui.SetWindowPos(hwnd, c.HWND_TOPMOST, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE)
        time.sleep(1)
        check(report, 'sdf', lambda: export_sdf(hwnd, proc.pid, project, sch, report))
        report['checks']['erc']['reason'] = '未取得可判读的 ERC 结果'
        gui.PostMessage(hwnd, c.WM_COMMAND, CMD_ERC_CHECK, 0)
        dlg = wait_dialog(proc.pid, 'ELECTRICAL RULES CHECK')
        gui.SetWindowPos(dlg, c.HWND_TOPMOST, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE)
        time.sleep(.6)
        image = folder / 'erc.png'
        try:
            capture(dlg, proc.pid, image)
        finally:
            gui.PostMessage(gui.GetDlgItem(dlg, 145), c.BM_CLICK, 0, 0)
        time.sleep(.5)
        if gui.IsWindowVisible(dlg) or not gui.IsWindowEnabled(hwnd):
            raise EvidenceMissing('ERC 窗口尚未关闭')
        check(report, 'erc', lambda: inspect_erc(image, report))
        if not frames:
            return
        report['frames'] = []
        try:
            for i in range(4):
                start = time.monotonic()
                gui.PostMessage(hwnd, c.WM_COMMAND, CMD_RUN_SIM, 0)
                time.sleep(.53 if i == 0 else .30)
                gui.PostMessage(hwnd, c.WM_COMMAND, CMD_PAUSE_SIM, 0)
                elapsed = time.monotonic() - start
                time.sleep(.4)
                stamp = folder / f'time-{i}.png'
                capture_time(hwnd, stamp)
                frame = export_frame(hwnd, proc.pid, project, i)
                report['frames'].append(dict(file=frame.name, sha256=digest(frame),
                                             timeImage=stamp.name, timeSha256=digest(stamp),
                                             runWallSeconds=round(elapsed, 3)))
        finally:
            gui.PostMessage(hwnd, c.WM_COMMAND, CMD_STOP_SIM, 0)
            time.sleep(.6)
        report['checks']['execution']['reason'] = '已采集原始帧，待复核仿真时间和引脚电平'
    finally:
        if hwnd and gui.IsWindow(hwnd):
            gui.SetWindowPos(hwnd, c.HWND_NOTOPMOST, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE)
            if gui.IsWindowEnabled(hwnd):
                gui.PostMessage(hwnd, c.WM_CLOSE, 0, 0)
                try:
                    proc.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    report['window']['closePending'] = True


def inspect_erc(image, report):
    from PIL import Image
    folder = image.parent
    enlarged = folder / 'erc-ocr.png'
    with Image.open(image) as original:
        area = original.crop((14, 34, min(600, original.width), original.height-40)).convert('L')
        area.resize((area.width*2, area.height*2)).save(enlarged)
    text = ocr(enlarged)
    (folder / 'erc.txt').write_text(text, encoding='utf-8')
    report['erc'] = dict(image=image.name, text='erc.txt', method='Windows OCR')
    report['erc']['errors'] = parse_erc(text)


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
