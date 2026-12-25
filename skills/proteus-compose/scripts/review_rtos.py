"""Review only the eight GPIO markers emitted by examples/stm32f401/rtos."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from proteus_compose.digital_wave import read_vcd


MS = 1_000_000_000  # picoseconds
TOL = MS // 10
PINS = ('FAST', 'SLOW', 'TICK', 'QUEUE', 'PREEMPT', 'SVC', 'PEND', 'FAIL')
MODES = ('probe', 'simple', 'queue')


def _edges(name, rows, end):
    if not rows or rows[0][0] != 0:
        raise ValueError(f'{name} 缺少初值')
    # Inputs can float before GPIOB is configured. Require a known low baseline.
    i = int(rows[0][1] == 'z')
    if i >= len(rows) or rows[i][1] != '0' or not i <= rows[i][0] <= TOL:
        raise ValueError(f'{name} 初始化未拉低')
    times = []
    last = rows[i][0]
    for t, value in rows[i + 1:]:
        if not last < t <= end or value != ('1' if len(times) % 2 == 0 else '0'):
            raise ValueError(f'{name} 时间或电平异常，{t} ps / {value}')
        times.append(t)
        last = t
    return times


def verify(channels, start, end, mode):
    if mode not in MODES or set(channels) != set(PINS) or (start, end) != (0, 62 * MS):
        raise ValueError('需要指定的实验模式、PB0…PB7 八通道和完整 0…62 ms 窗口')
    edges = {n: _edges(n, channels[n], end) for n in PINS}
    if edges['FAIL']:
        raise ValueError(f"FAIL 在 {edges['FAIL'][0]} ps 置位，后续诊断位不计入任务事件")
    counts = {n: len(ts) for n, ts in edges.items()}
    expected = dict(FAST=13, SLOW=7, TICK=61, QUEUE=0, PREEMPT=0, SVC=1, PEND=1, FAIL=0)
    if mode == 'probe':
        expected.update(FAST=1, SLOW=1, PREEMPT=1, QUEUE=1)
    elif mode == 'queue':
        expected.update(PREEMPT=6, QUEUE=6)
    for pin, count in expected.items():
        if counts[pin] != count:
            raise ValueError(f'{pin} 预期 {count} 次翻转，实测 {counts[pin]} 次')

    def after(t, *events):
        prev = t
        for pin, index in events:
            now = edges[pin][index]
            if not prev < now <= t + TOL:
                raise ValueError(f'{pin}[{index}] 顺序或相位异常，{now} ps')
            prev = now

    ticks = edges['TICK']
    base = 0 if mode == 'probe' else MS // 4
    for i, t in enumerate(ticks):
        if abs(t - base - (i + 1) * MS) > TOL or (i and abs(t - ticks[i-1] - MS) > TOL):
            raise ValueError(f'TICK[{i}] 节拍异常，{t} ps')
    if mode == 'probe':
        after(ticks[1], ('FAST', 0), ('SVC', 0), ('SLOW', 0))
        after(ticks[3], ('PEND', 0), ('QUEUE', 0))
        after(ticks[5], ('PREEMPT', 0))
    else:
        svc = edges['SVC'][0]
        if abs(svc - base) > TOL or abs(ticks[0] - svc - MS) > TOL:
            raise ValueError('SVC 与首个节拍相位异常')
        after(svc, ('FAST', 0), ('PEND', 0), ('SLOW', 0))
        for i in range(1, 13):
            events = [('FAST', i)]
            if i % 2 == 0:
                events.append(('SLOW', i // 2))
            elif mode == 'queue':
                events.extend([('PREEMPT', i // 2), ('QUEUE', i // 2)])
            after(ticks[5*i - 1], *events)
    return {'mode': mode, 'function': 'pass', 'transitions': counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vcd', type=Path)
    parser.add_argument('--mode', choices=MODES, required=True)
    args = parser.parse_args()
    try:
        result = verify(*read_vcd(args.vcd.read_text(encoding='utf-8')), args.mode)
    except (ValueError, OSError) as exc:
        print(json.dumps({'function': 'fail', 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
