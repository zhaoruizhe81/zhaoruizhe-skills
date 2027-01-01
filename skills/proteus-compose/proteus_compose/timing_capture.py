"""Adapt a single verified recorder clock to the timing and protocol assertions."""

import json
from pathlib import Path

from .evidence_io import EvidenceMissing
from .validation import read_json, require
from .capture_review import read_capture
from .run_decode import Decoder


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


def load(path: Path, *, session=None, scenario=None, pins=None):
    capture = read_capture(path, session=session, scenario=scenario, pins=pins)
    info = dict(kind=capture.kind, completeWindow=capture.complete)
    if capture.session is not None:
        info.update(session=capture.session, sourceInputs=capture.source_inputs)
    if capture.kind == 'run':
        info.update(rawCompared=capture.raw_compared, wave=f'wave-{capture.session}.vcd')
    elif capture.kind == 'analog':
        info['groups'] = capture.groups
    elif pins is not None:
        info['pins'] = pins
    return capture.digital, capture.settled(), capture.start_ps, capture.end_ps, info, capture.inputs
