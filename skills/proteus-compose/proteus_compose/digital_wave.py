"""四态数字波形。时刻均为绝对整数皮秒，初值只建立基线，终点不补边沿。"""

from heapq import merge
from itertools import pairwise
import re


_PS_PER_SECOND = 10**12
_FS = {'fs': 1, 'ps': 10**3, 'ns': 10**6, 'us': 10**9, 'ms': 10**12, 's': 10**15}
_ENCODED = '__pc_utf8_'


def _validate(channels, start_ps, end_ps):
    if type(start_ps) is not int or type(end_ps) is not int or not 0 <= start_ps < end_ps:
        raise ValueError('需要整数皮秒窗口 0 <= startPs < endPs')
    if not isinstance(channels, dict) or not channels:
        raise ValueError('至少需要一个数字通道')
    for name, rows in channels.items():
        if not isinstance(name, str) or not name.strip() or not name.isprintable():
            raise ValueError(f'通道名须为非空可打印字符串 {name!r}')
        if not isinstance(rows, list) or not rows:
            raise ValueError(f'{name} 缺少初值，未知请显式记录 x')
        previous = None
        for i, row in enumerate(rows):
            if not isinstance(row, list) or len(row) != 2:
                raise ValueError(f'{name}[{i}] 需要 [atPs, level]')
            at, level = row
            if type(at) is not int or not start_ps <= at <= end_ps:
                raise ValueError(f'{name}[{i}] 时刻须为窗口内的整数皮秒')
            if i == 0 and at != start_ps:
                raise ValueError(f'{name} 在 {start_ps} ps 缺少初值，未知请显式记录 x')
            if previous is not None and at <= previous:
                raise ValueError(f'{name}[{i}] 时刻重复或倒序 {at} ps')
            if not isinstance(level, str) or level not in ('0', '1', 'x', 'z'):
                raise ValueError(f'{name}[{i}] 非法数字电平 {level!r}')
            previous = at


class _Durations:
    def __init__(self):
        self.count = self.total = 0
        self.minimum = self.maximum = None

    def add(self, ps):
        self.count += 1
        self.total += ps
        self.minimum = ps if self.minimum is None else min(self.minimum, ps)
        self.maximum = ps if self.maximum is None else max(self.maximum, ps)

    def mean(self):
        if self.count:
            whole, remainder = divmod(self.total, self.count)
            return self.total / self.count if remainder else whole
        return None


def _measure(rows, end_ps):
    time = dict.fromkeys('01xz', 0)
    changes = rising = falling = cycle_high = 0
    periods, widths = _Durations(), _Durations()
    rise = fall = None
    for (before, old), (at, new) in pairwise(rows):
        time[old] += at - before
        if old == new:
            continue
        changes += 1
        if old == '0' and new == '1':
            rising += 1
            if rise is not None and fall is not None:
                periods.add(at - rise)
                cycle_high += fall - rise
            rise, fall = at, None
        elif old == '1' and new == '0':
            falling += 1
            fall = at
            if rise is not None:
                widths.add(fall - rise)
        else:
            # 经过 x 或 z 后，首个已知电平重新建立基线。
            rise = fall = None
    last, level = rows[-1]
    time[level] += end_ps - last
    return dict(initial=rows[0][1], final=level, sampleCount=len(rows), changeCount=changes,
                lowPs=time['0'], highPs=time['1'], unknownPs=time['x'], highImpedancePs=time['z'],
                edgeCount=rising + falling, risingEdges=rising, fallingEdges=falling,
                highPulseCount=widths.count, highPulseTimePs=widths.total, highWidthPs=widths.mean(),
                highWidthMinPs=widths.minimum, highWidthMaxPs=widths.maximum,
                cycleCount=periods.count, cycleTimePs=periods.total, cycleHighPs=cycle_high,
                periodPs=periods.mean(), periodMinPs=periods.minimum, periodMaxPs=periods.maximum,
                frequencyHz=periods.count * _PS_PER_SECOND / periods.total if periods.count else None,
                dutyPercent=100 * cycle_high / periods.total if periods.count else None)


def summarize(channels: dict[str, list[list]], start_ps: int, end_ps: int) -> dict:
    """时长积分到 end_ps，恰在终点的实测沿可结束脉冲或周期。

    highPs 含两端残段，highPulseTimePs 仅累加实测上升至下降沿的完整脉宽，
    highWidthPs 是这些脉宽的均值。上升→下降→上升界定完整周期，periodPs 取均值，
    frequencyHz 按周期总数和总时长计算，dutyPercent 取周期内累计高电平占比。
    没有对应的完整脉冲或周期时，均值、极值、频率及占空比返回 None。
    """
    _validate(channels, start_ps, end_ps)
    return dict(timeUnit='ps', startPs=start_ps, endPs=end_ps, durationPs=end_ps - start_ps,
                channels={name: _measure(rows, end_ps) for name, rows in channels.items()})


def _reference(name):
    # VCD 的转义标识符也不能包含空白。保留常见端点名可读，其他名称可逆编码。
    if not name.isascii() or ' ' in name or name.startswith(_ENCODED):
        return _ENCODED + name.encode('utf-8').hex()
    return name if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*', name) else '\\' + name


def _changes(code, rows):
    for i in range(1, len(rows)):
        at, level = rows[i]
        yield at, code, level


def to_vcd(channels: dict[str, list[list]], start_ps: int, end_ps: int) -> str:
    """输出 1 ps 标量 VCD，保留重复采样和静默尾段，返回前复读核对每个点。"""
    _validate(channels, start_ps, end_ps)
    count = sum(map(len, channels.values()))
    lines = [f'$version proteus_compose startPs={start_ps} endPs={end_ps} samples={count} $end',
             '$timescale 1ps $end', '$scope module capture $end']
    names = sorted(channels)
    for i, name in enumerate(names):
        lines.append(f'$var wire 1 v{i} {_reference(name)} $end')
    lines.extend(('$upscope $end', '$enddefinitions $end', f'#{start_ps}', '$dumpvars'))
    lines.extend(f'{channels[name][0][1]}v{i}' for i, name in enumerate(names))
    lines.append('$end')
    stamp = start_ps
    streams = [_changes(i, channels[name]) for i, name in enumerate(names)]
    for at, code, level in merge(*streams):
        if at != stamp:
            lines.append(f'#{at}')
            stamp = at
        lines.append(f'{level}v{code}')
    if stamp != end_ps:
        lines.append(f'#{end_ps}')
    lines.append('')
    text = '\n'.join(lines)
    del lines
    if read_vcd(text) != (channels, start_ps, end_ps):
        raise ValueError('VCD 复读与输入通道或采集窗口不一致')
    return text


def _header(tokens):
    version = scale = scope = None
    variables = {}
    for tag in tokens:
        args = []
        for word in tokens:
            if word == '$end':
                break
            args.append(word)
        else:
            raise ValueError(f'VCD 声明截断 {tag}')
        if tag == '$enddefinitions' and not args and scope is not True:
            break
        if tag in ('$date', '$comment'):
            continue
        if tag == '$version' and version is None:
            version = ' '.join(args)
        elif tag == '$timescale' and scale is None:
            match = re.fullmatch(r'(1|10|100)\s?(fs|ps|ns|us|ms|s)', ' '.join(args))
            if not match:
                raise ValueError('VCD 时基有误')
            scale = int(match[1]) * _FS[match[2]]
        elif tag == '$scope' and len(args) == 2 and scope is None and not variables:
            scope = True
        elif tag == '$upscope' and not args and scope is True:
            scope = False
        elif tag == '$var' and len(args) == 4 and scope is not False:
            kind, width, code, ref = args
            if kind not in ('wire', 'reg', 'logic') or code in variables or not re.fullmatch(r'[!-~]+', code):
                raise ValueError(f'VCD 变量类型或标识符有误、重复 {code!r}')
            variables[code] = width, ref.removeprefix('\\')
        else:
            raise ValueError(f'VCD 声明重复、错位或不支持 {tag}')
    else:
        raise ValueError('VCD 缺少 $enddefinitions')
    if not variables or scale is None:
        raise ValueError('VCD 缺少变量或时基')
    expected = None
    if version and version.startswith('proteus_compose'):
        meta = re.fullmatch(r'proteus_compose startPs=([0-9]+) endPs=([0-9]+) samples=([0-9]+)', version)
        if not meta or scale != _FS['ps']:
            raise ValueError('VCD 采集窗口声明或时基有误')
        expected = tuple(map(int, meta.groups()))
    ucsim = version == 'ucsim'
    names = {}
    for code, (width, name) in variables.items():
        if ucsim:
            if width != '32' or scale != _FS['ps'] or not re.fullmatch(r'port[0-3]_value|pin1|mxlatch|sample', name):
                raise ValueError(f'不支持该 uCsim 波形声明 {name}')
        elif width != '1':
            raise ValueError(f'只支持标量通道 {name}')
        elif expected and name.startswith(_ENCODED):
            name = bytes.fromhex(name[len(_ENCODED):]).decode('utf-8')
        names[code] = name
    if len(set(names.values())) != len(names):
        raise ValueError('VCD 通道名重复')
    return scale, names, expected, ucsim


def _port(channels, name, at, bits):
    # 端口仅低八位有效，sample 高 24 位是采样计数器，按原位保留。
    if name != 'sample':
        if bits[:24] != '0' * 24:
            raise ValueError(f'uCsim {name} 超出八位范围')
        bits = bits[24:]
    for index, bit in enumerate(reversed(bits)):
        rows = channels.setdefault(f'{name}[{index}]', [])
        if at == 0 and rows:
            # uCsim 可在 #0 的 $dumpvars 后立即施加一次外部驱动。
            rows[0][1] = bit
        elif not rows or rows[-1][1] != bit:
            rows.append([at, bit])


def read_vcd(text: str) -> tuple[dict[str, list[list]], int, int]:
    """读取单层标量 VCD 和项目的 uCsim pins.vcd（低位为 [0]）。

    外部标量文件的首末时间戳界定窗口。自写文件另核对起止与采样数，uCsim
    要求 #0 初值块和独立结束时间戳。时间换算不舍入，不补缺失的电平。
    """
    if not isinstance(text, str):
        raise ValueError('VCD 输入须为文本')
    tokens = (m[0] for m in re.finditer(r'\S+', text))
    scale, names, expected, ucsim = _header(tokens)
    channels = {}
    stamp = start = None
    dumping = initialized = False
    seen = set()
    for word in tokens:
        if word.startswith('#'):
            if dumping or not re.fullmatch(r'#[0-9]+', word):
                raise ValueError(f'VCD 时间戳错位或非法 {word!r}')
            at, remainder = divmod(int(word[1:]) * scale, _FS['ps'])
            if remainder:
                raise ValueError('VCD 时间戳不是整数皮秒')
            if stamp is None:
                start = at
            elif at <= stamp or (stamp != start and not seen):
                raise ValueError(f'VCD 时间戳重复、倒序或中间缺值 {at} ps')
            elif stamp == start and not initialized and seen != names.keys():
                raise ValueError('VCD 起点缺少通道初值')
            stamp = at
            seen.clear()
        elif word == '$dumpvars':
            if stamp is None and not (expected or ucsim):
                start = stamp = 0
            if stamp is None or stamp != start or seen or dumping or initialized:
                raise ValueError('VCD 初值块错位或重复')
            dumping = True
        elif word == '$end':
            if not dumping or seen != names.keys():
                raise ValueError('VCD 初值块错位或缺少通道')
            dumping, initialized = False, True
            if ucsim:
                seen.clear()
        else:
            if stamp is None or ((ucsim or expected) and not (dumping or initialized)):
                raise ValueError('VCD 电平缺少时间戳或初值块')
            if ucsim and re.fullmatch(r'[bB][01]{32}', word):
                code = next(tokens, None)
            elif not ucsim and word[0] in '01xXzZ':
                code = word[1:]
            else:
                raise ValueError(f'VCD 非法电平或记录 {word!r}')
            if code not in names or code in seen:
                raise ValueError(f'VCD 未声明或同刻重复的变量 {code!r} @ {stamp} ps')
            seen.add(code)
            name = names[code]
            if ucsim:
                if stamp == 0 and initialized and not name.startswith('port'):
                    raise ValueError(f'uCsim {name} 在起点重复写入')
                _port(channels, name, stamp, word[1:])
            else:
                channels.setdefault(name, []).append([stamp, word[0].lower()])
    if dumping or (ucsim and (start != 0 or seen)):
        raise ValueError('VCD 初值块或 uCsim 结束时间戳不完整')
    if expected and (start, stamp, sum(map(len, channels.values()))) != expected:
        raise ValueError('VCD 采集窗口或采样数与声明不一致')
    _validate(channels, start, stamp)
    return channels, start, stamp
