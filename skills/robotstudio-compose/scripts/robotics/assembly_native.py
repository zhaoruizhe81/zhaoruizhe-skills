"""RobotStudio 6.08 custom mechanisms: first build, isolated unpack and observation."""

import json
import os
import shutil
import subprocess
import uuid
from zipfile import ZIP_DEFLATED, ZipFile

import pipeline
import station
from compile_plan import ROOT
from planning import load, require

from . import assembly_audit, controller
from .assembly_evidence import accept, independent, required_files, snapshot
from .assembly_station import verify_geometry
from .machine import resolve, review_trace
from .project import encode, file_digest, put, sha

SOURCES = ROOT / 'scripts' / 'assembly608'
COMMON = ('run.ps1', 'AssemblyObserver.rsaddin', 'AssemblyObserver.cs', 'Contract.cs')
BUILDER = ('Builder.cs', 'AssemblyProcess.cs')


def prepare(raw, source, root, *, defer_review=False):
    a, p, _ = resolve(raw, root)
    require(
        not p.get('inputs') or 'native_choice' in p, '原生反馈须声明 native_choice；多次采样使用 control'
    )
    choice = {}
    if 'native_choice' in p:
        trace, other = controller.choice_arms(a, p)
        trace['alternate'] = other
        choice['choice'] = dict(p['native_choice'], high=controller.commands(other, p))
    else:
        trace = controller.execute(a, p)
    for arm in (trace, *([other] if choice else [])):
        if not defer_review:
            result = assembly_audit.inspect(a, p, arm)
            require(result['ok'], f'机构预检失败 {result["first_unmet"]}')
        require(
            len(arm['frames']) <= 12000 and p['dt'] >= 0.01, '原生控制限 12000 帧以内，dt 至少 10 ms'
        )
    frames = controller.commands(trace, p)
    payload = encode(
        dict(
            name=p['name'],
            plan=sha(source),
            assembly=a.spec,
            obstacles=p['obstacles'],
            names=a.names,
            dt=p['dt'],
            frames=frames,
            **choice,
        )
    )
    require(len(payload) <= 12 * 1024**2, '控制配方超过 12 MiB')
    return a, p, trace, payload


def verify(package, payload):
    report = station.inspect(package)
    model = station.one(report)
    require(not report['backups'] and not model['controllers'], '独立机构站出现控制器')
    require(model['code'] == ['RSQ.AssemblyProcess, AssemblyProcess.dll'], '原生驱动入口不符')
    files = {v['name']: v.get('sha256') for v in model['assets']}
    require(
        len(model['assets']) == 2
        and set(files) == {'AssemblyProcess.dll', 'recipe.json'}
        and files['AssemblyProcess.dll'],
        '原生组件资源缺失或重复',
    )
    require(files['recipe.json'] == sha(payload), '包内机构或控制程序与输入不符')
    geometry = verify_geometry(package, json.loads(payload))
    require(
        geometry['ok'] and file_digest(package) == report['sha256'], '机构几何核对失败或期间站包变化'
    )
    return dict(
        ok=True,
        recipe=sha(payload),
        package=report['sha256'],
        component=files['AssemblyProcess.dll'],
        geometry=geometry,
    )


def stage(out, source, payload, candidate=None):
    meta = verify(candidate, payload) if candidate else dict(package='', component='')
    config = dict(
        mode='reopened' if candidate else 'first',
        run=str(uuid.uuid4()),
        plan=sha(source),
        recipe=sha(payload),
        package=meta['package'],
        component=meta['component'],
    )
    out.mkdir(parents=True, exist_ok=False)
    for filename in COMMON + (() if candidate else BUILDER):
        shutil.copyfile(SOURCES / filename, out / filename)
    if candidate:
        target = out / 'candidate.rspag'
        shutil.copyfile(candidate, target)
        require(file_digest(target) == meta['package'], '复制时工程已变化')
    else:
        put(out / 'recipe.json', payload)
    put(out / 'stage.json', config)
    return dict(config, ok=True, status='staged', delivered=False, directory=str(out))


class PrecheckFailure(ValueError):
    def __init__(self, verdict, proof):
        self.verdict, self.proof = verdict, proof
        super().__init__(f'机构预检失败 {verdict["first_unmet"]}')


def _precheck(a, p, tr):
    verdict, records = review_trace(a, p, tr, 'mujoco')
    if not verdict['ok']:
        raise PrecheckFailure(verdict, records.get('mujoco.json'))
    if 'alternate' in tr:
        return dict(low=records['mujoco.json'], high=_precheck(a, p, tr['alternate']))
    return records['mujoco.json']


def _publish(directory, package, meta, validate):
    pending = directory / 'pending.zip'
    archive = directory / 'delivery.zip'
    instructions = (
        f'在 RobotStudio 6.08 中通过“解包并工作”打开 {package.name}。\n'
        '该站使用包内 RSQ_Process 组件驱动自建机构。确认组件来源后允许运行，启动仿真。\n'
        '这是独立机构运动学仿真，不需要虚拟控制器。\n'
    )
    try:
        with ZipFile(pending, 'x', ZIP_DEFLATED) as z:
            z.write(package, package.name)
            z.writestr('打开说明.txt', instructions)
        with ZipFile(pending) as z:
            require(
                z.namelist() == [package.name, '打开说明.txt']
                and sha(z.read(package.name)) == meta['package']
                and z.read('打开说明.txt') == instructions.encode(),
                '交付归档校验失败',
            )
        validate()
        digest = file_digest(pending)
        require(not archive.exists(), '交付文件已存在')
        pending.rename(archive)
        return dict(path=str(archive), sha256=digest)
    finally:
        pending.unlink(missing_ok=True)


def run(args, a, p, tr, source, payload):
    out = args.out.resolve()
    capture = bool(args.install)
    require(not capture or os.name == 'nt', '--install 需要 Windows 交互桌面')
    require(args.backend in (None, 'mujoco'), '原生机构验收如指定预检后端，请使用 mujoco')
    timeout = 1800 if args.timeout is None else args.timeout
    require(
        0 < timeout <= 86400 and (capture or args.timeout is None),
        '--timeout 仅适用于 --install，范围 1~86400 秒',
    )
    root = out if capture else args.evidence.resolve()
    require(
        capture or (root.is_dir() and not out.is_relative_to(root)), '证据路径不存在或输出目录混入证据'
    )
    out.mkdir(parents=True, exist_ok=False)
    package = root / (p['name'] + '.rspag')
    results = {}
    report = dict(
        ok=False,
        version=3,
        status='running',
        delivered=False,
        plan=sha(source),
        recipe=sha(payload),
        input='install' if capture else 'evidence',
        stages=results,
    )

    def save():
        tmp = out / 'run.json.tmp'
        put(tmp, report)
        tmp.replace(out / 'run.json')

    def unchanged():
        require(
            args.plan.read_bytes() == source and file_digest(package) == meta['package'],
            '归档前规划或工程变化',
        )
        require(
            all(file_digest(args.plan.parent / name) == digest for name, digest in p['modules'].items()),
            '归档前能力包变化',
        )
        for mode in ('first', 'reopened'):
            require(
                results[mode]['proof']['files'] == snapshot(root / mode / (mode + '.json'), mode),
                f'{mode} 证据在复验后变化',
            )

    current = 'precheck'
    save()
    try:
        # A stored trace proves joint motion, but it cannot rule out contact.
        proof = _precheck(a, p, tr)
        put(out / 'mujoco.json', proof)
        report['precheck'] = dict(backend='mujoco', sha256=file_digest(out / 'mujoco.json'))
        if not capture:
            required = {'verify': [package]}
            for mode in ('first', 'reopened'):
                required[mode] = required_files(root / mode, mode)
            for name, paths in required.items():
                missing = [str(path) for path in paths if not path.is_file()]
                if missing:
                    results[name] = dict(status='pending', missing=missing)
                    report.setdefault(
                        'first_unmet', dict(stage=name, reason='缺少原生证据', missing=missing)
                    )
            if results:
                report.update(status='pending')
                save()
                return report
        for current in ('first', 'reopened'):
            directory = root / current
            row = results[current] = {}
            save()
            if capture:
                generated = stage(directory, source, payload, package if current == 'reopened' else None)
                m = pipeline._capture(
                    directory, args.install.resolve(), timeout, row, save, generated, assembly=True
                )
                if current == 'first':
                    with (
                        (directory / 'Output' / package.name).open('rb') as src,
                        package.open('xb') as dest,
                    ):
                        shutil.copyfileobj(src, dest)
                require(file_digest(package) == m['package'], f'{current} 采集包指纹不符')
            meta = verify(package, payload)
            row['geometry'] = meta['geometry']
            proof = accept(a, p, tr, source, meta, directory / (current + '.json'), current)
            row.update(proof=proof)
            if not proof['ok']:
                report['first_unmet'] = dict(proof['first_unmet'], stage=current)
                raise pipeline._Rejected(proof['first_unmet'].get('reason', '原生证据复验失败'))
            if capture:
                require(
                    row['manifest_sha256'] == proof['files'][current + '.manifest.json'], '采集清单变化'
                )
        current = 'publish'
        independent(results['first']['proof']['session'], results['reopened']['proof']['session'])
        unchanged()
        delivery = _publish(out, package, meta, unchanged)
        report.update(
            ok=True, status='delivered', delivered=True, package=meta['package'], archive=delivery
        )
    except (Exception, KeyboardInterrupt) as exc:
        report.update(status='failed', failed=current)
        if isinstance(exc, PrecheckFailure):
            if exc.proof is not None:
                put(out / 'mujoco.json', exc.proof)
                report['precheck'] = dict(backend='mujoco', sha256=file_digest(out / 'mujoco.json'))
            report['first_unmet'] = dict(exc.verdict['first_unmet'], stage=current)
        report.setdefault('first_unmet', dict(stage=current, reason=str(exc) or type(exc).__name__))
        if not isinstance(
            exc,
            (pipeline._Rejected, RuntimeError, subprocess.SubprocessError, *pipeline.EVIDENCE_ERRORS),
        ):
            save()
            raise
    try:
        save()
    except Exception:
        if report['delivered']:
            (out / 'delivery.zip').unlink(missing_ok=True)
        raise
    return report


def dispatch(args, raw, source):
    op = args.command
    a, p, tr, payload = prepare(raw, source, args.plan.parent, defer_review=op in ('build', 'run'))
    if op == 'verify':
        return verify(args.candidate, payload)
    if op in ('build', 'reopen'):
        require(not args.install or os.name == 'nt', '--install 需要 Windows 交互桌面')
        if op == 'build':
            try:
                _precheck(a, p, tr)
            except PrecheckFailure as exc:
                return dict(
                    ok=False,
                    status='blocked',
                    delivered=False,
                    first_unmet=exc.verdict['first_unmet'],
                    verified_contacts=exc.verdict['verified_contacts'],
                )
        report = stage(args.out, source, payload, getattr(args, 'candidate', None))
        if args.install:
            try:
                pipeline._script(args.out.resolve(), args.install.resolve(), 90)
                report.update(status='launched', launch=load(args.out / 'launch.json'))
            except pipeline._Rejected as exc:
                report.update(ok=False, status='failed', first_unmet=dict(reason=str(exc)))
        return report
    if op == 'accept':
        return accept(a, p, tr, source, verify(args.candidate, payload), args.trace)
    return run(args, a, p, tr, source, payload)
