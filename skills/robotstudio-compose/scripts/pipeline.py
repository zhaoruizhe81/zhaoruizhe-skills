"""Synchronous preparation, native capture and replay of a single plan."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import checks
import compile_plan
import planning
from compile_plan import digest
from evidence import fingerprints
from planning import load, require

EVIDENCE_ERRORS = (ValueError, BadZipFile, ParseError, KeyError, IndexError, TypeError, OSError)


class _Rejected(Exception):
    """A completed check returned a negative verdict."""


def _files(directory):
    mode = directory.name
    return directory/(mode+'.json'), directory/'build.log', directory/(mode+'.manifest.json')


def _present(path):
    return path.is_file() and not path.is_symlink()


def _wait(directory, deadline, *, assembly=False):
    trace, log, manifest = _files(directory)
    # Session.cs publishes the manifest last, including for incomplete runs.
    while not _present(manifest):
        if assembly and _present(trace):
            failure = load(trace)
            if failure.get('ok') is False and 'package' not in failure:
                raise _Rejected(f"{directory.name} 建站或解包失败 {failure.get('error')}，检查 {log}")
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError(f'等待 {manifest} 超时，检查 {log}')
        time.sleep(min(.5, left))
    require(_present(trace) and _present(log), f'{manifest} 缺少轨迹或日志')
    return load(manifest)


_POWERSHELL = ['powershell.exe', '-NoProfile', '-NonInteractive']


def shell_env(**values):
    # A parent pwsh 7 module path hides Windows PowerShell 5.1's Get-FileHash.
    return {**{k: v for k, v in os.environ.items() if k.upper() != 'PSMODULEPATH'}, **values}


def _script(directory, install, timeout, doctor=False):
    command = [*_POWERSHELL, '-File', str(directory/'run.ps1'), '-Install', str(install)]
    if doctor:
        command.append('-Doctor')
    # Keep the GUI child from holding a capture pipe open after PowerShell exits.
    log = directory/('doctor.log' if doctor else 'launcher.log')
    with log.open('xb') as stream:
        result = subprocess.run(command, env=shell_env(), stdout=stream, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, timeout=timeout)
    if result.returncode:
        step = 'run.ps1 -Doctor' if doctor else 'run.ps1'
        raise _Rejected(f'{step} 退出码 {result.returncode}，详见 {log}')
    if doctor:
        info = json.loads(log.read_text(encoding='utf-8-sig', errors='replace'))
        stage = load(directory/'stage.json')
        if (info.get('desktop') is not True or info.get('launchable') is not True or
                info.get('mode') != stage['mode'] or info.get('run') != stage['run']):
            raise _Rejected(f'桌面预检未通过或运行标识不符，详见 {log}')
        return info


# All variable data travels outside the command. Hold the process handle while
# checking identity and asking that same instance to close its main window.
_CLOSE = r'''
$ErrorActionPreference = 'Stop'
$p = Get-Process -Id ([int]$env:RSQ_PID)
$null = $p.Handle
$session = (Get-Process -Id $PID).SessionId
$proc = Get-CimInstance -ClassName Win32_Process -Filter ('ProcessId = ' + $p.Id)
$expected = [string][char]34 + $env:RSQ_EXE + [char]34 + ' /emptyStation /addin:' + [char]34 + $env:RSQ_ADDIN + [char]34
if ($session -le 0 -or $p.SessionId -ne $session -or
    $p.StartTime.ToUniversalTime().ToString('o') -cne $env:RSQ_STARTED -or
    ![string]::Equals($p.MainModule.FileName, $env:RSQ_EXE, [StringComparison]::OrdinalIgnoreCase) -or
    ![string]::Equals($proc.CommandLine.TrimEnd(), $expected, [StringComparison]::OrdinalIgnoreCase) -or $p.HasExited) {
    throw 'RobotStudio process does not match this launch'
}
if (!$p.CloseMainWindow()) { throw 'CloseMainWindow failed' }
if (!$p.WaitForExit([int]$env:RSQ_WAIT)) { throw 'RobotStudio did not exit in time' }
if ($p.ExitCode -ne 0) { throw ('RobotStudio exit code ' + $p.ExitCode) }
'''


def _close(directory, install, launch, timeout, addin='CellBuilder.rsaddin'):
    wait = min(timeout, 30)
    env = shell_env(RSQ_PID=str(launch['pid']), RSQ_STARTED=launch['started'],
               RSQ_EXE=str(install/'Bin64/RobotStudio.exe'), RSQ_ADDIN=str(directory/addin),
               RSQ_WAIT=str(max(1, int(wait*1000))))
    try:
        result = subprocess.run([*_POWERSHELL, '-Command', _CLOSE], env=env, timeout=wait+10,
                                capture_output=True, text=True, errors='replace')
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('本轮 RobotStudio 关闭检查出错，未确认退出，已停止') from exc
    if result.returncode:
        raise RuntimeError('未确认本轮 RobotStudio 正常关闭，已停止。'+result.stderr.strip())


def _capture(directory, install, timeout, row, save, generated, *, assembly=False):
    mode = directory.name
    config = directory/'stage.json'
    stage = load(config)
    fingerprint = digest(config)
    require(stage['mode'] == mode and all(stage[k] == generated[k] for k in ('run', 'plan', 'package')),
            f'{mode} 的 stage.json 与本轮生成记录不符')
    identity = directory/'launch.json'
    require(not identity.exists() and not identity.is_symlink(), f'{identity} 已存在')
    row.update(close='skipped', launcher=str(directory/'launcher.log'))
    deadline = time.monotonic() + timeout
    _script(directory, install, timeout)
    require(_present(identity), f'缺少 {identity}，未请求关闭')
    launch = load(identity)
    require(launch['run'] == stage['run'] and launch['mode'] == mode and launch['stage'] == fingerprint
            and type(launch['pid']) is int and launch['pid'] > 0
            and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{7}Z', launch['started']),
            f'{identity} 身份不符，未请求关闭')
    row.update(launch=launch, close='pending')
    manifest = None
    try:
        save()
        manifest = _wait(directory, deadline, assembly=True) if assembly else _wait(directory, deadline)
        row['manifest_sha256'] = digest(_files(directory)[2])
    except (Exception, KeyboardInterrupt) as exc:
        row['capture_error'] = str(exc)
        raise
    finally:
        row['close'] = 'skipped'
        require(_present(identity) and load(identity) == launch and digest(config) == fingerprint,
                f'{mode} 启动身份变化，已停止，未请求关闭')
        if manifest is not None:
            require(all(manifest.get(k) == launch[k] for k in ('mode', 'run', 'pid', 'started'))
                    and Path(manifest['workspace']) == directory, f'{mode} 清单与本轮进程不符，未请求关闭')
        row['close'] = 'fail'
        if assembly:
            _close(directory, install, launch, timeout, 'AssemblyObserver.rsaddin')
        else:
            _close(directory, install, launch, timeout)
        row['close'] = 'pass'
    return manifest


def _accept(p, meta, directory, row):
    trace, log, path = _files(directory)
    row.update(trace=str(trace), manifest=str(path), log=str(log))
    fingerprint = digest(path)
    require(row.setdefault('manifest_sha256', fingerprint) == fingerprint, f'{path} 在采集后发生变化')
    return checks.accept(p, meta, trace, directory.name)


def _recheck(inputs, stages, result):
    for path, expected in inputs.items():
        require(_present(path) and digest(path) == expected, f'验收后文件缺失或变化 {path}')
    for mode in ('first', 'reopened'):
        row = stages[mode]
        accepted, repeated = row['result'], result[mode]
        require(all(accepted.get(k) == repeated.get(k) for k in ('run', 'plan', 'package', 'session', 'trace_file', 'files')),
                f'{mode} 单轮验收与复判来源不符')
        expected = accepted.get('files', {})
        for name in expected:
            require(_present(Path(name)), f'验收文件缺失或类型变化 {name}')
        current = fingerprints(row['trace'], mode)
        require(accepted['sha256'] == repeated['sha256'] == current[row['trace']], f"轨迹指纹变化 {row['trace']}")
        require(row['manifest_sha256'] == current[row['manifest']], f"清单指纹变化 {row['manifest']}")
        if accepted.get('session'):
            for name in sorted(expected.keys() | current.keys()):
                require(expected.get(name) == current.get(name), f'验收后文件发生变化 {name}')


def run(plan, out, install=None, evidence=None, timeout=1800, *, review=False):
    """Always create a fresh report. Only a successful archive is a delivery."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    out = out.resolve()
    mode = 'native' if install is not None else 'evidence' if evidence is not None else 'offline'
    stages = {k: dict(status='pending') for k in
              ('preflight', 'generate', 'doctor', 'verify', 'first', 'reopened', 'diff', 'package')}
    report = dict(ok=False, delivered=False, status='running', mode=mode, directory=str(out), stages=stages)

    def save():
        temp = out/'run.json.tmp'
        with temp.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write('\n')
        temp.replace(out/'run.json')

    def start(name):
        report['current'] = name
        save()
        return stages[name]

    def passed(result):
        row = stages[report['current']]
        row['result'] = result
        if result.get('ok') is not True:
            unmet = result.get('first_unmet') or {}
            raise _Rejected(unmet.get('reason') or result.get('reason') or '判据未通过')
        row['status'] = 'pass'

    def finish(status):
        report.pop('current', None)
        report.update(status=status, ok=status in ('staged', 'delivered'), delivered=status == 'delivered')
        save()
        return report

    try:
        start('preflight')
        require(install is None or evidence is None, '--install 和 --evidence 互斥')
        require(type(timeout) in (float, int) and math.isfinite(timeout) and timeout > 0, 'timeout 需为正数')
        require(install is None or sys.platform == 'win32', '--install 需要 Windows 交互桌面')
        plan = Path(plan).resolve()
        plan_hash = digest(plan)
        p = planning.read_plan(plan,check_schedule=evidence is not None)
        report.update(plan=plan_hash, name=p['name'])
        root = Path(evidence).resolve() if evidence is not None else out
        first, reopened = root/'first', root/'reopened'
        candidate = root/(p['name']+'.rspag')
        if evidence is not None:
            passed(dict(ok=True,scope='只校验原规划与联锁，按原始运行证据复判'))
            report['evidence'] = str(root)
            for key in ('generate', 'doctor'):
                stages[key].update(status='skipped', reason='复判已有证据')
            for key, paths in [('verify', [candidate]), ('first', _files(first)), ('reopened', _files(reopened))]:
                missing = [str(path) for path in paths if not _present(path)]
                if missing:
                    stages[key]['missing'] = missing
            if any('missing' in row for row in stages.values()):
                if review:
                    name, row = next((k, r) for k, r in stages.items() if 'missing' in r)
                    report['first_unmet'] = dict(stage=name, reason='缺少原生证据', missing=row['missing'])
                return finish('pending')
        else:
            def ready(result):
                require(result['plan']==plan_hash,'预检期间规划指纹变化')
                passed(result)
                start('generate')
            try:
                generated = compile_plan.stage(plan, p, first, before_build=ready)
            except compile_plan.PreflightFailure as exc:
                report['first_unmet'] = exc.report['first_unmet']
                passed(exc.report)
            require(generated['plan'] == plan_hash and generated['package'] == '', '首跑生成记录不符')
            passed({'ok': True, **generated})
            if install is None:
                return finish('staged')
            install = Path(install).resolve()
            start('doctor')
            passed({'ok': True, **_script(first, install, timeout, doctor=True)})
            manifest = _capture(first, install, timeout, start('first'), save, generated)
            packages = list((first/'Output').glob('*/'+candidate.name))
            require(len(packages) == 1 and _present(packages[0]), '首跑需生成唯一的 '+candidate.name)
            with packages[0].open('rb') as src, candidate.open('xb') as dst:
                shutil.copyfileobj(src, dst)
            require(digest(candidate) == manifest['package'], '首跑包与采集清单不符')

        start('verify')['candidate'] = str(candidate)
        meta = checks.verify(plan, p, candidate)
        passed(meta)
        require(meta['plan'] == plan_hash, '回读期间规划指纹变化')
        inputs = {plan: plan_hash, candidate: meta['package']}
        passed(_accept(p, meta, first, start('first')))
        row = start('reopened')
        if install is not None:
            replay = compile_plan.stage(plan, p, reopened, candidate)
            row['generated'] = replay
            require(replay['run'] != generated['run'] and replay['plan'] == plan_hash and
                    replay['package'] == digest(reopened/'candidate.rspag') == meta['package'], '复开会话或副本不符')
            _capture(reopened, install, timeout, row, save, replay)
        passed(_accept(p, meta, reopened, row))

        start('diff')
        result = checks.diff(p, meta, first/'first.json', reopened/'reopened.json')
        passed({k: v for k, v in result.items() if k not in ('first', 'reopened')})
        start('package')
        _recheck(inputs, stages, result)
        archive = out/'delivery.zip'
        with TemporaryDirectory(dir=out) as tmp:
            pending = Path(tmp)/'delivery.zip.tmp'
            packaged = checks.package(p, meta, result, candidate, pending)
            if packaged['ok'] is True:
                require(_present(pending) and digest(pending) == packaged['sha256'] and
                        packaged['candidate'] == inputs[candidate], '交付 ZIP 缺失或指纹不符')
                _recheck(inputs, stages, result)
                # Windows rename refuses an existing target. POSIX rename replaces it.
                if os.name == 'nt':
                    pending.rename(archive)
                else:
                    os.link(pending, archive)
                packaged['file'] = str(archive)
            passed(packaged)
        return finish('delivered')
    except (Exception, KeyboardInterrupt) as exc:
        if 'current' not in report:
            raise
        failed = report['current']
        stage = stages[failed]
        unmet = stage.get('result', {}).get('first_unmet') or {}
        if review:
            report['first_unmet'] = dict({'stage': failed}, **unmet)
            report['first_unmet'].setdefault('reason', str(exc) or type(exc).__name__)
        if isinstance(exc, _Rejected) and unmet.get('status') == 'pending':
            stage.update(status='pending', reason=str(exc))
            if 'missing' in unmet:
                stage['missing']=unmet['missing']
            return finish('pending')
        stage.update(status='fail', error=type(exc).__name__, reason=str(exc))
        invalid_evidence = review and evidence is not None and isinstance(exc, EVIDENCE_ERRORS)
        for row in stages.values():
            if row['status'] == 'pending':
                row.update(status='skipped', reason=failed+' 未通过')
        report['failed'] = failed
        finish('failed')
        if isinstance(exc, _Rejected) or invalid_evidence:
            return report
        raise
