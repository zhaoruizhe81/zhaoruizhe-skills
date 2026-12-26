"""Stage a one-use desktop task, transport by SSH, collect a bounded capture archive."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sysconfig
import tempfile
import zipfile

from . import live
from .build import digest, write_json
from .plan import read_json
from .verify import verify

_PS = ('windows', 'automation', 'launch', 'open', 'save', 'doctor', 'capture', 'accept')
_REMOTE = re.compile(r'[A-Za-z]:(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)+')
_PS_CMD = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File']


def scripts_dir():
    local = Path(__file__).resolve().parents[1]
    installed = Path(sysconfig.get_path('data')) / 'share/packet-tracer-labs/scripts'
    for path in (local, installed):
        if (path / 'win/pt_accept.ps1').is_file() and (path / 'xfer.sh').is_file():
            return path
    raise ValueError('安装缺少桌面脚本，请从开发目录重新安装')


def _call(command, timeout, env=None):
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, text=True, errors='replace', timeout=timeout, env=env)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('执行超时，请保留本次工作目录并检查桌面状态') from exc
    if result.returncode:
        raise ValueError(result.stdout.strip()[-1600:] or f'{command[0]} 退出 {result.returncode}')
    return result.stdout.strip()


def doctor(target, record=None):
    if record:
        return live.doctor_report(read_json(record), target)
    if os.name != 'nt':
        return dict(ok=False, status='UNKNOWN', delivery_ready=False, target=target,
                    next='在 Windows 交互桌面执行 pt_doctor.ps1 -Target '+target+
                    '，将 JSON 以 UTF-8 回传后运行 pkt-compose doctor FILE --target '+target,
                    script=str(scripts_dir() / 'win/pt_doctor.ps1'))
    data = _call(_PS_CMD + [scripts_dir() / 'win/pt_doctor.ps1', '-Target', target], 30)
    return live.doctor_report(json.loads(data), target)


def _transfer(host, remote, mode, archive):
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.@-]*', host) or not _REMOTE.fullmatch(remote):
        raise ValueError('主机别名或 Windows 工作目录格式不正确')
    env = dict(os.environ, PT_HOST=host, PT_REMOTE_DIR=remote)
    args = [archive] if mode == 'push' else [archive.name, archive]
    _call(['bash', scripts_dir() / 'xfer.sh', mode, *args], 120, env)


def _task(plan, packet, root, cycle, resaved=False):
    if root.exists() or root.is_symlink():
        raise ValueError('实测需要新的运行目录，收取已有任务请使用 --collect')
    check = verify(plan, packet, resaved)
    if not check['ok']:
        raise ValueError('原件严格检查或规划核对失败，请先运行 verify')
    task = live.job_for(plan, check['sha256'], secrets.token_hex(16), cycle, resaved)
    root.mkdir(parents=True)
    shutil.copyfile(packet, root/'input.pkt')
    if digest(root/'input.pkt') != task['packet_sha256']:
        raise ValueError('复制期间原稿发生变化')
    write_json(root/'job.json', task)
    stage = root / ('task-' + task['run_id'])
    stage.mkdir()
    for name in ('job.json', 'input.pkt'):
        shutil.copyfile(root/name, stage/name)
    for name in _PS:
        script = 'pt_' + name + '.ps1'
        shutil.copyfile(scripts_dir()/'win'/script, stage/script)
    archive = stage.with_suffix('.zip')
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for path in sorted(stage.iterdir()):
            z.write(path, path.name)
    return task, stage, archive


def _command(archive, remote):
    if not _REMOTE.fullmatch(remote):
        raise ValueError('远程目录限 C:/dir 一类无空格路径')
    return (f"$f='{remote}/{archive.name}'; $d='{remote}/{archive.stem}'; "
            f"if ((Get-FileHash -LiteralPath $f).Hash -ne '{digest(archive)}' -or (Test-Path -LiteralPath $d)) "
            "{throw 'HASH-OR-EXISTS'}; Expand-Archive -LiteralPath $f -DestinationPath $d -ErrorAction Stop; "
            'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$d/pt_accept.ps1" -Close; exit $LASTEXITCODE')


def _unpack(archive, root, job):
    allowed = {'saved.pkt', 'doctor.json', 'session.json'}
    for phase in ['first', 'reopen'] + (['cycle'] if job['cycle'] else []):
        allowed.add(f'{phase}-topology.png')
        for i, case in enumerate(job['cases'], 1):
            if case['command']:
                allowed.update(f'{phase}-case-{i:03d}.{ext}' for ext in ('json','png'))
    if archive.is_symlink() or archive.stat().st_size > 96 * 1024**2:
        raise ValueError('采集包过大或不是常规文件')
    try:
        with tempfile.TemporaryDirectory(dir=root) as tmp, zipfile.ZipFile(archive) as z:
            members = z.infolist()
            if (len(members) != len(allowed) or {m.filename for m in members} != allowed or
                    sum(m.file_size for m in members) > 96 * 1024**2):
                raise ValueError('采集包缺项、重复、过大或包含额外文件')
            for m in members:
                with z.open(m) as src, (Path(tmp)/m.filename).open('xb') as dest:
                    shutil.copyfileobj(src, dest)
            session = read_json(Path(tmp)/'session.json')
            if session['job_sha256'] != digest(root/'job.json') or session['run_id'] != job['run_id']:
                raise ValueError('采集包属于另一项任务')
            if any((root/name).exists() or (root/name).is_symlink() for name in allowed):
                raise ValueError('本轮已收取或文件冲突，用 diff 复判已有记录')
            for name in sorted(allowed):
                os.link(Path(tmp)/name, root/name)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise ValueError(f'无效采集包 {exc}') from exc


def run(plan, packet, root, *, cycle=False, resaved=False, host=None, remote_dir='C:/Users/Public', prepare=False, collect=None):
    packet, root = Path(packet), Path(root)
    remote = remote_dir.rstrip('/')
    if collect is None:
        task, stage, archive = _task(plan, packet, root, cycle, resaved)
        if host:
            _transfer(host, remote, 'push', archive)
        if prepare or host or os.name != 'nt':
            return dict(ok=False, status='UNKNOWN', stage='transferred' if host else 'prepared',
                        run_id=task['run_id'], delivery_ready=False, archive=str(archive),
                        windows=_command(archive, remote), result=f"result-{task['run_id']}.zip",
                        next='在 Windows 交互桌面运行 windows 字段中的命令，再用相同参数附加 --collect')
        _call(_PS_CMD + [stage/'pt_accept.ps1', '-Close'], 180 + 300*len(task['cases']))
        collect = Path('.')
    task = read_json(root/'job.json')
    if (not re.fullmatch('[0-9a-f]{32}',task['run_id']) or type(task['cycle']) is not bool or
            task.get('input_resaved', False) is not resaved or
            task != live.job_for(plan, digest(packet), task['run_id'], cycle, resaved) or
            digest(root/'input.pkt') != task['packet_sha256']):
        raise ValueError('工程、规划或采集参数已发生变化')
    result = root/f"result-{task['run_id']}.zip"
    if collect != Path('.'):
        result = Path(collect)
    elif host:
        _transfer(host, remote, 'pull', result)
    _unpack(result, root, task)
    report = live.review(plan, root)
    with (root/'review.json').open('x', encoding='utf-8') as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
    return report
