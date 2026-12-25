"""Passive I²C transaction capture, with independently replayable native records."""
from pathlib import Path
import re
import shutil

from .instrument_cli import desktop_arg, desktop_path
from .instruments import load_plan, read_json, require, verify_instrument_sdf
from .native import program_file
from .pipeline import EvidenceMissing, digest, dump


def register(sub):
    p = sub.add_parser('probe', help='在工程副本监听一次 I²C 事务，或离线复判原生树记录')
    p.add_argument('project', type=Path)
    p.add_argument('--plan', required=True, type=Path, help='含一个被动 i2cDebugger 和完整基准网络的清单')
    p.add_argument('-o', '--out', '--output', type=Path, required=True, help='新建记录目录')
    p.add_argument('--replay', type=Path, help='重读既有记录目录，无需 Windows')
    p.add_argument('--transaction', type=int, help='从 0 开始，默认首笔，复判默认使用原序号')
    p.add_argument('--timeout', type=int, default=12, help='等待事务的最长墙钟秒数，1–60')
    p.add_argument('--expect-ack', action='store_true', help='额外断言写事务的每个字节均收到 ACK')
    desktop_arg(p)


def _us(stamp):
    match = re.fullmatch(r'(\d+)(?:\.(\d+))?(s|ms|us|µs|μs)', stamp)
    if not match:
        raise EvidenceMissing(f'不支持的仪表时间 {stamp!r}')
    whole, part, unit = match.groups()
    digits = {'s': 6, 'ms': 3}.get(unit, 0)
    if len(part or '') > digits:
        raise EvidenceMissing('时间精度小于 1 µs')
    return int(whole + (part or '').ljust(digits, '0'))


def decode(rows):
    """Cross-check summary, byte rows and all nine samples. Scope is a simple S … P packet."""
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

    root = take(0)
    if len(root) < 6 or root[2] != 'S' or root[-1] != 'P' or (len(root) - 4) % 2 or 'S' in root[3:]:
        raise EvidenceMissing('只支持包含完整 START、字节及 STOP 的单次事务')
    start, end = map(_us, root[:2])
    first = take(1)
    require(len(first) == 2 and first[1] == 'S' and _us(first[0]) == start <= end, 'START 时间不一致')
    cursor = start
    data = []
    for i in range(3, len(root) - 1, 2):
        row = take(1)
        if len(row) != 4 or not re.fullmatch('[0-9a-fA-F]{2}', row[2]) or row[3] not in ('A', 'N'):
            raise EvidenceMissing(f'未取得第 {len(data)+1} 个完整字节')
        require(root[i:i+2] == row[2:], '事务摘要与字节不同')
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
            bits.append(dict(atUs=stamp, sda=level, strength=text[-1][1:-1], line=pos))
            cursor = stamp
        value = sum(b['sda'] << (7-j) for j, b in enumerate(bits[:8]))
        require(bits[0]['atUs'] == lo and cursor == hi, '首拍或第九拍与字节时间不一致')
        require(int(row[2], 16) == value and (row[3] == 'A') == (bits[8]['sda'] == 0), '逐位值或第九拍与字节不一致')
        data.append(dict(value=value, ack=row[3] == 'A', atUs=lo, endUs=hi, bits=bits))
    stop = take(1)
    if len(stop) != 3 or stop[2] != 'P':
        raise EvidenceMissing('缺少 STOP 记录')
    require(cursor <= _us(stop[0]) <= _us(stop[1]) == end, 'STOP 时间不一致')
    # The 8.17 model also shows the SDA-low setup sample just before STOP.
    tail = take(2)
    if tail[1:3] == ['Bit', '7']:
        require(tail[3:] in (['SDA=0', '(SLO)'], ['SDA=0', '(WLO)']) and _us(tail[0]) == _us(stop[0]),
                'STOP 建立电平不一致')
        tail = take(2)
    require(tail == [stop[1], 'P'], '结束时间不一致')
    require(pos == len(rows), 'STOP 后存在未知记录')
    return dict(kind='i2c', source='proteus.msaa', atUs=start, endUs=end, timeUnit='us',
                addressByte=data[0]['value'], address7=data[0]['value'] >> 1,
                direction='read' if data[0]['value'] & 1 else 'write', addressAck=data[0]['ack'],
                bytes=data, summary=' '.join(root[2:]))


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
    require(1 <= args.timeout <= 60, '超时须为 1–60 秒')
    project = args.project.resolve()
    plan = load_plan(args.plan)
    observers = [i for i in plan.instruments if i.kind == 'i2cDebugger']
    require(plan.base is not None and len(observers) == 1, '需要完整基准和一个被动 I²C 调试器')
    fw = program_file(project)
    paths = dict(project=project, firmware=fw, plan=args.plan)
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
        require(isinstance(trace, dict) and type(trace.get('version')) is int and trace['version'] == 1 and trace.get('inputs') == inputs,
                '仪表记录版本或输入不符')
        index = trace.get('transaction')
        require(type(index) is int and 0 <= index < 128 and args.transaction in (None, index), '事务序号不同')
        sdf = _original(source, name, trace.get('sdfSha256') or '')
        _original(source, 'instrument.png', trace.get('imageSha256') or '')
    else:
        from scripts.verify_instruments import Desktop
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
    report['result'] = result = dict(comparison=comparison, continuous=False, events=[])
    report['checks']['nativeSdf'] = 'pass' if comparison['matched'] else 'fail'
    if not comparison['matched']:
        return 1
    observer = observers[0]
    ref = comparison['instruments'][observer.ref]
    report.update(stage='sample', source='replay' if args.replay else 'desktop')
    if not args.replay:
        sample = collect(desk, dest/project.name, ref, index, args.timeout)
        trace = dict(version=1, inputs=inputs, transaction=index, instrument=ref, sdfSha256=digest(sdf),
                     imageSha256=digest(dest/'instrument.png'), **sample)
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
    event = decode(trace.get('rows'))
    event.update(transaction=index, pins={k: '.'.join(v) for k, v in observer.pins.items() if v},
                 evidence={'file': capture_path.name, 'sha256': report['traceSha256'],
                           'image': 'instrument.png', 'imageSha256': trace['imageSha256'], 'sdfSha256': trace['sdfSha256']})
    result.update(record=str(source), events=[event])
    report['checks']['transaction'] = 'pass'
    if args.expect_ack:
        require(event['direction'] == 'write', '--expect-ack 只适用于写事务，读取末字节可由主机 NACK')
        report['stage'] = 'ack'
        for i, byte in enumerate(event['bytes']):
            if not byte['ack']:
                report['checks']['ack'] = 'fail'
                report['evaluation'] = dict(firstDifference=dict(signal='SDA', expected='ACK', actual='NACK',
                    byteIndex=i, atUs=byte['endUs'], message='写事务第九拍 SDA 为高'))
                return 1
        report['checks']['ack'] = 'pass'
    return 0
