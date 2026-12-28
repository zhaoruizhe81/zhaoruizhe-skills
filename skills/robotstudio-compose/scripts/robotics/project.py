"""Evidence bundles, deterministic reconstruction and v2 CLI dispatch."""

import hashlib
import json
import math
import shutil
import subprocess
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from planning import load

from . import audit, engine, mj
from .model import need, normalize


def encode(data):
    return json.dumps(
        data, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(',', ':')
    ).encode()


def put(file, data):
    with file.open('xb') as fp:
        fp.write(data if isinstance(data, bytes) else encode(data))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def brief(v):
    return dict(
        v,
        surfaces={
            k: {s: n for s, n in val.items() if s not in ('grid', 'u_edges', 'v_edges')}
            for k, val in v['surfaces'].items()
        },
    )


def evaluate(p, trace, backend, xml):
    v = audit.assess(p, trace)
    physical = None
    if backend == 'mujoco':
        physical = mj.evaluate(p, trace, xml)
        v['mujoco'] = {k: n for k, n in physical.items() if k != 'samples'}
        if not physical['ok']:
            v['issues'].append(
                dict(
                    code='mujoco',
                    detail='引擎检测到接触或运动偏差',
                    first=physical['contacts'][:1],
                    error=physical['max_tcp_error'],
                )
            )
            v['ok'] = False
    return v, physical


def guidance(issue):
    return {
        'wait_timeout': '核对生产信号的任务、初值、锁的当前所有者和上游事件。',
        'deadlock': '沿等待环检查持有者和释放步骤，统一申请顺序或先归还资源再等待。',
        'occupied': '核对工件占用和交接时刻，让前一台设备释放后再夹持。',
        'collision': '检查给出的对象与接触时刻，调整路径、错峰启动或增加互斥。',
        'mujoco': '核对引擎接触对、工具半径和关节误差记录。',
        'occlusion': '检查命中物体与加工面的间距，移除遮挡或调整工具位置和加工分区。',
        'infeasible': '核对可达空间、通道净宽和规划器膨胀半径。',
        'grip_miss': '检查坐标系及取件前末端与物料中心距离。',
        'predicate': '比较本次实测与原定要求，调整工艺参数后重新执行。',
        'deadline': '核对未完成的步骤、等待关系与路径耗时。',
    }.get(issue['code'], '按首个失败动作的时间和对象核对原始帧与规划。')


def attempt(raw, i, backend):
    p = normalize(raw, i)
    xml = mj.xml(p)
    tr = engine.simulate(p)
    v, physical = evaluate(p, tr, backend, xml)
    row = dict(
        index=i, changes={} if not i else p['strategies'][i - 1], ok=v['ok'], metrics=v['metrics']
    )
    if not v['ok']:
        row.update(first_unmet=v['issues'][0], suggestion=guidance(v['issues'][0]))
    payload = {'resolved.json': p, 'model.xml': xml.encode(), 'trace.json': tr, 'verdict.json': v}
    if physical is not None:
        payload['mujoco.json'] = physical
    return row, payload


def file_digest(file):
    h = hashlib.sha256()
    with file.open('rb') as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def contents(path):
    found = {}
    need(path.is_dir() and not path.is_symlink(), '证据目录缺失或为符号链接')
    for f in sorted(path.rglob('*')):
        need(not f.is_symlink(), f'证据目录含符号链接 {f.name}')
        if f.is_file() and f not in [path / 'project.zip', path / 'run.json']:
            found[f.relative_to(path).as_posix()] = file_digest(f)
    return found


def pack(path, manifest):
    expected = manifest['files']
    # Keep the candidate outside the evidence tree until the final inventory matches.
    with TemporaryDirectory(dir=path.parent) as staging:
        partial = Path(staging) / 'project.zip'
        with zipfile.ZipFile(partial, 'x', zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            for file in expected:
                archive.write(path / file, file)
            archive.writestr('run.json', encode(manifest))
        with zipfile.ZipFile(partial) as archive:
            need(archive.read('run.json') == encode(manifest), '归档运行清单不符')
            for file, digest in expected.items():
                need(sha(archive.read(file)) == digest, f'归档期间证据变化 {file}')
        digest = file_digest(partial)
        need(contents(path) == expected, '归档期间文件清单改变')
        need(not (path / 'project.zip').exists() and not (path / 'run.json').exists(), '归档输出已存在')
        partial.rename(path / 'project.zip')
        return digest


def validate_bundle(source, raw, folder, backend=None, *, candidate=None, extracted=False):
    manifest = load(folder / 'run.json') if candidate is None else candidate
    mode = manifest['backend']
    need(mode in ('kinematic', 'mujoco') and backend in (None, mode), '复判后端与证据不一致')
    need(
        manifest['version'] == 2
        and manifest['plan'] == sha(source)
        and (folder / 'plan.json').read_bytes() == source,
        '原始规划字节不符',
    )
    need(contents(folder) == manifest['files'], '证据文件清单或内容变化')
    rows = manifest['attempts']
    need(1 <= len(rows) <= 1 + len(raw.get('strategies', [])), '重试次数不合法')
    expected = {'plan.json'}
    for i, row in enumerate(rows):
        sub = folder / f'pass-{i}'
        p = normalize(raw, i)
        actual = load(sub / 'trace.json')
        v, physical = evaluate(p, actual, mode, mj.xml(p))
        need(v == load(sub / 'verdict.json'), '原始逐帧记录与判据复算有差异')
        if physical is not None:
            need(physical == load(sub / 'mujoco.json'), '引擎独立复算不符')
        # A fresh execution also catches missing observations hidden by edited aggregates.
        recomputed, files = attempt(raw, i, mode)
        need(row == recomputed and (i == len(rows) - 1 or not row['ok']), '重规划路径或验收记录不匹配')
        for k, data in files.items():
            exact = data if isinstance(data, bytes) else encode(data)
            need((sub / k).read_bytes() == exact, f'确定性复放不符 pass-{i}/{k}')
            expected.add(f'pass-{i}/{k}')
    ok = rows[-1]['ok']
    need(
        manifest['ok'] == ok and manifest['status'] == ('delivered' if ok else 'failed'),
        '最终状态与验收不符',
    )
    if manifest.get('media'):
        need(ok, '失败运行不能附交付媒体')
        expected.update(['cover.png', 'finish.png', 'run.mp4', 'report.docx'])
        from .report import verify_media

        verify_media(
            folder,
            manifest,
            manifest['files'][f'pass-{len(rows) - 1}/trace.json'],
            p,
            files['trace.json'],
            files['verdict.json'],
        )
    need(set(manifest['files']) == expected, '证据文件不完整或包含额外内容')
    if candidate is None and not extracted and ok:
        with zipfile.ZipFile(folder / 'project.zip') as z:
            need(sorted(z.namelist()) == sorted([*expected, 'run.json']), '工程压缩包成员错误')
            for k in z.namelist():
                need(sha(z.read(k)) == file_digest(folder / k), f'压缩包内外不一致 {k}')
    if not ok:
        need(not (folder / 'project.zip').exists(), '失败运行中存在交付包')
    need(contents(folder) == manifest['files'], '复验期间文件清单改变')
    return dict(
        ok=ok, status=manifest['status'], reproduced=True, backend=mode, attempts=rows, verdict=brief(v)
    )


def audit_path(source, raw, path, backend=None):
    if path.is_dir():
        return validate_bundle(source, raw, path, backend)
    # Only stage the flat files and pass-N members that this exporter can produce.
    with zipfile.ZipFile(path) as z, TemporaryDirectory() as tmp:
        root = Path(tmp)
        fixed = {'run.json', 'plan.json', 'cover.png', 'finish.png', 'run.mp4', 'report.docx'}
        stages = {
            f'pass-{i}/{member}'
            for i in range(9)
            for member in ('resolved.json', 'trace.json', 'verdict.json', 'model.xml', 'mujoco.json')
        }
        names = z.namelist()
        need(len(set(names)) == len(names) and set(names) <= fixed | stages, '归档含重复或未知路径')
        need(
            sum(info.file_size for info in z.infolist()) <= 2 * 1024**3, '工程超过 2 GiB，请在原目录复判'
        )
        for name in names:
            dest = root / name
            dest.parent.mkdir(exist_ok=True)
            with z.open(name) as src, dest.open('xb') as target:
                shutil.copyfileobj(src, target)
        result = validate_bundle(source, raw, root, backend, extracted=True)
        need(result['ok'], '失败记录不应生成工程包')
        return result


def run(raw, source, out, backend, retry=False, media=False, fps=12, speed=2.0):
    need(math.isfinite(speed) and 0.1 <= speed <= 100 and 1 <= fps <= 60, '视频速度或帧率超限')
    out.mkdir(parents=True, exist_ok=False)
    try:
        return _execute(raw, source, out, backend, retry, media, fps, speed)
    except Exception as exc:
        if not (out / 'run.json').exists():
            put(
                out / 'run.json',
                dict(
                    ok=False,
                    status='error',
                    version=2,
                    backend=backend,
                    plan=sha(source),
                    detail=str(exc),
                ),
            )
        raise


def _execute(raw, source, out, backend, retry, media, fps, speed):
    put(out / 'plan.json', source)
    rows = []
    for i in range(1 + (len(raw.get('strategies', [])) if retry else 0)):
        row, payload = attempt(raw, i, backend)
        folder = out / f'pass-{i}'
        folder.mkdir()
        for key, data in payload.items():
            put(folder / key, data)
        rows.append(row)
        if row['ok']:
            break
    manifest = dict(
        version=2,
        plan=sha(source),
        backend=backend,
        attempts=rows,
        ok=row['ok'],
        status='delivered' if row['ok'] else 'failed',
    )
    if row['ok'] and media:
        from .render import export
        from .report import document

        p, tr, v = payload['resolved.json'], payload['trace.json'], payload['verdict.json']
        manifest['media'] = export(p, tr, v, out, fps=fps, speed=speed)
        document(p, tr, v, out, manifest, file_digest(folder / 'trace.json'))
    manifest['files'] = contents(out)
    result = validate_bundle(source, raw, out, backend, candidate=manifest)
    if result['ok']:
        digest = pack(out, manifest)
        result.update(package=str(out / 'project.zip'), sha256=digest)
    try:
        put(out / 'run.json', manifest)
    except Exception:
        if result['ok']:
            (out / 'project.zip').unlink(missing_ok=True)
        raise
    return result


def dispatch(a, raw, *, prepared=None):
    root = getattr(a, 'out', None) or getattr(a, 'directory', None)
    if root and a.report:
        need(not a.report.resolve().is_relative_to(root.resolve()), '把 --report 写在工程与证据目录之外')
    source = a.plan.read_bytes()
    need(json.loads(source.decode('utf-8-sig')) == raw, '规划读取过程中发生变化')
    p = prepared[0] if prepared is not None else normalize(raw)
    base = dict(
        ok=True,
        version=2,
        plan=sha(source),
        robots=sorted(p['robots']),
        tasks={k: len(v['steps']) for k, v in p['tasks'].items()},
        checks=[c['id'] for c in p['checks']],
    )
    if a.command == 'lint':
        return base
    if a.command == 'compile':
        xml = mj.xml(p)
        a.out.mkdir(parents=True, exist_ok=False)
        put(a.out / 'resolved.json', p)
        put(a.out / 'model.xml', xml.encode())
        put(a.out / 'plan.json', source)
        return dict(base, status='compiled', directory=str(a.out))
    if a.command == 'audit':
        try:
            return audit_path(source, raw, a.directory, a.backend)
        except (
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            AttributeError,
            OSError,
            ArithmeticError,
            RuntimeError,
            zipfile.BadZipFile,
            subprocess.SubprocessError,
        ) as exc:
            return dict(ok=False, reproduced=False, detail=str(exc))
    mode = a.backend or 'kinematic'
    if a.command == 'simulate':
        need(not (a.fault or a.candidate), 'v2 模拟可用 --block SIGNAL，归档复验用 audit')
        tr = engine.simulate(p, a.block)
        v, _ = evaluate(p, tr, mode, mj.xml(p))
        return dict(brief(v), backend=mode, events=tr['events'], samples=tr['samples'])
    need(not a.install and not a.evidence, 'v2 使用 --backend，复验目录用 audit')
    need(a.timeout is None, 'v2 仿真时限由规划的 timeout 指定，--timeout 用于 ABB 进程')
    need(a.media or (a.fps is None and a.speed is None), '--fps 和 --speed 只适用于 --media')
    return run(
        raw,
        source,
        a.out,
        mode,
        a.retry,
        a.media,
        12 if a.fps is None else a.fps,
        2.0 if a.speed is None else a.speed,
    )
