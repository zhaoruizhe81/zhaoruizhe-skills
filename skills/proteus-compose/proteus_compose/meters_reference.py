"""Optional C02 cross-check. One passive mid-point probe in the voltmeter process."""

from dataclasses import replace
from decimal import Decimal
import os
import re
import shutil
from uuid import uuid4

from .evidence_io import EvidenceMissing, digest, evidence_file
from .validation import require
from . import analog, injection_review
from .instruments import InstrumentPlan


REFERENCE = 'spiceMidpointV1'
PLAN = dict(schemaVersion=1, channels={'mid': 'R1.2'}, startPs=0, endPs=4_000_000_000_000,
            maxStepPs=1_000_000_000)


def planner(path, before):
    plan, positions, records = injection_review.plan(path, before)
    require(len(records) == 1 and records[0]['kind'] == 'dcVoltmeter' and
            plan.instruments[0].config == {'STATE': 2, 'LOAD': '100M'} and
            plan.instruments[0].pins == {'+': ('R1', '2'), '-': ('R2', '2')} and
            records[0]['targets']['-']['rail'] == 'GND', '同窗对照须使用分压中点对地的电压表')
    probe_plan, _, probes = analog.taps(analog.settings(PLAN), before)
    probe, = probe_plan.instruments
    extra, = probes
    # Both planners start at the first free UID. The passive probe follows the meter.
    uid = records[0]['uid'] + 1
    ref = f'$IOSCILLOSCOPE#{uid:04X}'
    extra.update(uid=uid, sdfRef=ref)
    require(probe.ref != records[0]['ref'] and not extra['sourcePin'], '对照探头位号或模式异常')
    return InstrumentPlan((*plan.instruments, replace(probe, sdf_ref=ref)), None), positions, [*records, extra]


def prepare(folder, trace):
    library = evidence_file(analog.MODEL.parent, analog.MODEL.name, analog.MODEL_SHA256)
    with library.open('rb') as src, (folder / library.name).open('xb') as dst:
        shutil.copyfileobj(src, dst)
    evidence_file(folder, library.name, analog.MODEL_SHA256)
    session = uuid4().hex
    config = folder / 'analog-00.in'
    with config.open('xb') as stream:
        stream.write(analog.config_text({'sourcePin': 0}, PLAN, session).encode('ascii'))
    trace['reference'] = dict(modelSha256=analog.MODEL_SHA256, session=session, configSha256=digest(config))
    return dict(os.environ, PRQ_ANALOG_DIR=str(folder))


def compare(folder, trace, frames, reading):
    if len(frames) < 2 or 'value' not in reading or 'resolution' not in reading:
        raise EvidenceMissing('同窗对照需要两次暂停及稳定的数值示值')
    ref = trace.get('reference')
    if not isinstance(ref, dict) or not ref.get('rawSha256'):
        raise EvidenceMissing('同窗模拟量原始回调不完整')
    session = ref.get('session')
    require(ref.get('modelSha256') == analog.MODEL_SHA256 and isinstance(ref.get('configSha256'), str) and
            isinstance(ref['rawSha256'], str) and isinstance(session, str) and
            re.fullmatch('[a-f0-9]{32}', session), '同窗模拟量记录器或会话错误')
    # Archives may omit a duplicate DLL. A local copy, when present, must match the pinned model too.
    models = folder if os.path.lexists(folder / analog.MODEL.name) else analog.MODEL.parent
    evidence_file(models, analog.MODEL.name, ref['modelSha256'])
    config = evidence_file(folder, 'analog-00.in', ref.get('configSha256'))
    require(config.read_bytes() == analog.config_text({'sourcePin': 0}, PLAN, session).encode('ascii'),
            '同窗记录器输入与被动观测配置不符')
    raw = evidence_file(folder, 'analog-00.raw', ref['rawSha256'])
    samples = analog.parse(raw, session, 0, ['mid'], PLAN)
    require(digest(raw) == ref['rawSha256'] and digest(config) == ref['configSha256'], '同窗记录读取期间变化')
    rows = []
    for frame in frames:
        at = frame['atNs'] * 1000
        start, end = at - frame['resolutionNs'] * 1000, at + frame['resolutionNs'] * 1000
        left = next((i for i in reversed(range(len(samples))) if samples[i][1] <= start), None)
        right = next((i for i, row in enumerate(samples) if row[1] >= end), None)
        if left is None or right is None:
            raise EvidenceMissing(f'模拟量未包围暂停读数 {at} ps')
        subset = samples[left:right + 1]
        gap = max(b[1] - a[1] for a, b in zip(subset, subset[1:]))
        if gap > PLAN['maxStepPs'] + 1:
            raise EvidenceMissing(f'暂停点附近的模拟量采样间隔 {gap} ps 过大')
        volts = [row[2][0] for row in subset]
        display = Decimal(str(reading['value']))
        error = max(abs(Decimal(str(v)) - display) for v in volts)
        tolerance = Decimal(str(reading['resolution'])) / 2
        require(error <= tolerance, f'{at} ps 表显与 SPICE 偏差 {error} V，容差 {tolerance} V')
        rows.append(dict(atPs=at, sequence=[left, right], sampleWindowPs=[subset[0][1], subset[-1][1]],
                         maxGapPs=gap, minV=min(volts), maxV=max(volts), maxErrorV=float(error),
                         toleranceV=float(tolerance)))
    return dict(status='pass', kind='SPICE.accept', channel='R1.2', reference='GND', samples=len(samples),
                frames=rows, binding=ref)
