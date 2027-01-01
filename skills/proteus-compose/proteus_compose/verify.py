"""Read-only verification of a published project on a Proteus 8.17 desktop."""
from contextlib import ExitStack
from pathlib import Path
import re
import shutil
import subprocess
import time

from .evidence_io import EvidenceMissing, digest
from .pipeline import check, readback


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


def _owned_window(hwnd, pid):
    import win32gui as gui
    import win32process

    if not hwnd or not gui.IsWindow(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
        raise EvidenceMissing('SESSION.OWNERSHIP 窗口归属已变化')
    return hwnd


def capture(hwnd, pid, path):
    import win32gui as gui
    import win32process
    import win32api
    from PIL import ImageGrab

    x, y, r, b = gui.GetWindowRect(_owned_window(hwnd, pid))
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
    image = ImageGrab.grab((x, y, r, b))
    _owned_window(hwnd, pid)
    image.save(path)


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


def export_sdf(hwnd, pid, project, sch, report, *, desk=None):
    path = project.with_suffix('.SDF')
    if path.exists() or path.is_symlink():
        raise EvidenceMissing('目录中已有 SDF，未使用旧证据')
    start = time.time_ns()
    if desk is not None:
        desk.export(hwnd, pid, path)
        return inspect_sdf(project, sch, report, start)
    from .desktop import _sdf_ready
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
    gui.PostMessage(_owned_window(hwnd, pid), c.WM_COMMAND, CMD_EXPORT_BITMAP, 0)
    dialog = wait_dialog(pid, 'Export Bitmap')
    time.sleep(.2)
    # Current sheet, 200 DPI, display colours, file output (never the clipboard).
    for cid in (514, 1025, 1539, 3585):
        button = _owned_window(gui.GetDlgItem(dialog, cid), pid)
        if not gui.SendMessage(button, c.BM_GETCHECK, 0, 0):
            gui.SendMessage(_owned_window(button, pid), c.BM_CLICK, 0, 0)
        if gui.SendMessage(button, c.BM_GETCHECK, 0, 0) != 1:
            raise EvidenceMissing(f'位图输出选项 {cid} 未选中')
    label = gui.GetWindowText(button)
    prefix, ellipsis, tail = label.partition('...')
    compact = (ellipsis and len(prefix) > 12 and str(bmp).startswith(prefix)
               and tail == '\\' + bmp.name)
    if (Path(label) != bmp and not compact) or bmp.exists():
        gui.PostMessage(_owned_window(dialog, pid), c.WM_CLOSE, 0, 0)
        raise EvidenceMissing('位图输出位置与本轮目录不符')
    gui.PostMessage(_owned_window(gui.GetDlgItem(dialog, 1), pid), c.BM_CLICK, 0, 0)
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
                time.sleep(.53 if i == 0 else .30)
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


def _erc_pixels(image):
    """Read the 8.17.02 text viewer from its own printed alphabet, without a reference bitmap."""
    from PIL import Image

    with Image.open(image) as src:
        if src.width < 640 or src.height < 310:
            raise EvidenceMissing('ERC 原图尺寸不足')
        ink = src.convert('L').point(lambda v: int(v < 154))
    # At 100% DPI the viewer uses 8 px cells and a 17 px baseline interval.
    bounds = ink.crop((15, 37, 220, 55)).getbbox()
    if not bounds:
        raise EvidenceMissing('ERC 缺少版本行')
    left, top = 15 + bounds[0] - 1, 37 + bounds[1]

    def cells(line, width):
        y = top + 17 * line
        return [ink.crop((x, y, x + 8, y + 10)).tobytes() for x in range(left, left + 8 * width, 8)]

    # Only train from known labels, never from the result or wiring diagnostics.
    headers = {0: '#I:ISIS Release 8.17.02 (Build 37159) (C) Labcenter Electronics 1990- 2024.',
               1: '#I:Compiling design ', 4: 'ELECTRICAL RULES CHECK', 6: 'Design:',
               7: 'Doc. no.:', 8: 'Revision:', 9: 'Author:', 10: 'Created:', 11: 'Modified:'}
    alphabet = {}
    for row, label in headers.items():
        for char, shape in zip(label, cells(row, len(label))):
            if char not in '012345789 ERCerorsfound.AI:':
                continue
            if alphabet.setdefault(char, shape) != shape:
                raise EvidenceMissing('ERC 页眉字形不一致')
    if len(set(alphabet.values())) != len(alphabet) or any(alphabet[' ']):
        raise EvidenceMissing('ERC 页眉字形重叠')
    # 6 is absent from the release string. Accept a new digit only if it recurs
    # in numeric date fields and is the sole missing member of the decimal alphabet.
    dates = [cells(i, 20)[10:] for i in (10, 11)]
    digits = {alphabet[c] for c in '012345789'}
    if all(row[4] == row[7] == dates[0][4] and row[4] not in digits for row in dates):
        extra = [shape for row in dates for j, shape in enumerate(row) if j not in (4, 7) and shape not in digits]
        if len(extra) > 1 and len(set(extra)) == 1 and extra[0] not in alphabet.values() and extra[0] != dates[0][4]:
            alphabet['6'] = extra[0]
    # The N of the independent Netlist heading is also present twice in <NONE>.
    for row in (7, 8, 9):
        label = cells(row, 16)[10:]
        if label[1] == label[3] and label[4] == alphabet['E'] and label[1] not in alphabet.values():
            alphabet['N'] = label[1]
            break
    table = {shape: c for c, shape in alphabet.items()}
    summaries, warnings = [], []
    for row in range(12, (ink.height - 40 - top) // 17):
        y = top + 17 * row
        line = ''.join(table.get(shape, '?') for shape in cells(row, 42)).rstrip()
        if re.fullmatch(r'\?ARNIN\?:.*', line):
            warnings.append(y)
        if 'ERC error' in line:
            summaries.append((line, y))
    if len(summaries) != 1:
        raise EvidenceMissing('ERC 汇总行缺失或不唯一')
    line, y = summaries[0]
    return dict(line=line, box=[left, y, left + len(line) * 8, y + 10], warningRows=warnings,
                calibratedDigits=''.join(c for c in '0123456789' if c in alphabet))


def review_erc(image, text_path):
    """Read-only, separate from Windows OCR. Never manufacture a missing count."""
    text = text_path.read_text(encoding='utf-8-sig')
    data = dict(imageSha256=digest(image), textSha256=digest(text_path), status='untested',
                method='8.17.02 viewer glyphs', numericCount=None)
    try:
        if re.search(r'^[uü]ndriven[:：]', re.sub(r'[^\S\n]', '', text.casefold()), re.M):
            raise ValueError('ERC 报告未驱动的引脚，请核对 erc.png')
        data.update(_erc_pixels(image))
        match = re.fullmatch(r'(No|[0-9]+) ERC errors? found\.', data['line'])
        if not match:
            raise EvidenceMissing('ERC 原图未读到明确的错误数，请核对汇总行')
        if match[1].isdigit():
            data['numericCount'] = int(match[1])
        else:
            data['explicitNo'] = True
        count = parse_erc(data['line'])
        # Keep explicit No separate from numeric evidence. An OCR contradiction
        # must not turn a multi-digit error or an obscured prefix into a pass.
        for line in text.splitlines():
            raw = re.fullmatch(r'(no|[0-9]+)ercerrors?found[.。，·]?', re.sub(r'\s+', '', line.casefold()))
            if raw and raw[1] != 'no' and int(raw[1]) != count:
                raise EvidenceMissing('ERC 原图与 Windows OCR 数量冲突')
        data.update(status='pass', errors=count)
    except EvidenceMissing as exc:
        data['reason'] = str(exc)
    except ValueError as exc:
        data.update(status='fail', reason=str(exc))
    return data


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
