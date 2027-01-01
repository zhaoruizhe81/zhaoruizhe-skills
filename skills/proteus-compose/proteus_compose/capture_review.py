"""Read-only verification of recorder evidence, independent of command verdicts and outputs."""

import io
import re
from dataclasses import dataclass

from .evidence_io import EvidenceMissing, digest, evidence_file
from .validation import read_json, require
from . import capture_io
from .capture_io import Capture, CaptureFiles
from .digital_wave import read_vcd, summarize, to_vcd
from .instruments import AnalogTap, DigitalTap
from .runtime import ANALOG_SHA256, RUN_SHA256, WAVE_SHA256
from .wave_raw import parse_group


@dataclass(frozen=True)
class ProjectCapture:
    """Original design and plan checked against a recorded copy, including native SDF."""
    capture: Capture
    receipt: dict
    plan: dict
    exports: dict


def bind_project(folder, original, receipt, taps):
    """Reconstruct the recorder connections from the original design, never from reported targets."""
    from . import injection_review
    from .project_io import read_project

    binding = receipt['binding']
    project = evidence_file(folder, original.name, binding.get('projectSha256') or '')
    before, members = read_project(original, receipt['inputs']['project'])
    plan, positions, records = taps(before)
    after, files = read_project(project)
    require(files.keys() == members.keys() and {n for n in files if files[n] != members[n]} == {'ROOT.DSN', 'ROOT.CDB'},
            '采集副本成员变化不符')
    comparison = injection_review.readback(before, after, plan, positions, records)
    result = {'comparison': comparison, 'instruments': records, 'firmware': before['firmware']}
    native = receipt['result']
    require(all(native.get(k) == v for k, v in result.items()) and native.get('originalsUnchanged') is True
            and native.get('projectSha256') == binding['projectSha256'] == after['source']['sha256'],
            '原生接线、工程或固件不符')
    return project, plan, after, result


def verify_project_files(folder, project, binding, raw):
    for name, sha in {**raw, **binding['firmware'], project.name: binding['projectSha256'],
                      project.with_suffix('.SDF').name: binding['sdfSha256']}.items():
        evidence_file(folder, name, sha)


def review_wave(files, doc, *, plan=None, exports=None):
    """Decode checks the archive's own mapping. Bound replays also require canonical exports and plan order."""
    require(isinstance(doc, dict) and doc.get('command') == 'wave' and doc.get('status') == 'pass'
            and doc.get('exitCode') == 0 and doc.get('protocolVersion') == 1, '需要成功的 wave 记录')
    result, binding = doc.get('result'), doc.get('binding')
    require(isinstance(result, dict) and result.get('continuous') is True and isinstance(binding, dict),
            'wave 连续采集声明或绑定缺失')
    require(binding.get('modelSha256') == WAVE_SHA256, '记录器版本或采集绑定不符')
    groups, summary, raw = result.get('groups'), result.get('summary'), binding.get('raw')
    require(isinstance(groups, list) and groups and isinstance(summary, dict) and isinstance(raw, dict),
            'wave 组、摘要或原始文件绑定错误')
    start, end = summary.get('startPs'), summary.get('endPs')
    columns = []
    for i, group in enumerate(groups):
        name = f'group-{i:02d}.raw'
        require(isinstance(group, dict) and group.get('file') == name, f'采集组不匹配 {name}')
        columns.append(group.get('channels'))
    if plan is not None:
        lo, hi, channels = plan
        names = list(channels)
        require(all(isinstance(h, str) and re.fullmatch('[a-f0-9]{64}', h) for h in
                    (binding.get('projectSha256'), binding.get('sdfSha256'), doc.get('traceSha256'), *raw.values())),
                '数字采集缺少有效的文件摘要')
        require((lo, hi) == (start, end) and list(result['channels'].items()) == list(channels.items())
                and columns == [names[i:i+4] for i in range(0, len(names), 4)], '采集通道或窗口与清单不符')
    signals, actual = capture_io.wave_groups(files, columns, start, end, raw)
    require(set(raw) == {p.name for p in files.root.glob('group-*.raw')} and len(raw) == len(groups), '采集组集合不符')
    require(all(a.items() <= g.items() for a, g in zip(actual, groups, strict=True)) and (plan is None or actual == groups),
            '按原始帧重算的采集组或回调数不符')
    require(summarize(signals, start, end) == summary, '按原始帧重算的通道统计不符')
    vcd = files('wave.vcd', doc.get('traceSha256') or '')
    if plan is None:
        require(read_vcd(vcd.read_text(encoding='utf-8')) == (signals, start, end), 'VCD 与原始帧不一致')
    else:
        canonical = to_vcd(signals, start, end).encode()
        require(vcd.read_bytes() == canonical, '原始帧复算与 VCD 不符')
        if exports is not None:
            exports['wave.vcd'] = canonical
    files.verify()
    return Capture('wave', start, end, signals, files.inputs, groups={g['file']: g['channels'] for g in actual})


def read_digital(path, pins=None):
    if not path.is_dir():
        return capture_io.read_standalone(path, pins)
    require(pins is None, 'wave 目录从原报告取得通道名')
    files = CaptureFiles(path)
    return review_wave(files, read_json(files('wave.report.json')))


def fields(obj, label, names):
    require(isinstance(obj, dict), f'{label} 须为对象')
    missing = set(names) - obj.keys()
    if missing:
        raise EvidenceMissing(f'{label} 缺少 {sorted(missing)}')


def analog_receipt(old, inputs=None, digital=None):
    fields(old, '实采回执', ('protocolVersion', 'command', 'inputs', 'source', 'stage', 'checks'))
    if inputs is None:
        inputs = old['inputs']
    fields(inputs, 'inputs', ('project', 'plan'))
    require(type(old['protocolVersion']) is int and old['protocolVersion'] == 1
            and old['command'] == 'analog' and old['source'] == 'vsm' and old['inputs'] == inputs,
            '原始工程、计划或实采来源不匹配')
    if old['stage'] != 'complete':
        raise EvidenceMissing(f'原生采集未完成，停在 {old["stage"]}')
    fields(old, '实采回执', ('binding', 'traceSha256', 'exitCode', 'status', 'evaluation', 'result'))
    stages = ('capture', 'nativeSdf', 'readback', 'sdfComparison', 'execution', 'waveform')
    fields(old['checks'], 'checks', (*stages, 'function'))
    if any(old['checks'][k] == 'untested' for k in stages):
        raise EvidenceMissing('原生采集缺少完整检查')
    require(all(old['checks'][k] == 'pass' for k in stages), '原生采集未通过检查')
    result, binding = old['result'], old['binding']
    fields(result, 'result', ('sdfBound', 'sdfStatus', 'sourceSha256', 'planSha256', 'projectSha256',
                              'originalsUnchanged', 'instruments', 'firmware', 'comparison', 'channels', 'groups'))
    hashes = ['projectSha256', 'modelSha256', 'sdfSha256']
    if digital is None:
        digital = 'digital' in result
    if digital:
        hashes.extend(('digitalModelSha256', 'vcdSha256'))
    fields(binding, 'binding', (*hashes, 'session', 'files', 'firmware'))
    require(isinstance(binding['session'], str) and re.fullmatch('[0-9a-f]{32}', binding['session']), '采集会话不符')
    require(isinstance(binding['files'], dict) and isinstance(binding['firmware'], dict), '证据清单格式不符')
    signatures = [old['traceSha256'], *(binding[k] for k in hashes),
                  *binding['files'].values(), *binding['firmware'].values()]
    require(all(isinstance(s, str) and re.fullmatch('[0-9a-f]{64}', s) for s in signatures), '实采摘要格式不符')
    require(result['sdfBound'] is True and result['sdfStatus'] == 'pass' and result['originalsUnchanged'] is True
            and result['sourceSha256'] == inputs['project'] and result['planSha256'] == inputs['plan']
            and result['projectSha256'] == binding['projectSha256'], '原生绑定信息不匹配')
    return old


class AnalogReview:
    """Validate the shared clock once. Session review can then diagnose each group independently."""

    def __init__(self, files, receipt, *, inputs=None, plan=None):
        analog_receipt(receipt, inputs, 'digital' in plan if plan is not None else None)
        self.files, self.receipt = files, receipt
        self.native, self.window, self.binding = receipt['result'], receipt['evaluation'], receipt['binding']
        self.groups = capture_io.analog_groups(self.native['instruments'])
        self.mixed = any(r['kind'] == 'digitalRecorder' for _, r in self.groups)
        self.session = self.binding['session']
        self.start, self.end, self.step = (self.window[k] for k in ('startPs', 'endPs', 'maxStepPs'))
        self.digital = {}
        self.source = self.native['sourceModel']
        if plan is not None:
            require((self.start, self.end, self.step) == (plan.get('startPs', 0), plan['endPs'], plan['maxStepPs'])
                    and self.source == plan.get('source'), '模拟采集时窗、步长或激励与原计划不符')
            self.source = plan.get('source')
        require(all(type(n) is int for n in (self.start, self.end, self.step)) and 0 <= self.start < self.end <= 3600*10**12
                and 0 < self.step <= self.end and self.step == self.native['requestedMaxStepPs']
                and self.window['timeUnit'] == 'ps' and self.native['unit'] == 'V' and self.native['reference'] == 'GND'
                and self.native['sampler'] == 'SPICE.accept', '模拟时窗、单位、步长或采样方式不符')
        require(self.mixed == ('digital' in self.native) == ('digitalModelSha256' in self.binding)
                == ('vcdSha256' in self.binding), '数模同窗记录器声明不符')
        require(self.binding['modelSha256'] == ANALOG_SHA256
                and (not self.mixed or self.binding['digitalModelSha256'] == WAVE_SHA256), '记录器模型摘要不符')
        names = {name for name, _ in self.groups}
        expected = names | {name[:-4] + '.in' for name in names if name.startswith('analog-')}
        fields(self.binding['files'], 'binding.files', expected)
        require(set(self.binding['files']) == expected and not any(p.name not in expected
                for pattern in ('*.raw', 'analog-*.in') for p in files.root.glob(pattern)), '采集组集合与绑定不符')
        require(len(self.native['groups']) == len(expected) - len(names), '模拟采样组数不符')

    def read_group(self, index, emit, voltages=None):
        name, record = self.groups[index]
        path = self.files(name)
        group = int(path.stem.split('-')[1])
        channels, props = record['channels'], record['properties']
        require(props['PRQGROUP'] == str(group) and props['PRQSTOP'] == str(self.end), f'{name} 组号或目标时刻不符')
        if record['kind'] == 'digitalRecorder':
            require(props['MODDLL'] == DigitalTap.dll, f'{name} 数字模型不符')
            part, stats = parse_group(path, group, channels, self.start, self.end)
            self.digital.update(part)
            info = {'frames': stats['rawCount'], 'firstPs': 0}
        else:
            require(props['MODDLL'] == AnalogTap.dll and props['PRQSTEP'] == str(self.step) and
                    props['PRQCOUNT'] == str(len(channels)) and props['PRQSOURCE'] == str(record['sourcePin']),
                    f'{name} 模拟模型或采样参数不符')
            config = path.with_suffix('.in').name
            text = capture_io.config_text(record, {'source': self.source}, self.session)
            require(self.files(config, self.binding['files'][config]).read_bytes() == text.encode('ascii'),
                    f'{config} 与采集会话或激励不符')
            stats = capture_io.analog_group(path, self.session, group, channels, self.window, emit, voltages)
            require(stats == self.native['groups'][group], f'{name} 采样统计与原报告不符')
            info = {'frames': stats['frames'], 'firstPs': stats['startPs'], 'lastPs': stats['endPs']}
        # Parse first so an absent END remains a gap, even with an out-of-date digest.
        require(self.files.inputs[name] == self.binding['files'][name], f'{name} 原始帧摘要不符')
        return info

    def verify_exports(self, csv_sha):
        self.files('analog.csv', self.receipt['traceSha256'])
        require(csv_sha == self.receipt['traceSha256'], '原始回调与模拟 CSV 不匹配')
        exports = {}
        if self.mixed:
            vcd = self.files('wave.vcd', self.binding['vcdSha256'])
            exports['wave.vcd'] = to_vcd(self.digital, self.start, self.end).encode()
            require(vcd.read_bytes() == exports['wave.vcd'] and
                    self.native['digital'] == summarize(self.digital, self.start, self.end), '同窗数字回调与 VCD 或统计不匹配')
        self.files.verify()
        return exports

    def read(self):
        from hashlib import sha256

        voltages = {}
        csv = io.BytesIO()
        csv.write(capture_io.CSV_HEADER)
        for i in range(len(self.groups)):
            self.read_group(i, csv.write, voltages)
        data = csv.getvalue()
        exports = self.verify_exports(sha256(data).hexdigest())
        require((self.files.root / 'analog.csv').read_bytes() == data, '重算的模拟 CSV 不符')
        exports['analog.csv'] = data
        return Capture('analog', self.start, self.end, self.digital, self.files.inputs, analog=voltages,
                       groups={name: r['channels'] for name, r in self.groups}, session=self.session,
                       source_inputs=self.receipt['inputs']), exports


def run_sessions(root, receipt, report):
    binding, result = receipt['binding'], receipt['result']
    require(report['command'] == 'run' and report['protocolVersion'] == binding['version'] == 1
            and report['inputs'] == binding['inputs'] and report['result'] == result
            and report['status'] == result['verdict'] and isinstance(receipt['files'], dict)
            and report['exitCode'] == {'pass': 0, 'fail': 1, 'untested': 3}[result['verdict']],
            'run 原始报告或输入绑定不符')
    runs = result['sessions']
    require(isinstance(runs, list) and runs and all(type(row['index']) is int and row['index'] == i
            for i, row in enumerate(runs)), 'run 会话顺序不符')
    require(not (root / 'raw').is_symlink(), 'run 原始数据目录为链接')
    return runs


def review_run(files, session, scenario):
    from .run_io import Stream, Wiring

    root = files.root
    receipt = read_json(files('replay.json'))
    runs = run_sessions(root, receipt, read_json(files('report.json')))
    binding = receipt['binding']
    require(binding['model'] == RUN_SHA256 and isinstance(receipt['waves'], list) and len(runs) == len(receipt['waves'])
            and all(isinstance(h, str) and re.fullmatch('[a-f0-9]{64}', h)
                    for h in (*receipt['waves'], receipt['events'], binding['inputs']['project'], binding['inputs']['plan'])),
            'run 模型、摘要或波形数量不符')
    if session is None:
        require(len(runs) == 1, 'run 含多个会话，须用 --session 选择一段')
        session = 0
    require(type(session) is int and 0 <= session < len(runs), 'run 会话编号越界')
    segment = runs[session]
    name = f'raw/{session}.raw'
    recorder = None
    if scenario is not None:
        require(digest(scenario) == binding['inputs']['plan'], 'run 场景摘要不符')
        recorder = Stream(Wiring(read_json(scenario)))
    capture_io.run_segment(files(name), {}, receipt['files'][name], segment, recorder=recorder)
    signature = receipt['waves'][session]
    wave = files(f'wave-{session}.vcd', signature)
    if not session and (root / 'wave.vcd').exists():
        files('wave.vcd', signature)
    if (root / 'events.json').exists():
        files('events.json', receipt['events'])
    channels, start, end, complete = capture_io.read_vcd_file(wave)
    require(complete and start == 0 and end == segment['endPs'], 'run 波形与会话时间窗不符')
    if recorder is not None:
        require(recorder.channels == channels, 'run 回调与会话波形不符')
        require(digest(scenario) == binding['inputs']['plan'], 'run 场景摘要不符')
    files.verify()
    return Capture('run', start, end, channels, files.inputs, session=session, source_inputs=binding['inputs'],
                   raw_compared=recorder is not None)


def read_capture(path, *, session=None, scenario=None, pins=None):
    """Read a single clock without claiming an original-project or command-specific verdict."""
    names = ('replay.json', 'analog.report.json', 'wave.report.json', 'session.json')
    receipts = [name for name in names if (path / name).is_file()] if path.is_dir() else []
    require(len(receipts) <= 1, '目录混有不同采集回执')
    if path.is_dir() and not receipts:
        raise EvidenceMissing('缺少 run、analog 或 wave 回执')
    if receipts != ['replay.json']:
        require(session is None and scenario is None, '--session 和 --scenario 只适用于 run 目录')
    require(not path.is_dir() or pins is None, '--pins 只适用于独立 PRQ1')
    require(receipts != ['session.json'], '请单独指定某一段的 VCD')
    try:
        if receipts == ['replay.json']:
            return review_run(CaptureFiles(path), session, scenario)
        if receipts == ['analog.report.json']:
            files = CaptureFiles(path)
            doc = read_json(files('analog.report.json'))
            if doc.get('stage') != 'complete':
                raise EvidenceMissing('模拟采集未完成')
            return AnalogReview(files, doc).read()[0]
        return read_digital(path, pins)
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError(f'采集回执字段或类型错误 {exc}') from exc
