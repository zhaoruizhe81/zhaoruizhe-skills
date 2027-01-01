"""Optional C02 cross-check. One passive mid-point probe in the voltmeter process."""

from dataclasses import replace
import os
import shutil
from uuid import uuid4

from .evidence_io import digest, evidence_file
from .validation import require
from . import analog, injection_review
from .instruments import InstrumentPlan
from .meters_pixels import MIDPOINT_PLAN as PLAN, compare_midpoint

compare = compare_midpoint


REFERENCE = 'spiceMidpointV1'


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
