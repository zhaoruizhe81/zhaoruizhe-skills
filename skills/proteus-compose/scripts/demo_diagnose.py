"""双轴演示 D03/D04 离线诊断。时间为仿真 ps 和墙钟 ns，速度为仿真秒/实际秒。

review(folder) 只读一次采集。compare({'base': {'folder': path, 'options': flags,
'disassembly': {'Master': text1, 'Slave': text2}}, ...}) 对照多次构建。
反汇编来自各自的 fromelf --text -c，PC 是首次 tick 自报值，静态调用点不证明执行。
"""

import argparse
from bisect import bisect_left, bisect_right
import hashlib
from itertools import pairwise
import json
from math import isfinite
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from proteus_compose.digital_wave import read_vcd
from proteus_compose.dual_trace import _frames, check_link
from proteus_compose.motion import _at, quadrature
from proteus_compose.run_decode import Decoder
from proteus_compose.run_io import MS, SHA, Stream, Wiring
from scripts import demo_oled


PLAN = ROOT / 'examples/demo/cases/boot.json'
ROLES = ('Master', 'Slave')
STILL_PS = 30 * MS  # control.h 的 DC_STILL_MS，按 AB 边沿观察机械运动。


def _raw(path):
    # 四种演示场景共用通道顺序。只还原 T 已提交的数字采样，不从 I 推断输入正确。
    stream = Stream(Wiring(json.loads(PLAN.read_text(encoding='utf-8'))))
    lines = []
    with path.open('rb') as source:
        for line in source:
            if not line.endswith(b'\n') or line.startswith((b'END ', b'ERROR ', b'OVERFLOW')):
                break
            if line.startswith(b'T '):
                stream.tick(lines)
                if int(line[2:]) != stream.now:
                    raise ValueError('stream.raw 的 T 与演示步长不符')
                lines.clear()
            elif not line.startswith(b'I '):
                lines.append(line.decode('ascii'))
    return (stream.channels, stream.now) if stream.now >= 0 else ({}, None)


def _clock(folder, slow_below):
    data = json.loads((folder / 'clock.json').read_text(encoding='utf-8-sig'))
    ticks, total = data['ticksPsNs'], data['totalNs']
    if not isfinite(slow_below) or slow_below < 0:
        raise ValueError('速度阈值须为非负有限数')
    if (type(total) is not int or total < 0 or not isinstance(ticks, list)
            or any(not isinstance(t, list) or len(t) != 2 or any(type(x) is not int or x < 0 for x in t)
                   for t in ticks) or (ticks and (ticks[0][0] != 0 or ticks[-1][1] > total))
            or any(b < a or y <= x for (a, x), (b, y) in pairwise(ticks))):
        raise ValueError('clock.json 时标无效或倒退')
    end, last = ticks[-1] if ticks else (None, None)
    before = ticks[0][1] if ticks else None
    wall = last - before if ticks else None
    speed = end / (1000 * wall) if wall else None
    if not ticks:
        state = 'unobserved'
    elif len(ticks) == 1 or ticks[-1][0] == ticks[-2][0]:
        state = 'stalled'
    else:
        state = 'slow' if speed < slow_below else 'advancing'
    return ticks, dict(state=state, ticks=len(ticks), simPs=end, wallNs=wall, totalNs=total,
                       beforeFirstNs=before, afterLastNs=total - last if ticks else None,
                       speed=speed, slowBelow=slow_below)


def _console(signals, node, end):
    pin = f'CONSOLE{node}'
    decoder = Decoder({pin: dict(type='uart', pin=pin, baud=9600)})
    text, lines, bad, errors = '', [], False, []
    for event in decoder.update(signals, end, final=True):
        value = event['value']
        if event['kind'] != 'uart':
            errors.append(event)
            bad = True
        elif value in '\r\n':
            if text and not bad:
                lines.append((event['ps'], text))
            text, bad = '', False
        else:
            text += value
    banner = next(((t, s) for t, s in lines if s in ('MASTER READY UART', 'SLAVE READY UART')), None)
    pc = next(((t, s[4:].upper()) for t, s in lines if re.fullmatch(r'@PC [0-9A-Fa-f]{8}', s)), None)
    info = dict(banner=banner and banner[1], bannerPs=banner and banner[0],
                bannerMatches=bool(banner and banner[1] == ROLES[node - 1].upper() + ' READY UART'),
                pc=pc and pc[1], pcPs=pc and pc[0], consoleLines=len(lines),
                consoleTail=text, consoleErrors=errors)
    return [t for t, _ in lines], info


def _nodes(signals, end):
    axes = {i: _frames(signals, i, end) for i in (1, 2)}
    links = check_link(axes)
    nodes, movement, console = {}, [], []
    for i, role in enumerate(ROLES, 1):
        times, info = _console(signals, i, end)
        console.extend(times)
        # PA0 由低到高进入第一次控制，忽略上电 x/z 到初值的解析。
        changes = [(t, bit) for (_, old), (t, bit) in pairwise(signals.get(f'CTRL{i}', []))
                   if old in ('0', '1') and bit in ('0', '1') and bit != old]
        first = next((t for t, bit in changes if bit == '1'), None)
        controls = [t for t, _ in changes if first is not None and t >= first]
        axes[i]['controls'] = controls
        try:
            edges = quadrature(signals.get(f'A{i}', []), signals.get(f'B{i}', []))
        except ValueError as exc:
            info.update(encoderError=str(exc), encoderEdges=None)
        else:
            axes[i]['encoder'] = edges
            movement.extend(t for t, _ in edges[1:])
            info.update(encoderEdges=len(edges) - 1, encoderDelta=edges[-1][1])
        frames = axes[i]['frames']
        periods = [b - a for a, b in pairwise(controls)]
        delays = [f['ps'] - t for f, t in zip(frames, controls[::5])]
        nodes[role] = dict(**info, firstControlPs=first, controls=len(controls),
                           lastControlPs=controls[-1] if controls else None,
                           controlMinPs=min(periods, default=None), controlMaxPs=max(periods, default=None),
                           txDelayMinPs=min(delays, default=None), txDelayMaxPs=max(delays, default=None),
                           txStates={k: [f[k] for f in frames[:1]] + [b[k] for a, b in pairwise(frames) if a[k] != b[k]]
                                     for k in ('mode', 'clamp', 'fault', 'alarm')},
                           firstFrame=frames[0] if frames else None, lastFrame=frames[-1] if frames else None,
                           link=links[i], frameErrors=axes[i]['errors'])
    return nodes, axes, sorted(movement), console


def _snapshots(axes, snapshots):
    """用两端有效帧和主轴 AB 增量校验显示字段，跳过断链、跨回零和陈旧帧。"""
    master, slave = axes[1]['frames'], axes[2]['frames']
    ticks, edges = axes[1]['controls'], axes[1].get('encoder')
    rows = []
    for snap in snapshots:
        at = snap['startPs']
        j = bisect_right(ticks, at) - 1
        if not edges or j < 0 or at - ticks[j] > MS or snap['slave'] is None:
            continue
        # 主机取最近控制周期，从机取当时已收齐的最后一包。串口发送期间位置仍会改变。
        now = ticks[j]
        m = bisect_right(master, at, key=lambda f: f['ps']) - 1
        s = bisect_right(slave, now, key=lambda f: f['endPs']) - 1
        if m < 0 or s < 0 or at - master[m]['ps'] > 6 * MS or now - slave[s]['endPs'] > 6 * MS:
            continue
        local, peer = master[m], slave[s]
        k = bisect_right(ticks, local['ps']) - 1
        if k < 0 or ticks[k] < edges[0][0] or local['ps'] - ticks[k] > MS:
            continue
        if m + 1 < len(master) and (local['flags'] ^ master[m + 1]['flags']) & 1:
            continue  # DC_HOMED 变化时，AB 增量不含固件的重新置零。
        pos = local['pos'] + _at(edges, now) - _at(edges, ticks[k])
        # node.c 的 DC_CLOSED=2、DC_OPEN=4。串口和 OLED 共用快照，互相匹配仍可能同时出错。
        grip = ''.join('-COX'[(f['flags'] >> 1) & 3] for f in (local, peer))
        expected = dict(master=pos, slave=peer['pos'], error=peer['pos'] - pos - local['offset'],
                        grip=grip, fault=f"{local['fault']}{peer['fault']}", alarm=bool(local['alarm'] | peer['alarm']))
        actual = {key: snap[key] for key in expected}
        differences = [key for key in expected if actual[key] != expected[key]]
        rows.append(dict(startPs=at, controlPs=now, masterPs=local['ps'], slaveEndPs=peer['endPs'],
                         expected=expected, actual=actual, differences=differences, match=not differences))
    matched = sum(r['match'] for r in rows)
    errors = {key: sum(key in r['differences'] for r in rows)
              for key in ('master', 'slave', 'error', 'grip', 'fault', 'alarm')}
    return dict(checked=len(rows), matched=matched, skipped=len(snapshots) - len(rows),
                consistent=matched == len(rows) if rows else None, mismatches=errors, comparisons=rows)


def _consistency(nodes):
    # 只在冷启动比较同一序号的载荷。回零和运动期间两轴的位置、模式允许不同。
    first = [node['firstFrame'] for node in nodes.values()]
    differences = consistent = None
    if all(first):
        a, b = first
        differences = [k for k in a if k not in ('ps', 'endPs', 'ack') and a[k] != b[k]]
        if any(f['ack'] != 255 for f, peer in ((a, b), (b, a)) if f['ps'] < peer['endPs']):
            differences.append('ack')
        if a['seq'] != 0 and 'seq' not in differences:
            differences.append('seq')
        consistent = not differences
    links = [node['link'] for node in nodes.values()]
    link = None
    if any(x['invalid'] or x['seqGaps'] or x['ackMismatches'] for x in links):
        link = False
    elif all(x['ackChecked'] for x in links):
        link = True
    return dict(firstFrameConsistent=consistent, firstFrameDifferences=differences, linkConsistent=link)


def _phases(ticks, nodes, axes, movement, console, display):
    phases = {k: dict(intervals=0, simPs=0, wallNs=0, uartFrames=0, tx1=0, tx2=0,
                      consoleLines=0, snapshots=0, i2cBytes=0, encoderEdges=0)
              for k in ('startup', 'firstScreen', 'idle', 'motion', 'unknown')}
    controls = [n['firstControlPs'] for n in nodes.values()]
    started = max(controls) if all(t is not None for t in controls) else None
    first_screen = display['firstCompletePs']
    valid_ab = all(n['encoderEdges'] is not None for n in nodes.values())
    ends, bins = [], []
    for (a, x), (b, y) in pairwise(ticks):
        # 每个 (a, b] 窗口只计一次。跨阶段的 UART 帧和 I²C 事务归到结束所在窗口。
        if started is None or a < started:
            name = 'startup'
        elif first_screen is None or a < first_screen:
            name = 'firstScreen'
        else:
            n = bisect_right(movement, b)
            if n and movement[n - 1] > a - STILL_PS:
                name = 'motion'
            else:
                name = 'idle' if valid_ab else 'unknown'
        phase = phases[name]
        phase['intervals'] += 1
        phase['simPs'] += b - a
        phase['wallNs'] += y - x
        ends.append(b)
        bins.append(phase)

    def count(at, field, value=1):
        i = bisect_left(ends, at)
        if i < len(bins):
            bins[i][field] += value

    for i, axis in axes.items():
        for frame in axis['frames']:
            count(frame['endPs'], f'tx{i}')
            count(frame['endPs'], 'uartFrames')
    for t in console:
        count(t, 'consoleLines')
    for t in movement:
        count(t, 'encoderEdges')
    for snapshot in display['snapshots']:
        count(snapshot['endPs'], 'snapshots')
    for tx in display['transactions']:
        count(tx['endPs'], 'i2cBytes', tx['bytes'])
    for p in phases.values():
        p['speed'] = p['simPs'] / (1000 * p['wallNs']) if p['wallNs'] else None
    return phases


def review(folder: Path, *, slow_below=0.01) -> dict:
    """按相邻 tick 计速，默认低于实时的 1% 为慢。总耗时另含工程准备和收尾。

    启动截至双端首次控制，首屏截至 OLED 首次完整，均归入包含该事件的 tick 窗口。
    后续按 AB 边沿及其后 30 ms 分运动和静止。uartFrames 只计 TX1、TX2 的有效包。
    中断时保留两端 lastFrame 和最后完整快照。没有回调时不推断固件停滞。
    """
    folder = Path(folder)
    return _review(folder, *_clock(folder, slow_below))


def _review(folder, ticks, clock):
    wave, raw = folder / 'wave.vcd', folder / 'raw/stream.raw'
    if wave.is_file():
        signals, start, end = read_vcd(wave.read_text(encoding='utf-8'))
        if start != 0 or end != clock['simPs']:
            raise ValueError('VCD 与 clock.json 时间窗不符')
        source = 'wave.vcd'
    elif raw.is_file():
        signals, end = _raw(raw)
        source = 'raw/stream.raw'
    else:
        signals, end, source = {}, None, None
    timeout = folder / 'timeout.png'
    report = folder / 'report.json'
    error = json.loads(report.read_text(encoding='utf-8-sig')).get('error') if report.is_file() else None
    timed_out = timeout.is_file() or bool(re.search(r'超时|timed?[ -]?out', str(error), re.I))
    if not timeout.is_file() and '窗口退出或墙钟超时' in str(error):
        timed_out = None
    nodes, axes, movement, console = _nodes(signals, end or 0)
    # demo_oled 用最后观测时刻判定末停止位，VCD 的静默尾段也在观测窗内。
    display = demo_oled.review({**signals, '_window': [[end or 0, '0']]})
    phases = _phases(ticks, nodes, axes, movement, console, display)
    snapshots = display['snapshots']
    oled = {k: display[k] for k in ('firstCompletePs', 'firstLines', 'bytes', 'ack', 'nack', 'matched', 'errors',
                                    'fullScreens', 'firstFullScreenPs', 'tail')}
    oled.update(transactions=len(display['transactions']), signChanges=len(display['signChanges']),
                tailClears=len(display['tailClears']), text=[s['lines'] for s in snapshots],
                markers=[s['marker'] for s in snapshots], snapshots=len(snapshots),
                firstSnapshot=snapshots[0] if snapshots else None,
                lastSnapshot=snapshots[-1] if snapshots else None)
    observed = all(signals.get(pin) for pin in ('CONSOLE1', 'CONSOLE2', 'TX1', 'TX2', 'SCL', 'SDA'))
    output = bool(console or display['bytes'] or any(a['frames'] for a in axes.values()))
    partial = any(n['consoleTail'] or n['consoleErrors'] or n['frameErrors'] or n['link']['truncated']
                  for n in nodes.values()) or bool(display['transactions'])
    status = clock['state']
    if status == 'advancing':
        if not output and partial:
            status = 'partial-output'
        elif not output:
            status = 'no-output' if observed and end >= 40 * MS else 'inconclusive'
        elif source != 'wave.vcd':
            status = 'interrupted'
    return dict(status=status, source=source, interrupted=source != 'wave.vcd', timedOut=timed_out,
                screenshot='timeout.png' if timeout.is_file() else None, error=error, clock=clock,
                signalEndPs=end, channels=sorted(signals), hasOutput=output, nodes=nodes, oled=oled, phases=phases,
                undriven=[pin for pin, rows in signals.items() if rows == [[0, 'z']]],
                snapshotCheck=_snapshots(axes, snapshots),
                **_consistency(nodes))


def match_pc(pc: str | int | None, text: str) -> dict:
    """核对 Thumb 指令首地址和最近符号。单列启动、除法与内存复制的静态分支。"""
    address = int(pc, 16) if isinstance(pc, str) else pc
    target = None if address is None else address & ~1
    label = hit = None
    calls = []
    for line in text.splitlines():
        row = line.strip()
        if re.fullmatch(r'[A-Za-z_.$][\w.$]*:?', row):
            label = row.rstrip(':').removeprefix('i.')
            continue
        match = re.match(r'(?:0x)?([\da-fA-F]{8}):\s+([\da-fA-F]{4}(?:[\da-fA-F]{4})?)\s+(.+)', row)
        if not match:
            continue
        at, instruction = int(match[1], 16), match[3].split(';')[0].strip()
        if re.search(r'\b(?:DC[DBW]|DCDU)\b', instruction):
            continue
        if at == target:
            hit = dict(address=f'{at:08X}', symbol=label, instruction=row)
        branch = re.search(r'\b(?:BLX?|B)(?:\.W)?\s+(.*)', instruction)
        if branch:
            callee = re.search(r'\b(__main|main|__scatterload|node_init|node_banner|node_foreground|__aeabi_uldivmod|'
                               r'__aeabi_memcpy[48]?|__rt_memcpy\w*|memcpy|snapshot)\b', branch[1])
            if callee:
                calls.append(dict(address=f'{at:08X}', caller=label, callee=callee[1], instruction=row))
    return dict(pc=None if address is None else f'{address:08X}', matched=hit is not None,
                location=hit, calls=calls)


def compare(builds: dict[str, dict], *, baseline=None, slow_below=0.01) -> dict:
    """按名称保留构建选项与两端 PC，时间差为本次减基线。缺少观测时不计算差值。"""
    if not builds:
        raise ValueError('没有构建记录')
    if baseline is None:
        baseline = next(iter(builds))
    if baseline not in builds:
        raise ValueError('基线不在构建记录中')
    results = {}
    for name, spec in builds.items():
        run = review(spec['folder'], slow_below=slow_below)
        times = dict(firstScreen=run['oled']['firstCompletePs'])
        locations = {}
        for role, node in run['nodes'].items():
            times[role + 'Control'] = node['firstControlPs']
            frame = node['firstFrame']
            times[role + 'Frame'] = frame and frame['endPs']
            text = spec.get('disassembly', {}).get(role)
            locations[role] = match_pc(node['pc'], text) if text is not None else None
        results[name] = dict(options=spec.get('options'), review=run, pc=locations, timesPs=times)
    ref = results[baseline]['timesPs']
    for record in results.values():
        record['deltaPs'] = {k: t - ref[k] if t is not None and ref[k] is not None else None
                             for k, t in record['timesPs'].items()}
    return dict(baseline=baseline, builds=results)


# 留存批次的回归判据，单次新采集用 review，不套用本批次的精确计数。
DEFINES = dict(base='', startup='', div='DIV_START', quiet='QUIET_START', copy='COPY_PEER', full='FULL_SCREEN')
LONG = ('base', 'copy', 'full')
FLASH = 0x08000000


def _json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def _raw_clock(path, ticks, end):
    # demo_capture 在收到 T 后取墙钟。不能用文件时间戳推断运行速度。
    times, frames, inputs = [], 0, []
    with path.open('rb') as stream:
        for line in stream:
            if line.startswith(b'T '):
                times.append(int(line[2:]))
            elif line.startswith(b'D '):
                frames += 1
            elif line.startswith(b'I '):
                inputs.append(line.strip())
            elif line.strip() == f'END {end}'.encode() and line.endswith(b'\n') and not stream.read(1):
                break
            else:
                raise ValueError(f'{path} 回调类型、END 或尾段异常')
        else:
            raise ValueError(f'{path} 缺失 END')
    if times != [t for t, _ in ticks] or times != list(range(0, end + 1, 5 * MS)):
        raise ValueError(f'{path} 原始 T 与 clock.json 或 5 ms 步长不符')
    return dict(frames=frames, ticks=len(times), inputs=len(inputs), endPs=end,
                inputSha256=hashlib.sha256(b'\n'.join(inputs)).hexdigest())


def _binding(folder, plan, files, ticks, end, check):
    from scripts.demo_build import digest

    receipt, report = (_json(folder / f'{key}.json') for key in ('replay', 'report'))
    binding = receipt['binding']
    check('原生单次采集', report['source'] == 'vsm' and report['exitCode'] == 0 and not report['diagnostics']
          and report['status'] == receipt['result']['verdict'] == 'pass' and report['result'] == receipt['result'])
    check('采集工程和场景', binding['inputs'] == report['inputs'] == dict(
        project=digest(PLAN.parents[1] / 'fixture/Demo.pdsprj'), plan=digest(PLAN.with_name(plan + '.json')))
        and binding['model'] == SHA and binding['project'] == digest(folder / 'project/Demo.pdsprj'))
    check('主从固件绑定', binding['firmware'] == {f'{r}.hex': files[f'{r}.hex'] for r in ROLES})
    check('原始回调和网表摘要', receipt['files'] == {k: digest(folder / k) for k in ('raw/0.raw', 'raw/project.SDF')})
    check('VCD 摘要', receipt['waves'] == [digest(folder / 'wave.vcd')])
    raw = _raw_clock(folder / 'raw/0.raw', ticks, end)
    check('逐点时钟及回调计数', receipt['result']['sessions'] == [dict(
        index=0, endPs=end, frames=raw['frames'], inputs=raw['inputs'])])
    return dict(**raw, clockSha256=digest(folder / 'clock.json'), waveSha256=receipt['waves'][0],
                rawSha256=receipt['files']['raw/0.raw'], binding=binding)


def _flash_bytes(text):
    """复原本批次 fromelf 的 ER_FLASH。Thumb-2 以两半字顺序列出，DCD 为小端整字。"""
    data = bytearray()
    for row in re.finditer(r'^\s*0x(08[\da-f]{6}):\s+([\da-f]{4,8})\s+(.+)', text, re.M):
        address, code = int(row[1], 16), row[2]
        if address != FLASH + len(data) or len(code) not in (4, 8):
            raise ValueError(f'ER_FLASH 反汇编地址不连续或指令长度异常 {address:08X}')
        value = int(code, 16).to_bytes(len(code) // 2, 'little')
        if len(value) == 4 and not re.search(r'\bDCD\s+', row[3]):
            value = value[2:] + value[:2]
        data.extend(value)
    return bytes(data)


def _target(build, role, node, check):
    from scripts import demo_build

    name = build.name
    log_path = build / f'{role}-build.log'
    log = demo_build.read_log(log_path, role)
    flash = demo_build.image(build / f'{role}.hex', role)
    sizes = re.search(r'Code=(\d+) RO-data=(\d+) RW-data=(\d+)', log_path.read_text(encoding='utf-8-sig'))
    text = (build / f'{role}.asm').read_text(encoding='utf-8-sig')
    check(f'{role} ARMCC5 日志及 AXF 目标', sizes and log['compiler'] == 'V5.05 update 1 (build 106)'
          and f'\\{name}\\work\\{role}\\MDK-ARM\\{role}\\{role}.axf' in text
          and 'ARM Compiler 5.05 update 1 (build 106) Tool: armlink' in text)
    code, ro, rw = map(int, sizes.groups())
    data = _flash_bytes(text)
    check(f'{role} ER_FLASH 逐字节与 HEX 一致', len(data) == code + ro and len(flash) == len(data) + rw
          and all(flash.get(FLASH + i) == b for i, b in enumerate(data)))
    symbols = {m[1]: int(m[2], 16) for m in re.finditer(r'^    (\w+)\n +0x(08[\da-f]{6}):', text, re.M)}
    reset = int.from_bytes(data[4:8], 'little')
    systick = int.from_bytes(data[60:64], 'little')
    check(f'{role} 复位和 SysTick 向量', reset == symbols['Reset_Handler'] + 1 and systick == symbols['tick'] + 1
          and f'Image Entry point: 0x{reset:08x}' in text)
    reset_code = text.split('\n    Reset_Handler\n')[1].split('\n    Trap\n')[0]
    reset_ops = re.findall(r'\b(LDR|STR|DSB|ISB|B\.W)\s', reset_code)
    check(f'{role} VTOR 启动路径', ('0xe000ed08' in reset_code) == (name != 'startup') and
          reset_ops == (['B.W'] if name == 'startup' else ['LDR', 'LDR', 'STR', 'DSB', 'ISB', 'B.W']))
    pc = match_pc(node['pc'], text)
    calls = [(c['caller'], c['callee']) for c in pc['calls']]
    main_calls = ['__aeabi_uldivmod'] if name == 'div' else []
    main_calls += ['node_init', 'node_banner']
    if name != 'quiet':
        main_calls.append('node_foreground')
    check(f'{role} 启动和除法调用顺序', ('Reset_Handler', '__main') in calls and ('__main', '__scatterload') in calls
          and [callee for caller, callee in calls if caller == 'main'] == main_calls)
    if name in ('div', 'quiet'):
        main = text.split('\n    main\n')[1].split('\n    $')[0]
        wait = main.index('WFI')
        check(f'{role} WFI 与初始化顺序', main.index('__aeabi_uldivmod') < wait < main.index('node_init')
              if name == 'div' else main.index('node_banner') < wait)
    has_display = role == 'Master' and name != 'quiet'
    copies = calls.count(('snapshot', '__aeabi_memcpy4'))
    check(f'{role} 快照及刷新路径', (('node_foreground', 'snapshot') in calls) == has_display
          and ('oled_service' in symbols) == has_display and ('draw_run' in symbols) == (has_display and name != 'full')
          and copies == (2 if name == 'copy' and has_display else 0))
    if name not in ('div', 'quiet'):
        location = pc['location']
        check(f'{role} 首控 PC 位于 tick 读取 PC 后的存储指令', location and location['symbol'] == 'tick'
              and node['pc'] == location['address'] and re.search(r'\bSTR\s+r0,', location['instruction'])
              and data[int(node['pc'], 16) - FLASH - 2:int(node['pc'], 16) - FLASH] == b'\x78\x46')
    return dict(**log, loadedBytes=len(flash), flashBytes=len(data), resetVector=f'{reset:08X}',
                systickVector=f'{systick:08X}', resetOps=reset_ops, mainCalls=main_calls,
                snapshotCopies=copies, pc=pc, symbols={k: f'{symbols[k]:08X}' for k in
                    ('Reset_Handler', 'main', 'tick', 'snapshot', 'node_init', 'oled_service', 'draw_run') if k in symbols})


def _runtime(name, run, check):
    long = name in LONG
    silent = name in ('div', 'quiet')
    oled, snap = run['oled'], run['snapshotCheck']
    check('时钟持续推进且采集完整', run['clock']['state'] == 'advancing' and not run['interrupted']
          and not run['timedOut'] and not run['error'] and run['source'] == 'wave.vcd')
    phases = run['phases'].values()
    check('各阶段时长和总线计数守恒', all(sum(p[k] for p in phases) == run['clock'][k] for k in ('wallNs', 'simPs'))
          and sum(p['uartFrames'] for p in phases) == sum(n['link']['frames'] for n in run['nodes'].values())
          and sum(p['i2cBytes'] for p in phases) == oled['bytes'] and sum(p['snapshots'] for p in phases) == oled['snapshots'])
    if long:
        check('四阶段均有实测区间', all(run['phases'][k]['simPs'] > 0 for k in ('startup', 'firstScreen', 'idle', 'motion'))
              and not run['phases']['unknown']['intervals'])
    if silent:
        check('无完整节点帧、控制沿、启动标记、PC 或显示', not run['hasOutput'] and not oled['transactions']
              and all(n['controls'] == n['consoleLines'] == n['link']['frames'] == 0 and not n['pc']
                      and not n['consoleErrors'] and not n['frameErrors'] and not n['link']['truncated']
                      for n in run['nodes'].values()))
        tails = [n['consoleTail'] for n in run['nodes'].values()]
        if name == 'div':
            check('除法组全程高阻', run['status'] == 'no-output' and tails == ['', ''] and
                  all(f'{pin}{i}' in run['undriven'] for pin in ('TX', 'CONSOLE', 'CTRL') for i in (1, 2)))
        else:
            check('静默组仅有两个启动残行', run['status'] == 'partial-output' and tails == ['MA', 'SL'])
        return

    check('双端首包及双向 ACK 一致', run['firstFrameConsistent'] and run['linkConsistent'])
    for role, node in run['nodes'].items():
        first, link = node['firstFrame'], node['link']
        count = 452 if long else 56
        check(f'{role} 启动顺序', node['bannerMatches'] and node['pc'] and node['firstControlPs']
              and 0 < node['firstControlPs'] < first['ps'] < first['endPs'] < node['bannerPs'] < node['pcPs']
              and all(e['kind'] == 'incomplete' and e['ps'] == run['signalEndPs'] for e in node['consoleErrors']))
        check(f'{role} 逐周期控制与发帧', node['controls'] == (2260 if long else 279)
              and 0.99 * MS <= node['controlMinPs'] <= node['controlMaxPs'] <= 1.01 * MS
              and 0 < node['txDelayMinPs'] <= node['txDelayMaxPs'] < MS // 10
              and not link['truncated'] and link['frames'] == count and link['ackMatched'] == count - 1)
        if long:
            mode = [0, 2, 3, 4, 5, 4] if role == 'Master' else [0, 2, 4, 5, 4]
        else:
            mode = [0, 2] if role == 'Master' else [0]
        states = dict(mode=mode, clamp=[0, 1] if long else [0], fault=[0], alarm=[0])
        check(f'{role} 节点状态及真实故障位', node['txStates'] == states)
    count = 11 if long else 1
    check('OLED 总线应答与完整快照', not oled['errors'] and oled['firstCompletePs'] and not oled['nack']
          and oled['bytes'] == oled['ack'] and oled['matched'] == oled['snapshots'] == snap['checked'] == count
          and oled['markers'] == ([None, None, 'C#+00001'] + ['M#+00002'] * 8 if long else [None]))
    check('I²C 字节与完整八页次数', oled['bytes'] == dict(base=1160, full=12158, copy=1053, startup=387)[name]
          and oled['fullScreens'] == (11 if name == 'full' else 0))
    check('末次写入边界', (oled['tail'] and oled['tail']['stage'] == 'data' and oled['tail']['bytes'] == 110)
          if name == 'full' else not oled['tail'])
    errors = dict(master=0, slave=0, error=0, grip=0, fault=0, alarm=0)
    if name == 'copy':
        errors.update(grip=11, fault=9, alarm=8)
    check('快照与主从状态分字段核对', snap['mismatches'] == errors and snap['matched'] == (0 if name == 'copy' else count))


def _case(root, name, source):
    from scripts.demo_build import digest

    checks = []

    def check(label, passed):
        if not passed:
            raise ValueError(f'{label} 未通过')
        checks.append(label)

    build = root / 'builds' / name
    folder = root / ('display' if name == 'base' else name)
    spec = _json(build / 'build.json')
    check('变体及基线输入', spec['case'] == name and spec['define'] == DEFINES[name] and spec['source'] == source)
    files = {role + ext: digest(build / (role + ext)) for role in ROLES for ext in ('.hex', '.asm', '-build.log')}
    check('双端 HEX、反汇编、日志摘要', files == spec['files'])
    ticks, clock = _clock(folder, 0.01)
    plan, end = ('display', 2260 * MS) if name in LONG else ('boot', 280 * MS)
    evidence = _binding(folder, plan, files, ticks, end, check)
    run = _review(folder, ticks, clock)
    check('VCD 全部采集通道', run['channels'] == sorted(_json(PLAN.with_name(plan + '.json'))['channels']))
    targets = {role: _target(build, role, run['nodes'][role], check) for role in ROLES}
    _runtime(name, run, check)
    return dict(capture=folder.name, plan=plan, define=spec['define'], files=files, targets=targets,
                evidence=evidence, review=run, checks=checks)


def _cross_check(builds):
    base, copy, full, startup = [builds[k]['review'] for k in ('base', 'copy', 'full', 'startup')]
    delta = {role: startup['nodes'][role]['firstControlPs'] - base['nodes'][role]['firstControlPs'] for role in ROLES}
    tests = {
        '同场景原始输入一致': all(len({b['evidence']['inputSha256'] for b in builds.values() if b['plan'] == plan}) == 1
                                  for plan in ('display', 'boot')),
        '三组长轨迹从机固件相同': len({builds[k]['files']['Slave.hex'] for k in LONG}) == 1,
        '六组主机固件可区分': len({b['files']['Master.hex'] for b in builds.values()}) == len(builds),
        '启动变体双端首控提前 0.5 μs': all(d == -500000 for d in delta.values()),
        '启动变体首屏内容不变': startup['oled']['firstLines'] == base['oled']['firstLines'],
        '三组长轨迹首控和双端首帧一致': all(b['nodes'][role][key] == base['nodes'][role][key]
                         for b in (full, copy) for role in ROLES for key in ('firstControlPs', 'firstFrame')),
        '逐条快照文字和符号清除一致': full['oled']['text'] == base['oled']['text']
                         and all(b['oled']['signChanges'] == 9 and b['oled']['tailClears'] == 2 for b in (base, full)),
        '复制版快照位置及误差与基线一致': all(a[0] == b[0] and a[1] == b[1].removesuffix(' ALARM')
                         for a, b in zip(base['oled']['text'], copy['oled']['text'], strict=True)),
        '局部刷新首屏更早且传输量更小': base['oled']['firstCompletePs'] < full['oled']['firstCompletePs']
                         and base['oled']['bytes'] < full['oled']['bytes'],
    }
    for label, passed in tests.items():
        if not passed:
            raise ValueError(f'构建对照 {label} 未通过')
    return dict(checks=list(tests), startupControlDeltaPs=delta,
                fullMinusBasePs=full['oled']['firstCompletePs'] - base['oled']['firstCompletePs'],
                fullMinusBaseBytes=full['oled']['bytes'] - base['oled']['bytes'],
                copyMismatches=copy['snapshotCheck']['mismatches'])


def audit(root: Path) -> dict:
    """只读复核 build/demo 六组记录。通过表示判据均满足，包括预期反例已复现。"""
    from scripts import demo_build

    source = demo_build.inspect(demo_build.SOURCE)
    builds = {}
    for name in DEFINES:
        try:
            builds[name] = _case(Path(root), name, source)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ValueError(f'{name} 复核失败，{exc}') from exc
    return dict(status='pass', source=source, builds=builds, comparison=_cross_check(builds))


def main(argv=None):
    parser = argparse.ArgumentParser(description='只读复判双轴演示 D03/D04 六组留存记录')
    parser.add_argument('root', type=Path, nargs='?', default=ROOT / 'build/demo')
    parser.add_argument('--json', action='store_true', help='输出含判据、构建和信号证据的 JSON')
    args = parser.parse_args(argv)
    try:
        result = audit(args.root)
    except (OSError, ValueError) as exc:
        print(f'{args.root} 复判失败，{exc}', file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, allow_nan=False, indent=2))
    else:
        for name, case in result['builds'].items():
            r = case['review']
            print(f"{name} ({case['capture']}) {r['status']}，{len(case['checks'])} 项判据通过，"
                  f"I²C {r['oled']['bytes']} 字节，节点一致快照 {r['snapshotCheck']['matched']}/{r['snapshotCheck']['checked']}")
        print(f"构建对照 {len(result['comparison']['checks'])} 项通过，已复现 div、quiet 和 copy 反例")
    return 0


if __name__ == '__main__':
    sys.exit(main())
