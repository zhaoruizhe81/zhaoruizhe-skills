"""Read one recorder clock. Keep SPICE accept points distinct from settled samples."""

import math
import os
import shutil
import time
import re
from dataclasses import dataclass, field
from itertools import pairwise

from .evidence_io import EvidenceMissing, digest, evidence_file
from .digital_wave import read_vcd
from .runtime import WAVE_MODEL, WAVE_SHA256
from .validation import keys, require
from .wave_raw import parse_group


def validate_settings(data):
    keys(data, {'schemaVersion', 'channels', 'endPs'}, {'startPs'}, 'wave')
    require(type(data['schemaVersion']) is int and data['schemaVersion'] == 1, '不支持的波形清单版本')
    start, end = data.get('startPs', 0), data['endPs']
    require(type(start) is int and type(end) is int and 0 <= start < end <= 3600 * 10**12,
            '需要整数皮秒窗口 0 <= startPs < endPs <= 3600000000000000')
    channels = data['channels']
    require(isinstance(channels, dict) and 1 <= len(channels) <= 256, 'channels 需要 1–256 个通道')
    for name, target in channels.items():
        require(name and name == name.strip() and name.isprintable(), f'无效通道名 {name!r}')
        require(isinstance(target, str) and target.strip() and not target.strip().upper().startswith('@LOCAL.'),
                f'{name} 需要原工程的网络目标')
    return start, end, channels


@dataclass(frozen=True)
class Capture:
    kind: str
    start_ps: int
    end_ps: int
    digital: dict
    inputs: dict
    complete: bool = True
    analog: dict = field(default_factory=dict)
    groups: dict = field(default_factory=dict)
    session: int | str | None = None
    source_inputs: dict = field(default_factory=dict)
    raw_compared: bool = False

    def settled(self):
        """Timing and statistics need increasing timestamps. ERC uses analog directly."""
        return settled(self.analog)

    def digital_tuple(self):
        return self.digital, self.start_ps, self.end_ps, self.complete, self.inputs


def settled(channels):
    samples = {}
    for name, rows in channels.items():
        samples[name] = [a for a, b in pairwise(rows) if a[0] != b[0]]
        if rows:
            samples[name].append(rows[-1])
    return samples


class CaptureFiles:
    """Track only the files actually used, including a selected run segment."""

    def __init__(self, root):
        self.root = root
        self.inputs = {}

    def __call__(self, name, expected=None):
        path = evidence_file(self.root, name, expected)
        self.inputs[name] = digest(path) if expected is None else expected
        return path

    def verify(self):
        for name, sha in self.inputs.items():
            evidence_file(self.root, name, sha)


def read_vcd_file(path):
    text = path.read_text(encoding='utf-8')
    # An external VCD's last change does not prove how long observation continued.
    return (*read_vcd(text), text.lstrip().startswith('$version proteus_compose '))


def read_standalone(path, pins=None):
    inputs = {path.name: digest(path)}
    kind = path.suffix.lower()[1:]
    if kind == 'vcd':
        require(pins is None, 'VCD 从变量声明取得通道名')
        channels, start, end, complete = read_vcd_file(path)
    else:
        require(kind == 'raw' and pins, '需要 wave 目录、.vcd 或 .raw 配合 --pins')
        with path.open('rb') as stream:
            head = stream.readline(64)
        if not head.endswith(b'\n'):
            raise EvidenceMissing('PRQ1 文件头截断')
        header = re.fullmatch(rb'PRQ1 (\d+) (\d+)\r?\n', head)
        require(header is not None, '需要 PRQ1 数字采集组')
        group, end = map(int, header.groups())
        channels, _ = parse_group(path, group, pins, 0, end)
        start, complete = 0, True
    require(digest(path) == inputs[path.name], '解码期间波形文件发生变化')
    return Capture(kind, start, end, channels, inputs, complete)


def wave_groups(files, columns, start, end, signatures):
    signals, groups = {}, []
    for i, names in enumerate(columns):
        name = f'group-{i:02d}.raw'
        require(name in signatures, f'采集组不匹配 {name}')
        path = files(name, signatures[name] or '')
        part, info = parse_group(path, i, names, start, end)
        require(not signals.keys() & part.keys(), f'重复通道 {name}')
        signals.update(part)
        groups.append(dict(info, file=name, channels=names))
    return signals, groups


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


def config_text(record, data, session):
    source = data['source'] if record['sourcePin'] else {}
    return f'{session} {source.get("ohms", 0):.17g}\n' + ''.join(
        f'{p} {v:.17g}\n' for p, v in source.get('pwl', [])
    )


PS = 10**12
CSV_HEADER = b'group,sequence,seconds,ps,channel,reference,unit,value,valid\n'
_DECIMAL = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


def raw_number(text):
    require(_DECIMAL.fullmatch(text), '原始记录数值格式不符')
    value = float(text)
    require(math.isfinite(value), '原始记录含非有限数值')
    if value == 0.0:
        require(not re.search('[1-9]', text.lower().partition('e')[0]), '原始记录中非零值下溢')
    return value


def parse_analog(path, session, group, names, data):
    header = f'PRQA1 {session} {group} {len(names)} {data["endPs"]} {data["maxStepPs"]} s V\n'
    rows = []
    # Match Probe::accept in seconds before rounding any labels to picoseconds.
    start = data.get('startPs', 0) * 1.0e-12 + 1.0e-16
    stop = data['endPs'] * 1.0e-12 - 1.0e-16
    with path.open('r', encoding='ascii', newline='') as stream:
        require(stream.readline() == header, f'{path.name} 单位、会话或组不符')
        for line in stream:
            if not line.endswith('\n') or line.startswith('OVERFLOW'):
                raise EvidenceMissing(f'{path.name} 在第 {len(rows)} 帧截断或溢出')
            if line.startswith('END '):
                require(line == f'END {len(rows)}\n' and not stream.read(1), 'END 计数不符或尾部多出数据')
                break
            parts = line.split()
            require(len(parts) == len(names) + 2 and parts[0] == str(len(rows)) and len(rows) < 1000000,
                    '帧宽、序号或上限不符')
            require(not rows or rows[-1][0] < stop, '到达原生终点后仍有额外帧')
            seconds, *volts = map(raw_number, parts[1:])
            require(0 <= seconds <= 7200, '时钟越界')
            require(not rows or seconds >= rows[-1][0], '求解器时间倒退')
            rows.append((seconds, round(seconds * PS), volts))
        else:
            raise EvidenceMissing(
                f'{path.name} 缺少 END，最后有效时刻 {rows[-1][1] if rows else None} ps，目标 {data["endPs"]} ps'
            )
    if len(rows) < 2 or rows[0][0] > start or rows[-1][0] < stop:
        raise EvidenceMissing(
            f'{path.name} 实际覆盖 {rows[0][0] if rows else None} 至 {rows[-1][0] if rows else None} s，目标 {data["endPs"]} ps'
        )
    return rows


def analog_group(path, session, group, names, data, emit, channels=None):
    """Emit the canonical CSV in accept order, optionally retaining every point for ERC."""
    rows = parse_analog(path, session, group, names, data)
    gaps = [b[1] - a[1] for a, b in pairwise(rows)]
    if channels is not None:
        channels.update({name: [] for name in names})
    for seq, (seconds, ps, values) in enumerate(rows):
        for name, v in zip(names, values, strict=True):
            emit(f'{group},{seq},{seconds:.17g},{ps},{name},GND,V,{v:.17g},1\n'.encode('ascii'))
            if channels is not None:
                channels[name].append((ps, v))
    return {'channels': names, 'frames': len(rows), 'startPs': rows[0][1], 'endPs': rows[-1][1],
            'maxGapPs': max(gaps), 'sameTime': gaps.count(0)}


def run_segment(path, segment, signature, receipt, *, recorder=None):
    """Check one segment and optionally reconstruct the recorded inputs in the same pass."""
    last = tick = None
    complete = False
    frames = inputs = 0
    rows = []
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
                if recorder is not None:
                    recorder.tick(rows)
                    require(recorder.now == ps, '回调时钟与场景不符')
                    rows = []
            elif line.startswith(b'END '):
                require(not rows, '末次 T 后仍有回调')
                require(last is not None and int(line[4:]) == last == receipt['endPs'], f'{path.name} 结束时刻不符')
                complete = True
            elif line.startswith((b'OVERFLOW', b'ERROR ')):
                raise EvidenceMissing(f'{path.name} 模型报告溢出或错误')
            else:
                require(line.startswith((b'D ', b'I ', b'V ')), f'{path.name} 记录类型不符')
                frames += line.startswith(b'D ')
                inputs += line.startswith(b'I ')
                if recorder is not None:
                    # Command scheduling belongs to run --replay, not the timing observer.
                    if line.startswith(b'I '):
                        recorder.expected.append(tuple(map(int, line.split()[1:])))
                    rows.append(line.decode('ascii'))
    if not complete:
        raise EvidenceMissing(f'{path.name} 缺失 END')
    require(frames == receipt['frames'] and inputs == receipt['inputs'], f'{path.name} 回调帧数或输入次数不符')
    require(digest(path) == signature, f'{path.name} 摘要不符')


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
