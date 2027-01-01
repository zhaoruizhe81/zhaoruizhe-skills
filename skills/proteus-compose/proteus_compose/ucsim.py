"""uCsim 0.9.12 的外部进程、校准及引脚采集。仅接受由本程序生成的命令。"""

import re
import subprocess
import time

from .evidence_io import save, sha
from .calibration import make_hex
from .engine import Incomplete, require


ARGS = ['-q', '-R', '1', '-t', 'C51', '-X', '12000000', 'input.hex']
STDIN = b'exec "run.sim"\nquit\n'
MAX_WAVE = 16 * 1024 * 1024


def expect(actual, expected, label):
    if actual != expected:
        raise ValueError(f'{label}，期望 {expected}，实测 {actual}')


def identify(sim):
    version = subprocess.run([sim, '-v'], capture_output=True, timeout=5)
    require(version.returncode == 0 and (version.stdout + version.stderr).strip().endswith(b': 0.9.12'),
            '需要 uCsim 0.9.12')
    return {'path': str(sim), 'version': '0.9.12', 'sha256': sha(sim.read_bytes()),
            'args': ARGS, 'stdin': STDIN.decode('ascii'), 'cpu': '51 CMOS'}


def parse_vcd(text, end_us, signals):
    """仅解析本实验使用的 uCsim 向量格式。以整数机器周期消除浮点时钟尾差。"""
    require('$timescale 1ps $end' in text and '$enddefinitions $end' in text, '波形头或时基有误')
    fields = re.findall(r'^\$var wire 32 (\S+) (\w+) \$end$', text, re.M)
    names = dict(fields)
    require(len(names) == len(fields) and sorted(names.values()) == sorted(signals), '波形信号缺失或重复')
    traces = {name: [] for name in signals}
    body = text.split('$enddefinitions $end', 1)[1].strip()
    initial = re.match(r'#0\n\$dumpvars\n((?:b[01]{32} \S+\n)+)\$end\n', body)
    require(initial and sorted(row.split()[1] for row in initial[1].splitlines()) == sorted(names),
            '复位信号不完整')
    stamp = last_ps = None
    has_value = False
    for line in body.splitlines():
        if line in ('', '$dumpvars', '$end'):
            continue
        if re.fullmatch(r'#\d+', line):
            require(stamp is None or has_value, 'VCD 时间戳后缺少电平记录')
            has_value = False
            ps = int(line[1:])
            us = (ps + 500000) // 1000000
            require(abs(ps - us * 1000000) < 10000 and (last_ps is None or ps >= last_ps), '波形时钟异常')
            stamp, last_ps = us, ps
            continue
        match = re.fullmatch(r'b([01]{32}) (\S+)', line)
        require(match and match[2] in names and stamp is not None, f'未知电平或非法记录 {line!r}')
        has_value = True
        name = names[match[2]]
        trace = traces[name]
        word = int(match[1], 2)
        # sample 的高 24 位是读次数，每次都必须递增，即使 ACC 和上次相同。
        if name == 'sample':
            require(word >> 8 == len(trace), 'CPU 采样计数不连续')
            trace.append([stamp, f'{word & 255:02X}'])
            continue
        require(word <= 255, '端口电平超出八位范围')
        value = f'{word:02X}'
        if not trace or value != trace[-1][1]:
            trace.append([stamp, value])
    require(stamp == end_us and not has_value, 'VCD 终点与 CPU 时钟不一致')
    require(all(t and t[0][0] == 0 for t in traces.values()), '缺少复位初值')
    return traces


def _execute(sim, directory, timeout):
    # 主机时间和输出大小只用于中止失控的进程，仿真时间取自 CPU 计数器。
    wave = directory / 'pins.vcd'
    deadline = time.monotonic() + timeout
    with (directory / 'console.log').open('wb') as log, subprocess.Popen(
        [sim, *ARGS], cwd=directory, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT
    ) as proc:
        try:
            proc.stdin.write(STDIN)
            proc.stdin.close()
            while True:
                if wave.exists() and wave.stat().st_size > MAX_WAVE:
                    raise Incomplete('波形超过 16 MiB，请缩短仿真时间')
                left = deadline - time.monotonic()
                if left <= 0:
                    raise Incomplete(f'引擎超过主机时限 {timeout} s')
                try:
                    return proc.wait(timeout=min(left, 0.05))
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def script_bytes(commands, signals, setup):
    lines = ['conf', *setup]
    if signals:
        lines.append('set hw vcd[0] output "pins.vcd"')
        lines.extend(f'set hw vcd[0] add {s}' for s in signals)
        lines.append('set hw vcd[0] start')
    lines.extend(commands)
    if signals:
        lines.append('set hw vcd[0] stop')
    return ('\n'.join(lines + ['quit', ''])).encode('ascii')


def run(sim, out, name, firmware, commands, signals=(), *, timeout=30, details=None, setup=()):
    directory = out / name
    directory.mkdir()
    (directory / 'input.hex').write_bytes(firmware)
    (directory / 'run.sim').write_bytes(script_bytes(commands, signals, setup))
    code = _execute(sim, directory, timeout)
    data, output = decode_run(directory, name, code, firmware, commands, signals, details)
    save(directory / 'observed.json', data)
    return data, output


def decode_run(directory, name, code, firmware, commands, signals, details=None):
    if details is not None:
        details['processExitCode'] = code
    output = (directory / 'console.log').read_text('ascii', errors='replace')
    require(code == 0 and 'Type of microcontroller: 51 CMOS' in output,
            f'{name} 启动异常，退出码 {code}')
    # 固件的字面量也可能含有 Error:，ROM 转储的 ASCII 栏不参与错误识别。
    messages = re.sub(r'^0x[0-9a-f]{4} (?:[0-9a-f]{2} ){16}.*$', '', output, flags=re.M)
    require(not re.search('Parser error|Invalid argument|Unknown command|Error:', messages, re.I),
            f'{name} 引擎命令报错，检查 console.log')
    clocks = [int(n) for n in re.findall(r'Total time since last reset=.*?\((\d+) clks\)', output)]
    pcs = re.findall(r'CPU state= OK PC= 0x([0-9a-f]+) frequency= 12000000 HZ', output)
    require(len(clocks) == len(pcs) == commands.count('state') and all(n % 12 == 0 for n in clocks),
            f'{name} CPU 状态或周期数缺失')
    times = [n // 12 for n in clocks]
    data = {'exitCode': code, 'pc': pcs, 'stopUs': times, 'hexSha256': sha(firmware)}
    if details is not None:
        details.update(stopUs=times, pc=pcs, clocks=clocks)
    if signals:
        path = directory / 'pins.vcd'
        require(path.is_file(), f'{name} 缺少 VCD 文件')
        require(path.stat().st_size <= MAX_WAVE, '波形超过 16 MiB，请缩短仿真时间')
        try:
            data['signals'] = parse_vcd(path.read_text('ascii'), times[-1], signals)
        except UnicodeDecodeError:
            raise Incomplete('波形包含非法字符') from None
    return data, output


def ram(log):
    match = re.search(r'^0x30 ((?:[0-9a-f]{2} ){3})', log, re.M)
    require(match, '未读出 RAM 30h–32h')
    return match[1].strip().upper()


def ports(log):
    # 十六进制后的单字符是 ASCII 预览，0x77 等可打印值会显示为 w。
    rows = re.findall(r'^0x0([123]) 000000([0-9a-f]{2}) [ -~] (Outside value of port pins|Value of the port|Value of output register) ', log, re.M)
    order = [('1', 'Outside value of port pins'), ('2', 'Value of the port'), ('3', 'Value of output register')]
    require(rows and len(rows) % 3 == 0 and all((n, label) == order[i % 3]
            for i, (n, _, label) in enumerate(rows)), '端口配置记录不全')
    return [' '.join(v for _, v, _ in rows[i:i+3]).upper() for i in range(0, len(rows), 3)]


def calibrate(sim, out, *, observer_tests=True):
    firmware = make_hex().encode('ascii')
    cmds = ['set hw port[1] 0xfe', 'step 5 ms', 'state', 'info hw port[1]', 'set hw port[1] 0xff',
            'step 7 ms', 'state', 'info hw port[1]', 'di 0x30 0x32', 'info hw timer[0]']
    data, log = run(sim, out, 'calibration', firmware, cmds, ('port1_value', 'port2_value', 'port3_value'))
    expect(data['stopUs'][0], 5000, '释放时刻')
    require(12000 <= data['stopUs'][-1] <= 12002, '校准未覆盖 12 ms')
    expect(ram(log), 'FE FD A5', '读引脚及完成标志')
    expect(ports(log), ['FE FC FD', 'FF FD FD'], '外部驱动、引脚和锁存器')
    require('16 bit timer OFF irq=1' in log, '未观察到 Timer 0 溢出停表')
    traces = data['signals']
    expect(traces['port1_value'], [[0, 'FF'], [0, 'FE'], [3, 'FC'], [5000, 'FD']], 'P1 读改写')
    p2, p3 = traces['port2_value'], traces['port3_value']
    expect([v for _, v in p2], ['FF', 'FE', 'FF'], 'Timer 0 标记')
    width = p2[2][0] - p2[1][0]
    if width not in (10004, 10006):
        raise ValueError(f'Timer 0 标记宽度异常 {width} µs')
    expect([v for _, v in p3], ['FF', 'FE', 'FF'], 'P3 重复写不计边沿')
    expect(p3[2][0] - p3[1][0], 10, 'P3 脉宽 µs')

    # 单独复跑，以取指断点读取 MOV 结果，以写断点数出三次写入。
    probe = ['set hw port[1] 0xfe', 'tbreak 0x3', 'break sfr w 0xb0', 'step 1 ms', 'state',
             'di 0x30 0x32'] + ['step 1 ms', 'state'] * 3 + ['step 4985 us', 'state',
             'set hw port[1] 0xff', 'step 7 ms', 'state', 'di 0x30 0x32']
    audit, raw = run(sim, out, 'write-audit', firmware, probe)
    expect(audit['stopUs'][:5], [2, 5, 10, 15, 5000], '指令结束时刻 µs')
    expect(raw.count("Event `write' at sfr[0xb0]"), 3, 'P3 写入次数')
    require(ram(raw).startswith('FE ') and '0x30 fe fd a5 ' in raw, '独立读值不符')
    expect(audit['stopUs'][-1], data['stopUs'][-1], '独立校准结束时刻')
    offsets = [t - stop for (t, _), stop in zip(p3[1:], (5, 15))]
    require(max(map(abs, offsets)) <= 1, '边沿与写指令结束时刻偏差超限')

    # 两种有副作用的观测方式仅在独立进程重现，永不用于判定受测固件。
    risky = {}
    result = {'timerMarkerUs': width, 'p3WidthUs': p3[2][0] - p3[1][0], 'p3WriteUs': audit['stopUs'][1:4],
              'writeOffsetUs': offsets, 'p1ExternalPinsLatch': ports(log), 'ram': ram(log)}
    if not observer_tests:
        return result
    for name, lines in [('watch-sfr', ['set hw vcd[0] output "sfr.vcd"', 'set hw vcd[0] add P1',
                                         'set hw vcd[0] start']), ('break-read', ['break sfr r 0x90'])]:
        probe = lines + ['set hw port[1] 0xfe', 'step 1 ms', 'state', 'di 0x30 0x32']
        if name == 'watch-sfr':
            probe.append('set hw vcd[0] stop')
        _, observed = run(sim, out, name, firmware, probe)
        risky[name] = ram(observed)[:2]
    return dict(result, unsafeProbeFirstRead=risky)
