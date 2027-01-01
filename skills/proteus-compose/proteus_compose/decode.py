"""离线复判 PRQ1 原始数字记录或 VCD，不启动仿真器。"""

from pathlib import Path
import re

from .decode_assert import evaluate
from .digital_wave import read_vcd, summarize
from .instruments import keys, read_json, require
from .pipeline import EvidenceMissing, digest, evidence_file
from .run_decode import Decoder
from .wave_raw import parse_group


def register(sub):
    cmd = sub.add_parser('decode', help='从 wave 目录、PRQ1 或 VCD 解码数字事件并核对时序')
    cmd.add_argument('capture', type=Path, help='wave 原生记录目录、单组 .raw 或 .vcd')
    cmd.add_argument('--plan', type=Path, required=True, help='解码器和断言 JSON')
    cmd.add_argument('--pins', nargs='+', help='单组 .raw 按 A–D 顺序的通道名')
    cmd.add_argument('-o', '--output', type=Path, help='新建 JSON 报告')


def _wave(folder, inputs):
    path = evidence_file(folder, 'wave.report.json')
    inputs[path.name] = digest(path)
    doc = read_json(path)
    require(isinstance(doc, dict) and doc.get('command') == 'wave' and doc.get('status') == 'pass'
            and doc.get('exitCode') == 0 and doc.get('protocolVersion') == 1, '需要成功的 wave 记录')
    result, binding = doc.get('result'), doc.get('binding')
    require(isinstance(result, dict) and result.get('continuous') is True and isinstance(binding, dict),
            'wave 连续采集声明或绑定缺失')
    groups, summary, raw = result.get('groups'), result.get('summary'), binding.get('raw')
    require(isinstance(groups, list) and groups and isinstance(summary, dict) and isinstance(raw, dict),
            'wave 组、摘要或原始文件绑定错误')
    start, end = summary.get('startPs'), summary.get('endPs')
    channels = {}
    for index, group in enumerate(groups):
        name = f'group-{index:02d}.raw'
        require(isinstance(group, dict) and group.get('file') == name and name in raw, f'采集组不匹配 {name}')
        path = evidence_file(folder, name, raw[name] or '')
        data, stats = parse_group(path, index, group.get('channels'), start, end)
        require(not channels.keys() & data.keys() and stats.items() <= group.items(), f'重复通道或回调数不符 {name}')
        channels.update(data)
        inputs[name] = raw[name]
    require(set(raw) == {p.name for p in folder.glob('group-*.raw')} and len(raw) == len(groups), '采集组集合不符')
    require(summarize(channels, start, end) == summary, '按原始帧重算的通道统计不符')
    vcd = evidence_file(folder, 'wave.vcd', doc.get('traceSha256') or '')
    require(read_vcd(vcd.read_text(encoding='utf-8')) == (channels, start, end), 'VCD 与原始帧不一致')
    inputs[vcd.name] = doc['traceSha256']
    for name, expected in inputs.items():
        evidence_file(folder, name, expected)
    return channels, start, end, True


def load_capture(path, pins=None):
    """返回通道、起止时刻、是否有完整窗口声明、各文件摘要。"""
    inputs = {}
    if path.is_dir():
        require(pins is None, 'wave 目录从原报告取得通道名')
        return (*_wave(path, inputs), inputs)
    inputs[path.name] = digest(path)
    if path.suffix.lower() == '.vcd':
        require(pins is None, 'VCD 从变量声明取得通道名')
        text = path.read_text(encoding='utf-8')
        channels, start, end = read_vcd(text)
        # 外部 VCD 末次变化未必是约定的窗口终点，不能仅凭静默判定未发生。
        complete = text.lstrip().startswith('$version proteus_compose ')
    else:
        require(path.suffix.lower() == '.raw' and pins, '需要 wave 目录、.vcd 或 .raw 配合 --pins')
        with path.open('rb') as stream:
            head = stream.readline(64)
        if not head.endswith(b'\n'):
            raise EvidenceMissing('PRQ1 文件头截断')
        header = re.fullmatch(rb'PRQ1 (\d+) (\d+)\r?\n', head)
        require(header is not None, '需要 PRQ1 数字采集组')
        group, end = map(int, header.groups())
        channels, _ = parse_group(path, group, pins, 0, end)
        start, complete = 0, True
    require(digest(path) == inputs[path.name], '解码期间波形文件发生变化')
    return channels, start, end, complete, inputs


def execute(args, report):
    report.update(stage='plan', source='replay')
    report['inputs']['plan'] = digest(args.plan)
    plan = read_json(args.plan)
    keys(plan, {'schemaVersion', 'decoders'}, {'assertions'}, 'decode')
    require(type(plan['schemaVersion']) is int and plan['schemaVersion'] == 1 and plan['decoders'],
            '需要 schemaVersion=1 和非空 decoders')
    decoder = Decoder(plan['decoders'], evidence=True)
    report.update(stage='binding')
    channels, start, end, complete, inputs = load_capture(args.capture, args.pins)
    report['inputs']['capture'] = inputs
    require(digest(args.plan) == report['inputs']['plan'], '解码清单已变更')
    missing = decoder.positions.keys() - channels.keys()
    if missing:
        raise EvidenceMissing(f'缺少解码通道 {sorted(missing)}')
    report.update(stage='decode')
    events = decoder.update(channels, end, final=True)
    report['result'] = dict(timeUnit='ps', startPs=start, endPs=end, completeWindow=complete,
                            capture=str(args.capture), decoders=plan['decoders'], events=events)
    report['stage'] = 'assertions'
    assertions = plan.get('assertions', [])
    result = report['evaluation'] = evaluate(decoder, events, channels, assertions, start, end, complete=complete)
    code = {'pass': 0, 'fail': 1, 'untested': 3}[result['status']]
    report['checks'].update(execution='untested', function='untested', decode=result['status'])
    if not code:
        report['stage'] = 'complete'
    return code
