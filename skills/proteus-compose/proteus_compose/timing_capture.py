"""Select one simulation clock and verify its recorded samples before timing analysis."""

import json
import re
from pathlib import Path

from .decode import load_capture
from .digital_wave import summarize
from .health_session import _run_segment, analog_groups
from .instruments import read_json, require
from .pipeline import EvidenceMissing, digest, evidence_file
from .run_decode import Decoder
from .wave_raw import parse_group


def check_decoded(path, inputs, channels, start, end, complete, decoders):
    """Recompute an optional protocol receipt. Never join timelines on timestamps alone."""
    doc = read_json(path)
    require(isinstance(doc, dict) and doc.get('command') == 'decode' and doc.get('protocolVersion') == 1
            and isinstance(doc.get('inputs'), dict) and doc['inputs'].get('capture') == inputs,
            'decode 回执未绑定同一份采集')
    result = doc.get('result')
    require(isinstance(result, dict) and result.get('timeUnit') == 'ps' and result.get('startPs') == start
            and result.get('endPs') == end and result.get('completeWindow') is complete,
            'decode 时基或窗口不符')
    cfg = result.get('decoders')
    require(isinstance(cfg, dict) and cfg and all(k in decoders and decoders[k] == v
            and v['type'] != 'crossing' for k, v in cfg.items()),
            '时序计划须包含回执中相同的解码器')
    decoder = Decoder(cfg, evidence=True)
    if decoder.positions.keys() - channels.keys():
        raise EvidenceMissing('缺少复核协议事件所需的通道')
    actual = decoder.update(channels, end, final=True)
    require(json.dumps(actual, sort_keys=True) == json.dumps(result.get('events'), sort_keys=True),
            '协议事件与同窗原始边沿不符')
    return len(actual)


def _run_channels(raw, scenario):
    from .run_io import Stream, Wiring

    # Replay only the recorder. Actual I rows belong to the trace, not to a new
    # controller run. Command scheduling is checked separately by run --replay.
    stream = Stream(Wiring(read_json(scenario)))
    rows = []
    with raw.open(encoding='ascii') as f:
        for line in f:
            if line.startswith('END '):
                require(not rows, '末次 T 后仍有回调')
                break
            if line.startswith('T '):
                stream.tick(rows)
                require(stream.now == int(line[2:]), '回调时钟与场景不符')
                rows = []
            else:
                if line.startswith('I '):
                    stream.expected.append(tuple(map(int, line.split()[1:])))
                rows.append(line)
    return stream.channels


def _run(root, session, scenario, files):
    from .run_io import SHA

    receipt = read_json(files('replay.json'))
    report = read_json(files('report.json'))
    binding, result = receipt['binding'], receipt['result']
    require(report['command'] == 'run' and report['protocolVersion'] == binding['version'] == 1
            and report['inputs'] == binding['inputs'] and report['result'] == result
            and report['status'] == result['verdict'] and binding['model'] == SHA
            and report['exitCode'] == {'pass': 0, 'fail': 1, 'untested': 3}[result['verdict']],
            'run 原始报告、输入或模型绑定不符')
    runs = result['sessions']
    require(isinstance(runs, list) and runs and isinstance(receipt['waves'], list) and len(runs) == len(receipt['waves'])
            and all(isinstance(h, str) and re.fullmatch('[a-f0-9]{64}', h)
                    for h in (*receipt['waves'], receipt['events'], binding['inputs']['project'], binding['inputs']['plan']))
            and all(type(row['index']) is int and row['index'] == i for i, row in enumerate(runs)),
            'run 会话顺序或波形数量不符')
    if session is None:
        require(len(runs) == 1, 'run 含多个会话，须用 --session 选择一段')
        session = 0
    require(type(session) is int and 0 <= session < len(runs), 'run 会话编号越界')
    require(not (root / 'raw').is_symlink(), 'run 原始数据目录为链接')
    segment = runs[session]
    name = f'raw/{session}.raw'
    raw = files(name)
    _run_segment(raw, {}, receipt['files'][name], segment)
    signature = receipt['waves'][session]
    wave = files(f'wave-{session}.vcd', signature)
    if not session and (root / 'wave.vcd').exists():
        files('wave.vcd', signature)
    # Some archived runs retain only the original callback stream and VCD.
    if (root / 'events.json').exists():
        files('events.json', receipt['events'])
    channels, start, end, complete, _ = load_capture(wave)
    require(complete and start == 0 and end == segment['endPs'], 'run 波形与会话时间窗不符')
    if scenario is not None:
        require(digest(scenario) == binding['inputs']['plan'], 'run 场景摘要不符')
        require(_run_channels(raw, scenario) == channels, 'run 回调与会话波形不符')
    info = {'kind': 'run', 'session': session, 'sourceInputs': binding['inputs'],
            'rawCompared': scenario is not None, 'wave': wave.name}
    return channels, {}, start, end, info


def _analog(root, files):
    from . import analog, wave

    doc = read_json(files('analog.report.json'))
    if doc.get('stage') != 'complete':
        raise EvidenceMissing('模拟采集未完成')
    native, window = doc['result'], doc['evaluation']
    groups = analog_groups(native['instruments'])
    probes = [r for _, r in groups if r['kind'] == 'spiceRecorder']
    mixed = len(groups) > len(probes)
    binding = analog._receipt(root, doc['inputs'], mixed)['binding']
    session = binding['session']
    start, end, step = (window[k] for k in ('startPs', 'endPs', 'maxStepPs'))
    require(all(type(n) is int for n in (start, end, step)) and 0 <= start < end and 0 < step <= end
            and step == native['requestedMaxStepPs'] and window['timeUnit'] == 'ps'
            and native['unit'] == 'V' and native['reference'] == 'GND' and native['sampler'] == 'SPICE.accept'
            and binding['modelSha256'] == analog.MODEL_SHA256
            and mixed == ('digital' in native) == ('vcdSha256' in binding)
            and (not mixed or binding['digitalModelSha256'] == wave.MODEL_SHA256),
            '模拟采集时基、单位、模型或数字通道声明不符')
    expected = {name for name, _ in groups} | {f'analog-{i:02d}.in' for i in range(len(probes))}
    require(set(binding['files']) == expected and not any(p.name not in expected
            for pattern in ('*.raw', 'analog-*.in') for p in root.glob(pattern)), '采集组集合与绑定不符')
    signals = {}
    for name, record in groups:
        path = files(name)
        index = int(path.stem.split('-')[1])
        if record['kind'] == 'digitalRecorder':
            group, _ = parse_group(path, index, record['channels'], start, end)
            signals.update(group)
        else:
            cfg = path.with_suffix('.in').name
            text = analog.config_text(record, {'source': native['sourceModel']}, session)
            require(files(cfg, binding['files'][cfg]).read_bytes() == text.encode('ascii'), '激励或会话不符')
    data = dict(window, channels={name: None for r in probes for name in r['channels']})
    voltages, stats, csv = analog.read_samples(root, probes, data, session)
    for name, sha in binding['files'].items():
        evidence_file(root, name, sha)
    require(stats == native['groups'] and files('analog.csv', doc['traceSha256']).read_bytes() == csv,
            '模拟回调与采样统计或导出值不符')
    if mixed:
        vcd = files('wave.vcd', binding['vcdSha256'])
        require(load_capture(vcd)[:4] == (signals, start, end, True)
                and native['digital'] == summarize(signals, start, end), '同窗数字回调与波形或统计不符')
    info = {'kind': 'analog', 'session': session, 'sourceInputs': doc['inputs'],
            'groups': {name: r['channels'] for name, r in groups}}
    return signals, voltages, start, end, info


def load(path: Path, *, session=None, scenario=None, pins=None):
    """No sidecar matching by name or timestamp. A directory has one receipt."""
    inputs = {}

    def files(name, expected=None):
        item = evidence_file(path, name, expected)
        inputs[name] = digest(item)
        return item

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
            digital, analog, start, end, info = _run(path, session, scenario, files)
        elif receipts == ['analog.report.json']:
            digital, analog, start, end, info = _analog(path, files)
        else:
            digital, start, end, complete, inputs = load_capture(path, pins)
            info = {'kind': 'wave' if path.is_dir() else path.suffix.lower()[1:], 'completeWindow': complete}
            if pins is not None:
                info['pins'] = pins
            return digital, {}, start, end, info, inputs
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError(f'采集回执字段或类型错误 {exc}') from exc
    for name, sha in inputs.items():
        evidence_file(path, name, sha)
    return digital, analog, start, end, dict(info, completeWindow=True), inputs
