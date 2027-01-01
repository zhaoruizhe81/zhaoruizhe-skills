"""Desktop ownership and append-only per-process evidence. No Win32 imports on replay."""

from contextlib import contextmanager
import json
import os
import re
from threading import RLock
import time
from uuid import uuid4

from .instruments import read_json, require
from .pipeline import EvidenceMissing, digest, evidence_file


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


def analog_groups(records):
    """The two recorders use independent group numbers even in the same process."""
    require(isinstance(records, list) and records, '缺少模拟采集分组')
    groups, seen = [], set()
    for kind, prefix, limit in [('spiceRecorder', 'analog', 16), ('digitalRecorder', 'group', 64)]:
        rows = [r for r in records if r['kind'] == kind]
        require(len(rows) <= limit and (rows or prefix == 'group'), '记录器组数不符')
        for i, record in enumerate(rows):
            names = record['channels']
            require(isinstance(names, list) and 1 <= len(names) <= 4 and (i == len(rows)-1 or len(names) == 4)
                    and all(isinstance(n, str) and n and n.isprintable() for n in names)
                    and len(set(names)) == len(names) and not seen.intersection(names), '采集通道重复或格式不符')
            seen.update(names)
            groups.append((f'{prefix}-{i:02d}.raw', record))
    require([r for _, r in groups] == records, '记录器类型或顺序不符')
    return groups


_ANALOG_HEADER = re.compile(rb'PRQA1 ([a-f0-9]{32}) (\d|1[0-5]) ([1-4]) ([1-9]\d{0,15}) ([1-9]\d{0,15}) s V\n')


def _analog_frame(line, width):
    from .analog import _raw_number

    fields = line.split()
    if len(fields) != width + 2 or not re.fullmatch(rb'0|[1-9]\d{0,5}', fields[0]):
        return None
    try:
        seconds, *_ = (_raw_number(field.decode('ascii')) for field in fields[1:])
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


def _run_segment(path, segment, signature, receipt):
    last = tick = None
    complete = False
    frames = inputs = 0
    with path.open('rb') as stream:
        for line in stream:
            require(not complete, f'{path.name} END 之后仍有记录')
            if not line.endswith(b'\n'):
                break
            if line.startswith(b'T '):
                ps = int(line[2:])
                if last is not None and tick is None:
                    tick = ps - last
                require(ps == 0 if last is None else tick > 0 and ps == last + tick, f'{path.name} 时间步长或原点不符')
                last = segment['lastPs'] = ps
            elif line.startswith(b'END '):
                require(last is not None and int(line[4:]) == last == receipt['endPs'], f'{path.name} 结束时刻不符')
                complete = True
            elif line.startswith((b'OVERFLOW', b'ERROR ')):
                raise EvidenceMissing(f'{path.name} 模型报告溢出或错误')
            else:
                require(line.startswith((b'D ', b'I ', b'V ')), f'{path.name} 记录类型不符')
                frames += line.startswith(b'D ')
                inputs += line.startswith(b'I ')
    if not complete:
        raise EvidenceMissing(f'{path.name} 缺失 END')
    require(frames == receipt['frames'] and inputs == receipt['inputs'], f'{path.name} 回调帧数或输入次数不符')
    require(digest(path) == signature, f'{path.name} 摘要不符')


def _wave_segment(root, segment, signatures, names, start, end):
    from .digital_wave import to_vcd
    from .wave_raw import parse_group

    expected = {f'group-{i // 4:02d}.raw' for i in range(0, len(names), 4)}
    require(names and set(signatures) == expected | {'wave.vcd'} and
            not ({p.name for p in root.glob('group-*.raw')} - expected), '波形分组或文件集合不匹配')
    signals = {}
    for i in range(0, len(names), 4):
        name = f'group-{i // 4:02d}.raw'
        segment['lastPs'] = None
        path = evidence_file(root, name)
        segment['lastPs'] = raw_tail(path)['lastPs']
        part, _ = parse_group(path, i // 4, names[i:i + 4], start, end)
        require(digest(path) == signatures.get(name), f'{name} 摘要不符')
        signals.update(part)
    vcd = evidence_file(root, 'wave.vcd', signatures.get('wave.vcd') or '')
    require(vcd.read_bytes() == to_vcd(signals, start, end).encode(), '原始回调与 VCD 不匹配')
    segment['lastPs'] = end


def _firmware(folder, binding, *, archived=False):
    files = binding.get('firmware')
    require(isinstance(files, dict), '固件清单无效')
    checked = 0
    for name, signature in files.items():
        require(re.fullmatch(r'[^/\\:]+\.(?:hex|elf|axf)', name, re.I) and isinstance(signature, str)
                and re.fullmatch('[a-f0-9]{64}', signature), '固件路径或摘要无效')
        # Older run archives omit redistributable firmware and only retain its identity.
        if archived and not os.path.lexists(folder / name):
            continue
        evidence_file(folder, name, signature)
        checked += 1
    return 'pass' if files and len(files) == checked else 'untested'


def _run_windows(folder, data, journals):
    from .scenario_run import verify_windows, _sdf_name, SHA

    binding, result, files = data['binding'], data['result'], data['files']
    sessions, images = result['sessions'], result['screenshots']
    require(binding.get('model') == SHA and not (folder / 'project').is_symlink(), '原生模型或工程目录不符')
    copies = list((folder / 'project').glob('*.pdsprj'))
    if not copies:
        raise EvidenceMissing('缺少采集工程副本')
    require(len(copies) == 1 and not copies[0].is_symlink() and digest(copies[0]) == binding['project'],
            '工程副本与采集摘要不符')
    for directory in ('raw', 'screenshots'):
        root = folder / directory
        require(not root.is_symlink() and (not root.exists() or all(f'{directory}/{p.name}' in files for p in root.iterdir())),
                '含未登记原始回调、网表或截图')
    transitions = []
    for step in result['steps']:
        action = step['step'].get('action')
        if action in ('restart', 'reopen'):
            require(step['session'] == len(transitions), '重启步骤与会话编号不符')
            transitions.append(action)
    transitions.append('stop')
    require(len(sessions) == len(transitions), '会话与重启步骤数量不符')
    windows = binding.get('windows', [])
    require(isinstance(windows, list), '窗口记录格式不符')
    expected = {f'raw/{i}.raw' for i in range(len(sessions))}
    for i in range(max(1, len(windows))):
        name = 'raw/' + _sdf_name(i)
        expected.add(name)
        evidence_file(folder, name, files.get(name) or '')
    for image, meta in images.items():
        require(re.fullmatch(r'[^/\\:]+\.[pP][nN][gG]', image), '无效截图路径')
        for prefix, field in [('', 'sha256'), ('clock-', 'clockSha256')]:
            name = 'screenshots/' + prefix + image
            expected.add(name)
            require(files.get(name) == meta[field], '截图文件摘要未登记')
            evidence_file(folder, name, meta[field])
    require(set(files) == expected, '原生会话文件清单异常')
    verify_windows(folder, sessions, transitions, images, binding)
    require({j['file'] for j in journals} == {w['file'] for w in windows}, '窗口日志与回执不匹配')
    return transitions


def _analog_journal(folder, journals, receipt, project, streams):
    if not journals:
        return 'untested'
    require(len(journals) == 1, '模拟采集混入多份桌面记录')
    rows = read_journal(folder / journals[0]['file'])
    binding = receipt['binding']
    require(rows[0].get('project') == project.name and rows[0].get('projectSha256') == binding['projectSha256']
            and rows[-1]['pid'] == receipt['result']['verificationPid']
            and [r.get('sha256') for r in rows if r['stage'] == 'sdf'] == [binding['sdfSha256']],
            '模拟采集日志与工程、PID 或 SDF 不符')
    if rows[0]['kind'] in ('desktop', 'wave'):
        # Older captures did not distinguish the SPICE and digital recorders.
        callbacks = [r['lastValid'] for r in rows if r['stage'] == 'firstCallback']
        require(not callbacks or (rows[0]['kind'] == 'wave' and 'digitalModelSha256' in binding
                                  and callbacks == ['group-00.raw:2']), '旧采集日志含非预期的首回调')
        return 'untested'
    require(rows[0]['kind'] == 'analog', '模拟采集日志种类不符')
    if not any(r['stage'] == 'firstCallback' for r in rows):
        raise EvidenceMissing('SESSION.FIRST_FRAME 桌面日志缺少首个模拟回调')
    require([r['stage'] for r in rows[4:]] == ['export', 'sdf', 'run', 'firstCallback', 'stop', 'close', 'cleanup'],
            '模拟采集日志阶段不符')
    first = rows[7]
    require(any(s.get('firstPs') is not None and first['simPs'] == s['firstPs']
                and first['lastValid'] == s['file'] + ':2' for s in streams), '首个模拟回调与原始帧不符')
    require(rows[8].get('streams') == rows[-1].get('streams') == streams and
            rows[8]['lastValid'] == f"{streams[0]['file']}:{streams[0]['lastSequence'] + 2}" and
            rows[8]['simPs'] == streams[0]['lastPs'], '停止或清理记录与采集分组不符')
    return 'pass'


def _analog_review(folder, receipt, report, check, issues):
    from hashlib import sha256
    from . import analog, wave
    from .digital_wave import summarize, to_vcd
    from .wave_raw import parse_group

    require(receipt.get('command') == 'analog' and receipt.get('source') == 'vsm'
            and receipt.get('protocolVersion') == 1, '需要原始模拟采集报告')
    result = report['result']
    report['checks']['analogFirstCallback'] = 'untested'
    native = receipt.get('result', {})
    complete = receipt.get('stage') == 'complete'
    groups = analog_groups(native['instruments']) if complete or native.get('instruments') else []
    names = {name for name, _ in groups}
    streams = {s['file']: s for s in stream_tails(folder, 'analog')}
    for name in names - streams.keys():
        streams[name] = dict(file=name, lastPs=None, end=False, issue='SESSION.FIRST_FRAME')
    result['streams'] = [streams[k] for k in sorted(streams)]
    if not complete:
        # A timeout inside wave._capture happens before analog creates the binding and CSV.
        target = next((s['targetPs'] for s in streams.values() if 'targetPs' in s), None)
        if groups and 'PRQSTOP' in groups[0][1].get('properties', {}):
            target = int(groups[0][1]['properties']['PRQSTOP'])
        for i, stream in enumerate(result['streams']):
            end = target if target is not None else stream.get('targetPs')
            item = dict(index=i, name=stream['file'], status='untested', lastPs=stream['lastPs'],
                        endPs=end, end=stream['end'])
            result['segments'].append(item)
            if not stream['end']:
                item['missing'] = dict(afterPs=stream['lastPs'], untilPs=end)
                code = stream.get('issue', 'SESSION.STREAM_GAP')
                issues.append((1 if code == 'SESSION.MISMATCH' else 3, code, stream['file']))
        reason = receipt.get('error') or '缺少完整模拟采集报告'
        rc = 1 if receipt.get('exitCode') == 1 else 3
        issues.append((rc, 'SESSION.MISMATCH' if rc == 1 else classify(reason, stage=receipt.get('stage')), reason))
        return

    binding, evaluation = receipt['binding'], receipt['evaluation']
    session, files = binding['session'], binding['files']
    start, end, step = evaluation['startPs'], evaluation['endPs'], evaluation['maxStepPs']
    require(all(type(n) is int for n in (start, end, step)) and 0 <= start < end <= 3600 * 10**12
            and 0 < step <= end and step == native['requestedMaxStepPs'] and re.fullmatch('[a-f0-9]{32}', session),
            '模拟时窗、步长或会话号不符')
    expected = names | {name[:-4] + '.in' for name in names if name.startswith('analog-')}
    require(set(files) == expected and set(streams) == names and
            all(p.name in expected for p in folder.glob('analog-*.in')), '模拟采集文件集合不符')
    require(all(receipt['checks'].get(key) == 'pass' for key in
                ('readback', 'nativeSdf', 'sdfComparison', 'execution', 'capture', 'waveform'))
            and native.get('originalsUnchanged') is True and native.get('sdfBound') is True
            and native.get('sdfStatus') == 'pass' and native.get('sampler') == 'SPICE.accept'
            and native.get('sourceSha256') == receipt['inputs']['project']
            and native.get('planSha256') == receipt['inputs']['plan']
            and native['projectSha256'] == binding['projectSha256'], '模拟采集报告的原件或网表绑定不符')
    digital = any(name.startswith('group-') for name in names)
    require(digital == ('digital' in native) == ('digitalModelSha256' in binding) == ('vcdSha256' in binding),
            '数模同窗记录器声明不符')
    models = [(analog, 'modelSha256')]
    if digital:
        models.append((wave, 'digitalModelSha256'))
    for module, field in models:
        require(binding[field] == module.MODEL_SHA256, f'{module.MODEL.name} 模型摘要不符')
        if os.path.lexists(folder / module.MODEL.name):
            evidence_file(folder, module.MODEL.name, binding[field])
    copies = list(folder.glob('*.pdsprj'))
    if not copies:
        raise EvidenceMissing('缺少模拟采集工程副本')
    require(len(copies) == 1, '模拟采集目录工程不唯一')
    project = evidence_file(folder, copies[0].name, binding['projectSha256'])
    evidence_file(folder, project.with_suffix('.SDF').name, binding['sdfSha256'])
    require({r['program']: r['sha256'] for r in native['firmware']} == binding['firmware'], '采集固件清单不符')
    report['checks']['firmwareCopy'] = _firmware(folder, binding)
    signals = {}
    # Stream the canonical CSV into the digest without keeping all groups' voltages in memory.
    csv = sha256(b'group,sequence,seconds,ps,channel,reference,unit,value,valid\n')

    def verify(item):
        name = item['name']
        _, record = groups[item['index']]
        tail = streams[name]
        item.update(lastPs=tail['lastPs'], end=tail['end'], firstPs=tail.get('firstPs'))
        if tail.get('issue') == 'SESSION.FIRST_FRAME':
            raise EvidenceMissing(f'SESSION.FIRST_FRAME {name} 缺少完整首帧')
        path = evidence_file(folder, name)
        group = int(path.stem.split('-')[1])
        channels = record['channels']
        props = record['properties']
        require(props['PRQGROUP'] == str(group) and props['PRQSTOP'] == str(end), f'{name} 组号或目标时刻不符')
        if record['kind'] == 'digitalRecorder':
            require(props['MODDLL'] == wave.MODEL.name, f'{name} 数字模型不符')
            part, stats = parse_group(path, group, channels, start, end)
            signals.update(part)
            item.update(frames=stats['rawCount'], firstPs=0)
        else:
            require(props['MODDLL'] == analog.MODEL.name and props['PRQSTEP'] == str(step) and
                    props['PRQCOUNT'] == str(len(channels)) and props['PRQSOURCE'] == str(record['sourcePin']),
                    f'{name} 模拟模型或采样参数不符')
            config = path.with_suffix('.in').name
            expected_input = analog.config_text(record, {'source': native['sourceModel']}, session)
            require(evidence_file(folder, config, files[config]).read_bytes() == expected_input.encode('ascii'),
                    f'{config} 与采集会话或激励不符')
            rows = analog.parse(path, session, group, channels, evaluation)
            item.update(frames=len(rows), lastPs=rows[-1][1], firstPs=rows[0][1])
            summary = native['groups'][group]
            gaps = [rows[i][1] - rows[i-1][1] for i in range(1, len(rows))]
            require(summary == dict(channels=channels, frames=len(rows), startPs=rows[0][1], endPs=rows[-1][1],
                                    maxGapPs=max(gaps), sameTime=gaps.count(0)), f'{name} 采样统计与原报告不符')
            for seq, (seconds, ps, values) in enumerate(rows):
                for channel, v in zip(channels, values):
                    csv.update(f'{group},{seq},{seconds:.17g},{ps},{channel},GND,V,{v:.17g},1\n'.encode('ascii'))
        require(digest(path) == files[name], f'{name} 原始帧摘要不符')

    for i, (name, _) in enumerate(groups):
        check(i, name, end, verify)
    if all(s['status'] == 'pass' for s in result['segments']):
        require(len(native['groups']) == len(expected) - len(names), '模拟采样组数不符')
        evidence_file(folder, 'analog.csv', receipt['traceSha256'])
        require(csv.hexdigest() == receipt['traceSha256'], '原始回调与模拟 CSV 不匹配')
        if digital:
            vcd = evidence_file(folder, 'wave.vcd', binding['vcdSha256'])
            require(vcd.read_bytes() == to_vcd(signals, start, end).encode() and
                    native['digital'] == summarize(signals, start, end), '同窗数字回调与 VCD 或统计不匹配')
        report['checks']['analogFirstCallback'] = _analog_journal(folder, result['processes'], receipt,
                                                                 project, result['streams'])
    rc = receipt['exitCode']
    require(receipt['status'] == evaluation['status'] and rc == {'pass': 0, 'fail': 1, 'untested': 3}[receipt['status']],
            '原始模拟测量状态与退出码不符')
    if rc:
        issues.append((rc, 'ASSERT.MISMATCH' if rc == 1 else 'ASSERT.INCOMPLETE', 'analog.report.json'))


def review(folder, report):
    """Check each segment independently. A later complete segment never fills an earlier gap."""
    from . import diagnostics

    report.update(stage='replay', source='replay')
    report['checks'].update(execution='untested', nativeSdf='untested', function='untested')
    segments, journals = [], []
    result = report['result'] = dict(segments=segments, processes=journals, physicalPowerLoss='untested')
    issues = []

    def problem(exc, name):
        code = 1 if isinstance(exc, (ValueError, KeyError, TypeError, IndexError, AttributeError)) else 3
        reason = 'SESSION.FIRST_FRAME' if str(exc).startswith('SESSION.FIRST_FRAME') else 'SESSION.STREAM_GAP'
        issues.append((code, 'SESSION.MISMATCH' if code == 1 else reason, f'{name}: {exc}'))
        return code

    entries = [name for name in ('session.json', 'replay.json', 'wave.report.json', 'analog.report.json')
               if (folder / name).is_file()]
    require(len(entries) <= 1, '混有不同会话的原始回执')
    for path in sorted(folder.glob('desktop-*.jsonl')):
        try:
            rows = read_journal(path)
        except (EvidenceMissing, OSError, ValueError) as exc:
            problem(exc, path.name)
            continue
        cleanup = rows[-1]
        fault = next((r for r in rows if r['stage'] == 'fault'), None)
        journals.append(dict(file=path.name, cleanup=cleanup, fault=fault,
                             firstWaitNs=[r['firstWaitNs'] for r in rows if r['stage'] == 'firstCallback']))
        if fault or not cleanup.get('exited') or cleanup.get('forced') or cleanup.get('exitCode') != 0:
            issues.append((3, fault.get('code', 'SESSION.ERROR') if fault else 'SESSION.EXIT', path.name))
    if (folder / 'clock.json').is_file():
        data = read_json(evidence_file(folder, 'clock.json'))
        result['clock'] = progress(data.get('ticksPsNs'), data.get('totalNs'))
        if result['clock']['state'] in ('stalled', 'unobserved'):
            code = 'SESSION.STALLED' if result['clock']['state'] == 'stalled' else 'SESSION.FIRST_FRAME'
            issues.append((3, code, 'clock.json'))

    def check(index, name, end, action):
        item = dict(index=index, name=name, endPs=end, lastPs=None, status='untested')
        segments.append(item)
        try:
            action(item)
            item['status'] = 'pass'
        except (EvidenceMissing, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            code = problem(exc, name)
            item.update(error=str(exc), status='fail' if code == 1 else 'untested',
                        missing=dict(afterPs=item['lastPs'], untilPs=end))

    if (folder / 'session.json').is_file():
        data = read_json(evidence_file(folder, 'session.json'))
        from .wave import _settings, MODEL_SHA256
        start, end, channels = _settings(evidence_file(folder, 'wave.json'))
        capture = folder / 'capture'
        require(not capture.is_symlink() and data.get('recorder') == MODEL_SHA256
                and not os.path.lexists(folder / 'active.txt') and not any(capture.glob('group-*.raw')),
                '记录器版本不符或含未归档的活动会话')
        for pattern, field in [('*.pdsprj', 'project'), ('*.hex', 'firmware')]:
            copies = list(capture.glob(pattern))
            if not copies:
                raise EvidenceMissing(f'采集目录缺少 {pattern}')
            require(len(copies) == 1, '采集目录有多个工程或固件候选')
            evidence_file(capture, copies[0].name, data.get(field) or '')
        runs = data.get('runs')
        require(isinstance(runs, list) and runs, '缺少分段记录')
        require(len({r['name'] for r in runs}) == len(runs), '分段名称重复')
        for i, row in enumerate(runs):
            name = row['name']
            require(re.fullmatch('[A-Za-z0-9_-]+', name) and not (folder / name).is_symlink()
                    and type(row['pid']) is int and row['pid'] > 0 and type(row['window']) is int
                    and row['window'] >= 0 and isinstance(row['files'], dict), '会话路径或进程记录无效')
            require(row['window'] == 0 if not i else row['window'] == runs[i-1]['window'] + int(row['pid'] != runs[i-1]['pid']),
                    '进程与重开记录不一致')

            def verify_wave(item):
                evidence_file(folder, f"window-{row['window']}.SDF", row['sdf'])
                _wave_segment(folder / name, item, row['files'], list(channels), start, end)

            check(i, name, end, verify_wave)
            segments[-1].update(pid=row['pid'], window=row['window'],
                                transition='start' if not i else 'restart' if runs[i-1]['pid'] == row['pid'] else 'reopen')
    elif (folder / 'replay.json').is_file():
        data = read_json(evidence_file(folder, 'replay.json'))
        source = read_json(evidence_file(folder, 'report.json'))
        require(source.get('command') == 'run' and source.get('result') == data.get('result')
                and source.get('protocolVersion') == 1 and data['result']['verdict'] == source.get('status')
                and source.get('exitCode') == {'pass': 0, 'fail': 1, 'untested': 3}.get(source.get('status'))
                and isinstance(data.get('binding'), dict) and data['binding'].get('inputs') == source.get('inputs')
                and isinstance(data.get('files'), dict) and not (folder / 'raw').is_symlink(), '会话与原报告不匹配')
        runs = data['result']['sessions']
        require(isinstance(runs, list) and runs, '缺少会话记录')
        for i, row in enumerate(runs):
            require(row['index'] == i, '会话编号不符')
            name = f'raw/{i}.raw'
            check(i, name, row['endPs'], lambda item: _run_segment(evidence_file(folder, name), item,
                                                                    data['files'].get(name), row))
        try:
            transitions = _run_windows(folder, data, journals)
            report['checks']['firmwareCopy'] = _firmware(folder / 'project', data['binding'],
                                                        archived='windows' not in data['binding'])
            for item, transition in zip(segments, transitions):
                item.update(endAction=transition)
        except (EvidenceMissing, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            problem(exc, 'replay.json')
        if source.get('exitCode') != 0:
            issues.append((1 if source.get('exitCode') == 1 else 3, 'SESSION.ASSERT_TIMEOUT', 'report.json'))
    elif (folder / 'analog.report.json').is_file():
        try:
            receipt = read_json(evidence_file(folder, 'analog.report.json'))
            _analog_review(folder, receipt, report, check, issues)
        except (EvidenceMissing, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            problem(exc, 'analog.report.json')
    elif (folder / 'wave.report.json').is_file():
        receipt = read_json(evidence_file(folder, 'wave.report.json'))
        if receipt.get('exitCode') == 0:
            from .wave import MODEL_SHA256
            require(receipt.get('command') == 'wave' and receipt.get('source') == 'vsm'
                    and receipt.get('status') == 'pass' and receipt.get('checks', {}).get('execution') == 'pass',
                    '缺少原生采集报告')
            binding = receipt['binding']
            require(binding.get('modelSha256') == MODEL_SHA256, '原生模型版本不符')
            copies = list(folder.glob('*.pdsprj'))
            if not copies:
                raise EvidenceMissing('缺少波形采集工程副本')
            require(len(copies) == 1 and not copies[0].is_symlink() and digest(copies[0]) == binding['projectSha256'],
                    '波形工程与摘要不符')
            evidence_file(folder, copies[0].with_suffix('.SDF').name, binding['sdfSha256'])
            report['checks']['firmwareCopy'] = _firmware(folder, binding)
            if journals:
                require(len(journals) == 1 and journals[0]['cleanup']['kind'] == 'wave' and
                        journals[0]['cleanup']['pid'] == receipt['result']['verificationPid']
                        and len(journals[0]['firstWaitNs']) == 1, '波形日志与采集报告不匹配')
            raw = receipt['binding']['raw']
            sig = dict(raw, **{'wave.vcd': receipt['traceSha256']})
            summary = receipt['result']['summary']
            start, end = summary['startPs'], summary['endPs']
            names = list(receipt['result']['channels'])
            check(0, 'wave', end, lambda item: _wave_segment(folder, item, sig, names, start, end))
        elif not issues:
            issues.append((3, classify(receipt.get('error'), stage=receipt.get('stage')), 'wave.report.json'))
    elif (folder / 'report.json').is_file():
        source = read_json(evidence_file(folder, 'report.json'))
        partial = source.get('partial', {})
        require(source.get('command') == 'run' and not (folder / 'raw').is_symlink(), '缺少闭环采集报告')
        for i, row in enumerate(partial.get('completed', [])):
            name = f'raw/{i}.raw'
            check(i, name, row['endPs'], lambda item: _run_segment(evidence_file(folder, name), item,
                                                                   partial.get('files', {}).get(name), row))
        raw = folder / 'raw/stream.raw'
        if raw.is_file():
            result['interrupted'] = raw_tail(evidence_file(folder, 'raw/stream.raw'))
        if not issues:
            issues.append((3, partial.get('fault', 'SESSION.STREAM_GAP'), '缺少完整会话回执'))
    elif not issues:
        raise EvidenceMissing('缺少可复判的原始会话与摘要')
    result['completed'] = sum(item['status'] == 'pass' for item in segments)
    if issues:
        code = min(i[0] for i in issues)
        _, key, report['error'] = next(item for item in issues if item[0] == code)
        diagnostics.finish(report, code, error_code=key)
        result['issues'] = [dict(exitCode=c, code=k, detail=d) for c, k, d in issues]
        return code
    report['checks']['segments'] = 'pass'
    report['stage'] = 'complete'
    return 0
