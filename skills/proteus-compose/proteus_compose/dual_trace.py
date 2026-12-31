"""从双轴标量 VCD 复算编码器、桥驱动和节点间通信，时刻单位为 ps。"""

from itertools import pairwise
from struct import Struct

from .motion import _at, _binary, quadrature
from .run_decode import Decoder


_MS = 10**9
_BAUD = 115200
_STOP = 19 * 10**12 // (2 * _BAUD)
_FRAME_STOP = 190 * 10**12 // _BAUD + _STOP
_HEADER = b'\xa5\x5a'
_PAYLOAD = Struct('<Bhhhh6B')
_FIELDS = ('seq', 'pos', 'vel', 'target', 'offset', 'mode', 'fault', 'clamp', 'alarm', 'flags', 'ack')
_AUX = ('HOME', 'LIMIT', 'CLOSED', 'OPEN', 'CLAMP', 'ALARM', 'STOP')


def _issue(block, chunk, node):
    if any(e['kind'] != 'uart' for e in chunk):
        return 'uart'
    if not block.startswith(_HEADER):
        return 'header'
    if block[2] != node:
        return 'node'
    if block[19] != 10:
        return 'terminator'
    if sum(block[:18]) & 255 != block[18]:
        return 'checksum'


def _frames(signals, node, until):
    pin = f'TX{node}'
    receiver = Decoder({pin: dict(type='uart', pin=pin, baud=_BAUD)})
    events = receiver.update(signals, until, final=True)
    frames, errors, truncated = [], [], 0
    # 同一帧内允许字节间短暂停顿。跨过静默间隔后，残包不得借下一帧补齐。
    cuts = [i for i in range(1, len(events)) if events[i]['ps'] - events[i - 1]['ps'] > _MS]
    for first, last in pairwise([0, *cuts, len(events)]):
        burst = events[first:last]
        data = bytes(ord(e['value']) if e['kind'] == 'uart' else 0 for e in burst)
        i = 0
        while i < len(burst):
            block = data[i:i + 20]
            chunk = burst[i:i + 20]
            ps = chunk[0]['ps'] - _STOP
            if len(block) < 20 or chunk[-1]['kind'] == 'incomplete':
                if last == len(events) and (_HEADER.startswith(block) or block.startswith(_HEADER)
                                            or chunk[-1]['kind'] == 'incomplete'):
                    truncated = 1
                elif block.startswith(_HEADER):
                    errors.append(dict(ps=ps, reason='short'))
                break
            reason = _issue(block, chunk, node)
            if not reason:
                frame = dict(zip(_FIELDS, _PAYLOAD.unpack(block[3:18])))
                frames.append(dict(ps=ps, endPs=chunk[-1]['ps'], **frame))
                i += 20
                continue
            # 失步后只用完整合法帧重同步，避免把坏帧载荷里的 A5 5A 另计一次。
            errors.append(dict(ps=ps, reason=reason))
            for j in range(i + 1, min(i + 20, len(data) - 19)):
                if data.startswith(_HEADER, j) and not _issue(data[j:j + 20], burst[j:j + 20], node):
                    i = j
                    break
            else:
                i += 20
    return dict(frames=frames, invalid=len(errors), errors=errors, truncated=truncated)


def _drive(signals, node, until):
    pwm, fwd, rev = (_binary(signals[f'{pin}{node}'], f'{pin}{node}')
                     for pin in ('PWM', 'FWD', 'REV'))
    start = max(rows[0][0] for rows in (pwm, fwd, rev))
    times = sorted({t for rows in (pwm, fwd, rev) for t, _ in rows if t >= start})
    # 同刻采样三根线，双低制动和双高均无方向。按方向切段以保留亚毫秒停驱。
    spans = []
    for t in times:
        sign = _at(fwd, t) - _at(rev, t)
        high = _at(pwm, t)
        if not spans or spans[-1][1:] != (sign, high):
            spans.append((t, sign, high))

    drive = [] if start == 0 else [[0, 0]]
    for i, (t, sign, high) in enumerate(spans):
        stop = spans[i + 1][0] if i + 1 < len(spans) else until
        if not sign or not high:
            if not i or sign != spans[i - 1][1]:
                drive.append([t, 0])
            continue
        # 正常 PWM 低段属于前一周期。没有下一上升沿时按标称周期量脉宽，
        # 长高电平逐毫秒记录，不能因没有上升沿漏掉满幅。
        if i + 1 == len(spans) or spans[i + 1][1] != sign:
            drive.extend([at, sign * 1000] for at in range(t, max(t + 1, stop), _MS))
            continue
        # 只有同方向下一上升沿才可作为实测周期终点。
        following = spans[i + 2] if i + 2 < len(spans) else None
        next_ps = following[0] if following else until
        while stop - t > _MS and next_ps - t > 11 * _MS // 10:
            drive.append([t, sign * 1000])
            t += _MS
        gap = next_ps - t
        period = _MS
        if following and following[1:] == (sign, 1) and 9 * _MS // 10 <= gap <= 11 * _MS // 10:
            period = gap
        duty = min(1000, ((stop - t) * 1000 + period // 2) // period)
        drive.append([t, sign * duty])
        if gap > 11 * _MS // 10 or (not following and gap >= _MS):
            drive.append([stop, 0])
    return drive


def decode(signals, *, end_ps=None) -> dict:
    """接受 read_vcd 的通道映射。可传实际窗口终点，严格限定末停止位采样。

    仅有边沿时，末字节 0A 的停止位上升沿后允许不足一位的静默。edges 从首对
    有效 AB 开始累计，未作回零。pins 保留辅助通道的原始四态电平。
    """
    last = max((rows[-1][0] for rows in signals.values() if rows), default=0)
    if end_ps is not None and end_ps < last:
        raise ValueError('采集终点早于最后一个采样点')
    until = last if end_ps is None else end_ps
    result = {}
    for node in (1, 2):
        for pin in ('A', 'B', 'PWM', 'FWD', 'REV', 'TX'):
            if not signals.get(f'{pin}{node}'):
                raise ValueError(f'缺少 {pin}{node} 通道')
        edges = quadrature(signals[f'A{node}'], signals[f'B{node}'])
        tx_end = until
        if end_ps is None and signals[f'TX{node}'][-1][1] == '1':
            tx_end += 3 * 10**12 // (4 * _BAUD)
        result[node] = dict(**_frames(signals, node, tx_end), edges=list(map(list, edges)),
                            drive=_drive(signals, node, until),
                            pins={p: signals[f'{p}{node}'] for p in _AUX if f'{p}{node}' in signals})
    return result


def check_link(decoded) -> dict:
    """按发送节点统计有效帧间隔、序号和 ACK。首个对端停止位之前的 ACK 不参与匹配。

    实测 endPs 优先。外部仅含起点的帧按连续 20 字节估算末停止位中心。
    """
    result = {}
    for node in (1, 2):
        axis = decoded[node]
        frames, peer = axis['frames'], decoded[3 - node]['frames']
        stops = [f.get('endPs', f['ps'] + _FRAME_STOP) for f in peer]
        gaps, periods, mismatches, ages = [], [], [], []
        for prev, frame in pairwise(frames):
            periods.append(frame['ps'] - prev['ps'])
            if frame['seq'] != (prev['seq'] + 1) & 255:
                gaps.append(dict(ps=frame['ps'], previous=prev['seq'], seq=frame['seq']))
        j = 0
        for frame in frames:
            while j < len(peer) and stops[j] <= frame['ps']:
                j += 1
            if not j:
                continue
            received = peer[j - 1]
            ages.append(frame['ps'] - stops[j - 1])
            if frame['ack'] != received['seq']:
                mismatches.append(dict(ps=frame['ps'], seq=frame['seq'], ack=frame['ack'],
                                       expected=received['seq'], peerPs=received['ps']))
        result[node] = dict(frames=len(frames), invalid=axis['invalid'], truncated=axis.get('truncated', 0),
                            seqGaps=gaps, ackChecked=len(ages), ackMatched=len(ages) - len(mismatches),
                            ackMismatches=mismatches, peerMaxAgePs=max(ages, default=None),
                            periodMinPs=min(periods, default=None), periodMaxPs=max(periods, default=None),
                            periodMeanPs=sum(periods) / len(periods) if periods else None,
                            periodMaxDeviationPs=max((abs(p - 5 * _MS) for p in periods), default=None))
    return result
