"""Run a fixed prq command in a fresh trial and checkpoint only complete evidence."""

from pathlib import Path
import shutil
import subprocess
import sys
from threading import Lock
from time import monotonic

from .evidence_io import EvidenceMissing, ROOT, canonical, digest, fingerprint
from .validation import read_json, require
from . import __version__, diagnostics
from .batch_plan import compare, number, snapshot, tree


REPORTS = {'extract': 'extract.json', 'wave': 'wave.report.json', 'run': 'report.json', 'analog': 'analog.report.json'}
_reader = Lock()


def runtime(command):
    code = [ROOT / 'prq.py', *(ROOT / 'proteus_compose').glob('*.py'),
            *(ROOT / 'vendor/proteus-auto/core').glob('*.py')]
    model = {'extract': None, 'run': 'PRQ_RUN', 'wave': 'PRQ_WAVE', 'analog': 'PRQ_ANALOG'}[command]
    dll = ROOT / 'proteus_compose/resources/vsm' / f'{model}.DLL'
    return dict(command=command, version=__version__, python=sys.version.split()[0], model=model,
                modelSha256=digest(dll) if model and dll.is_file() else None,
                codeSha256=fingerprint({f.relative_to(ROOT).as_posix(): digest(f) for f in code}))


def problem(exc):
    if isinstance(exc, subprocess.TimeoutExpired):
        return 3, dict(signal='timeoutSeconds', expected=exc.timeout, actual=None, reason='子命令超时，保留本轮现场')
    code = 3 if isinstance(exc, EvidenceMissing) else 1 if isinstance(exc, (ValueError, AssertionError)) else 2
    return code, dict(signal=getattr(exc, 'filename', None) or 'input', expected=None, actual=None,
                      reason=str(exc) or type(exc).__name__)


def _get(report, path):
    value = report
    for key in path.split('.'):
        if isinstance(value, dict):
            value = value.get(key)
        elif isinstance(value, list) and key.isdecimal():
            # A step is identified by its own index, even if the receipt is reordered.
            found = [v for v in value if isinstance(v, dict) and v.get('index') == int(key)]
            value = found[0] if len(found) == 1 else None
        else:
            return None
    return value


def evaluate(report, expect):
    rows = []
    for path, spec in expect.items():
        actual = _get(report, path)
        value, tol = (spec['value'], spec['tolerance']) if isinstance(spec, dict) else (spec, 0)
        if actual is None:
            verdict = 'untested'
        elif number(actual) and number(value):
            verdict = 'pass' if abs(actual - value) <= tol else 'fail'
        else:
            verdict = 'pass' if canonical(actual) == canonical(value) else 'fail'
        item = dict(signal=path, expected=value, tolerance=tol, actual=actual, status=verdict)
        if path.startswith('result.steps.'):
            step = _get(report, '.'.join(path.split('.')[:3]))
            if isinstance(step, dict):
                item['alignment'] = {k: step.get(k) for k in ('index', 'session', 'startPs', 'endPs')}
        elif path.startswith('result.channels.') and path.endswith(('.crossingPs', '.riseTimePs')):
            channel, metric = path.rsplit('.', 1)
            data = _get(report, channel)
            if isinstance(data, dict):
                item['alignment'] = {k: data.get(k) for k in ('triggerPs', 'startPs', 'endPs')}
                bounds = data.get(metric.removesuffix('Ps') + 'RangePs')
                if bounds is not None and number(actual) and number(value):
                    require(isinstance(bounds, list) and len(bounds) == 2 and all(map(number, bounds))
                            and bounds[0] <= actual <= bounds[1], f'{path} 插值与采样区间冲突')
                    item['rangePs'] = bounds
                    left, right = bounds
                    if left >= value - tol and right <= value + tol:
                        item['status'] = 'pass'
                    elif left > value + tol or right < value - tol:
                        item['status'] = 'fail'
                    else:
                        item.update(status='untested', reason='原始采样区间跨越容差边界')
        rows.append(item)
    return rows


def _invoke(work, args, dest, timeout):
    name = args[0]
    flags = ['-B', '-X', 'utf8'] + (['-S'] if sys.flags.no_site else [])
    command = [sys.executable, *flags, str(ROOT / 'prq.py'), *map(str, args), '-o', str(dest)]
    diagnostics.write_new(work / f'{name}.argv.json', command)
    stdout = work / f'{name}.stdout.json'
    with stdout.open('xb') as log, (work / f'{name}.stderr').open('xb') as err:
        proc = subprocess.run(command, stdout=log, stderr=err, timeout=timeout, cwd=work)
    if not stdout.stat().st_size:
        raise OSError(f'{name} 未输出回执，见 {err}')
    report = read_json(stdout)
    require(isinstance(report, dict) and report.get('command') == name and report.get('protocolVersion') == 1
            and type(report.get('exitCode')) is int and proc.returncode in (0, 1, 2, 3)
            and proc.returncode == report['exitCode'] and report.get('status') == ('pass', 'fail', 'untested', 'untested')[proc.returncode],
            f'{name} 标准输出与退出码冲突')
    receipt = dest if name == 'extract' else dest / REPORTS.get(name, 'edit.report.json')
    if not proc.returncode and not receipt.is_file():
        raise EvidenceMissing(f'{name} 缺少落盘报告 {receipt}')
    if receipt.is_file():
        require(canonical(report) == canonical(read_json(receipt)), f'{name} 标准输出与落盘报告不一致')
    return report


def _verify_inputs(work, source):
    for name, sha in source.inputs.items():
        if name == 'replay':
            require(fingerprint(tree(work / name)) == sha == fingerprint(tree(source.replay)), '原始证据或副本有变化')
        else:
            require(digest(work / name) == sha == digest(source.sources[name]), f'输入或副本有变化 {name}')


def _resume(old, work, key):
    if old is None:
        return False
    try:
        record = old / 'complete.json'
        if old.is_symlink() or record.is_symlink() or not record.is_file():
            return False
        checkpoint = read_json(record)
        if not isinstance(checkpoint, dict) or checkpoint.get('key') != key:
            return False
        for name in ('input.json', 'trial.json'):
            path = old / name
            if path.is_symlink() or checkpoint.get(name) != digest(path):
                return False
        previous = read_json(old / 'trial.json')
        if not isinstance(previous, dict) or previous.get('exitCode') != 0 or previous.get('key') != key:
            return False
        manifest = tree(old / 'work')
        if manifest != checkpoint.get('files') or not manifest:
            return False
    except (OSError, ValueError, EvidenceMissing):
        return False
    shutil.copytree(old / 'work', work, symlinks=True)
    require(tree(work) == manifest, '复制续跑证据时发生变化')
    return True


def _child_failure(trial, report, work):
    first = (report.get('evaluation') or {}).get('firstDifference')
    if not first and report['command'] == 'wave' and report.get('source') == 'replay':
        observed = report.get('binding', {}).get('raw')
        if isinstance(observed, dict):
            saved = read_json(work / 'replay/wave.report.json')['binding'].get('raw')
            if isinstance(saved, dict):
                for name in sorted(saved.keys() | observed.keys()):
                    if saved.get(name) != observed.get(name):
                        first = dict(signal=name, expected=saved.get(name), actual=observed.get(name),
                                     reason=f'{name} 原始回调摘要不符')
                        break
    if not first:
        diag = next(iter(report.get('diagnostics', [])), {})
        first = dict(signal=diag.get('object') or report['command'], expected=diag.get('expected'),
                     actual=diag.get('actual'), reason=report.get('error') or diag.get('message') or '子命令失败')
    first.setdefault('reason', first.get('message') or report.get('error') or '子命令失败')
    trial.update(exitCode=report['exitCode'], firstDifference=first, stage=report['stage'])


def _measure(plan, row, source, trial, work, reuse):
    action = plan['command']
    desktop = plan['backend'] == 'desktop'
    timeout = plan['limits']['timeoutSeconds']
    project = work / 'project' / Path(source.sheet['source']['path']).name
    if not reuse:
        for name, path in source.sources.items():
            target = work / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, target)
        if source.replay:
            shutil.copytree(source.replay, work / 'replay', symlinks=True)
    _verify_inputs(work, source)
    if row.get('edit'):
        change, = trial['changes']
        args = ['edit', project, '--sha256', digest(project), '--set', change['field'], change['before'], change['after']]
        edit = read_json(work / 'edit.stdout.json') if reuse else _invoke(work, args, work / 'edit', timeout)
        if edit['exitCode']:
            return _child_failure(trial, edit, work)
        project = work / 'edit' / project.name
        measured = dict(project=str(project))
        if 'scenario' in row:
            measured['scenario'] = 'scenario.json'
        # The bundled inspector temporarily modifies sys.path during import.
        with _reader:
            actual = snapshot(work, measured)
        diffs, errors = compare(source, actual, plan['factors'], row)
        if errors or diffs != trial['changes']:
            trial.update(exitCode=1, firstDifference=errors[0] if errors else dict(
                signal='edit', expected=trial['changes'], actual=diffs, reason='副本读回变化不符'))
            return
        trial['editVerified'] = True
    trial['projectSha256'] = digest(project)
    dest = work / ('extract.json' if action == 'extract' else 'result')
    args = [action, project]
    if action != 'extract':
        args += ['--scenario' if action == 'run' else '--plan', work / 'scenario.json']
        if source.replay:
            args += ['--replay', work / 'replay']
        else:
            args += ['--timeout', timeout]
    # Desktop tools own the simulator and its cleanup. Never kill their Python driver.
    report = read_json(work / f'{action}.stdout.json') if reuse else _invoke(work, args, dest, None if desktop else timeout)
    trial.update(childRunId=report.get('runId'), checks=report.get('checks', {}), source=report.get('source', 'readback'))
    if reuse:
        trial['previousChecks'] = trial['checks']
        trial['checks'] = dict(execution='untested', capture='untested', function='untested')
    if report['exitCode']:
        return _child_failure(trial, report, work)
    require(report.get('inputs', {}).get('project') == trial['projectSha256'] == digest(project), '子命令工程摘要不符')
    if action != 'extract':
        require(report['inputs'].get('plan') == source.inputs['scenario.json'], '子命令场景摘要不符')
        if source.replay:
            require(report.get('source') == 'replay', '复判来源不符')
    _verify_inputs(work, source)
    if desktop:
        trial['rawBytes'] = sum(p.stat().st_size for p in dest.rglob('*.raw'))
        if trial['rawBytes'] > plan['limits']['rawBytesPerRun']:
            raise EvidenceMissing('实采原始数据超过单次预算')
    observations = trial['observations'] = evaluate(report, row['expect'])
    unexpected = [item for item in observations if item['status'] != 'pass']
    if unexpected:
        code = 1 if any(o['status'] == 'fail' for o in unexpected) else 3
        first = unexpected[0]
        reason = first.get('reason') or ('指标缺证' if first['status'] == 'untested' else '指标超出容差')
        trial.update(exitCode=code, firstDifference=dict(first, reason=reason))
    else:
        trial['exitCode'] = 0


def run_trial(plan, row, source, trial, out, resume):
    started = monotonic()
    folder = out / trial['directory']
    work = folder / 'work'
    old = resume / trial['directory'] if resume else None
    try:
        folder.mkdir()
        diagnostics.write_new(folder / 'input.json', trial)
        if 'exitCode' not in trial:
            reuse = _resume(old, work, trial['key'])
            if reuse:
                trial['reusedFrom'] = str(old)
            _measure(plan, row, source, trial, work, reuse)
            if trial['exitCode'] == 0:
                files = tree(work)
    except (OSError, ValueError, EvidenceMissing, subprocess.TimeoutExpired, AssertionError) as exc:
        trial['exitCode'], trial['firstDifference'] = problem(exc)
    trial['status'] = ('pass', 'fail', 'untested', 'untested')[trial['exitCode']]
    trial['elapsedSeconds'] = round(monotonic() - started, 6)
    diagnostics.write_new(folder / 'trial.json', trial)
    if trial['exitCode'] == 0:
        record = {name: digest(folder / name) for name in ('input.json', 'trial.json')}
        diagnostics.write_new(folder / 'complete.json', dict(record, key=trial['key'], files=files))
    return trial
