"""从关节控制器 PB6/PB7 的数字边沿复核 SSD1306 页写入。时间单位为 ps。"""

from pathlib import Path
import re

from .serial_memory import _changes, decode_i2c


_INIT = bytes.fromhex('7800 AE D580 A83F D300 40 8D14 2002 A1 C8 DA12 817F D9F1 DB40 A4 A6 2E AF')
_NUMBER = r'(?:0|-?[1-9][0-9]*)'
_LINES = {
    0: rf'POS {_NUMBER} SET {_NUMBER}',
    2: rf'TURN {_NUMBER} DEG (?:0|[1-9][0-9]?|[12][0-9]{{2}}|3[0-5][0-9])',
    4: r'EE (?:FAIL|OK|EMPTY) REC [01]',
    6: r'(?:HOME|FAULT|LOCK|MIN|MAX|RUN) ADC (?:0|[1-9][0-9]{0,3})',
}
_SETUP = {p: bytes((0x78, 0, 0xb0 + p, 0, 0x10)) for p in _LINES}


def _font(path):
    alphabet = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ- '
    source = path.read_text(encoding='utf-8')
    table = re.search(r'\bfont\s*\[\s*\]\s*\[5\]\s*=\s*\{(.*?)\}\s*;', source, re.S)
    entries = re.findall(r'\{([^{}]*)\}', table[1]) if table else []
    if len(entries) != len(alphabet):
        raise ValueError('font[][5] 应有 38 个字模')
    glyphs = {}
    for char, entry in zip(alphabet, entries):
        columns = bytes(int(v, 0) for v in entry.rstrip(', ').split(','))
        # C 的末项 {0} 会补足五列。
        if char == ' ' and columns == b'\0':
            columns = bytes(5)
        if len(columns) != 5 or columns in glyphs or (columns == bytes(5)) != (char == ' '):
            raise ValueError(f'字模 {char!r} 重复、空白或列数异常')
        glyphs[columns] = char
    return glyphs


def _read_row(pixels, glyphs, page):
    chars, faults = [], []
    if len(pixels) != 128:
        faults.append(f'应有 128 列，收到 {len(pixels)} 列')
    for x in range(0, min(126, len(pixels) - 4), 6):
        glyph = pixels[x:x+5]
        chars.append(glyphs.get(glyph, '?'))
        if chars[-1] == '?':
            faults.append(f'第 {x} 列字模未知 {glyph.hex()}')
    text = ''.join(chars).rstrip(' ')
    if page not in _LINES or not re.fullmatch(_LINES[page], text):
        faults.append(f'行格式错误或有残字 {text!r}')
    if any(pixels[5:126:6]) or any(pixels[6 * len(text):]):
        faults.append('字间隔或行尾未清零')
    return text, faults


def _startup_stop(scl, sda, transfers):
    # GPIO 释放两线可形成无 START 的伪 STOP，也可能先出现一次无时钟的 SDA 低脉冲。
    if not transfers:
        return None
    first = transfers[0]
    if first['stop'] and not first['bytes'] and not any(
            first['startPs'] < t < first['endPs'] for t, _ in scl):
        transfers.pop(0)
        return first['endPs']
    last = None
    for at, _, data, clock, new_data in _changes(scl, sda):
        if at >= first['startPs']:
            break
        if clock == '1' and data == '0' and new_data == '1':
            last = at
    return last


def _open_transfer(tx, initial, pending, errors):
    data = bytes(tx['bytes'])
    if initial:
        stage, prefix = 'init', _INIT.startswith(data)
    elif pending:
        stage = 'data'
        prefix = len(data) <= 130 and data[:2] == b'\x78\x40'[:len(data)]
    else:
        stage = 'setup'
        prefix = any(cmd.startswith(data) for cmd in _SETUP.values())
    if not prefix:
        errors.append(f"{tx['startPs']} ps 截断事务前缀异常 {data.hex()}")
    return dict(stage=stage, startPs=tx['startPs'], endPs=tx['endPs'],
                page=pending['page'] if pending else None, bytes=data.hex(), acks=tx['acks'], stop=False)


def _refresh(rows, errors):
    frames, cache = [], {}
    previous = None
    duplicates = 0
    for row in rows:
        if not row['valid']:
            continue
        page, text = row['page'], row['text']
        old = cache.get(page)
        if old == text:
            errors.append(f"{row['startPs']} ps 页 {page} 缓存重复写 {text!r}")
            duplicates += 1
        cache[page] = text
        if len(cache) == 4:
            # display() 轮询 0、2、4、6。跳过下一页才有缓存局部更新的直接证据。
            frames.append(dict(endPs=row['endPs'], page=page, lines=[cache[p] for p in _LINES],
                               changed=old is not None and old != text,
                               shortened=old is not None and len(text) < len(old),
                               skipped=old is not None and page != (previous + 2) % 8))
        previous = page
    updates = [f for f in frames if f['changed']]
    checks = dict(fourRows=[r['page'] for r in rows[:4] if r['valid']] == list(_LINES),
                  cache=bool(updates) and not duplicates, continuous=len(updates) >= 2,
                  longToShort=any(f['shortened'] for f in updates),
                  partialUpdate=any(f['skipped'] for f in updates))
    return frames, checks


def review_display(signals, font_path: Path) -> dict:
    """rows 含故障写入的观测值。frames 为完整有效页写入后的四行快照。

    判据仅覆盖已完成写入。末笔未见 STOP 或只看到页定位时单列 tail，
    其中已采到的 NACK、协议错误仍判失败。屏幕原图和目标值另行对照。
    """
    glyphs = _font(font_path)
    scl, sda = signals.get('OSCL', []), signals.get('OSDA', [])
    transfers = decode_i2c(scl, sda)
    errors, rows = [], []
    tail = None
    startup = _startup_stop(scl, sda, transfers)
    if not transfers:
        errors.append('缺少 OSCL/OSDA 或未观察到 OLED 写入')

    pending = None
    initialized = False
    ack_count = 0
    for i, tx in enumerate(transfers):
        at, data = tx['startPs'], bytes(tx['bytes'])
        before = len(errors)
        incomplete = i == len(transfers) - 1 and not tx['stop']
        errors.extend(e for e in tx['errors'] if not (incomplete and e == f"{tx['endPs']} ps 缺少 STOP"))
        if tx['repeated'] or (not incomplete and not tx['stop']):
            errors.append(f'{at} ps 需要独立 START/STOP')
        if not all(tx['acks']):
            nacks = [j for j, ack in enumerate(tx['acks']) if not ack]
            errors.append(f'{at} ps NACK 字节下标 {nacks}')
        if incomplete:
            tail = _open_transfer(tx, i == 0, pending, errors)
            break
        ack_count += sum(tx['acks'])
        if not i:
            if data != _INIT:
                errors.append(f'{at} ps SSD1306 初始化错误 {data.hex()}')
            initialized = len(errors) == before
            if data not in _SETUP.values():
                continue
        # 一笔缺失后在下一条完整定位命令重新同步，保留后续可辨读的内容。
        transfer_ok = len(errors) == before
        if pending and data in _SETUP.values():
            errors.append(f"{pending['startPs']} ps 页 {pending['page']} 定位后缺少数据")
            pending = None
        if pending is None and data[:2] == b'\x78\x40':
            errors.append(f'{at} ps 数据前缺少页定位')
            pending = dict(startPs=at, page=None, valid=False)
        if pending is None:
            page = data[2] - 0xb0 if len(data) > 2 else None
            correct = data == _SETUP.get(page)
            if not correct:
                errors.append(f'{at} ps 页定位错误 {data.hex()}')
            pending = dict(startPs=at, endPs=tx['endPs'], page=page, valid=transfer_ok and correct)
            continue
        page = pending['page']
        if data[:2] != b'\x78\x40':
            errors.append(f'{at} ps 页 {page} 数据地址或控制字错误 {data[:2].hex()}')
        text, faults = _read_row(data[2:], glyphs, page)
        errors.extend(f'{at} ps 页 {page} {fault}' for fault in faults)
        row = dict(startPs=pending['startPs'], dataPs=at, endPs=tx['endPs'], page=page,
                   text=text, valid=pending['valid'] and len(errors) == before)
        if not row['valid']:
            row['raw'] = data.hex()
        rows.append(row)
        pending = None
    if pending and tail is None:
        tail = dict(**pending, stage='awaitData', stop=True)

    protocol = initialized and not errors
    frames, checks = _refresh(rows, errors)
    checks.update(initialization=initialized, protocol=protocol)
    failed = [key for key, ok in checks.items() if not ok]
    if failed:
        errors.append('未通过或证据不足 ' + ', '.join(failed))
    return dict(errors=errors, checks=checks, rows=rows, frames=frames, tail=tail,
                startupStopPs=startup, acknowledgedBytes=ack_count,
                completedTransactions=sum(t['stop'] for t in transfers))
