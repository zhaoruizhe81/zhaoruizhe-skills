"""从七次关节实验的数字采样核对 24C02B 保存、锁定及重启。时间单位为 ps。"""

from pathlib import Path
import re

from .joint_display import review_display
from .motion import _at, _between, _binary, _brake, _held, _lines, _query, quadrature, uart
from .serial_memory import review_memory


_MS = 10**9
_FONT = Path(__file__).resolve().parents[1] / 'build/stm32f401/joint-servo/src/font.h'
_SEEDS = ('a507fe6401005aa6', 'a508015900005a32')  # 序号 8 的正确 CRC 为 33
_BANNER = 'JOINT 9600  Q C R / ANGLE'
_COLD = 'NO VALID FRAME  SEEK HOME K1'
_RESTORED = 'CRC OK  RESTORED'
_STATUS = re.compile(r'(RUN|LOCK|HOME|FAULT) POS (-?\d+) TURN (-?\d+) DEG (\d+) '
                     r'SET (-?\d+) PWM (-?\d+) ADC (\d+)')
_COMMANDS = {
    'wp': ('Q', 'C'), 'stop': ('Q',), 'bad': ('Q',),
    'save': ('-365\r', 'Q', '450\r', 'Q'), 'cycle': ('-90\r', 'Q', 'Q'),
    'restart': ('Q', '90\r', 'Q'), 'reopen': ('Q', '90\r', 'Q'),
}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _requests(rows, commands):
    frames = uart(rows)
    _require(bytes(b for _, b in frames) == ''.join(commands).encode('ascii'), 'RX 命令或顺序不符')
    result = []
    i = 0
    for command in commands:
        start = frames[i][0]
        i += len(command)
        ready = frames[i - 1][0] + 19 * 10**12 // (2 * 9600)
        result.append(dict(command=command.rstrip('\r'), startPs=start, readyPs=ready))
    return result


def _dialogue(r, expected):
    tx = r['tx']
    _require(len(tx) == len(expected) + 2, 'TX 应答数不符')
    for row, text in zip(tx[2:], expected):
        if text is None:
            _require(_STATUS.fullmatch(row['text']), f"TX 缺少状态行 {row['text']!r}")
        else:
            _require(row['text'] == text, f'TX 缺少 {text}')


def _status(r, index, ready, state, target, position=None):
    row = r['tx'][index]
    t = row['startPs']
    match = _STATUS.fullmatch(row['text'])
    _require(match and ready <= t and match[1] == state, f'TX {state} 状态或应答时序错误 @ {t} ps')
    pos, turns, deg, goal, pwm, adc = map(int, match.groups()[1:])
    _require(goal == target and (turns, deg) == divmod(pos, 360), 'TX SET、圈数或余角不符')
    _require(0 <= adc <= 4095 and abs(pwm) <= 950, 'TX ADC 或 PWM 越界')
    _require(state == 'LOCK' or adc >= 2300, 'TX 非锁定状态的 ADC 低于预警阈值')
    if position is not None:
        row['query'] = _query(match, ready, t, position)
    else:
        row['query'] = dict(pos=pos, target=goal, pwm=pwm, adc=adc, state=state)
    return row['query']


def _wp(r, signals):
    _dialogue(r, ['HOME WRITE FAIL', None, 'WRITE FAIL'])
    writes = r['writes']
    _require(len(writes) == 2 and writes[0]['position'] == 0 and writes[1]['clear'],
             'WP 缺少回零及清除两次写入')
    for w in writes:
        _require(w['changedRequest'] and w['unchanged'] and not w['verified'] and w['readback']['empty'],
                 'WP 写入后未读回原空页')
    tx, rx = r['tx'], r['rx']
    _require(r['homePs'] < writes[0]['startPs'] < r['releasePs'] and
             writes[0]['endPs'] < tx[2]['startPs'] < rx[0]['startPs'] and
             tx[3]['startPs'] < rx[1]['startPs'] < rx[1]['readyPs'] < writes[1]['startPs'] and
             writes[1]['endPs'] < tx[4]['startPs'], 'WP 回读与 TX 失败提示时序错误')
    _status(r, 3, rx[0]['readyPs'], 'RUN', 0)
    _require(writes[0]['endPs'] < r['alarmPs'] < rx[0]['startPs'], 'WP 告警时序不符')
    display = review_display(signals, _FONT)
    pages = [p for p in display['rows'] if p['page'] == 4]
    _require(display['checks']['protocol'] and pages and
             all(p['valid'] and p['text'] == 'EE FAIL REC 0' and p['startPs'] > writes[0]['endPs']
                 for p in pages), 'OLED 缺少 EE FAIL REC 0 总线证据')
    r['errorPage'] = pages[0]


def _braked(pins, start, end):
    _require(all(_held(pins[n], level, start, end) for n, level in [('FWD', 0), ('REV', 0), ('PWM', 1)]),
             '未保持桥双低及 PWM 高使能制动')


def _seek(pins, start, end):
    pulses = sum(v and _at(pins['REV'], t) and not _at(pins['FWD'], t)
                 for t, v in _between(pins['PWM'], start, end))
    _require(pulses >= 2, '寻零缺少反向驱动及 PWM 脉冲')
    return pulses


def _periodic(r, position, writes, last, until):
    # 逐个 500 ms 检查点对照 AB，连同变化不超过 5° 时未写入的窗口一起核验。
    remaining = iter(writes)
    write = next(remaining, None)
    checks = []
    for at in range(500 * _MS, until, 500 * _MS):
        # 主循环可能正忙于一行约 4.8 ms 的 OLED 传输，另容许一个 SysTick。
        due = write is not None and -_MS <= write['startPs'] - at <= 6 * _MS
        sampled = write['startPs'] if due else at
        x = _at(position, sampled)
        checks.append(dict(atPs=at, position=x, previous=last, written=due))
        _require(due == (abs(x - last) > 5), f'{at} ps 定时保存与 AB 变化阈值不符')
        if due:
            _require(write['position'] == x, f'{at} ps 定时写入与 AB 位置不符')
            last = x
            write = next(remaining, None)
    _require(write is None, '存在与 500 ms 检查点不符的定时写入')
    r['periodic'] = checks


def _save(name, r, pins, position):
    full = name == 'save'
    target, low, release = (-365, 2600, 2760) if full else (-90, 925, 1050)
    low *= _MS
    release *= _MS
    _dialogue(r, ['HOME ZERO SAVED', None, None, 'LOW VOLT SAVED', None] +
              (['INTERLOCK', None] if full else [None]))
    tx, rx, writes = r['tx'], r['rx'], r['writes']
    _require(len(writes) >= 3 and not any(w['clear'] for w in writes), '缺少回零、定时或紧急保存')
    first, emergency = writes[0], writes[-1]
    _require(first['position'] == 0 and r['zeroPs'] <= first['startPs'] < r['releasePs'] and
             first['endPs'] < tx[2]['startPs'] < rx[0]['startPs'], '回零写入或 UART 确认时序不符')
    _periodic(r, position, writes[1:-1], 0, low)
    _status(r, 3, rx[0]['readyPs'], 'RUN', target, position)
    before = _status(r, 4, rx[1]['readyPs'], 'RUN', target, position)
    _require(tx[3]['startPs'] < rx[1]['startPs'] and tx[4]['startPs'] < low and before['adc'] >= 2300,
             '低压前 RX/TX 或 ADC 异常')
    _require(low <= emergency['startPs'] < emergency['endPs'] < tx[5]['startPs'] < release,
             '紧急保存不在模拟低压窗口内或确认早于回读')
    saved = emergency['position']
    _require(saved == _at(position, emergency['startPs']), '紧急保存与 AB 位置不符')
    locked = _status(r, 6, tx[5]['startPs'], 'LOCK', target, position)
    recovered = _status(r, -1, rx[-1]['readyPs'], 'LOCK', target, position)
    _require(tx[6]['startPs'] < release < rx[2]['startPs'] and locked['adc'] < 2300 <= recovered['adc']
             and not locked['pwm'] and not recovered['pwm'], 'ADC 降低及恢复后锁定状态不符')
    _require(emergency['endPs'] < r['alarmPs'] < rx[2]['startPs'], '低压告警时序异常')
    _braked(pins, emergency['startPs'], r['lastEdgePs'])
    if full:
        _require(rx[2]['readyPs'] <= tx[7]['startPs'] < rx[3]['startPs'], '再给定未触发 INTERLOCK')
        _require(abs(saved - target) <= 1 and before['pos'] == saved == locked['pos'] == recovered['pos']
                 and before['pwm'] == 0, '保存位置或锁定期间稳态不符')
    else:
        brake = _between(pins['REV'], low, emergency['startPs'])
        _require(_at(pins['REV'], low) and len(brake) == 1 and not brake[0][1]
                 and brake[0][0] <= low + 2 * _MS, '运动中模拟低压后未在保存前制动')
        r['brakePs'] = brake[0][0]
    r['emergency'] = dict(position=saved, adcBefore=before['adc'], adcLow=locked['adc'],
                          adcRecovered=recovered['adc'], locked=True, blockedCommand=True if full else None,
                          finalQueryPosition=recovered['pos'], lastAbPosition=position[-1][1],
                          plannedLowPs=low, plannedReleasePs=release, startPs=emergency['startPs'])


def _resume(name, r, pins, position):
    boot, rx, tx = r['boot'], r['rx'], r['tx']
    _dialogue(r, [None, None if boot['restored'] else 'INTERLOCK', None])
    _require(tx[2]['startPs'] < rx[1]['startPs'] < rx[1]['readyPs'] <= tx[3]['startPs']
             < rx[2]['startPs'], '恢复试验的给定与查询时序不符')
    if not boot['restored']:
        _require(all(p['empty'] for p in boot['slots']) and not r['writes'], '重开后出现非空无效页或意外保存')
        start = _status(r, 2, rx[0]['readyPs'], 'HOME', 0, position)
        end = _status(r, 4, rx[2]['readyPs'], 'HOME', 0, position)
        _require(end['pos'] < start['pos'] < 0 and start['pwm'] == end['pwm'] == -360 and
                 _held(pins['REV'], 1, start['txPs'], end['txPs']) and
                 _held(pins['FWD'], 0, start['txPs'], end['txPs']), '空槽重开后未持续寻零')
        r['seekPulses'] = _seek(pins, start['txPs'], end['txPs'])
        return
    saved = boot['position']
    start = _status(r, 2, rx[0]['readyPs'], 'RUN', saved, position)
    _braked(pins, boot['endPs'], rx[1]['readyPs'])
    command = _status(r, 3, rx[1]['readyPs'], 'RUN', 90, position)
    end = _status(r, 4, rx[2]['readyPs'], 'RUN', 90, position)
    _require(start['pos'] == command['pos'] == saved and not start['pwm'], '恢复位置或目标不符')
    pulses = sum(bit and _at(pins['FWD'], t) and not _at(pins['REV'], t)
                 for t, bit in _between(pins['PWM'], rx[1]['readyPs'], end['txPs']))
    if name == 'restart':
        _require(pulses >= 2 and saved < 0 < end['pos'], '恢复后缺少正向 PWM 及 AB 跨零运动')
    _periodic(r, position, r['writes'], saved, end['txPs'])
    r['motion'] = dict(target=90, position=end['pos'], pwm=end['pwm'], forwardPulses=pulses,
                       displacement=end['pos'] - saved, settled='untested')


def _review_case(name, signals):
    wp = name == 'wp'
    pins = ('HOME', 'ALARM') if wp else ('HOME', 'ALARM', 'FWD', 'REV', 'PWM')
    for channel in (*pins, 'TX', 'RX', 'SCL', 'SDA', *(['OSCL', 'OSDA'] if wp else ['A', 'B'])):
        _require(signals.get(channel), f'缺少 {channel} 通道')
    pins = {n: _binary(signals[n], n) for n in pins}
    memory = review_memory(signals, seeds=_SEEDS if name == 'bad' else ())
    errors = memory['errors']
    if wp:
        _require(len(errors) == 2 and all(e.endswith('写后回读不符') for e in errors),
                 f'WP 应有且仅有两次回读不符，实测 {errors}')
    else:
        _require(not errors, '，'.join(errors))
    _require(len(memory['boots']) == 1, '应有一次双槽启动读取')
    boot = memory['boots'][0]
    tx = [dict(startPs=t, text=text) for t, text in _lines(signals['TX'])]
    rx = _requests(signals['RX'], _COMMANDS[name])
    r = dict(boot=boot, startupStop=memory['startupStop'], writes=memory['writes'], tx=tx, rx=rx,
             lastEdgePs=max(rows[-1][0] for rows in signals.values() if rows))
    _require(len(tx) >= 2 and tx[0]['text'] == _BANNER and tx[0]['startPs'] < boot['startPs'] and
             boot['endPs'] < tx[1]['startPs'] < rx[0]['startPs'], '启动读取与串口时序错误')
    _require(tx[1]['text'] == (_RESTORED if boot['restored'] else _COLD), '双槽选择与 TX 启动状态不符')
    if name not in ('restart', 'reopen', 'bad'):
        _require(all(p['empty'] for p in boot['slots']), '冷启动应读出两个空槽')
    for w in memory.get('seeds', []) + r['writes']:
        _require(w['readyPs'] - w['stopPs'] < 13 * _MS, 'ACK 轮询超时')
        if not wp:
            _require(len(w['polls']) > 1 and w['verified'], '未观察到忙 NACK、就绪 ACK 和一致回读')
    alarm = pins['ALARM']
    _require([v for _, v in alarm] == ([0, 1] if name in ('wp', 'save', 'cycle') else [0]),
             'ALARM 告警电平或锁存错误')
    if len(alarm) == 2:
        r['alarmPs'] = alarm[1][0]
    home = pins['HOME']
    if name in ('wp', 'save', 'cycle'):
        _require([v for _, v in home] == [1, 0, 1] and tx[1]['startPs'] < home[1][0], 'HOME 按键时序错误')
        r.update(homePs=home[1][0], releasePs=home[2][0])
    else:
        _require([v for _, v in home] == [1], '非寻零场景出现 HOME 按下')
    if wp:
        _wp(r, signals)
        return r
    raw = quadrature(signals['A'], signals['B'])
    position = [(t, x + (boot['position'] or 0)) for t, x in raw]
    if name in ('save', 'cycle'):
        r['seekPulses'] = _seek(pins, boot['endPs'], r['homePs'])
        zero = _brake(pins, 'HOME', r['homePs'], 'REV')
        r.update(zeroPs=zero, zeroRaw=_at(raw, zero))
        position = [(t, x - r['zeroRaw']) for t, x in raw]
        _save(name, r, pins, position)
    elif name == 'bad':
        _dialogue(r, [None])
        r['seeds'] = memory['seeds']
        _require(r['seeds'][-1]['endPs'] < tx[0]['startPs'] and boot['fallback'] and boot['slot'] == 0
                 and boot['badSlots'] == [1] and boot['slots'][1]['faults'] == ['crc'] and not r['writes'],
                 'CRC 坏新槽未回退旧槽')
        q = _status(r, 2, rx[0]['readyPs'], 'RUN', -364, position)
        _require(q['pos'] == -364 and q['pwm'] == 0 and len(raw) == 1, '坏槽恢复后位置错误')
        _braked(pins, boot['endPs'], r['lastEdgePs'])
    elif name == 'stop':
        _dialogue(r, [None])
        q = _status(r, 2, rx[0]['readyPs'], 'HOME', 0, position)
        r['seekPulses'] = _seek(pins, boot['endPs'], q['txPs'])
        _require(not r['writes'] and q['pwm'] == -360 and q['pos'] < 0 and _at(pins['REV'], q['txPs']),
                 '冷启动未反向寻零')
        _require(r['startupStop']['status'] == 'pass', '分步释放 STOP 建立时间不足')
    else:
        _resume(name, r, pins, position)
    return r


def _final_pages(case):
    pages = [s['raw'] for s in case['boot']['slots']]
    for write in case['writes']:
        pages[write['slot']] = write['readback']['raw']
    return pages


def review_cases(cases) -> dict:
    """复判七组实采。只据总线、引脚和串口作结论，工程身份、WP 接线及会话边界另核。"""
    results = {}
    for name in _COMMANDS:
        _require(cases.get(name), f'缺少 {name} 采集')
        try:
            results[name] = _review_case(name, cases[name])
        except ValueError as exc:
            raise ValueError(f'{name} {exc}') from exc
    original = results['save']['startupStop']
    separated = results['stop']['startupStop']
    _require(original['setupPs'] == 0 and original['status'] == 'fail', '原版缺少两线同升 STOP 对照')
    cycle, restart, reopen = (results[k] for k in ('cycle', 'restart', 'reopen'))
    _require(restart['boot']['restored'] and [s['raw'] for s in restart['boot']['slots']] == _final_pages(cycle),
             'restart 读取两槽与 cycle 保存结果不符')
    saved = cycle['emergency']['position']
    _require(saved == restart['boot']['position'], 'restart 未恢复紧急保存的记录')
    retained = reopen['boot']['restored']
    if retained:
        _require([s['raw'] for s in reopen['boot']['slots']] == _final_pages(restart),
                 'reopen 恢复的两槽与上次会话不符')
    return dict(function='pass', cases=results,
                startupStop=dict(originalPs=original['setupPs'], separatedPs=separated['setupPs'],
                                 minimumPs=separated['minimumPs']),
                session=dict(savedPosition=saved, restoredPosition=restart['boot']['position'],
                             afterMotion=restart['motion']['position'], reopenHasRecord=retained,
                             reopenState='restored' if retained else 'emptySeekHome'),
                voltageEvidence='simulatedAdcWarning', physicalPowerLoss='untested')
