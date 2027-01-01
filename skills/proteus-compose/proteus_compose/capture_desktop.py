"""Run the recorder against an owned Proteus window."""

import os
import shutil
import time

from .evidence_io import EvidenceMissing, evidence_file
from .runtime import WAVE_MODEL, WAVE_SHA256
from .validation import require


def finished(path):
    if not path.is_file():
        return False
    try:
        with path.open('rb') as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - 96))
            tail = stream.read()
    except PermissionError:  # Some CRT versions deny readers until the callback closes the stream.
        return False
    if b'\nOVERFLOW\n' in tail:
        raise EvidenceMissing(f'{path.name} 超过单组 100 万次回调，请缩短窗口')
    return b'\nEND ' in tail and tail.endswith(b'\n')


def capture_native(exe, project, sdf, paths, timeout, compare, report, *, recorder=None, digital=False):
    from .desktop import Desktop
    from core.driver import CMD_RUN_SIM, CMD_STOP_SIM

    require(max(len(str(p)) for p in paths) < 260, 'Windows 记录路径过长')
    models = [recorder] if recorder else []
    if digital or not recorder:
        models.append((WAVE_MODEL, WAVE_SHA256, 'PRQ_WAVE_DIR'))
    env = dict(os.environ)
    for library, signature, variable in models:
        evidence_file(library.parent, library.name, signature)
        model = project.parent / library.name
        with library.open('rb') as src, model.open('xb') as dst:
            shutil.copyfileobj(src, dst)
        evidence_file(project.parent, model.name, signature)
        env[variable] = str(project.parent)
    desk = Desktop(exe)
    report['stage'] = 'export'
    with desk.open(project, env=env) as (hwnd, pid):
        report['result']['verificationPid'] = pid
        desk.export(hwnd, pid, sdf)
        compare()
        report['stage'] = 'sample'
        deadline = time.monotonic() + timeout
        desk.gui.PostMessage(hwnd, desk.con.WM_COMMAND, CMD_RUN_SIM, 0)
        try:
            while not all(finished(p) for p in paths):
                if not desk.gui.IsWindow(hwnd) or desk.owner(hwnd) != pid:
                    raise EvidenceMissing('采集窗口提前关闭')
                if time.monotonic() >= deadline:
                    missing = [p.name for p in paths if not finished(p)]
                    raise EvidenceMissing(f'采集超时，缺少结束记录 {missing}')
                time.sleep(.08)
        finally:
            if desk.gui.IsWindow(hwnd) and desk.owner(hwnd) == pid:
                desk.gui.PostMessage(hwnd, desk.con.WM_COMMAND, CMD_STOP_SIM, 0)
                time.sleep(.5)
    for library, signature, _ in models:
        evidence_file(project.parent, library.name, signature)
