"""Desktop ownership, append-only process journals and stream observations."""

import json
import os
import re
import time
from contextlib import contextmanager
from threading import RLock
from uuid import uuid4

from .capture_io import raw_number
from .evidence_io import EvidenceMissing, digest, evidence_file
from .validation import read_json, require

_local = RLock()


def paused_clock(path):
    """Proteus 8.17 PAUSED glyphs measured in scripts/demo_pixels.py (100% DPI)."""
    from PIL import Image

    digits = ((455, 257, 257, 487), (2, 2, 511, 0), (451, 353, 289, 282), (387, 257, 273, 238),
              (80, 76, 487, 64), (415, 265, 265, 241), (190, 273, 273, 499), (1, 193, 33, 13),
              (430, 273, 273, 494), (411, 273, 273, 250))
    paused = (511, 17, 17, 17, 14, 0, 384, 96, 46, 35, 44, 224, 256, 0, 255, 256, 256, 256,
              256, 255, 0, 128, 398, 273, 273, 273, 226, 0, 0, 511, 273, 273, 273, 273, 0, 0,
              511, 257, 257, 257, 130, 124, 0, 0, 264)
    with Image.open(path) as image:
        if image.size != (400, 15):
            raise EvidenceMissing('暂停时钟图尺寸异常')
        pixels = image.convert('L').load()
        mask = tuple(sum((pixels[x, y + 3] < 155) << y for y in range(9)) for x in range(133))
    if mask[3:48] != paused:
        raise EvidenceMissing('时钟图未识别 PAUSED')

    def number(x, n):
        try:
            return int(''.join(str(digits.index(mask[i+1:i+5])) for i in range(x, x + 6*n, 6)))
        except ValueError as exc:
            raise EvidenceMissing('暂停时钟数字无法辨认') from exc

    if mask[59] == 256 and mask[115:119] == (176, 296, 328, 208):
        return dict(pausedPs=(number(52, 1) * 10**9 + number(61, 9)) * 1000, resolutionPs=1000)
    if (mask[65], mask[80], mask[95]) == (264, 264, 256):
        seconds = number(52, 2) * 3600 + number(67, 2) * 60 + number(82, 2)
        return dict(pausedPs=(seconds * 10**6 + number(97, 6)) * 10**6, resolutionPs=10**6)
    raise EvidenceMissing('暂停时钟分隔符不符')


@contextmanager
def desktop_lock(timeout=7200):
    """A Windows session has one interactive desktop. Permit nested opens on its owner thread."""
    if os.name != 'nt':
        # Exercise the same wait/timeout contract with test doubles on non-Windows hosts.
        if not _local.acquire(timeout=timeout):
            raise TimeoutError('SESSION.BUSY')
        try:
            yield
        finally:
            _local.release()
        return
    import win32event

    handle = win32event.CreateMutex(None, False, r'Local\ProteusCompose.InteractiveDesktop')
    try:
        result = win32event.WaitForSingleObject(handle, int(timeout * 1000))
        if result not in (win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED):
            raise TimeoutError('SESSION.BUSY')
        try:
            if result == win32event.WAIT_ABANDONED:
                raise OSError('SESSION.ABANDONED 上轮桌面未正常释放，请检查窗口')
            yield
        finally:
            win32event.ReleaseMutex(handle)
    finally:
        handle.Close()


def progress(ticks, total_ns, slow_below=0.01):
    """A repeated clock is evidence of no progress. Missing callbacks alone are not."""
    require(type(total_ns) is int and total_ns >= 0 and isinstance(ticks, list), '时钟记录无效')
    last, wall = 0, -1
    for i, item in enumerate(ticks):
        require(isinstance(item, list) and len(item) == 2 and all(type(n) is int for n in item)
                and (item[0] == 0 if i == 0 else item[0] >= last) and wall < item[1] <= total_ns,
                f'时标缺失或倒退 ticksPsNs[{i}]')
        last, wall = item
    elapsed = wall - ticks[0][1] if ticks else 0
    speed = last / (elapsed * 1000) if elapsed else None
    if len(ticks) < 2:
        state = 'unobserved'
    elif ticks[-2][0] == last:
        state = 'stalled'
    else:
        state = 'slow' if speed < slow_below else 'advancing'
    return dict(state=state, speed=speed, slowBelow=slow_below, ticks=len(ticks),
                lastPs=last if ticks else None, firstWaitNs=ticks[0][1] if ticks else None,
                sinceLastNs=total_ns - wall if ticks else None, totalNs=total_ns)


def classify(error, *, stage='', blocked=False, clock=None):
    text = str(error)
    explicit = re.search(r'\bSESSION\.[A-Z_]+', text)
    if explicit:
        return explicit[0]
    if isinstance(error, KeyboardInterrupt) or '取消' in text:
        return 'SESSION.CANCELLED'
    if 'ERC' in text and ('错误数' in text or '汇总行' in text):
        return 'SESSION.ERC_UNREADABLE'
    if 'PID' in text or '归属' in text:
        return 'SESSION.OWNERSHIP'
    if any(word in text for word in ('退出码', '提前关闭', 'failed to close', '异常提前退出')):
        return 'SESSION.EXIT'
    if blocked or any(word in text for word in ('弹出错误框', '未知窗口', '弹窗')):
        return 'SESSION.DIALOG'
    if any(word in text for word in ('遮挡', '画布中', 'obstructed', 'foreground')):
        return 'SESSION.OBSTRUCTED'
    if 'SDF' in text or stage in ('export', 'sdf'):
        return 'SESSION.SDF'
    if stage == 'assert' or '条件超时' in text:
        return 'SESSION.ASSERT_TIMEOUT'
    if clock and clock['state'] in ('slow', 'stalled'):
        return 'SESSION.' + clock['state'].upper()
    if isinstance(error, TimeoutError) or '超时' in text or 'timed out' in text:
        return 'SESSION.TIMEOUT'
    if 'END' in text or '截断' in text or '结束记录' in text:
        return 'SESSION.STREAM_GAP'
    if 'ANIMATING' in text or '首帧' in text or '时间数字' in text:
        return 'SESSION.FIRST_FRAME'
    return 'SESSION.ERROR'


class Journal:
    def __init__(self, folder, project, kind):
        self.start = self.previous = time.monotonic_ns()
        self.path = folder / f'desktop-{uuid4().hex}.jsonl'
        self.kind = kind
        self.pid = self.window = self.ps = self.run_ns = None
        self.segment = -1
        self.last_record = None
        self.side_effects = False
        with self.path.open('xb'):
            pass
        self.mark('queued', project=project.name, projectSha256=digest(project), startedUtcNs=time.time_ns())

    def mark(self, stage, **detail):
        now = time.monotonic_ns()
        row = dict(version=1, stage=stage, kind=self.kind, pid=self.pid, hwnd=self.window,
                   elapsedNs=now - self.start, durationNs=now - self.previous, simPs=self.ps,
                   segment=self.segment, lastValid=self.last_record, **detail)
        with self.path.open('ab') as stream:
            stream.write((json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n').encode())
        self.previous = now

    def started(self):
        self.segment += 1
        self.run_ns = time.monotonic_ns()
        self.ps = self.last_record = None
        self.mark('run')

    def callback(self, ps, record):
        first = self.last_record is None
        self.ps, self.last_record = ps, record
        if first:
            self.mark('firstCallback', firstWaitNs=time.monotonic_ns() - self.run_ns)

    def failure(self, exc, *, streams=(), **context):
        missing = dict(afterPs=self.ps, untilPs=None)
        gap = next((s for s in streams if not s['end']), None)
        if gap:
            missing.update(file=gap['file'], afterPs=gap['lastPs'], untilPs=gap.get('targetPs'),
                           code=gap.get('issue', 'SESSION.STREAM_GAP'))
        self.mark('fault', code=classify(exc, **context), error=str(exc) or type(exc).__name__,
                  retry='new-trial' if self.side_effects else 'manual', missing=missing)


_ANALOG_HEADER = re.compile(rb'PRQA1 ([a-f0-9]{32}) (\d|1[0-5]) ([1-4]) ([1-9]\d{0,15}) ([1-9]\d{0,15}) s V\n')


def _analog_frame(line, width):
    fields = line.split()
    if len(fields) != width + 2 or not re.fullmatch(rb'0|[1-9]\d{0,5}', fields[0]):
        return None
    try:
        seconds, *_ = (raw_number(field.decode('ascii')) for field in fields[1:])
    except ValueError:
        return None
    if 0 <= seconds <= 7200:
        return int(fields[0]), round(seconds * 10**12), seconds
    return None


def _analog_tail(path, stream, size, lines, terminated):
    # Only inspect the two ends during desktop cleanup. Offline replay checks every frame.
    info = dict(file=path.name, bytes=size, firstPs=None, lastPs=None, end=False)
    stream.seek(0)
    header = stream.readline(128)
    match = _ANALOG_HEADER.fullmatch(header)
    if not match or path.name != f'analog-{int(match[2]):02d}.raw':
        info['issue'] = 'SESSION.MISMATCH' if header.endswith(b'\n') else 'SESSION.FIRST_FRAME'
        return info
    width, target, step = map(int, match.groups()[2:])
    if not step <= target <= min(3600 * 10**12, step * 999999):
        info['issue'] = 'SESSION.MISMATCH'
        return info
    info.update(session=match[1].decode(), targetPs=target, maxStepPs=step, width=width)
    first = stream.readline(256)
    sample = _analog_frame(first, width) if first.endswith(b'\n') else None
    if not sample or sample[0] != 0:
        info['issue'] = ('SESSION.MISMATCH' if first.endswith(b'\n') and not first.startswith((b'END ', b'OVERFLOW'))
                         else 'SESSION.FIRST_FRAME')
        return info
    info['firstPs'] = sample[1]
    last = next((row for line in reversed(lines) if (row := _analog_frame(line, width))), sample)
    info.update(lastSequence=last[0], lastPs=last[1], lastSeconds=last[2])
    trailer = re.fullmatch(rb'END (\d{1,7})', lines[-1]) if terminated and lines else None
    if trailer:
        info['endCount'] = int(trailer[1])
        if info['endCount'] != last[0] + 1 or len(lines) < 2 or _analog_frame(lines[-2], width) != last:
            info['issue'] = 'SESSION.MISMATCH'
            return info
        if last[0] and last[2] >= target * 1e-12 - 1e-16:
            info['end'] = True
            return info
    info['issue'] = 'SESSION.STREAM_GAP'
    return info


def wave_observation(folder, journal):
    """Both recorders flush their headers before the first callback is readable."""
    if journal.kind == 'analog':
        for path in sorted(folder.glob('analog-??.raw')):
            if path.is_symlink() or not path.is_file():
                continue
            try:
                info = raw_tail(path)
                if info['firstPs'] is None:
                    continue
                config = path.with_suffix('.in')
                if config.is_symlink():
                    continue
                if config.is_file():
                    with config.open('rb') as stream:
                        if stream.read(33) != (info['session'] + ' ').encode():
                            continue
                journal.callback(info['firstPs'], path.name + ':2')
                return
            except OSError:
                continue
        return
    path = folder / 'group-00.raw'
    try:
        with path.open('rb') as stream:
            if not re.fullmatch(rb'PRQ1 0 \d+\r?\n', stream.readline(64)):
                return
            if not re.fullmatch(rb'0 1 \d+ \d+ \d+ \d+\r?\n', stream.readline(64)):
                return
            journal.callback(0, path.name + ':2')
    except (FileNotFoundError, PermissionError):
        return


def raw_tail(path):
    """Summarize complete records at EOF without trusting partial lines as timestamps."""
    with path.open('rb') as stream:
        size = os.fstat(stream.fileno()).st_size
        offset = max(0, size - 4096)
        stream.seek(offset)
        data = stream.read()
        lines = data.split(b'\n')[int(offset > 0):-1]
        if path.name.startswith('analog-'):
            return _analog_tail(path, stream, size, lines, data.endswith(b'\n'))
    last = next((int(m[1]) for line in reversed(lines)
                 if (m := re.fullmatch(rb'(?:T )?(\d+)(?: [124] \d+ \d+ \d+ \d+)?\r?', line))), None)
    return dict(file=path.name, bytes=size, lastPs=last,
                 end=bool(data.endswith(b'\n') and lines and re.fullmatch(rb'END \d+(?: \d+)?\r?', lines[-1])))


def stream_tails(folder, kind, mixed=False):
    if kind not in ('wave', 'run', 'analog'):
        return []
    paths = set(folder.glob('*.raw'))
    if kind == 'analog':
        paths.add(folder / 'analog-00.raw')
        paths.update(p.with_suffix('.raw') for p in folder.glob('analog-??.in'))
        if mixed:
            paths.add(folder / 'group-00.raw')
    tails = []
    for path in sorted(paths):
        if not path.is_symlink() and path.is_file():
            try:
                tails.append(raw_tail(path))
                continue
            except OSError:
                pass
        tails.append(dict(file=path.name, bytes=None, lastPs=None, end=False, issue='SESSION.FIRST_FRAME'))
    return tails


@contextmanager
def desktop_session(args, report, run=None):
    """Serialize legacy verify/native entry points without creating their output early."""
    if getattr(args, 'replay', None):
        yield
        return
    folder = run if run is not None else args.output.resolve()
    queued = time.monotonic_ns()
    with desktop_lock():
        start = time.monotonic_ns()
        existed = folder.exists()
        exc = None
        try:
            yield
        except BaseException as error:
            exc = error
            if isinstance(error, KeyboardInterrupt):
                raise EvidenceMissing('SESSION.CANCELLED') from error
            raise
        finally:
            if folder.is_dir() and (run is not None or not existed and not isinstance(exc, FileExistsError)
                                    and (folder / 'native.trace.json').is_file()):
                info = report if run is not None else read_json(folder / 'native.trace.json')
                samples = info.get('samples', [])
                window = info.get('window', {})
                reason = exc or info.get('error')
                data = dict(version=1, kind=args.command, waitNs=start - queued,
                            durationNs=time.monotonic_ns() - start, pid=info.get('pid', window.get('pid')),
                            samples=samples, frames=info.get('frames', []), checks=info.get('checks', {}),
                            lastValid=samples[-1] if samples else None, cleanup='pending' if window.get('closePending') else 'untested',
                            fault=classify(reason, stage=info.get('stage')) if reason else None)
                paths = list(folder.glob('desktop-*.jsonl'))
                if len(paths) == 1:
                    rows = read_journal(paths[0])
                    cleanup = rows[-1]
                    data.update(journal=paths[0].name, journalSha256=digest(paths[0]), pid=cleanup['pid'],
                                cleanup='exited' if cleanup['exited'] else 'pending', process=cleanup,
                                firstWaitNs=[r['firstWaitNs'] for r in rows if r['stage'] == 'firstCallback'])
                with (folder / 'desktop-session.json').open('x', encoding='utf-8') as stream:
                    json.dump(data, stream, ensure_ascii=False, indent=2)


def read_journal(path):
    require(not path.is_symlink(), '桌面记录不能使用链接')
    rows = []
    with path.open('rb') as stream:
        for line in stream:
            if not line.endswith(b'\n'):
                raise EvidenceMissing(f'{path.name} 桌面日志截断')
            row = json.loads(line)
            previous = rows[-1]['elapsedNs'] if rows else 0
            require(isinstance(row, dict) and row.get('version') == 1 and isinstance(row.get('stage'), str)
                    and isinstance(row.get('kind'), str) and (not rows or row['kind'] == rows[0]['kind'])
                    and type(row.get('segment')) is int and type(row.get('elapsedNs')) is int
                    and row['elapsedNs'] >= previous and row.get('durationNs') == row['elapsedNs'] - previous,
                    '桌面日志版本或时间不符')
            if row['stage'] == 'firstCallback':
                require(type(row.get('firstWaitNs')) is int and 0 <= row['firstWaitNs'] <= row['elapsedNs'],
                        '桌面日志首帧等待时间无效')
            rows.append(row)
    if not rows or rows[-1]['stage'] != 'cleanup':
        raise EvidenceMissing(f'{path.name} 缺少清理结果')
    require(rows[0]['stage'] == 'queued' and all(r['stage'] != 'cleanup' for r in rows[:-1])
            and type(rows[-1].get('exited')) is bool and type(rows[-1].get('forced')) is bool
            and all(r.get('pid') in (None, rows[-1].get('pid')) and r.get('hwnd') in (None, rows[-1].get('hwnd'))
                    for r in rows), '清理记录或窗口归属异常')
    if not any(r['stage'] == 'fault' for r in rows):
        pid, hwnd = rows[-1].get('pid'), rows[-1].get('hwnd')
        require([r['stage'] for r in rows[:4]] == ['queued', 'launch', 'launched', 'open']
                and rows[-2]['stage'] == 'close' and type(pid) is int and pid > 0 and type(hwnd) is int and hwnd > 0
                and rows[2].get('pid') == pid and all(r.get('pid') == pid and r.get('hwnd') == hwnd for r in rows[3:]),
                '桌面日志缺少启动、窗口归属或关闭证据')
    return rows


def sdf_name(i):
    return 'project.SDF' if i == 0 else f'window-{i}.SDF'


def verify_windows(folder, sessions, transitions, images, binding):
    windows = binding.get('windows')
    pauses = {}
    if 'windows' not in binding:
        require('reopen' not in transitions, '缺少关闭重开的原生进程记录')
        return pauses
    require(isinstance(windows, list) and len(sessions) == len(transitions) and
            len(windows) == 1 + transitions.count('reopen'), '原生窗口数量不符')
    index = 0
    previous_pid = None
    for i, window in enumerate(windows):
        require(isinstance(window, dict) and isinstance(window.get('file'), str)
                and re.fullmatch(r'desktop-[a-f0-9]{32}\.jsonl', window['file'])
                and isinstance(window.get('sha256'), str), '窗口证据路径或摘要无效')
        rows = read_journal(evidence_file(folder, window['file'], window['sha256']))
        cleanup = rows[-1]
        pid, hwnd = cleanup.get('pid'), cleanup.get('hwnd')
        require(len(rows) >= 4 and type(pid) is int and pid > 0 and pid != previous_pid and type(hwnd) is int and hwnd > 0
                and cleanup.get('exited') is True and cleanup.get('forced') is False and cleanup.get('exitCode') == 0
                and rows[0].get('projectSha256') == binding['project'] and rows[0]['stage'] == 'queued'
                and rows[0]['kind'] == 'run' and rows[2].get('pid') == pid
                and all(r.get('pid') == pid and r.get('hwnd') == hwnd for r in rows[3:]), '窗口归属、工程摘要或退出状态异常')
        previous_pid = pid
        sdf = sdf_name(i)
        require([r.get('sha256') for r in rows if r['stage'] == 'sdf' and r.get('file') == sdf] ==
                [digest(evidence_file(folder / 'raw', sdf))], '窗口与 SDF 不匹配')
        expected = ['queued', 'launch', 'launched', 'open', 'export', 'sdf']
        first = index
        while index < len(sessions):
            expected.extend(['run', 'firstCallback', 'end', 'stop'])
            transition = transitions[index]
            index += 1
            if transition != 'restart':
                break
        expected.extend(['identity', 'close', 'cleanup'])
        require([r['stage'] for r in rows if r['stage'] not in ('resume', 'dispatch', 'pause', 'screenshot')] == expected,
                '原生会话动作顺序不符')
        require([r.get('index') for r in rows if r['stage'] == 'end'] == list(range(first, index)),
                '原生窗口内会话编号错位')
        identity = rows[-3]
        require(identity.get('projectSha256') == binding['project'] and identity.get('firmware') == binding['firmware'],
                '窗口结束时的工程或固件不符')
        expected_segment = -1
        for r in rows:
            if r['stage'] == 'run':
                expected_segment += 1
            require(r['segment'] == expected_segment, '窗口内会话编号不连续')
            if r['stage'] == 'firstCallback':
                require(r['simPs'] == 0, '会话未从零开始')
            if r['stage'] == 'end':
                j = r.get('index')
                require(type(j) is int and 0 <= j < len(sessions) and r['simPs'] == sessions[j]['endPs']
                        and r.get('transition') == transitions[j], '分段时刻或重启方式与原始记录不符')
            if r['stage'] == 'screenshot':
                image = r.get('image')
                require(image in images and image not in pauses and images[image]['clockSha256'] == r.get('clockSha256')
                        and images[image]['session'] == first + expected_segment
                        and images[image]['requestedPs'] == r.get('requestedPs') == r['simPs'] and type(r.get('pausedPs')) is int
                        and r.get('resolutionPs') in (1000, 10**6) and r['pausedPs'] + r['resolutionPs'] > r['requestedPs'],
                        '暂停原图与截图请求不符')
                pauses[image] = {key: r[key] for key in ('requestedPs', 'pausedPs', 'resolutionPs')}
    require(index == len(sessions) and pauses.keys() == images.keys(), '会话或截图时刻记录缺失')
    return pauses
