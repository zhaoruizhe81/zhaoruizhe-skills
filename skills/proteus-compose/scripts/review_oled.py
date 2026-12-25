"""复核 F401 OLED 静态文字示例的完整上电写入序列。"""

import argparse
from heapq import merge
from itertools import chain
import json
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proteus_compose.digital_wave import read_vcd


LINES = {1: 'F401 OLED ONLINE    A', 4: 'I2C DISPLAY READY   B', 7: 'TEXT ENDS HERE      C'}
# Independent reference columns, including the glyphs at x=120..124.
FONT = dict(zip(' 0124ABCDEFHILNOPRSTXY', map(bytes.fromhex, (
    '0000000000', '3e5149453e', '00427f4000', '4261514946', '1814127f10',
    '7e1111117e', '7f49494936', '3e41414122', '7f4141221c', '7f49494941',
    '7f09090901', '7f0808087f', '00417f4100', '7f40404040', '7f0408107f',
    '3e4141413e', '7f09090906', '7f09192946', '4649494931', '01017f0101',
    '6314081463', '0708700807')), strict=True))


def decode(channels):
    """One START and one STOP per write. Sample data and ACK only on rising SCL."""
    scl, sda = channels['SCL'], channels['SDA']
    if scl[0][1] != '1' or sda[0][1] != '1':
        raise ValueError('采集必须从总线空闲开始')
    clock = data = '1'
    active, bits, frame, frames = False, [], bytearray(), []
    previous = None
    for at, line, level in merge(((t, 0, x) for t, x in scl[1:]), ((t, 1, x) for t, x in sda[1:])):
        if at == previous:
            raise ValueError(f'{at} ps: 时钟和数据同时跳变')
        previous = at
        if line:
            # The model briefly drives X during the initial SDA transition.
            # Require a resolved level before any sampling edge.
            if level not in '01':
                if active or clock != '1' or data != '1':
                    raise ValueError(f'{at} ps: SDA 电平未知')
                data = level
                continue
            if clock == '1' and data != level:
                if level == '0' and not active:
                    active = True
                elif level == '1' and active and bits == ['0'] and frame:
                    # Raising SCL with SDA low to generate STOP contributes one edge.
                    frames.append(bytes(frame))
                    active, bits, frame = False, [], bytearray()
                else:
                    raise ValueError(f'{at} ps: START/STOP 或字节长度异常')
            data = level
        else:
            if level not in '01' or data not in '01' or not active:
                raise ValueError(f'{at} ps: 时钟或采样电平异常')
            if level == '1' and clock == '0':
                if len(bits) == 8:
                    byte = int(''.join(bits), 2)
                    if data != '0':
                        raise ValueError(f'{at} ps: 事务 {len(frames)+1} 字节 {len(frame)+1} 0x{byte:02X} NACK')
                    frame.append(byte)
                    bits = []
                else:
                    bits.append(data)
            clock = level
    if active or data != '1' or clock != '1':
        raise ValueError('采集截断或缺少 STOP')
    return frames


def verify(frames):
    expected = [('初始化', bytes.fromhex('7800 AE D580 A83F D300 40 8D14 2002 A1 C8 DA12 817F D9F1 DB40 A4 A6 2E'))]
    for page, text in chain(((n, '') for n in range(8)), LINES.items()):
        expected.append((f'定位页 {page}', bytes((0x78, 0, 0xb0 + page, 0, 0x10))))
        pixels = b''.join(FONT[c] + b'\0' for c in text).ljust(128, b'\0')
        expected.append((f'{"文字" if text else "清屏"}页 {page}', b'\x78\x40' + pixels))
    expected.append(('开屏', bytes.fromhex('7800AF')))
    if len(frames) != len(expected):
        raise ValueError(f'应有 {len(expected)} 笔事务，实测 {len(frames)} 笔')
    for index, (actual, (action, target)) in enumerate(zip(frames, expected), 1):
        if len(actual) != len(target):
            raise ValueError(f'事务 {index} {action}应有 {len(target)} 字节，收到 {len(actual)}')
        for pos, (got, want) in enumerate(zip(actual, target)):
            if got != want:
                raise ValueError(f'事务 {index} {action}字节 {pos+1} 应为 {want:02X}，收到 {got:02X}')
    return dict(transactions=len(frames), acknowledgedBytes=sum(map(len, frames)),
                clearedPages=8, textPages=LINES, displayOnCommand=True)


def review(path):
    channels, _, _ = read_vcd(path.read_text(encoding='utf-8'))
    return verify(decode(channels))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vcd', type=Path)
    try:
        print(json.dumps(review(parser.parse_args().vcd), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f'OLED: {exc}\n')
