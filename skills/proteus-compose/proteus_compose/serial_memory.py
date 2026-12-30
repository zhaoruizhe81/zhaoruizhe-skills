"""从数字边沿复原 I²C，并独立复核关节控制器的 24C02B 记录。"""

from heapq import merge
from itertools import groupby


def _changes(scl, sda):
    edges = merge(((t, 0, v) for t, v in scl), ((t, 1, v) for t, v in sda))
    levels = [None, None]
    for at, group in groupby(edges, key=lambda row: row[0]):
        clock, data = levels
        for _, line, value in group:
            levels[line] = value
        if (clock, data) != tuple(levels):
            yield at, clock, data, *levels


def decode_i2c(scl, sda) -> list[dict]:
    """每个 START 一段，bytes 和 acks 含地址，True 表示第九拍为低。

    repeated 描述段首，stop 描述段尾。重复 START 同时结束前段并开始后段。
    未完成的段保留至最后一条边沿。调用方应先检查 errors，再按设备判读 ACK。
    """
    frames = []
    active = None
    bits = []
    idle_high = False
    for at, clock, data, new_clock, new_data in _changes(scl, sda):
        if active is None and frames and new_clock != '1' and not frames[-1]['errors']:
            frames[-1]['errors'].append(f'{at} ps STOP 后没有 START 即出现时钟变化')
        if active is not None:
            if new_clock not in ('0', '1') or (new_clock == '1' and new_data not in ('0', '1')):
                active['errors'].append(f'{at} ps 电平未知')
                continue
            if clock == '0' and new_clock == '1':
                if data != new_data:
                    active['errors'].append(f'{at} ps SCL 上升时 SDA 同时变化')
                bits.append(new_data)
                if len(bits) == 9:
                    active['bytes'].append(int(''.join(bits[:8]), 2))
                    active['acks'].append(bits[8] == '0')
                    bits.clear()

        # OLED 模型在第一个 START 前短暂从高电平过渡到 X，再解析为低。
        high = clock == new_clock == '1'
        start = high and new_data == '0' and (data == '1' or idle_high)
        stop = high and data == '0' and new_data == '1'
        if active is not None and (start or stop):
            active['endPs'] = at
            active['stop'] = stop
            # 为 STOP 或重复 START 拉高 SCL 时会额外采到一位。
            if not active['bytes'] or bits != [data]:
                active['errors'].append(f'{at} ps 字节不完整或缺少第九拍')
            bits.clear()
            if stop:
                active = None
        if start:
            active = dict(startPs=at, endPs=None, repeated=active is not None,
                          stop=False, bytes=[], acks=[], errors=[])
            frames.append(active)
        idle_high = (active is None and new_clock == '1' and
                     (new_data == '1' or (idle_high and new_data == 'x')))
    if active is not None:
        active['endPs'] = at
        active['errors'].append(f'{at} ps 缺少 STOP')
    return frames


def _startup_stop(scl, sda, first):
    # 标准模式 tSU;STO。GPIO 同时释放两根线时也要计入，不能靠排序虚构间隔。
    result = dict(atPs=None, setupPs=None, minimumPs=4_000_000, status='untested')
    rise = None
    for at, clock, data, new_clock, new_data in _changes(scl, sda):
        if at >= first:
            break
        if new_clock != '1':
            rise = None
        elif clock == '0':
            rise = at
        if data == '0' and new_data == '1' and new_clock == '1':
            result['atPs'] = at
            if rise is not None:
                result['setupPs'] = at - rise
                result['status'] = 'pass' if at - rise >= result['minimumPs'] else 'fail'
    if result['atPs'] is None and scl[0][0] == sda[0][0] == 0:
        result['status'] = 'absent'
    return result


def _record(page):
    crc = 0xff
    for value in page[:7]:
        crc ^= value
        for _ in range(8):
            crc = ((crc << 1) ^ (7 if crc & 128 else 0)) & 255
    degrees = page[3] + 256 * page[4]
    turns = page[2] if page[2] < 128 else page[2] - 256
    position = turns * 360 + degrees
    faults = [name for name, bad in (
        ('crc', crc != page[7]), ('magic', page[0] not in (0xa5, 0xc1)),
        ('degrees', degrees >= 360), ('travel', abs(position) > 1080),
        ('offset', page[5] != 0), ('ppr', page[6] != 90),
    ) if bad]
    clear = not faults and page[0] == 0xc1
    return dict(raw=bytes(page).hex(), seq=page[1], clear=clear, valid=not faults,
                empty=page == [255] * 8, faults=faults, crc=crc,
                position=None if faults or clear else position)


def _boot(a, b):
    slots = [a, b]
    slot = None
    if a['valid']:
        slot = 0
    if b['valid'] and (not a['valid'] or (b['seq'] - a['seq']) % 256 < 128):
        slot = 1
    selected = {} if slot is None else slots[slot]
    bad = [i for i, item in enumerate(slots) if not item['valid'] and not item['empty']]
    return dict(slots=slots, slot=slot, seq=selected.get('seq', 0), badSlots=bad,
                fallback=slot is not None and bool(bad), clear=selected.get('clear', False),
                position=selected.get('position'), restored=selected.get('position') is not None)


def _read(frames, i, slot):
    if i + 1 >= len(frames):
        raise ValueError(f'槽 {slot} 缺少完整随机读')
    pointer, data = frames[i:i + 2]
    if (pointer['repeated'] or pointer['stop'] or pointer['bytes'] != [0xa0, slot * 8]
            or pointer['acks'] != [True, True] or not data['repeated'] or not data['stop']
            or data['bytes'][:1] != [0xa1] or data['acks'] != [True] * 8 + [False]):
        raise ValueError(f"{pointer['startPs']} ps 槽 {slot} 随机读地址、重复 START、ACK/NACK 或 STOP 错误")
    return _record(data['bytes'][1:])


def _write(frames, i, slot, seq, old, *, seed=None):
    frame = frames[i]
    at = frame['startPs']
    if (frame['repeated'] or not frame['stop'] or frame['bytes'][:2] != [0xa0, slot * 8]
            or frame['acks'] != [True] * 10):
        raise ValueError(f'{at} ps 页写应为槽 {slot} 且十字节全部 ACK')
    page = _record(frame['bytes'][2:])
    if seed is not None:
        # 故障注入只允许清单中逐字节指定的页，仍须核对轮询、实际回读和启动读取。
        if page['raw'] != seed:
            raise ValueError(f'{at} ps 槽 {slot} 注入记录不符')
    elif not page['valid'] or page['seq'] != seq or (page['clear'] and any(frame['bytes'][4:7])):
        raise ValueError(f"{at} ps 页写记录错误，期望序号 {seq}，实测 {page['raw']} {page['faults']}")
    i += 1
    polls = []
    while i < len(frames) and frames[i]['bytes'] == [0xa0]:
        poll = frames[i]
        if poll['repeated'] or not poll['stop']:
            raise ValueError(f'{at} ps ACK 轮询缺少独立 START/STOP')
        polls.append(poll['acks'][0])
        i += 1
        if polls[-1]:
            break
    if not polls or not polls[-1]:
        raise ValueError(f'{at} ps 页写未轮询到 ACK')
    readback = _read(frames, i, slot)
    return dict(**page, startPs=at, stopPs=frame['endPs'], endPs=frames[i + 1]['endPs'],
                slot=slot, polls=polls, readyPs=frames[i - 1]['endPs'], readback=readback,
                verified=readback == page, changedRequest=None if old is None else page != old,
                unchanged=None if old is None else readback == old, wrapped=seq == 0), i + 2


def review_memory(signals, *, seeds=()) -> dict:
    """复核以首次双槽读取开头的会话，启动 STOP 和读写错误分别报告。

    seeds 可指定启动前写入两槽的十六进制原文，仅用于故障注入试验。
    boots 给出根据两槽内容应恢复的值，实际采用情况还须对比 TX。
    写后读数未变仅是总线现象，确认写保护还需 WP 接线或电平证据。
    """
    errors, boots, writes = [], [], []
    scl, sda = signals.get('SCL', []), signals.get('SDA', [])
    frames = decode_i2c(scl, sda)
    result = dict(errors=errors, boots=boots, writes=writes, segments=len(frames),
                  startupStop=_startup_stop(scl, sda, frames[0]['startPs']) if frames else None)
    if not frames:
        errors.append('缺少 SCL/SDA 或未观察到 START')
        return result
    # 截断或坏拍不能作证，仍保留此前完整的启动和保存记录。
    for index, frame in enumerate(frames):
        if frame['errors']:
            errors.extend(frame['errors'])
            frames = frames[:index]
            break
    i = 0
    slots = None
    try:
        if seeds:
            if len(seeds) != 2:
                raise ValueError('启动前需指定两条注入记录')
            result['seeds'] = []
            for index, seed in enumerate(seeds):
                if i >= len(frames):
                    raise ValueError(f'缺少槽 {index} 注入记录')
                write, i = _write(frames, i, index, None, None, seed=seed)
                if not write['verified']:
                    raise ValueError(f'槽 {index} 注入回读不符')
                result['seeds'].append(write)
            if i == len(frames):
                raise ValueError('注入后缺少启动读取')
        while i < len(frames):
            at = frames[i]['startPs']
            if slots is None or frames[i]['bytes'] == [0xa0, 0]:
                boot = _boot(_read(frames, i, 0), _read(frames, i + 2, 1))
                if seeds and slots is None and [s['raw'] for s in boot['slots']] != list(seeds):
                    errors.append(f'{at} ps 启动读取与注入记录不符')
                if slots is not None and slots != boot['slots']:
                    errors.append(f'{at} ps 重启读数与上次回读不符')
                boot.update(startPs=at, endPs=frames[i + 3]['endPs'])
                boots.append(boot)
                slots = boot['slots'].copy()
                slot, seq = boot['slot'], boot['seq']
                i += 4
            else:
                target = 1 if slot == 0 else 0
                write, i = _write(frames, i, target, (seq + 1) % 256, slots[target])
                writes.append(write)
                slots[target] = write['readback']
                if write['verified']:
                    slot, seq = target, write['seq']
                else:
                    errors.append(f'{at} ps 槽 {target} 写后回读不符')
    except ValueError as exc:
        errors.append(str(exc))
    return result
