"""离线生成与 Windows 实验共用同一条阶段记录。"""
from contextlib import contextmanager
from ipaddress import ip_address
from math import isfinite
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from time import perf_counter
from types import SimpleNamespace
from zipfile import ZipFile

from . import artifacts
from .compiler.project import build
from .driver.converge import converge
from .spec import loader


def _load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def _write(path, data):
    # 运行目录由本次独占，每个阶段结束时替换快照，保留最近的完整记录。
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


@contextmanager
def _stage(report, root, name):
    row = dict(stage=name, ok=False)
    report['stages'].append(row)
    start = perf_counter()
    try:
        yield row
        row['ok'] = row.get('all_ok', True)
    except Exception as exc:
        row['error'] = str(exc)
        raise
    finally:
        row['seconds'] = perf_counter() - start
        _write(root / 'run.json', report)


def _prepare(plan, root, report):
    with _stage(report, root, 'build'):
        p = loader.load(plan)
        project = build(p, root / 'build', offline=True)
    with _stage(report, root, 'verify'):
        if not artifacts.compare(p, project.topo, strict=True)['ok']:
            raise ValueError('离线工程严格回读失败')
    with _stage(report, root, 'package'):
        artifacts.package(p, project.topo, root / 'project.zip')
    return p, project.topo.name


_START = r'''
$ErrorActionPreference='Stop'
if(Get-Process eNSP_Client -ErrorAction SilentlyContinue){throw 'Close existing eNSP project first'}
if($env:FORGE_RETRY){
    $user=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    if(-not $user.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'Retry requires elevation'}
    & $env:FORGE_RETRY | Out-Null
}
$p=Start-Process -FilePath $env:FORGE_CLIENT -WorkingDirectory (Split-Path $env:FORGE_CLIENT) -ArgumentList ('"'+$env:FORGE_TOPO+'"') -PassThru
$w=New-Object -ComObject WScript.Shell
$end=(Get-Date).AddSeconds(40)
do {
    Start-Sleep -Milliseconds 300
    $p.Refresh()
    if($p.HasExited){throw 'eNSP exited during startup'}
    if((Get-Date) -gt $end){throw 'eNSP main window timeout'}
} until($p.MainWindowHandle -and $p.MainWindowTitle -match 'eNSP')
[void]$p.WaitForInputIdle(5000)
Start-Sleep -Seconds 2
if($env:FORGE_RETRY){
    while(-not (Get-Process eNSP_VBoxServer -ErrorAction SilentlyContinue)){
        if((Get-Date) -gt $end){throw 'VBoxServer startup timeout'}
        Start-Sleep -Milliseconds 200
    }
    $retry=Start-Process pwsh -WindowStyle Hidden -PassThru -ArgumentList '-NoProfile -Command & $env:FORGE_RETRY -RetrySeconds 35 -ReadyFile $env:FORGE_READY > $env:FORGE_BOOT_LOG 2> $env:FORGE_BOOT_ERR'
    while(-not (Test-Path -LiteralPath $env:FORGE_READY)){
        if($retry.WaitForExit(100) -or (Get-Date) -gt $end){throw 'Neighbor retry did not start, see boot.err'}
    }
}
foreach($key in @('^a','^%a')){
    if(-not $w.AppActivate($p.Id)){throw 'Cannot activate eNSP'}
    Start-Sleep -Milliseconds 400
    $w.SendKeys($key)
}
$p.Id
'''


def _powershell(*args, **env):
    try:
        result = subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', *map(str, args)],
                                capture_output=True, encoding='utf-8', errors='replace', timeout=100,
                                env={**os.environ, **env})
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Windows 操作超时') from exc
    if result.returncode:
        raise ValueError(result.stderr.strip()[-500:] or 'Windows 操作失败')
    return result.stdout.strip()


def _tasks(path):
    tasks = _load(path)
    if not isinstance(tasks, list) or not tasks:
        raise ValueError('终端任务必须是非空数组')
    for t in tasks:
        if (not isinstance(t, dict) or set(t) - {'name','x','y','target','mode','gateway','row'}
                or not isinstance(t.get('name'), str) or not re.fullmatch(r'[\w][\w.-]*', t['name'])
                or t.get('mode', 'pc') not in ('pc','sta','connected')
                or any(type(t.get(k)) is not int or not 0 <= t[k] < n for k,n in [('x',1920),('y',1080)])
                or type(t.get('row', 1)) is not int or not 1 <= t.get('row', 1) <= 5):
            raise ValueError('请检查终端名、坐标、类型和 VAP 行号')
        for k in ('target','gateway'):
            if k == 'gateway' and t.get('mode','pc') == 'pc':
                continue
            if not isinstance(t.get(k), str) or '%' in t[k]:
                raise ValueError(f'终端任务需填写 {k} 地址')
            t[k] = str(ip_address(t[k]))
    return tasks


def evidence(tasks, root, dry):
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve().parents[2] / 'win' / 'sta.ps1'
    result = dict(ok=False, dry_run=dry, cases=[], timings=[])
    for i,t in enumerate(tasks, 1):
        dest = root.resolve() / f'{i:03}.png'
        case = dict(**t, status='PLANNED' if dry else 'FAILED')
        result['cases'].append(case)
        start = perf_counter()
        try:
            if not dry:
                opts = ['-Wired'] if t.get('mode','pc') == 'pc' else ['-Gateway', t['gateway'], '-Row', t.get('row',1)]
                if t.get('mode') == 'connected':
                    opts.append('-Connected')
                _powershell('-File', script, '-Name', t['name'], '-X', t['x'], '-Y', t['y'],
                            '-Target', t['target'], '-Out', dest, '-Close', *opts)
                if not dest.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'):
                    raise ValueError('未生成终端截图')
                case.update(status='MANUAL', image=dest.name)
        except (ValueError, OSError) as exc:
            case['error'] = str(exc)
            raise
        finally:
            if not dry:
                result['timings'].append(dict(device=t['name'], command='ipconfig + ping '+t['target']+' + screenshot', seconds=perf_counter()-start))
            _write(root/'index.json', result)
    result['ok'] = True
    _write(root/'index.json', result)
    return result


def _run(args, root, report):
    from .cli import _cmd_accept
    with _stage(report, root, 'preflight'):
        tasks = _tasks(args.evidence) if args.evidence else []
        if not isfinite(args.wait) or not isfinite(args.interval) or args.wait < 0 or args.interval <= 0 or args.jobs < 1:
            raise ValueError('等待时间须非负，探测间隔和并发数须为正')
        if not args.dry_run:
            if os.name != 'nt' or not args.deploy or not args.ensp or not args.ensp.is_file():
                raise ValueError('在线运行需要 Windows、新 --deploy 目录和 --ensp 程序路径')
            if args.host not in ('127.0.0.1','localhost'):
                raise ValueError('run 的控制台必须属于启动工程的本机')
            if not str(args.deploy.resolve()).isascii() or args.deploy.exists():
                raise ValueError('--deploy 必须是全新的 ASCII 路径')
    plan, name = _prepare(args.plan, root, report)
    if args.dry_run:
        report['skipped'] = ['transfer','start','converge','accept','evidence']
        return 0
    topo = args.deploy.resolve() / name
    with _stage(report, root, 'transfer'):
        topo.parent.mkdir(parents=True, exist_ok=False)
        with ZipFile(root / 'project.zip') as archive:
            archive.extractall(topo.parent)
        if not artifacts.compare(plan, topo, strict=True)['ok']:
            raise ValueError('部署目录回读失败')
    with _stage(report, root, 'start'):
        script = Path(__file__).resolve().parents[2] / 'win' / 'ar_boot.ps1'
        report['pid'] = int(_powershell('-Command', _START, FORGE_CLIENT=str(args.ensp.resolve()),
            FORGE_TOPO=str(topo), FORGE_RETRY=str(script) if args.retry_neighbors else '',
            FORGE_READY=str(root.resolve()/'boot.ready'),
            FORGE_BOOT_LOG=str(root.resolve()/'boot.log'), FORGE_BOOT_ERR=str(root.resolve()/'boot.err')))
    with _stage(report, root, 'converge'):
        ready = converge(plan, topo, host=args.host, jobs=args.jobs, wait=args.wait, interval=args.interval)
        _write(root/'converge.json', ready)
        report['timings'].extend(dict(t, stage='converge') for t in ready['timings'])
        if not ready['ok']:
            raise ValueError('未收敛 ' + ', '.join(ready['pending']))
    with _stage(report, root, 'accept') as row:
        path = root/'accept.json'
        code = _cmd_accept(SimpleNamespace(plan=args.plan, topo=topo, host=args.host, jobs=args.jobs,
                           saved_project=None, changed=None, resume=None, json=path,
                           endpoints=getattr(args, 'endpoints', False)), plan)
        accepted = _load(path)
        report['timings'].extend(dict(t, stage='accept') for t in accepted['timings'])
        row['all_ok'] = accepted['all_ok']
    with _stage(report, root, 'evidence'):
        if tasks:
            result = evidence(tasks, root/'screens', False)
            report['timings'].extend(dict(t, stage='evidence') for t in result['timings'])
        _write(root/'evidence.json', dict(accept='accept.json', convergence='converge.json',
               screenshots='screens/index.json' if tasks else None,
               manual=[c['title'] for c in accepted['cases'] if c['manual']]))
    return code


def benchmark(data):
    if not isinstance(data, dict) or not (data.get('timings') or data.get('stages') or
            (data.get('timings') == [] and isinstance(data.get('seconds'), (float, int)))):
        raise ValueError('报告没有计时记录')
    rows = data.get('timings', [])
    result = dict(stages=data.get('stages', []), seconds=data.get('seconds'), devices=[], commands=[])
    for row in rows:
        if not isinstance(row, dict) or not row.get('device') or not isinstance(row.get('seconds'), (int,float)):
            raise ValueError('无效设备计时记录')
        result['commands' if 'command' in row else 'devices'].append(row)
    for name in ('devices','commands'):
        result[name].sort(key=lambda t: t['seconds'], reverse=True)
    return result


def execute(args):
    if args.cmd == 'evidence':
        result = evidence(_tasks(args.tasks), args.out, args.dry_run)
    elif args.cmd == 'benchmark':
        if args.report:
            result = benchmark(_load(args.report))
        else:
            with tempfile.TemporaryDirectory() as tmp:
                data = dict(stages=[])
                start = perf_counter()
                _prepare(args.plan, Path(tmp), data)
                result = benchmark(dict(data, seconds=perf_counter()-start))
    else:
        root = args.out
        root.mkdir(parents=True, exist_ok=False)
        result = dict(ok=False, dry_run=args.dry_run, stages=[], timings=[])
        start = perf_counter()
        try:
            code = _run(args, root, result)
            result['ok'] = code == 0
        finally:
            result['seconds'] = perf_counter()-start
            _write(root/'run.json', result)
        print(root/'run.json')
        return code
    print(json.dumps(result, ensure_ascii=False))
    return 0
