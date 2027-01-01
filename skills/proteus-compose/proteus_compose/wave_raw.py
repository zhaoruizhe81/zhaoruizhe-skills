"""只读解析 prq_wave.cpp 输出的 PRQ1 原始帧，时刻均为绝对整数皮秒。"""

from pathlib import Path
import re

from .evidence_io import EvidenceMissing



_MAX_END = 3_600_000_000_000_000
_MAX_COUNT = 1_000_000
_BOOT, _SETTLE, _NORMAL = 1, 2, 4
# VSM STATE 的引脚电平常量。只按极性掩码解码会把未知编码误判为有效驱动。
_LEVEL = {0: 'x', 4: 'x', 12: 'x', 2: 'z',
          5: '0', 13: '0', 21: '0', 29: '0',
          7: '1', 15: '1', 23: '1', 31: '1'}
_NUMBER = rb'(0|[1-9][0-9]*)'
_FRAME = re.compile(b' '.join([_NUMBER] * 6))
_END = re.compile(rb'END ' + _NUMBER + b' ' + _NUMBER)


def _line(raw, line_no):
    # 合法行最长为 16 位时间戳、模式、四个两位状态及分隔符。
    line = raw.readline(64)
    if len(line) == 64:
        raise ValueError(f'PRQ1 第 {line_no} 行过长')
    if not line.endswith(b'\n'):
        raise EvidenceMissing(f'PRQ1 第 {line_no} 行缺失或截断')
    return line[:-1].removesuffix(b'\r')


def _emit(channels, at, levels):
    for rows, level in zip(channels.values(), levels):
        if not rows or rows[-1][1] != level:
            rows.append([at, level])


def _parse(raw, group, names, start_ps, end_ps):
    if _line(raw, 1) != f'PRQ1 {group} {end_ps}'.encode('ascii'):
        raise ValueError(f'PRQ1 文件头与组号 {group} 或终点 {end_ps} ps 不符')
    channels = {name: [] for name in names}
    count = same_time = 0
    last = levels = None
    normal = False
    while True:
        line_no = count + 2
        line = _line(raw, line_no)
        if line == b'OVERFLOW':
            raise EvidenceMissing(f'PRQ1 组 {group} 采集溢出 OVERFLOW')
        if line.startswith(b'END'):
            trailer = _END.fullmatch(line)
            if not trailer or int(trailer[1]) != end_ps + 1 or int(trailer[2]) != count:
                raise ValueError(f'PRQ1 第 {line_no} 行 END 时刻或帧数不符，期望 {end_ps + 1} {count}')
            if raw.read(1):
                raise ValueError('PRQ1 的 END 后仍有数据')
            if not count:
                raise EvidenceMissing('PRQ1 缺少 BOOT 初值帧')
            _emit(channels, max(start_ps, last), levels)
            return channels, dict(rawCount=count, sameTimeCount=same_time)

        match = _FRAME.fullmatch(line)
        if not match or count >= _MAX_COUNT:
            raise ValueError(f'PRQ1 第 {line_no} 行须为六个十进制整数且总帧数不超过 {_MAX_COUNT}')
        at, mode, a, b, c, d = map(int, match.groups())
        if at > end_ps or (last is not None and at < last):
            raise ValueError(f'PRQ1 第 {line_no} 行时间倒序或超过终点 {at} ps')
        if mode not in (_BOOT, _SETTLE, _NORMAL):
            raise ValueError(f'PRQ1 第 {line_no} 行未知模式 {mode}')
        try:
            current = _LEVEL[a], _LEVEL[b], _LEVEL[c], _LEVEL[d]
        except KeyError as exc:
            raise ValueError(f'PRQ1 第 {line_no} 行非法引脚状态 {exc.args[0]}') from None
        if not count and mode != _BOOT:
            raise EvidenceMissing('PRQ1 缺少 BOOT 初值帧')
        if mode == _BOOT and (count or at):
            raise ValueError('PRQ1 仅允许首帧在 0 ps 进入 BOOT')
        if mode == _SETTLE and (normal or at):
            raise ValueError(f'PRQ1 第 {line_no} 行启动模式错位')
        if mode == _NORMAL:
            normal = True

        # 等到下一时间戳才提交当前帧。窗前最后状态在起点建立基线。
        if at == last:
            same_time += 1
        elif last is not None and at > start_ps:
            _emit(channels, max(start_ps, last), levels)
        last, levels = at, current
        count += 1


def parse_group(path: Path, group: int, names: list[str], start_ps: int, end_ps: int) -> tuple[dict, dict]:
    """取 A–D 前 N 列。rawCount 和 sameTimeCount 按裁窗前的帧和同刻追加帧计数。

    同一皮秒保留最后一次回调，跨皮秒只合并相同电平。真实终点帧保留，
    end_ps + 1 的 END 仅证明采集完成。缺证抛 EvidenceMissing，格式矛盾抛 ValueError。
    """
    if type(group) is not int or not 0 <= group < 64:
        raise ValueError('PRQ1 组号须为 0–63 的整数')
    if type(start_ps) is not int or type(end_ps) is not int or not 0 <= start_ps < end_ps <= _MAX_END:
        raise ValueError(f'PRQ1 需要整数皮秒窗口 0 <= startPs < endPs <= {_MAX_END}')
    if (not isinstance(names, list) or not 1 <= len(names) <= 4 or
            any(not isinstance(n, str) or not n.strip() or not n.isprintable() for n in names) or
            len(set(names)) != len(names)):
        raise ValueError('PRQ1 需要 1 至 4 个非空、可打印且互异的通道名')
    try:
        with path.open('rb') as raw:
            return _parse(raw, group, names, start_ps, end_ps)
    except OSError as exc:
        raise EvidenceMissing(f'PRQ1 原始记录读取失败 {path}: {exc}') from exc
