"""Bind effective Windows display measurements to the CM3 desktop and its frames."""
import ctypes

from .evidence_io import EvidenceMissing, canonical
from .validation import read_snapshot_json as read_json


def _need(test, message):
    if not test:
        raise EvidenceMissing(message)


def measure(hwnd=None):
    # GetDpiForSystem returns 96 unconditionally for unaware callers. The PDS
    # window may itself be unaware, so also check its DPI after maximizing.
    try:
        user = ctypes.windll.user32
        switch = user.SetThreadDpiAwarenessContext
        switch.restype = ctypes.c_void_p
        previous = switch(ctypes.c_void_p(-3))
        _need(previous, '未确认 DPI 感知上下文')
        try:
            dpi = user.GetDpiForSystem()
            screen = [user.GetSystemMetrics(i) for i in (0, 1)]
            if hwnd is not None:
                window_dpi = user.GetDpiForWindow(ctypes.c_void_p(hwnd))
                _need(window_dpi == dpi, f'窗口与系统 DPI 不一致 {window_dpi}/{dpi}')
        finally:
            _need(switch(ctypes.c_void_p(previous)), '还原 DPI 感知上下文失败')
    except (AttributeError, OSError) as exc:
        raise EvidenceMissing('缺少 Windows DPI 测量接口') from exc
    _need(48 <= dpi <= 960 and min(screen) > 0, '未读到有效的系统 DPI 或屏幕分辨率')
    return dict(dpi=dpi, screen=screen)


def observe(gui, hwnd, pid, pds, frame):
    measured = measure(hwnd)
    size = list(gui.ClientToScreen(hwnd, gui.GetClientRect(hwnd)[2:]))
    _need(size == frame and measured == {k: pds[k] for k in measured}, '主屏、主窗尺寸或 DPI 发生变化')
    return dict(**measured, windowDpi=measured['dpi'], frame=size, hwnd=hwnd, pid=pid, title=gui.GetWindowText(hwnd))


def verify(raw, checked, frame, hwnd):
    pds = raw['pds']
    _need('dpi' in pds and 'display.json' in raw['files'], '缺少 DPI 与屏幕测量原件')
    samples = read_json(checked('display.json'))
    expected = dict(dpi=pds['dpi'], windowDpi=pds['dpi'], screen=pds['screen'], frame=frame,
                    hwnd=hwnd, pid=raw['pid'], title=raw['title'])
    _need(type(hwnd) is int and hwnd > 0 and type(raw['pid']) is int and raw['pid'] > 0
          and isinstance(samples, dict) and bool(samples), '缺少窗口归属或显示测量')
    frames = [f['name'] for f in raw['frames']]
    _need('read-2' in frames and len(set(frames)) == len(frames) and set(frames) == samples.keys(),
          '显示测量和帧清单不一致')
    for key in frames:
        _need(canonical(samples[key]) == canonical(expected), f'{key} 的 DPI、主屏、主窗口或进程与测量不符')
    return expected


def identity(pds):
    # The original fixed-pixel CM3 decoder was qualified only at 100%.
    # This constraint belongs to old *profiles*, never to a queried host.
    return {'dpi': 96, **pds}
