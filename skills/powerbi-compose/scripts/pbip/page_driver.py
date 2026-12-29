"""可选的 Windows 采集端。仅连接本次启动的临时 PBIX 副本。"""

import os
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from types import SimpleNamespace

from .fingerprints import digest_file

VERSION = '0.3.1'
METHOD = f'pbidriver {VERSION} / WebView2'


def probe_driver():
    if os.name != 'nt':
        raise ValueError('页面采集需要 Windows 交互桌面与 Power BI Desktop')
    try:
        if version('pbidriver') != VERSION:
            raise ValueError(f'当前仅适配 pbidriver=={VERSION}')
        from pbidriver import cli
        from PIL import Image  # noqa: F401
        import win32gui  # noqa: F401
    except (ImportError, PackageNotFoundError) as exc:
        raise ValueError(f'请在运行本命令的 Python 环境安装 pbidriver=={VERSION} 和依赖') from exc
    try:
        return cli.find_pbi_exe()
    except cli.DriverError as exc:
        raise ValueError(str(exc)) from exc


def check_png(path, size):
    from PIL import Image
    with Image.open(path, formats=['PNG']) as image:
        if list(image.size) != size or min(size) < 32 or size[0] * size[1] > 40_000_000:
            raise ValueError(f'截图尺寸不符或异常 {image.size} / {size}')
        image.load()
        rgb = image.convert('RGBA')
        if rgb.getextrema()[3][1] == 0:
            raise ValueError('全透明截图')
        thumb = Image.new('RGB', image.size, 'white')
        thumb.paste(rgb, mask=rgb.getchannel('A'))
        thumb.thumbnail((320, 240))
        if max(b - a for a, b in thumb.getextrema()) < 12:
            raise ValueError('黑屏、纯色或近似空白截图')
        # 空壳常有细边框和标题栏，单看全图的极值会漏判。
        w, h = thumb.size
        center = thumb.crop((w // 12, h // 12, w - w // 12, h - h // 12))
        if max(b - a for a, b in center.getextrema()) < 8:
            raise ValueError('画布内部近似纯色，可能只有窗口外壳')
        # 大片灰底加一个加载图标仍然会有很高的极值差。
        counts = center.getcolors(maxcolors=256)
        if counts and max(n for n, _ in counts) > .995 * center.width * center.height:
            raise ValueError('画布近乎空白，需核对渲染状态')


def _guard(session, expected=None):
    from pbidriver import cli
    page = session.report
    cli.guard_not_blocked(session, False)
    if page.evaluate('''() => [...document.querySelectorAll('[role=alertdialog],[aria-modal=true]')]
            .some(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden')'''):
        raise ValueError('报表被模态弹窗遮挡，停止采集')
    if not cli.settle(page, 30)['settled']:
        raise ValueError('报表仍在加载，画布未稳定')
    alerts = cli.collect_alerts(session)
    if alerts:
        raise ValueError(f'存在弹窗、提示条或视觉错误 {sorted(alerts)}')
    if page.evaluate('''() => [...document.querySelectorAll(
        'div.displayArea [aria-busy=true], div.displayArea [role=progressbar], div.displayArea .spinner'
    )].some(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden')'''):
        raise ValueError('画布仍有加载指示')
    tabs = page.evaluate(cli.PAGES_JS)
    if expected is not None and [p['index'] for p in tabs if p['selected']] != [expected]:
        raise ValueError('当前选中页与目标页不一致')
    return tabs


class Driver:
    def __init__(self, process, port, source):
        self.process, self.port, self.source = process, port, source

    def _owner(self):
        import win32gui
        from pbidriver import cli
        win = cli.pbi_window(self.port)
        if (self.process.poll() is not None or not win or win[2] != self.process.pid or
                Path(cli.report_file(self.port) or '').resolve() != self.source):
            raise ValueError('WebView2 实例或打开的 PBIX 路径不符')
        if win32gui.IsIconic(win[0]):
            raise ValueError('报表已最小化，请保持窗口展开，可由其他应用遮挡')

    def pages(self):
        # 仅重连只读的启动阶段。切片器、焦点和滚动操作绝不自动重放。
        deadline = time.monotonic() + 100
        self.startup_retries = []
        for attempt in range(3):
            try:
                return self._pages(deadline)
            except (ConnectionError, TimeoutError) as exc:
                if self.process.poll() is not None or attempt == 2 or time.monotonic() + 1 >= deadline:
                    raise
                self.startup_retries.append(type(exc).__name__)
                time.sleep(.4 * (attempt + 1))

    def _pages(self, deadline):
        from pbidriver import cli
        while not cli.pbi_window(self.port):
            if self.process.poll() is not None or time.monotonic() >= deadline:
                raise ValueError('未找到本次 Desktop 的 WebView2，请在普通权限的交互桌面运行')
            time.sleep(.4)
        self._owner()
        with cli.pbi_session(self.port, wait=max(1, min(60, int(deadline-time.monotonic())))) as session:
            while time.monotonic() < deadline:
                if session.report.evaluate(cli.PAGES_JS) and session.report.evaluate(cli.CANVAS_JS):
                    return _guard(session)
                if cli.native_windows(self.port)['blocked']:
                    raise ValueError('Desktop 启动被弹窗阻塞')
                time.sleep(.5)
        raise ValueError('等待报表页面超时')

    def frame(self, tab, path, action, slicer_index, *, full=()):
        from pbidriver import cli
        self._owner()
        index = str(tab['index'])
        if isinstance(action, list):
            from .page_detail import select_visible
            with cli.pbi_session(self.port) as session:
                _guard(session, tab['index'])
                select_visible(session, slicer_index, action[1])
        elif action is not None:
            option = ['--select', action] if action else ['--clear']
            args = cli.build_parser().parse_args(['slicer', '--port', str(self.port), '--page', index,
                                                  '--visual', str(slicer_index), '--settle', '10', *option])
            result = cli.cmd_slicer(args)
            if (result.get('warning') or result.get('alerts') or result['visual']['index'] != slicer_index or
                    result['selected'] != ([action] if action else [])):
                raise ValueError(f'切片器未切换到指定状态，实际选中 {result.get("selected")}')
        with cli.pbi_session(self.port) as session:
            page = session.report
            cli.guard_not_blocked(session, False)
            current = cli.goto_page(page, index, 10)
            if current['name'] != tab['name']:
                raise ValueError(f'页面切换错误 {current["name"]}')
            with cli.fit_canvas(page, session.cdp(page), 10):
                _guard(session, tab['index'])
                shot = cli.canvas_capture(session, page, SimpleNamespace(settle=10), tab['name'], path, [], True, 2)
                from .page_detail import READ_DETAIL
                shot['detail'] = page.evaluate(READ_DETAIL)
                if full:
                    from .grid import scan_grid
                    indices = {v['id']: v['index'] for v in shot['legend']}
                    for name in full:
                        self._owner()
                        i = indices[name]
                        shot['detail'][i]['views'] = scan_grid(page, i)
                visuals = cli.visual_list(page, 100)['visuals']
                reads = [cli.read_visual(page, v, 50, 10, False) for v in visuals
                         if not v['hidden'] and v['type'] in ('card', 'slicer')]
                _guard(session, tab['index'])
                self._owner()
        check_png(path, shot['size'])
        return current['name'], shot, reads

    def focus(self, tab, index, path):
        from pbidriver import cli
        from PIL import Image
        self._owner()
        with cli.pbi_session(self.port) as session:
            page = session.report
            _guard(session, tab['index'])
            item = page.locator('div.displayArea visual-container').nth(index)
            body = item.locator('div.visualContainer').first
            label = body.evaluate("e => e.getAttribute('aria-label')?.trim()")
            if not label:
                raise ValueError('焦点目标缺少可核对的视觉标题')
            body.hover(timeout=4000)
            item.locator('button.vcPopOutBtn:visible').click(timeout=4000)
            back = page.locator('[aria-label="返回到报表"]:visible,[aria-label="Back to report"]:visible')
            back.wait_for(state='visible', timeout=6000)
            _guard(session)
            text = page.evaluate('() => document.body.innerText')
            if label not in text:
                raise ValueError(f'焦点模式未能核对标题 {label}')
            page.screenshot(path=path, timeout=8000)
            back.click(timeout=4000)
            back.wait_for(state='hidden', timeout=6000)
            _guard(session, tab['index'])
            self._owner()
        with Image.open(path) as image:
            size = list(image.size)
        check_png(path, size)
        return dict(label=label, returned=True, size=size)


def _close(process, port):
    from pbidriver import cli
    import win32gui
    if process.poll() is not None:
        return
    try:
        win = cli.pbi_window(port)
        if win and win[2] == process.pid:
            win32gui.PostMessage(win[0], 0x0010, 0, 0)
        process.wait(timeout=4)
    except (subprocess.TimeoutExpired, OSError, win32gui.error):
        pass  # 窗口可能已销毁，仍以本轮进程句柄确认退出。
    finally:
        if process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            except OSError:
                if process.poll() is None:
                    raise


@contextmanager
def desktop_copy(pbix, digest):
    exe = probe_driver()
    folder = Path(tempfile.mkdtemp(prefix='pbip-pages-')).resolve()
    try:
        target = folder / pbix.name
        shutil.copyfile(pbix, target)
        if digest_file(target) != digest:
            raise ValueError('临时副本与原件指纹不符')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = dict(os.environ, WEBVIEW2_USER_DATA_FOLDER=str(target.parent / 'webview'),
                   WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f'--remote-debugging-port={port}')
        process = subprocess.Popen([str(exe), str(target)], env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            yield Driver(process, port, target)
        finally:
            # 只关闭这一进程。选择引起保存确认时，丢弃临时副本，不向其他窗口发键。
            _close(process, port)
        if digest_file(target) != digest:
            raise ValueError('采集期间临时 PBIX 被保存，取证作废')
    finally:
        # WebView2 子进程可能晚于 Desktop 释放缓存文件。
        for attempt in range(21):
            try:
                shutil.rmtree(folder)
                break
            except OSError as exc:
                if attempt == 20:
                    raise ValueError(f'未能清理临时目录 {folder}，请在 WebView2 退出后检查') from exc
                time.sleep(.5)
