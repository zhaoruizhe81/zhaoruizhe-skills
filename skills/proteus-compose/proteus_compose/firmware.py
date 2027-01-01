"""在冷启动的 uCsim 进程中运行一份 AT89C51 HEX，留存离线证据。"""

import platform
import re
import subprocess

from .evidence_io import save, sha
from .program import load_program
from .ucsim import Incomplete, calibrate, identify, ports, require, run


STARTUP = 'FF FE FD FB F7 EF DF BF 7F FF'.split()
SIGNALS = ('port1_value', 'port3_value')


def startup_result(p3, end_us):
    """同一个判定用于主组和恒定固件。末尾不足时不能推测缺失边沿。"""
    if not p3 or p3[0][0] != 0 or end_us < 2500000:
        raise Incomplete('自检观察窗不足')
    prefix = [(t, v) for t, v in p3 if t <= 2500000]
    for i, expected in enumerate(STARTUP):
        if i >= len(prefix):
            return {'status': 'fail', 'index': i, 'expected': expected, 'held': prefix[-1][1],
                    'deadlineUs': prefix[-1][0] + 255000}
        t, value = prefix[i]
        if value != expected:
            return {'status': 'fail', 'index': i, 'expected': expected, 'observed': value, 'atUs': t}
        if i >= 2 and not 245000 <= t - prefix[i-1][0] <= 255000:
            return {'status': 'fail', 'index': i, 'stepUs': t - prefix[i-1][0]}
    if len(prefix) != len(STARTUP):
        return {'status': 'fail', 'extra': prefix[len(STARTUP)]}
    return {'status': 'pass', 'offUs': prefix[-1][0]}


def _rom(log, image):
    rows = re.findall(r'^0x([0-9a-f]{4}) ((?:[0-9a-f]{2} ){16})', log, re.M)
    require([int(addr, 16) for addr, _ in rows] == list(range(0, 4096, 16)), '缺少完整的 4 KiB 程序回读')
    actual = bytes.fromhex(''.join(row for _, row in rows))
    for addr, value in enumerate(actual):
        require(value == image.get(addr, 0xFF), f'程序回读与 HEX 不符，首个偏差在 0x{addr:04X}')
    return sha(actual)


def _verify(data, log, image, starts, deadline, detail, *, boundaries=(), signals=SIGNALS, drive_count=0):
    detail['romSha256'] = _rom(log, image)
    times = data['stopUs']
    start = times[0]
    first = data['pc'][0]
    require(start == 0 and int(first, 16) == 0, 'CPU 未从复位向量冷启动')
    planned = [0, *boundaries, deadline]
    require(len(planned) == len(times), '仿真时间点不完整')
    for i in range(1, len(times)):
        extra = times[i] - times[i-1] - (planned[i] - planned[i-1])
        require(0 <= extra <= 4 and times[i] - planned[i] <= 50,
                f'仿真停止于 {times[i]} µs，要求覆盖 {planned[i]} µs，单步或累计偏差超限')
    for pc in data['pc'][1:]:
        require(int(pc, 16) in starts, f'停止 PC 0x{pc} 不在已检查的代码中')
    stops = re.findall(r'^Stop at 0x([0-9a-f]+): (.+)$', log, re.M)
    require(stops == [(pc, '(104) Breakpoint') for pc in data['pc'][1:]], f'引擎停止原因异常 {stops}')
    counts = re.findall(r'^Inst= (\d+) ', log, re.M)
    require(len(counts) == len(times) and counts[0] == '0' and
            all(int(a) < int(b) for a, b in zip(counts, counts[1:])), '缺少从零开始的执行指令计数')
    readings = ports(log)
    require(len(readings) == len(signals) + drive_count, '缺少驱动或终点端口读数')
    for name, reading in zip(signals, readings[-len(signals):]):
        trace = data['signals'][name]
        require(trace[0] == [0, 'FF'], f'{name} 的复位值异常')
        require(reading.split()[1] == trace[-1][1], f'{name} 波形与终点读数不符')
    detail.update(instructions=int(counts[-1]), stopReason='duration', stopMessage=stops[-1][1],
                  finalExternalPinsLatch=dict(zip(signals, readings[-len(signals):])))


def execute(source, sim, out, *, override=None, duration_ms=6000, check_startup=False):
    """只在新目录执行，返回的报告把输入、引擎、离线功能及原生检查分开。"""
    out.mkdir(parents=True, exist_ok=False)
    checks = dict.fromkeys(('input', 'calibration', 'offlineExecution', 'offlineInput',
                            'offlineFunction', 'execution', 'function'), 'untested')
    report = {'schemaVersion': 1, 'platform': platform.system(), 'checks': checks,
              'model': {'device': 'AT89C51', 'clockHz': 12000000, 'clocksPerCycle': 12,
                        'cycleUs': 1, 'externalInput': 'released', 'signals': list(SIGNALS)},
              'requestedMs': duration_ms, 'checkStartup': check_startup}
    stage = 'input'
    try:
        if type(duration_ms) is not int or duration_ms <= 0:
            raise ValueError('仿真时长须为正整数毫秒')
        binary, image, starts = load_program(source, override, out, report)
        checks['input'] = 'pass'
        stage = 'engine'
        sim = sim.resolve()
        report['engine'] = identify(sim)
        stage = 'calibration'
        report['calibration'] = calibrate(sim, out, observer_tests=False)
        checks['calibration'] = 'pass'
        stage = 'offlineExecution'
        report['run'] = detail = {}
        commands = ['set error memory on', 'state', 'dump /h rom 0 0xfff 16',
                    f'step {duration_ms} ms', 'state', 'info hw port[1]', 'info hw port[3]']
        data, log = run(sim, out, 'run', binary, commands, SIGNALS, details=detail)
        _verify(data, log, image, starts, duration_ms * 1000, detail)
        detail['vcdSha256'] = sha((out / 'run' / 'pins.vcd').read_bytes())
        checks['offlineExecution'] = 'pass'
        if check_startup:
            stage = 'offlineFunction'
            result = startup_result(data['signals']['port3_value'], data['stopUs'][-1])
            report['startup'] = result
            checks['offlineFunction'] = result['status']
            if result['status'] == 'fail':
                raise ValueError(f'P3 上电自检未通过 {result}')
        status, code = 'pass', 0
    except ValueError as exc:
        report.update(stage=stage, reason=str(exc))
        if stage in ('input', 'offlineFunction'):
            checks[stage] = 'fail'
            status, code = 'fail', 1
        else:
            status, code = 'untested', 3
    except OSError as exc:
        report.update(stage=stage, reason=str(exc))
        status, code = 'untested', 2
    except (Incomplete, subprocess.SubprocessError) as exc:
        report.update(stage=stage, reason=str(exc))
        status, code = 'untested', 3
    report.update(status=status, exitCode=code)
    save(out / 'firmware.report.json', report)
    return report
