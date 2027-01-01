"""Bind the inputs for native capture or replay and publish the reviewed report."""
import json
import shutil

from .evidence_io import EvidenceMissing as EvidenceMissing, digest, dump
from .native_pixels import (
    _DIGITS as _DIGITS, _FONT as _FONT, _PREFIX as _PREFIX,
    clock_us as clock_us, terminal_text as terminal_text,
)
from .native_review import _LEVEL as _LEVEL, _file, _require, _serial as _serial, program_file, review, validate


def run(args):
    project, scenario = args.project.resolve(), args.scenario.resolve()
    plan = validate(json.loads(scenario.read_text(encoding='utf-8-sig')))
    fw = program_file(project)
    inputs = dict(project=digest(project), firmware=digest(fw), scenario=digest(scenario))
    dst = args.output.resolve()
    dst.mkdir(parents=True, exist_ok=False)
    if args.replay:
        root = args.replay.resolve()
        trace = json.loads((root/'native.trace.json').read_text(encoding='utf-8'))
        _require(trace.get('inputs') == inputs and trace.get('version') == 1, '原工程、固件或场景与采集记录不符')
    else:
        from .native_desktop import collect
        root = dst
        for file, key in ((project,'project'), (fw,'firmware')):
            shutil.copyfile(file, dst/file.name)
            _file(dst, file.name, inputs[key])
        trace = dict(version=1, inputs=inputs, samples=[], videoRequested=args.video)
        try:
            collect(dst/project.name, plan, trace, args.video)
        except Exception as exc:
            trace['error'] = str(exc) or type(exc).__name__
        finally:
            dump(dst/'native.trace.json', trace)
    _require(digest(project)==inputs['project'] and digest(fw)==inputs['firmware'] and digest(scenario)==inputs['scenario'], '输入文件发生变化')
    report = review(root, plan, trace)
    report.update(command='native', inputs=inputs, source='replay' if args.replay else 'desktop',
                  traceSha256=digest(root/'native.trace.json'))
    from .diagnostics import finish
    dump(dst/'native.report.json', finish(report))
    return report
