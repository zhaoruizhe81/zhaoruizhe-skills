"""Passive I²C transaction capture, with independently replayable native records."""
import re
import shutil
from pathlib import Path

from .evidence_io import EvidenceMissing, digest, dump
from .validation import read_json, require
from .backend_registry import desktop_path
from .command_registry import add_command, desktop_arg
from .instruments import load_plan, verify_instrument_sdf
from .native_review import program_file


def register(sub):
    p = add_command(sub, 'probe')
    p.add_argument('project', type=Path)
    p.add_argument('--plan', required=True, type=Path, help='含一个被动 i2cDebugger 和完整基准网络的清单')
    p.add_argument('-o', '--out', '--output', type=Path, required=True, help='新建记录目录')
    p.add_argument('--replay', type=Path, help='重读既有记录目录，无需 Windows')
    p.add_argument('--transaction', type=int, help='从 0 开始，默认首笔，复判默认使用原序号')
    p.add_argument('--timeout', type=int, default=12, help='等待事务的最长墙钟秒数，1–60')
    p.add_argument('--expect-ack', action='store_true', help='额外断言写事务的每个字节均收到 ACK')
    desktop_arg(p)
    p.add_argument('--count', type=int, help='同一暂停树中连续读取的根节点数，默认 1，复判默认使用原数量')
    p.add_argument('--expect-restart', action='store_true', help='要求所读事务中至少有一次重复 START')


def _timestamp(stamp, *, nanoseconds=False):
    match = re.fullmatch(r'(\d+)(?:\.(\d+))?(s|ms|us|µs|μs)', stamp)
    if not match:
        raise EvidenceMissing(f'不支持的仪表时间 {stamp!r}')
    whole, part, unit = match.groups()
    digits = {'s': 6, 'ms': 3}.get(unit, 0) + (3 if nanoseconds else 0)
    if len(part or '') > digits:
        raise EvidenceMissing('时间精度小于 1 ns' if nanoseconds else '时间精度小于 1 µs')
    return int(whole + (part or '').ljust(digits, '0'))


def _us(stamp):
    return _timestamp(stamp)


def decode(rows):
    """Cross-check one S … [Sr …] P root against its child rows and all nine samples."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= 4096:
        raise EvidenceMissing('未取得完整的仪表树')
    pos = 0

    def take(depth):
        nonlocal pos
        if pos == len(rows):
            raise EvidenceMissing(f'记录在第 {pos} 行后截断')
        row = rows[pos]
        pos += 1
        if (not isinstance(row, dict) or type(row.get('depth')) is not int or row['depth'] != depth
                or not isinstance(row.get('text'), str) or not row['text'].strip()):
            raise EvidenceMissing(f'仪表行 {pos} 缺失或层级不同')
        return row['text'].split()

    def boundary(marker, cursor, end):
        row = take(1)
        if len(row) != 3 or row[2] != marker:
            raise EvidenceMissing(f'缺少完整 {marker} 边界记录')
        lo, hi = map(_us, row[:2])
        require(cursor <= lo <= hi <= end, f'{marker} 时间不一致')
        tail = take(2)
        if marker == 'Sr' and tail[1:3] != ['Bit', '7']:
            raise EvidenceMissing('重复 START 缺少 SDA 高电平建立采样')
        if tail[1:3] == ['Bit', '7']:
            # The 8.17 tree may show the setup sample before the actual transition.
            level, strengths = ('0', ('(SLO)', '(WLO)')) if marker == 'P' else ('1', ('(SHI)', '(WHI)'))
            require(len(tail) == 5 and tail[3] == 'SDA=' + level and tail[4] in strengths
                    and _us(tail[0]) == lo, f'{marker} 建立电平不一致')
            tail = take(2)
        require(tail == [row[1], marker], f'{marker} 结束时间不一致')
        return hi

    root = take(0)
    # The tree can put SCL noise and the following transaction in the same root.
    # Only explicit pre-START Noise rows may account for leading '?' tokens.
    noise = []
    i = 2
    while i < len(root) and root[i] == '?':
        row = take(1)
        if len(row) != 4 or row[1] != 'Noise' or row[2] not in ('SCL=0', 'SCL=1'):
            raise EvidenceMissing('START 前的 ? 缺少对应的 SCL Noise 记录')
        stamp = _timestamp(row[0], nanoseconds=True)
        level = int(row[2][-1])
        require(row[3] in (('(SLO)', '(WLO)') if level == 0 else ('(SHI)', '(WHI)')), 'SCL 噪声强度与电平不符')
        if noise:
            require(stamp >= noise[-1]['atNs'], 'START 前的噪声时间倒退')
        noise.append({'atNs': stamp, 'scl': level, 'strength': row[3][1:-1], 'line': pos})
        i += 1
    if len(root) - i < 4 or root[i] != 'S' or root[-1] != 'P':
        raise EvidenceMissing('需要同一根节点内的完整 START、字节及 STOP')
    first = take(1)
    if len(first) != 2 or first[1] != 'S':
        raise EvidenceMissing('缺少 START 明细行')
    start, end = _us(first[0]), _us(root[1])
    if noise:
        require(noise[0]['atNs'] == _timestamp(root[0], nanoseconds=True), '噪声时间与根节点不符')
    require(start <= end and (noise[-1]['atNs'] < start * 1000 if noise else _us(root[0]) == start),
            'START 时间不一致')
    cursor = start
    data, segments = [], []
    summary = ' '.join(root[i:])
    i, offset, segment_start = i + 1, 0, start
    while i < len(root) - 1:
        if root[i] == 'Sr':
            if offset == len(data):
                raise EvidenceMissing('重复 START 前缺少地址字节')
            cursor = boundary('Sr', cursor, end)
            segments.append(_segment(data, offset, segment_start, cursor))
            offset, segment_start = len(data), cursor
            i += 1
            continue
        if not re.fullmatch('[0-9a-fA-F]{2}', root[i]) or root[i+1] not in ('A', 'N'):
            raise EvidenceMissing('仪表摘要有未完成或不支持的字节、应答或边界')
        row = take(1)
        if len(row) != 4 or not re.fullmatch('[0-9a-fA-F]{2}', row[2]) or row[3] not in ('A', 'N'):
            raise EvidenceMissing(f'未取得第 {len(data)+1} 个完整字节')
        require(root[i:i+2] == row[2:], '事务摘要与字节不同')
        i += 2
        lo, hi = map(_us, row[:2])
        require(cursor <= lo <= hi <= end, '字节时钟越界或倒退')
        bits = []
        for bit in range(7, -2, -1):
            text = take(2)
            label = ['Bit', str(bit)] if bit >= 0 else ['Ack' if row[3] == 'A' else 'Nak']
            if text[1:-2] != label or text[-2] not in ('SDA=0', 'SDA=1'):
                raise EvidenceMissing(f'第 {pos} 行位序、ACK 或 SDA 电平缺失')
            level, stamp = int(text[-2][-1]), _us(text[0])
            require(cursor <= stamp and lo <= stamp <= hi, 'SDA 采样时间不在字节内')
            require(text[-1] in (('(SLO)', '(WLO)') if level == 0 else ('(SHI)', '(WHI)')), 'SDA 强度与电平不符')
            bits.append({'atUs': stamp, 'sda': level, 'strength': text[-1][1:-1], 'line': pos})
            cursor = stamp
        value = sum(b['sda'] << (7-j) for j, b in enumerate(bits[:8]))
        require(bits[0]['atUs'] == lo and cursor == hi, '首拍或第九拍与字节时间不一致')
        require(int(row[2], 16) == value and (row[3] == 'A') == (bits[8]['sda'] == 0), '逐位值或第九拍与字节不一致')
        data.append({'value': value, 'ack': row[3] == 'A', 'atUs': lo, 'endUs': hi, 'bits': bits})
    if offset == len(data):
        raise EvidenceMissing('末段缺少地址字节')
    require(boundary('P', cursor, end) == end, 'STOP 时间不一致')
    require(pos == len(rows), 'STOP 后存在未知记录')
    extra = {}
    if noise:
        extra.update(preStartNoise=noise, rawSummary=' '.join(root[2:]))
    if segments:
        segments.append(_segment(data, offset, segment_start, end))
        extra.update(segments=segments, repeatedStarts=len(segments) - 1)
    return dict(kind='i2c', source='proteus.msaa', atUs=start, endUs=end, timeUnit='us',
                addressByte=data[0]['value'], address7=data[0]['value'] >> 1,
                direction='read' if data[0]['value'] & 1 else 'write', addressAck=data[0]['ack'],
                bytes=data, summary=summary, **extra)


def _segment(data, offset, start, end):
    address = data[offset]['value']
    return {'atUs': start, 'endUs': end, 'start': 'Sr' if offset else 'S', 'byteOffset': offset,
            'byteCount': len(data) - offset, 'addressByte': address, 'address7': address >> 1,
            'direction': 'read' if address & 1 else 'write', 'addressAck': data[offset]['ack']}


def _packets(rows, count):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 4096:
        raise EvidenceMissing('仪表树为空或超过 4096 行上限')
    roots = [i for i, row in enumerate(rows) if isinstance(row, dict) and row.get('depth') == 0]
    if not roots or roots[0] != 0:
        raise EvidenceMissing('缺失仪表起始根节点')
    require(len(roots) <= count, '仪表根节点多于记录声明')
    end = -1
    for lo, hi in zip(roots, roots[1:] + [len(rows)]):
        event = decode(rows[lo:hi])
        require(event['atUs'] >= end, '相邻事务重叠或时间倒退')
        for noise in event.get('preStartNoise', []):
            require(noise['atNs'] >= end * 1000, 'START 前的噪声时间与上一笔重叠')
            noise['line'] += lo
        end = event['endUs']
        for byte in event['bytes']:
            for bit in byte['bits']:
                bit['line'] += lo
        yield event


def _original(folder, name, expected=None):
    path = folder / name
    if not path.is_file() or path.is_symlink():
        raise EvidenceMissing(f'缺失原始记录 {name}')
    if expected is not None:
        require(digest(path) == expected, f'原始记录摘要不匹配 {name}')
    return path


def execute(args, report):
    report['stage'] = 'binding'
    require(args.transaction is None or 0 <= args.transaction < 128, '事务序号须为 0–127')
    require(args.count is None or 1 <= args.count <= 128 - (args.transaction or 0), '读取范围须在 0–127 内')
    require(1 <= args.timeout <= 60, '超时须为 1–60 秒')
    project = args.project.resolve()
    plan = load_plan(args.plan)
    observers = [i for i in plan.instruments if i.kind == 'i2cDebugger']
    require(plan.base is not None and len(observers) == 1, '需要完整基准和一个被动 I²C 调试器')
    fw = program_file(project)
    paths = {'project': project, 'firmware': fw, 'plan': args.plan}
    inputs = report['inputs'] = {k: digest(v) for k, v in paths.items()}
    dest = args.out.resolve()
    source = args.replay.resolve() if args.replay else dest
    if not args.replay:
        exe = desktop_path(args.pds)
    dest.mkdir(parents=True, exist_ok=False)
    report['reportPath'] = str(args.out / 'probe.report.json')
    name = project.with_suffix('.SDF').name
    capture_path = source/'probe.trace.json'
    if args.replay:
        receipt = read_json(_original(source, 'probe.report.json'))
        require(isinstance(receipt, dict) and receipt.get('command') == 'probe' and receipt.get('inputs') == inputs,
                '复判来源与工程、固件、仪表清单不符')
        _original(source, capture_path.name, receipt.get('traceSha256') or '')
        trace = read_json(capture_path)
        require(isinstance(trace, dict) and type(trace.get('version')) is int and trace['version'] in (1, 2)
                and trace.get('inputs') == inputs,
                '仪表记录版本或输入不符')
        index = trace.get('transaction')
        require(type(index) is int and 0 <= index < 128 and args.transaction in (None, index), '事务序号不同')
        if trace['version'] == 2:
            require(type(trace.get('count')) is int and 1 <= trace['count'] <= 128 - index
                    and type(trace.get('rowLimitReached')) is bool, '多笔仪表记录的范围或读取上限标记缺失')
        else:
            require('count' not in trace and 'rowLimitReached' not in trace, '单笔记录含多笔字段')
        require(args.count is None or trace.get('count', 1) <= args.count <= 128 - index, '复判读取范围与原记录不符')
        sdf = _original(source, name, trace.get('sdfSha256') or '')
        _original(source, 'instrument.png', trace.get('imageSha256') or '')
    else:
        from .desktop import Desktop
        from .i2c_desktop import collect
        report['stage'] = 'copy'
        index = args.transaction or 0
        for key, path in [('project', project), ('firmware', fw)]:
            shutil.copyfile(path, dest/path.name)
            _original(dest, path.name, inputs[key])
        desk = Desktop(exe)
        sdf = dest/name
        report['stage'] = 'export'
        with desk.open(dest/project.name) as (h, pid):
            desk.export(h, pid, sdf)
        _original(dest, project.name, inputs['project'])
    report['stage'] = 'compare'
    comparison = verify_instrument_sdf(sdf, plan, design=project.name)
    report['result'] = result = {'comparison': comparison, 'continuous': False, 'events': []}
    report['checks']['nativeSdf'] = 'pass' if comparison['matched'] else 'fail'
    if not comparison['matched']:
        return 1
    observer = observers[0]
    ref = comparison['instruments'][observer.ref]
    report.update(stage='sample', source='replay' if args.replay else 'desktop')
    if not args.replay:
        sample = collect(desk, dest/project.name, ref, index, args.timeout, args.count or 1)
        trace = dict(version=2 if 'count' in sample else 1, inputs=inputs, transaction=index, instrument=ref,
                     sdfSha256=digest(sdf), imageSha256=digest(dest/'instrument.png'), **sample)
        dump(capture_path, trace)
        _original(dest, project.name, inputs['project'])
        _original(dest, fw.name, inputs['firmware'])
    require(all(digest(v) == inputs[k] for k, v in paths.items()), '采集期间输入发生变化')
    require(trace.get('instrument') == ref, '仪表身份与 SDF 不一致')
    _original(source, name, trace['sdfSha256'])
    _original(source, 'instrument.png', trace['imageSha256'])
    report['traceSha256'] = digest(capture_path)
    if args.replay:
        require(report['traceSha256'] == receipt['traceSha256'], '复判期间原始记录发生变化')
    count = trace.get('count', 1)
    requested = args.count or count
    result.update(record=str(source))
    events = result['events']
    if requested > 1 or trace['version'] == 2:
        result.update(source='proteus.msaa', firstTransaction=index, requestedCount=requested,
                      consecutive=False, bufferTruncation='unknown', rowLimitReached=trace.get('rowLimitReached', False))
        report['checks']['transaction'] = 'untested'
    for number, event in enumerate(_packets(trace.get('rows'), count), index):
        event.update(transaction=number, pins={k: '.'.join(v) for k, v in observer.pins.items() if v},
                     evidence={'file': capture_path.name, 'sha256': report['traceSha256'],
                               'image': 'instrument.png', 'imageSha256': trace['imageSha256'], 'sdfSha256': trace['sdfSha256']})
        events.append(event)
    if trace.get('rowLimitReached') or len(events) < requested:
        raise EvidenceMissing(f'需要相邻 {requested} 笔，仅取得 {len(events)} 笔完整事务，请检查树记录与读取上限')
    if requested > 1:
        result.update(consecutive=True, repeatedStarts=sum(e.get('repeatedStarts', 0) for e in events))
    report['checks']['transaction'] = 'pass'
    if args.expect_restart:
        report['stage'] = 'restart'
        if not any(e.get('repeatedStarts') for e in events):
            report['checks']['restart'] = 'fail'
            report['evaluation'] = {'firstDifference': {
                'signal': 'SDA', 'expected': 'Sr', 'actual': 0, 'message': '所选完整事务中未见重复 START',
            }}
            return 1
        report['checks']['restart'] = 'pass'
    if args.expect_ack:
        require(all(s['direction'] == 'write' for e in events for s in e.get('segments', [e])),
                '--expect-ack 只适用于写事务，读取末字节可由主机 NACK')
        report['stage'] = 'ack'
        for event in events:
            for i, byte in enumerate(event['bytes']):
                if not byte['ack']:
                    report['checks']['ack'] = 'fail'
                    report['evaluation'] = {'firstDifference': {
                        'signal': 'SDA', 'expected': 'ACK', 'actual': 'NACK', 'byteIndex': i,
                        'atUs': byte['endUs'], 'message': '写事务第九拍 SDA 为高',
                    }}
                    if requested > 1:
                        report['evaluation']['firstDifference']['transaction'] = event['transaction']
                    return 1
        report['checks']['ack'] = 'pass'
    return 0
