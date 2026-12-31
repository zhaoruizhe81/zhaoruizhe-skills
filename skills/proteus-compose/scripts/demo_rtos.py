"""Build the dual-axis FreeRTOS pair and compare measured D12 captures."""

import argparse
import hashlib
from itertools import pairwise
import json
from math import sqrt
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

RTOS = ROOT / 'examples/demo/rtos'
APP = RTOS.parent / 'firmware/App'
KERNEL = RTOS / 'kernel'
PORT = KERNEL / 'portable/RVDS/ARM_CM3'
PORT_HASH = '6cd031959a82070aa304b60cd545d8030980965b64aae41911b614fb6f1638d1'
MS = 10**9
MODES = ('bare', 'normal', 'stress')


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def simulation_port(out):
    src = PORT / 'port.c'
    require(digest(src) == PORT_HASH, '需要原版 V11.1.0 的 RVDS/ARM_CM3/port.c (LF)')
    text = src.read_bytes()
    require(text.count(b'    svc 0') == 1, '首次 SVC 入口不唯一')
    copy = out / 'port.c'
    copy.write_bytes(text.replace(b'    svc 0', b'    mov r0, #0\n    msr basepri, r0\n    svc 0'))
    return copy


def build(out, tools, stress):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    port = simulation_port(out)
    # The upstream license file omits the notice, which is in each source.
    (out / 'FreeRTOS-LICENSE.md').write_bytes(
        b'FreeRTOS Kernel V11.1.0\n\nCopyright (C) 2021 Amazon.com, Inc. or its affiliates. '
        b'All Rights Reserved.\n\n' + (KERNEL / 'LICENSE.md').read_bytes())
    sources = [APP / 'node.c', APP / 'oled.c', RTOS / 'scheduler.c',
               KERNEL / 'tasks.c', KERNEL / 'list.c', KERNEL / 'queue.c', port]
    inputs = [*sources[:-1], APP / 'node.h', APP / 'control.h', APP / 'link.sct',
              RTOS / 'start.s', RTOS / 'FreeRTOSConfig.h', PORT / 'port.c',
              PORT / 'portmacro.h', *sorted((KERNEL / 'include').glob('*.h')), Path(__file__).resolve()]
    files = {p.relative_to(ROOT).as_posix(): digest(p) for p in inputs}
    cpu = ['--cpu=Cortex-M4', '--fpu=SoftVFP']
    flags = [*cpu, '--thumb', '--c99', '-O2', '--split_sections', '-DDEMO_RTOS=1',
             f'-DDEMO_IO_DELAY={12 if stress else 0}', f'-I{APP}', f'-I{RTOS}',
             f'-I{KERNEL / "include"}', f'-I{PORT}']
    with (out / 'compile.log').open('wb') as log:
        def run(name, *args):
            argv = [str(tools.resolve() / (name + '.exe')), *map(str, args)]
            log.write((subprocess.list2cmdline(argv) + '\n').encode())
            log.flush()
            subprocess.run(argv, check=True, cwd=out, stdout=log, stderr=subprocess.STDOUT)

        run('armcc', '--vsn')
        run('armasm', *cpu, '--apcs=interwork', '-o', 'start.o', RTOS / 'start.s')
        images = {}
        for node, name in enumerate(('Master', 'Slave'), 1):
            (out / name).mkdir()
            objects = ['start.o']
            for src in sources:
                obj = f'{name}/{src.stem}.o'
                run('armcc', *flags, f'-DNODE={node}', '-c', src, '-o', obj)
                objects.append(obj)
            run('armlink', cpu[0], f'--scatter={APP / "link.sct"}', '--entry=Reset_Handler',
                '--map', '--symbols', f'--list={name}.map', '-o', f'{name}.axf', *objects)
            run('fromelf', '--i32combined', f'--output={name}.hex', f'{name}.axf')
            images[name + '.hex'] = digest(out / (name + '.hex'))
    require(len(set(images.values())) == 2, '两端固件重复')
    report = dict(mode='stress' if stress else 'normal', flags=flags, sources=files,
                  simulationPort=digest(port), images=images)
    write_report(out / 'build.json', report)
    return report


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def serial(signals, pin, end):
    from proteus_compose.run_decode import Decoder

    decoder = Decoder({pin: dict(type='uart', pin=pin, baud=9600)})
    events = decoder.update(signals, end, final=True)
    require(all(e['kind'] == 'uart' or (pin != 'RX1' and e['kind'] == 'incomplete')
                for e in events), f'{pin} 串口帧错误')
    events = [e for e in events if e['kind'] == 'uart']
    return ''.join(e['value'] for e in events), [e['ps'] for e in events]


STAT = re.compile(r'@R(\d+)P(\d+)/(\d+)L(\d+)T(\d+)Q(\d+)D(\d+)J(\d+)M(\d+)W(\d+)S(\d+)/(\d+)')
FIELDS = 'node controlPriority ioPriority delayMs ticks depth drops jitterCycles missed waitMs controlWords ioWords'.split()


def telemetry(text, node, mode, ticks, mute):
    banner = ('MASTER' if node == 1 else 'SLAVE') + ' READY UART'
    lines = text.split('\r\n')[:-1]  # A last, partial UART line is not evidence.
    require(lines and lines[0] == banner, f'CONSOLE{node} 启动标记不符')
    records = []
    for line in lines:
        if not line.startswith('@R'):
            continue
        match = STAT.fullmatch(line)
        require(match and mode != 'bare', f'CONSOLE{node} 统计行异常 {line}')
        row = dict(zip(FIELDS, map(int, match.groups())))
        require([row[k] for k in FIELDS[:4]] == [node, 2, 1, 12 if mode == 'stress' else 0],
                f'CONSOLE{node} 版本或优先级错误')
        require(0 < row['ticks'] <= len(ticks) and 1 <= row['depth'] <= 4
                and row['drops'] < row['ticks'] and row['missed'] == 0
                and 0 < min(row['controlWords'], row['ioWords'])
                and max(row['controlWords'], row['ioWords']) <= 512,
                f'CONSOLE{node} 队列、节拍或栈值异常 {line}')
        if records:
            last = records[-1]
            require(row['ticks'] > last['ticks'] and all(row[k] >= last[k] for k in FIELDS[5:10])
                    and row['drops'] - last['drops'] <= row['ticks'] - last['ticks'],
                    f'CONSOLE{node} 计数不连续')
        records.append(row)
    if mode == 'bare':
        return None
    before = [r for r in records if ticks[r['ticks'] - 1] < mute]
    require(before and ticks[records[-1]['ticks'] - 1] > mute + 35 * MS,
            f'CONSOLE{node} 缺少断链前后统计')
    if mode == 'stress':
        require(before[-1]['depth'] == 4 and before[-1]['waitMs'] >= 4
                and records[-1]['drops'] > before[-1]['drops'] > 0,
                f'CONSOLE{node} 未实测到持续积压和溢出')
    return dict(count=len(records), beforeMute=before[-1], last=records[-1])


def timing(edges, start, end, node):
    ticks = [t for t, _ in edges[1:]]
    require(len(ticks) > 2 and ticks[0] < start and end - ticks[-1] < 2 * MS,
            f'CTRL{node} 缺少控制周期')
    intervals = [b - a for a, b in pairwise(ticks)]
    require(min(intervals) > MS // 2 and max(intervals) < 3 * MS // 2,
            f'CTRL{node} 控制周期异常或缺沿')
    return ticks, dict(count=len(ticks), minUs=min(intervals) / 10**6,
                       maxUs=max(intervals) / 10**6,
                       maxJitterUs=max(abs(v - MS) for v in intervals) / 10**6)


def stop_input(signals, pins, node):
    from proteus_compose.motion import _binary

    key = f'STOP{node}'
    rows = signals[key]
    ctrl = signals[f'CTRL{node}']
    startup = None
    # PA15 and PA0 switch to outputs in one GPIOA_MODER write. Only accept
    # the initial pull-up/release when that independent marker agrees.
    if [v for _, v in rows[:3]] == ['1', 'z', '0']:
        high_z, low = rows[1][0], rows[2][0]
        require(rows[0][0] == 0 and 0 < high_z < low < MS and low - high_z <= MS // 1000
                and ctrl[:2] == [[0, 'z'], [low, '0']] and len(ctrl) >= 3 and ctrl[2][1] == '1',
                f'{key} 上电高阻与 CTRL{node} 配置不符')
        for pin in ('FWD', 'REV'):
            motor = pins[f'{pin}{node}']
            require(motor[0][0] < ctrl[2][0] and not any(v for t, v in motor if t < ctrl[2][0]),
                    f'{key} 首拍前方向脚未保持停驱')
        startup = dict(highZStartPs=high_z, highZDurationPs=low - high_z, lowPs=low)
        rows = rows[2:]
    edges = _binary(rows, key)
    require(edges[0][0] < MS and edges[0][1] == 0, f'{key} 上电未及时拉低')
    return edges, startup


def halt(pins, node, mute):
    from proteus_compose.motion import _at

    trips = pins[f'STOP{node}']
    require([v for _, v in trips] == [0, 1] and trips[1][0] > mute,
            f'STOP{node} 缺少持续联锁或提前触发')
    trip = trips[1][0]
    motor = [pins[f'{k}{node}'] for k in ('FWD', 'REV')]
    require(all(not rows[-1][1] for rows in motor), f'轴 {node} 末态未停驱')
    require(any(_at(rows, mute - 15 * MS) or any(v and mute - 15 * MS < t <= mute
                for t, v in rows) for rows in motor), f'轴 {node} 断链前无驱动')
    off = max(rows[-1][0] for rows in motor)
    require(mute <= off <= trip + MS // 10 and not any(
            v for rows in motor for t, v in rows if t >= trip), f'轴 {node} 停驱时刻异常或锁定后重启')
    return trip, off


def display_activity(signals, start, mute, stopped):
    from proteus_compose.serial_memory import decode_i2c

    if not {'SCL', 'SDA'} <= signals.keys():
        return dict(status='untested')
    transactions = decode_i2c(signals['SCL'], signals['SDA'])
    writes = [f for f in transactions if f['stop'] and not f['errors'] and all(f['acks'])
              and f['bytes'][:2] == [0x78, 0x40] and len(f['bytes']) > 2]
    motion = [f for f in writes if f['startPs'] < mute and f['endPs'] >= start]
    overlap = [f for f in writes if f['startPs'] <= stopped and f['endPs'] >= mute]
    return dict(status='observed' if motion else 'untested', motionWrites=len(motion),
                stopWindowWrites=len(overlap), nackBytes=sum(f['acks'].count(False) for f in transactions),
                overlapMs=[[f['startPs'] / MS, f['endPs'] / MS] for f in overlap])


def analyze(signals, end, mode):
    from proteus_compose.dual_trace import _frames, check_link
    from proteus_compose.motion import _at, _binary, quadrature

    names = ('A', 'B', 'FWD', 'REV', 'STOP', 'TX', 'DRAG', 'CONSOLE', 'CTRL')
    needed = {f'{key}{i}' for i in (1, 2) for key in names} | {'RX1', 'MUTE1'}
    require(needed <= signals.keys(), f'缺少通道 {sorted(needed - signals.keys())}')
    pins = {k: _binary(signals[k], k) for k in sorted(needed) if not k.startswith(('TX', 'CONSOLE', 'STOP'))}
    startup = {}
    for i in (1, 2):
        pins[f'STOP{i}'], startup[i] = stop_input(signals, pins, i)
    require([v for _, v in pins['MUTE1']] == [0, 1], 'MUTE1 须只拉高一次且持续至结束')
    mute = pins['MUTE1'][1][0]
    require(end - mute >= 35 * MS, '断链后记录太短')
    commands, times = serial(signals, 'RX1', end)
    moves = list(re.finditer(r'(?<![^\r\n])M[^\r\n]+[\r\n]', commands, re.I))
    require(len(moves) == 1, 'RX1 须有一条完整 M 轨迹')
    command = times[moves[0].end() - 1]
    start = command + 20 * MS
    require(mute - command >= 100 * MS, '轨迹窗口不足 100 ms')
    axes = {i: _frames(signals, i, end) for i in (1, 2)}
    links = check_link(axes)
    last = axes[1]['frames'][-1] if axes[1]['frames'] else None
    require(last and -MS < mute - last['ps'] < 6 * MS and not axes[1]['truncated'],
            '主端静默与 MUTE1 不符')
    offset = last['offset']
    result, positions, stops = [], [], []
    for i in (1, 2):
        link = links[i]
        frames = axes[i]['frames']
        require(not link['invalid'] and not link['seqGaps'] and link['ackMatched'] > 0
                and not link['ackMismatches'] and link['periodMaxDeviationPs'] < MS,
                f'TX{i} 帧校验、间隔或 ACK 异常')
        ready = [f for f in frames if f['ps'] < command and f['mode'] == 4 and f['flags'] & 1]
        run = [f for f in frames if start <= f['ps'] < mute]
        require(ready and run and run[0]['ps'] < start + 6 * MS and mute - run[-1]['ps'] < 6 * MS
                and all(f['mode'] == 5 and f['offset'] == offset and not f['fault']
                        and f['clamp'] and f['flags'] & 6 == 2 for f in run),
                f'TX{i} 缺少就绪、夹紧或连续运动')
        edges = quadrature(signals[f'A{i}'], signals[f'B{i}'])
        base = _at(edges, ready[-1]['ps']) - ready[-1]['pos']
        require(any(start < t < mute for t, _ in edges) and all(
            abs(_at(edges, f['ps']) - base - f['pos']) <= 1 for f in run),
            f'轴 {i} 编码器缺失或与位置帧偏离')
        positions.append([_at(edges, t) - base for t in range(start, mute, MS)])
        trip, off = halt(pins, i, mute)
        if f'CLAMP{i}' in signals:
            clamp = _binary(signals[f'CLAMP{i}'], f'CLAMP{i}')
            require(clamp[-1][1] and clamp[-1][0] <= start, f'轴 {i} 运动或停驱后夹持丢失')
        if f'BRAKE{i}' in signals:
            require(not any(v for _, v in _binary(signals[f'BRAKE{i}'], f'BRAKE{i}')),
                    f'轴 {i} 存在额外制动输入')
        stops.append(off)
        ticks, period = timing(pins[f'CTRL{i}'], start, end, i)
        text, _ = serial(signals, f'CONSOLE{i}', end)
        stats = telemetry(text, i, mode, ticks, mute)
        result.append(dict(node=i, stopStartup=startup[i], period=period, telemetry=stats, frames=len(frames),
                           tripMs=(trip - mute) / MS, stopMs=(off - mute) / MS,
                           load=[[t / MS, v] for t, v in pins[f'DRAG{i}']]))
    locked = [f for f in axes[2]['frames'] if f['ps'] >= mute + 35 * MS]
    require(locked and end - locked[-1]['ps'] < 8 * MS and all(
            f['mode'] == 6 and f['fault'] == 3 and f['clamp'] for f in locked),
            '从端缺少持续断链故障或夹持丢失')
    require(29 <= (pins['STOP2'][1][0] - last['endPs']) / MS <= 32
            and 0 <= result[0]['tripMs'] - result[1]['tripMs'] <= 1.5
            and max(stops) - last['endPs'] <= 34 * MS, '断链至联停时序超限')
    errors = [s - m - offset for m, s in zip(*positions)]
    return dict(mode=mode, commands=commands.splitlines(), commandMs=command / MS,
                muteMs=mute / MS, offsetDeg=offset, axis=result,
                oled=display_activity(signals, start, mute, max(stops)),
                lastValidMs=last['endPs'] / MS, bothOffMs=(max(stops) - mute) / MS,
                lastValidToOffMs=(max(stops) - last['endPs']) / MS,
                samples=len(errors), peakDeg=max(map(abs, errors)),
                rmsDeg=sqrt(sum(e * e for e in errors) / len(errors)))


def review(path, mode):
    from proteus_compose.digital_wave import read_vcd

    signals, _, end = read_vcd(path.read_text(encoding='utf-8'))
    result = analyze(signals, end, mode)
    return dict(vcd=str(path), sha256=digest(path), **result)


def compare(runs):
    require(tuple(r['mode'] for r in runs) == MODES, '需要裸机、常规、积压三组')
    bare = runs[0]
    for run in runs[1:]:
        require(all(run[k] == bare[k] for k in ('commands', 'offsetDeg')) and
                all(abs(run[k] - bare[k]) <= 5 for k in ('commandMs', 'muteMs', 'samples')),
                '三组轨迹或断链时间不一致')
        for a, b in zip(run['axis'], bare['axis']):
            require(len(a['load']) == len(b['load']) and all(
                av == bv and abs(at - bt) <= 5 for (at, av), (bt, bv) in zip(a['load'], b['load'])),
                '三组负载不一致')
    keys = ('peakDeg', 'rmsDeg', 'bothOffMs', 'lastValidToOffMs')
    return dict(runs=runs, deltaFromBare={r['mode']: {k: r[k] - bare[k] for k in keys}
                                         for r in runs[1:]},
                jitterDeltaUs={r['mode']: [a['period']['maxJitterUs'] - b['period']['maxJitterUs']
                                            for a, b in zip(r['axis'], bare['axis'])] for r in runs[1:]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    compile_pair = actions.add_parser('build')
    compile_pair.add_argument('--bin', type=Path, default=os.getenv('ARMCC_BIN', 'E:/Tools/Keil_v5/ARM/ARMCC/bin'))
    compile_pair.add_argument('--stress', action='store_true')
    compile_pair.add_argument('-o', type=Path, required=True)
    single = actions.add_parser('review')
    single.add_argument('vcd', type=Path)
    single.add_argument('--mode', choices=MODES, required=True)
    group = actions.add_parser('compare')
    for mode in MODES:
        group.add_argument(mode, type=Path)
    for action in (single, group):
        action.add_argument('-o', type=Path)
    args = parser.parse_args()
    try:
        if args.action == 'build':
            result = build(args.o, args.bin, args.stress)
        else:
            if args.action == 'review':
                result = review(args.vcd, args.mode)
            else:
                result = compare([review(getattr(args, mode), mode) for mode in MODES])
            if args.o:
                write_report(args.o, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f'D12 {args.action}: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
