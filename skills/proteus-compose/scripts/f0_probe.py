"""四键八灯 F0 选型实验。只接受已核对指令地址的两份 HEX 和 uCsim 0.9.12。"""

import argparse
import platform
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proteus_compose.ucsim import (Incomplete, calibrate, expect, identify, parse_vcd, ports,
                                   require, run, save, sha)
from proteus_compose.firmware import STARTUP, startup_result

FIRMWARE = ROOT / 'examples' / 'e1_key' / 'firmware'
KNOWN = {
    'e1_key': '7e5a5f8503dbabba51d8bbb5deeed69feb1f84002780c846f573327989169721',
    'constant': '04b366a1d2d0185d78d51aa01f2ef759192576da6e19b4c1ece1455e740386d6',
}
REVERSE = '7F BF DF EF F7 FB FD FE 7F BF DF EF'.split()
PRESS = ['step 3000 ms', 'state', 'set hw port[1] 0xfd', 'info hw port[1]']
RELEASE = ['step 100 ms', 'state', 'set hw port[1] 0xff', 'info hw port[1]']


def cpu_reads(sim, out, firmware, edges):
    # 主固件 0011h 是 MOV A,P1。只在下一条指令取指时观察 ACC。
    # 按下和释放分两次冷启动复现，断点停顿不参与主波形的输入调度。
    samples = []
    for name, setup, count, value in [('press', PRESS, 2, 'FD'), ('release', PRESS + RELEASE, 1, 'FF')]:
        data, log = run(sim, out, 'read-' + name, firmware,
                        setup + ['tbreak 0x13', 'step 20 ms', 'state'] * count)
        expect(data['pc'][-count:], ['000013'] * count, 'MOV A,P1 后的断点')
        expect(data['stopUs'][:-count], edges[:len(data['stopUs']) - count], '重放输入时间')
        acc = re.findall(r'ACC= 0x([0-9a-f]{2})', log)
        require(len(acc) == len(data['pc']), '缺少 ACC 读值')
        for us, code in zip(data['stopUs'][-count:], acc[-count:]):
            expect(code.upper(), value, 'CPU 对 P1 的读值')
            samples.append([us, code.upper()])
    return samples


def check_case(name, data):
    end = data['stopUs'][-1]
    require(6000000 <= end <= 6001000, '未按计划覆盖 6 秒')
    p1, p3 = (data['signals'][s] for s in ('port1_value', 'port3_value'))
    startup = startup_result(p3, end)
    result = {'startup': startup, 'endUs': end}
    if name == 'constant':
        expect(startup.get('status'), 'fail', '恒定固件应被自检识别')
        expect(startup.get('index'), 2, '首个缺失的自检值应为 FD')
        expect([v for _, v in p3], ['FF', 'FE'], '恒定输出')
    else:
        expect(startup['status'], 'pass', f'自检 {startup}')
    if name != 'k2':
        expect(p1, [[0, 'FF']], '无按键输入')
        if name == 'idle':
            expect(len(p3), len(STARTUP), '空闲时禁止重新启动')
        # 原生样点来自 build/README.md，只比对各自四个离散时刻。
        times, values = (([0, 200000, 400000, 600000], ['FF', 'FE', 'FE', 'FE']) if name == 'constant'
                         else ([0, 200000, 450000, 650000], ['FF', 'FE', 'FD', 'FB']))
        samples = [next(v for t, v in reversed(p3) if t <= when) for when in times]
        expect(samples, values, '与 Proteus 上电样点对照')
        result['nativeSamples'] = list(zip(times, samples))
        return result

    require([v for _, v in p1] == ['FF', 'FD', 'FF'], 'K2 输入未证实')
    edges = [t for t, _ in p1[1:]]
    require(edges == data['stopUs'][:2], 'K2 引脚与操作时刻不符')
    errors = [t - req for t, req in zip(edges, (3000000, 3100000))]
    require(all(0 <= err <= 1000 for err in errors), '按键调度误差超限')
    series = p3[len(STARTUP):]
    expect([v for _, v in series], REVERSE, 'K2 反向流水与回绕')
    delay = series[0][0] - edges[0]
    if not 0 <= delay <= 30000:
        raise ValueError(f'K2 首响应越界 {delay} µs')
    steps = [b[0] - a[0] for a, b in zip(series, series[1:])]
    if not all(245000 <= dt <= 255000 for dt in steps):
        raise ValueError(f'K2 步间隔异常 {steps} µs')
    result.update(pressReleaseUs=edges, scheduleErrorUs=errors, firstResponseUs=delay,
                  stepRangeUs=[min(steps), max(steps)], cycleUs=series[8][0] - series[0][0],
                  sequence=[v for _, v in series])
    return result


def probe(sim, out, report):
    report['engine'] = identify(sim)
    binaries = {name: (FIRMWARE / f'{name}.hex').read_bytes() for name in KNOWN}
    for name, binary in binaries.items():
        require(sha(binary) == KNOWN[name], f'{name}.hex 已变化，需重核指令地址和基准')
    report['calibration'] = calibrate(sim, out)
    for name in ('idle', 'constant', 'k2'):
        firmware = binaries['constant' if name == 'constant' else 'e1_key']
        commands = PRESS + RELEASE + ['step 2900 ms'] if name == 'k2' else ['step 6000 ms']
        data, log = run(sim, out, name, firmware, commands + ['state'], ('port1_value', 'port3_value'))
        report[name] = check_case(name, data)
        if name == 'k2':
            expect(ports(log), ['FD FD FF', 'FF FF FF'], 'K2 外部驱动、引脚和锁存器')
            result = report[name]
            reads = cpu_reads(sim, out, firmware, result['pressReleaseUs'])
            first = result['pressReleaseUs'][0] + result['firstResponseUs']
            require(reads[0][0] < reads[1][0] <= first < result['pressReleaseUs'][1] < reads[2][0],
                    'P1 读取与 P3 响应顺序不符')
            result.update(cpuReadsUs=reads, p1ExternalPinsLatch=ports(log))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sim', required=True, type=Path, help='uCsim 0.9.12 的 8051 可执行文件')
    parser.add_argument('-o', '--out', required=True, type=Path, help='只写入新目录')
    args = parser.parse_args(argv)
    try:
        args.out.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        parser.error(str(exc))
    report = {'platform': platform.system(), 'arch': platform.machine(), 'python': platform.python_version(),
              'scriptSha256': sha(Path(__file__).read_bytes())}
    try:
        probe(args.sim.resolve(), args.out, report)
        status, code = 'pass', 0
    except (OSError, subprocess.SubprocessError, Incomplete) as exc:
        status, code, report['reason'] = 'untested', 3, str(exc)
    except ValueError as exc:
        status, code, report['reason'] = 'fail', 1, str(exc)
    report.update(status=status, exitCode=code)
    save(args.out / 'f0.report.json', report)
    print(status, args.out / 'f0.report.json', report.get('reason', ''))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
