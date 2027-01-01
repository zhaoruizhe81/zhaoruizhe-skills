"""Bind repeated native DLA reads to the original project, exported SDF and desktop journal."""

import re
from pathlib import PureWindowsPath

from .evidence_io import digest, evidence_file
from .instruments import LOGIC_INPUTS, LOGIC_SDF, endpoint
from .meters_pixels import _image, _path, _visible, paused
from .net_targets import parse_sdf
from .session_journal import read_journal
from .validation import integer, keys, read_json, require


def _plan(plan):
    keys(plan, {'schemaVersion', 'channels', 'count'}, {'buses', 'trigger', 'wait', 'buffer'}, 'panel')
    integer(plan['schemaVersion'], 1, 1, 'schemaVersion')
    integer(plan['count'], 1, 8, 'count')
    integer(plan.get('wait', 30), 2, 120, 'wait')
    require(type(plan.get('buffer', False)) is bool, 'buffer 须为布尔值')
    channels = plan['channels']
    keys(channels, set(), set(LOGIC_INPUTS), 'channels')
    require(channels, '需要接线的独立通道')
    for value in channels.values():
        endpoint(value)
    buses = plan.get('buses', {})
    keys(buses, set(), {f'B{i}' for i in range(4)}, 'buses')
    for bus, lines in buses.items():
        require(isinstance(lines, list) and len(lines) == 8 and all(isinstance(p, str) and p in channels for p in lines)
                and len(set(lines)) == 8, f'{bus} 须按 SDF 第 0…7 位指定八路独立参照')
    if 'trigger' in plan:
        trigger = plan['trigger']
        keys(trigger, {'pin', 'edge'}, set(), 'trigger')
        require(trigger['pin'] == 'A0' and 'A0' in channels and trigger['edge'] in ('rising', 'falling'),
                '仅支持已接线 A0 的单沿触发')
    return plan


def wiring(path, project, plan):
    title, parts, nets = parse_sdf(path)
    require(PureWindowsPath(title).name.casefold() == project.name.casefold(), 'SDF Design 与工程名冲突')
    instruments = [ref for ref, (model, _) in parts.items() if model == '$ILOGIC ANALYSER']
    require(len(instruments) == 1, 'SDF 应只有一台逻辑分析仪')
    ref, = instruments
    props = parts[ref][1]
    require(props.get('MODDLL') == 'DLA' and re.fullmatch('[0-9A-Fa-f]+', props.get('EID', '')) and
            ref == f"$ILOGIC ANALYSER#{props['EID'].upper().zfill(4)}",
            'DLA 位号或模型不符')
    _visible(all(k in props for k in ('HORIZVAL', 'HORIZSCALE', 'TRIGGERPOS')), '缺少原生刻度与位置属性')
    _visible(props['TRIGGERPOS'] == '50' and props.get('HORIZPOS') == '0' and
             all(props.get(f'MODE{i}') == '0' for i in range(16)) and
             all(props.get(f'BUSMODE{i}') == '-1' for i in range(4)), 'DLA 初始触发或位置属性未标定')
    by_pin = {}
    for net, pins in nets.items():
        for owner, kind, pin in pins:
            if not pin:
                continue
            if owner == ref:
                require(LOGIC_SDF.get(pin) == kind, f'DLA 引脚类型错误 {pin}')
            require((owner, pin) not in by_pin, f'SDF 引脚重复 {owner}.{pin}')
            by_pin[owner, pin] = net
    require({p for r, p in by_pin if r == ref} == LOGIC_SDF.keys(), '原生 SDF 需要 16 路 A 与 32 个 B 位')
    connected = dict(plan['channels'])
    for bus, lines in plan.get('buses', {}).items():
        connected.update({bus + str(i): connected[name] for i, name in enumerate(lines)})
    targets = {}
    for pin in LOGIC_SDF:
        net = by_pin[ref, pin]
        label = connected.get(pin)
        if label:
            part, port = endpoint(label)
            require(part in parts and part != ref and by_pin.get((part, port)) == net, f'{pin} 与 {label} 不同网')
        else:
            require(len(nets[net]) == 1, f'{pin} 有计划外连接')
        targets[pin] = {'endpoint': label, 'sourceNet': net if label else None}
    for bus, lines in plan.get('buses', {}).items():
        require(len({targets[p]['sourceNet'] for p in lines}) == 8, f'{bus} 参照通道同网')
        require(all(not any(kind == 'PT' for _, kind, _ in nets[targets[p]['sourceNet']]) for p in lines),
                f'{bus} 参照通道含电源端子')
    return {'sdfRef': ref, 'properties': props, 'targets': targets, 'nets': len(nets)}


def _session(folder, trace, project):
    require(isinstance(trace, dict) and type(trace.get('schemaVersion')) is int and trace['schemaVersion'] == 1,
            '未知面板记录版本')
    _visible(trace.get('complete') is True, '面板实采未完成')
    require(all(type(trace.get(k)) is int and trace[k] > 0 for k in ('pid', 'hwnd', 'popup')) and
            trace['hwnd'] != trace['popup'], '面板会话标识异常')
    rect = trace.get('rect')
    require(isinstance(rect, list) and len(rect) == 4 and all(type(n) is int for n in rect) and
            (rect[2]-rect[0], rect[3]-rect[1]) == (1214, 903), '面板矩形未标定')
    copy = _path(folder, trace.get('project'), project.name)
    require(digest(copy) == digest(project), '原始工程与实采副本不符')
    sdf = _path(folder, trace.get('sdf'), project.with_suffix('.SDF').name)
    entry = trace.get('journal')
    _visible(isinstance(entry, dict) and isinstance(entry.get('file'), str), '缺少桌面日志')
    require(re.fullmatch('desktop-[0-9a-f]{32}\\.jsonl', entry['file']), '桌面日志文件名异常')
    path = _path(folder, entry, entry['file'])
    rows = read_journal(path)
    require(digest(path) == entry['sha256'] and rows[0].get('project') == project.name and
            rows[0].get('projectSha256') == digest(copy) and rows[0]['kind'] == 'desktop' and
            rows[-1]['pid'] == trace['pid'] and rows[-1]['hwnd'] == trace['hwnd'], '桌面日志与工程或主窗冲突')
    require(rows[-1]['exited'] and not rows[-1]['forced'] and rows[-1].get('exitCode') == 0, '会话退出异常')
    require(len(rows) > 6 and rows[5].get('file') == sdf.name and rows[5].get('sha256') == digest(sdf),
            '桌面导出记录与 SDF 冲突')
    return sdf, rows


def _actions(trace, rows):
    actions = []
    for row in rows:
        stage = row['stage']
        if stage == 'activate':
            require(row.get('verified') is True and row.get('target') == row.get('foreground') == trace['popup'],
                    '激活目标与面板冲突')
            if row.get('method') == 'panelCaption':
                require(row.get('point') == [trace['rect'][0]+1080, trace['rect'][1]+13], '标题栏激活位置不符')
            continue
        require(stage not in ('slider', 'capture', 'zero', 'left', 'right'), '面板操作缺少 dispatch')
        if stage == 'dispatch':
            stage = row.get('operation')
            require(stage in ('slider', 'capture', 'zero', 'left', 'right') and row.get('target') == trace['popup'],
                    '操作目标与面板冲突')
            point = row.get('point')
            if stage == 'capture':
                require(point == [1184, 247] and row.get('end') is None, 'Capture 位置不符')
            elif stage == 'slider':
                require(point == [23, 78], '滑块起点不符')
                integer(row.get('end'), 23, 152, '滑块终点')
                _visible(row['end'] == 145, 'A0 滑块档位未标定')
            else:
                require(isinstance(point, list) and len(point) == 2 and type(point[0]) is int and
                        207 <= point[0] <= 1023 and point[1] == 880 and
                        row.get('end') == {'zero': 473, 'left': 210, 'right': 1020}[stage],
                        '平移位置不符')
        actions.append((stage, row['elapsedNs']))
    stages = [s for s, _ in actions]
    count = stages.count('capture')
    _visible(count, '未见 Capture 动作')
    require(count <= 8, '采集轮数异常')
    # Each action is paired with the frames that must precede the next action.
    groups = [('run', ['before'])]
    if 'slider' in stages:
        groups.append(('slider', ['slider']))
    for i in range(count):
        if i:
            groups.append(('resume', []))
        groups[-1][1].append(f'{i}-ready')
        groups.append(('capture', [f'{i}-armed', f'{i}-running']))
        views = ['home'] + ([] if i else [v for v in ('zero', 'left', 'right') if v in stages])
        for v in views:
            groups.append(('pause' if v == 'home' else v, [f'{i}-{v}{s}' for s in ('', '-257', '-617', '-977')]))
        groups[-1][1].append(f'{i}-end')
    expected = ['queued', 'launch', 'launched', 'open', 'export', 'sdf', *(s for s, _ in groups)]
    require(('left' in stages) == ('right' in stages) and stages == expected + ['stop', 'close', 'cleanup'],
            '桌面命令次序不符')
    return {label: (a[1], b[1]) for (_, labels), a, b in zip(groups, actions[6:], actions[7:]) for label in labels}, count


def _index(trace, labels):
    items = trace.get('images')
    _visible(isinstance(items, list) and len(items) == len(labels), '面板原图数量不足或多余')
    last, start, stop = -1, 0, None
    for name, item in zip(labels, items):
        require(isinstance(item, dict) and item.get('title') == 'VSM Logic Analyser' and
                item.get('method') == 'PrintWindow' and item.get('pid') == trace['pid'] and
                item.get('hwnd') == trace['popup'] and item.get('file') == f'logic-{name}.png' and
                type(item.get('atNs')) is int and item['atNs'] > last, f'{name} 面板归属、时序或文件名冲突')
        last = item['atNs']
        # The journal measures elapsed time. A single monotonic origin must fit all frames.
        before, after = labels[name]
        start = max(start, last - after)
        stop = min(stop, last - before) if stop is not None else last - before
        require(start <= stop, '桌面动作与面板截图的时间顺序冲突')
    return dict(zip(labels, items))


def _clocks(folder, trace, count):
    clocks = trace.get('clocks')
    _visible(isinstance(clocks, list) and len(clocks) == count * 2, '缺少成对暂停时钟')
    result = []
    for i in range(count):
        now = paused(_image(folder, clocks[2*i], f'time-{i}.png'))
        require(now == paused(_image(folder, clocks[2*i+1], f'after-{i}.png')), '读图期间仿真时钟变化')
        _visible(now[0] > (result[-1] if result else 0), '相邻捕获的仿真时钟未推进')
        result.append(now[0])
    return result


def execute(args, report):
    from .meters_panel_pixels import review

    report.update(stage='plan', source='replay' if args.replay else 'native')
    require(not (args.replay and args.pds), '--pds 仅用于实采')
    inputs = report['inputs'] = {'plan': digest(args.plan), 'project': digest(args.project)}
    plan = _plan(read_json(args.plan))
    checks = report['checks']
    checks.update(execution='untested', nativeAnalyzer='untested', sdfComparison='untested',
                  trigger='untested', buffer='untested', buses='untested', consecutive='untested')
    folder = args.replay or args.out
    if not args.replay:
        from .meters_panel_capture import capture
        _visible(plan.get('trigger', {}).get('edge', 'falling') == 'falling', '实采仅标定 A0 下降沿')
        report['stage'] = 'capture'
        capture(args.project, args.out, args.pds, plan, wiring)
    report['stage'] = 'binding'
    path = evidence_file(folder, 'panel.json')
    inputs['panel'] = digest(path)
    trace = read_json(path)
    sdf, journal = _session(folder, trace, args.project)
    record = wiring(sdf, args.project, plan)
    require(digest(sdf) == trace['sdf']['sha256'], '读取时 SDF 发生变化')
    checks['sdfComparison'] = 'pass'
    labels, count = _actions(trace, journal)
    images = _index(trace, labels)
    times = _clocks(folder, trace, count)
    if not args.replay:
        checks['execution'] = 'pass'
    report['stage'] = 'readings'
    result = report['result'] = {'source': 'nativeLogicAnalyser', 'sourceFormat': 'PrintWindow',
                                     'pid': trace['pid'], 'hwnd': trace['popup'], 'sdf': trace['sdf'], 'journal': trace['journal'],
                                     'channels': plan['channels'], 'sdfRef': record['sdfRef'],
                                     'connected': {k: v for k, v in record['targets'].items() if v['endpoint']},
                                     'captures': [], 'continuous': False,
                                     'nativeBufferTruncation': 'unknown', 'captureCount': count}
    gaps = review(folder, images, plan, record, times, checks, result)
    require(inputs == {'plan': digest(args.plan), 'project': digest(args.project), 'panel': digest(path)}, '读取时输入发生变化')
    if gaps:
        report['gaps'] = gaps
        return 3
    report['stage'] = 'complete'
    return 0
