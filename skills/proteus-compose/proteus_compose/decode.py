"""离线复判 PRQ1 原始数字记录或 VCD，不启动仿真器。"""

from pathlib import Path

from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest
from .validation import keys, read_json, require
from .capture_io import CaptureFiles
from .capture_review import read_digital, review_wave
from .decode_assert import evaluate
from .run_decode import Decoder


def register(sub):
    cmd = add_command(sub, 'decode')
    cmd.add_argument('capture', type=Path, help='wave 原生记录目录、单组 .raw 或 .vcd')
    cmd.add_argument('--plan', type=Path, required=True, help='解码器和断言 JSON')
    cmd.add_argument('--pins', nargs='+', help='单组 .raw 按 A–D 顺序的通道名')
    cmd.add_argument('-o', '--output', type=Path, help='新建 JSON 报告')


def _wave(folder, inputs):
    files = CaptureFiles(folder)
    capture = review_wave(files, read_json(files('wave.report.json')))
    inputs.update(capture.inputs)
    return capture.digital_tuple()[:4]


def load_capture(path, pins=None):
    """返回通道、起止时刻、是否有完整窗口声明、各文件摘要。"""
    return read_digital(path, pins).digital_tuple()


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
