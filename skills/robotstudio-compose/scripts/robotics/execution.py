"""Dispatch validated workcells through a common capability matrix and result envelope."""

import os
import subprocess
from argparse import Namespace
from pathlib import Path

from planning import require

from .workcell import ACTIONS, BACKENDS, FORMAT, Workcell, capabilities, load_cell


def discover():
    return dict(
        ok=True,
        format=FORMAT,
        actions=list(ACTIONS),
        backends=list(BACKENDS),
        families={name: capabilities(name) for name in ('abb', 'platform', 'assembly', 'coupled')},
        with_abb_binding=capabilities('platform', True),
        units=dict(length='m', angle='rad', time='s'),
        edits={
            'set': 'graph.edits 中的对象 ID、参数和 SI 数值',
            'prepend': '任务 ID 对应的有序步骤，每步含 op、args 和可选 refs',
            'fingerprint': '原始模型指纹',
        },
        constraints=[
            '默认只推演。原生启动须显式 run --install，独立复判用 audit --evidence --out。',
            '通用规划需有受支持的设备绑定才能生成 ABB 工程。自建机构的运动学结果仅供预览。',
            'compile、stage、run 和原生复判使用新目录。仿真复判用 --project 目录或 ZIP。',
            '闭环规划使用 version=4，只支持 MuJoCo，复判用原始记录目录。',
        ],
    )


def _abb(args, cell):
    import checks
    from compile_plan import PreflightFailure, stage
    from preflight import evaluate
    from scheduler import replay

    p, ir = cell.prepared
    op = args.command
    require(
        not any(getattr(args, k, None) is not None for k in ('backend', 'fps', 'speed'))
        and not getattr(args, 'retry', False)
        and not getattr(args, 'media', False),
        'ABB 规划不支持该仿真选项',
    )
    if op == 'run':
        from pipeline import run

        return run(
            cell.path,
            args.out,
            args.install,
            args.evidence,
            1800 if args.timeout is None else args.timeout,
            review=getattr(args, 'review', False),
        )
    if op == 'preflight':
        from trials import attempts

        return attempts(cell.path, args.out, args.try_clear, search=args.search)
    if op == 'replan':
        from replan import replan

        return replan(cell.path, args.candidate, args.revised, args.out)
    require(
        op in ('lint', 'simulate', 'doctor', 'build', 'reopen', 'verify', 'accept', 'diff', 'package'),
        f'ABB 工艺站不支持 {op}',
    )
    if op not in ('simulate', 'build', 'doctor'):
        logical = replay(p, ir)
        require(logical['ok'], '任务联锁或超时 ' + str(logical.get('first_unmet')))
    if op == 'lint':
        return dict(
            ok=True,
            plan=cell.document['inputs']['plan'],
            cases=[c['id'] for c in p['cases']],
            assumptions=p['assumptions'],
        )
    if op == 'simulate':
        package = None
        if args.candidate:
            meta, ir = checks.verify(cell.path, p, args.candidate, include_ir=True)
            package = meta['package']
        return dict(
            evaluate(p, ir, args.block, args.fault),
            plan=cell.document['inputs']['plan'],
            package=package,
        )
    candidate = getattr(args, 'candidate', None)
    if candidate:
        meta = checks.verify(cell.path, p, candidate)
    if op in ('doctor', 'build', 'reopen'):
        require(not args.install or os.name == 'nt', '--install 需要 Windows 交互桌面')
        try:
            info = stage(cell.path, p, args.out, candidate)
        except PreflightFailure as exc:
            return exc.report
        switch = ['-Doctor'] if op == 'doctor' else []
        info.update(ok=True, status='staged', script='run.ps1', switches=switch)
        if args.install:
            from pipeline import shell_env

            cmd = [
                'powershell.exe',
                '-NoProfile',
                '-File',
                str(args.out.resolve() / 'run.ps1'),
                '-Install',
                str(args.install.resolve()),
                *switch,
            ]
            r = subprocess.run(
                cmd, env=shell_env(), capture_output=True, timeout=90, text=True, errors='replace'
            )
            info.update(
                ok=r.returncode == 0,
                output=r.stdout,
                errors=r.stderr,
                status='failed' if r.returncode else ('checked' if switch else 'launched'),
            )
        return info
    if op == 'verify':
        return meta
    if op == 'accept':
        return checks.accept(p, meta, args.trace, historical=getattr(args, 'historical', False))
    result = checks.diff(p, meta, args.first, args.reopened,
                         historical=op == 'diff' and getattr(args, 'historical', False))
    if op == 'package':
        return checks.package(p, meta, result, candidate, args.out)
    return result


def _platform(args, cell):
    if args.command == 'bridge':
        from bridge import bridge

        require(cell.binding, '原生执行需要 --binding 或已绑定的模型')
        return bridge(
            cell.path,
            cell.binding,
            args.out,
            args.backend,
            install=args.install,
            evidence=args.evidence,
            review=getattr(args, 'review', False),
        )
    from . import project

    require(
        args.command in ('lint', 'simulate', 'compile', 'run', 'audit'),
        '通用规划生成原生站请使用设备绑定',
    )
    return project.dispatch(args, cell.raw, prepared=cell.prepared)


def _assembly(args, cell):
    from . import machine

    require(
        args.command
        in (
            'lint',
            'simulate',
            'compile',
            'run',
            'audit',
            'certify',
            'build',
            'reopen',
            'verify',
            'accept',
        ),
        f'自建机构不支持 {args.command}',
    )
    return machine.dispatch(args, cell.raw, prepared=cell.prepared)


def _coupled(args, cell):
    from .coupled import _process

    op = args.command
    require(op in ('lint', 'simulate', 'run', 'audit'), f'闭环不支持 {op}')
    require(getattr(args, 'backend', None) in (None, 'mujoco'), '闭环需要 MuJoCo')
    for flag in ('retry', 'block', 'candidate', 'media', 'fps', 'speed', 'timeout', 'install', 'evidence', 'fault'):
        val = getattr(args, flag, None)
        require(val is None or val is False, f'闭环不支持 --{flag}')
    exp, = cell.prepared
    if op == 'lint':
        return dict(ok=True, plan=cell.document['inputs']['plan'], axes=exp.a.names, drives=exp.drives)
    if op == 'simulate':
        return exp.execute(lambda _: None)
    return _process(cell.path, args.directory if op == 'audit' else args.out, op == 'audit', prepared=exp)


ADAPTERS = {'abb': _abb, 'platform': _platform, 'assembly': _assembly, 'coupled': _coupled}


def _dispatch(args, cell):
    if getattr(args, 'out', None):
        for root in (cell.snapshot and cell.snapshot.parent, getattr(args, 'evidence', None)):
            require(
                not root or not args.out.resolve().is_relative_to(root.resolve()),
                '输出目录不得混入模型或原始证据',
            )
    if getattr(args, 'report', None):
        for root in (
            cell.snapshot and cell.snapshot.parent,
            getattr(args, 'out', None),
            getattr(args, 'directory', None),
            getattr(args, 'evidence', None),
        ):
            require(
                not root or not args.report.resolve().is_relative_to(root.resolve()),
                '将 --report 写在模型、输出和证据目录之外',
            )
    args = Namespace(**{**vars(args), 'plan': cell.path})
    result = ADAPTERS[cell.family](args, cell)
    cell.check_inputs()
    return result


def legacy(args):
    """The original commands retain their output formats and native-only switches."""
    return _dispatch(args, load_cell(args.plan, binding=getattr(args, 'binding', None)))


def _select(cell, action, backend, native):
    caps = cell.document['capabilities']
    require(backend in BACKENDS and action in ACTIONS, '未知动作或后端')
    if backend == 'auto':
        if native or action == 'stage' or (action == 'audit' and cell.family == 'abb'):
            backend = 'robotstudio'
        elif action == 'audit':
            return 'auto'  # The archived backend is verified by the replayer.
        else:
            backend = caps['defaults'].get(action, backend)
    require(
        action in caps['routes'].get(backend, []),
        f'{cell.family} 未声明 {backend}/{action}，请检查模型 capabilities 和设备绑定',
    )
    return backend


def _envelope(cell, action, backend, result):
    verdict = result.get('verdict', result)
    ok = result['ok']
    err = result.get('first_unmet') or result.get('native', {}).get('first_unmet')
    issues = verdict.get('issues') or result.get('platform', {}).get('issues')
    if not ok and not err:
        err = (
            issues[0]
            if issues
            else next((row for row in verdict.get('checks', []) if not row.get('ok')), None)
        )
        if not err:
            stage = result.get('stages', {}).get(result.get('failed'), {})
            err = dict(
                reason=result.get('detail') or stage.get('reason') or result.get('status', '验收未通过')
            )
    status = result.get('status') or (
        dict(lint='valid', simulate='simulated', preflight='prechecked').get(action, 'passed')
        if ok
        else 'failed'
    )
    pending = list(result.get('pending') or [])
    for stage, data in result.get('stages', {}).items():
        if data.get('missing'):
            pending.append(dict(stage=stage, missing=data['missing']))
    if status in ('staged', 'launched'):
        pending.append('需完成原生首跑和独立复开验收')
    summary = dict(
        tasks=len(cell.graph['tasks']),
        actions=sum(len(t['actions']) for t in cell.graph['tasks'].values()),
        checks=len(cell.graph['checks']),
        duration_s=verdict.get('metrics', {}).get('duration', verdict.get('duration')),
        verified_contacts=verdict.get('verified_contacts'),
    )
    if native_stages := result.get('stages'):
        for mode in ('first', 'reopened'):
            row = native_stages.get(mode, {})
            proof = row.get('result', row.get('proof', {}))
            for item in proof.get('pending', []):
                if item not in pending:
                    pending.append(item)
            if 'duration' in proof:
                summary[mode + '_s'] = proof['duration']
            elif proof.get('elapsed_ms') is not None:
                summary[mode + '_s'] = proof['elapsed_ms'] / 1000
        if result.get('precheck', {}).get('backend') == 'mujoco':
            summary['verified_contacts'] = True
    if backend == 'robotstudio' and cell.family == 'platform':
        for check in result.get('checks', []):
            if check.get('kind') == 'route':
                summary[check['mode'] + '_s'] = check['elapsed_ms'] / 1000
    if cell.binding and action in ('audit', 'run'):
        summary['binding_verified'] = bool(backend == 'robotstudio' and ok and status == 'delivered')
        if backend != 'robotstudio':
            pending.append('仿真归档仅绑定通用规划，设备绑定须通过原生双轮复验')
    if result.get('estimate_ms') is not None:
        summary['estimated_duration_s'] = result['estimate_ms'] / 1000
    if backend == 'auto' and action == 'audit':
        backend = result.get('backend', backend)
    return dict(
        ok=ok,
        status=status,
        delivered=bool(ok and status == 'delivered'),
        operation=action,
        family=cell.family,
        backend=backend,
        plan=cell.document['inputs']['plan'],
        model=cell.fingerprint,
        summary=summary,
        first_unmet=err,
        pending=pending,
        result=result,
    )


def execute(
    source,
    *,
    action='simulate',
    backend='auto',
    out=None,
    project=None,
    binding=None,
    fingerprint=None,
    install=None,
    evidence=None,
    block=None,
    candidate=None,
    report=None,
    retry=False,
):
    """Resolve from the original bytes even if a caller has changed a prepared cache."""
    if isinstance(source, Workcell):
        require(binding is None, '已加载模型的绑定不可替换')
        source.check_inputs()
        require(fingerprint is None or fingerprint == source.fingerprint, '指定指纹与模型不符')
        fingerprint = source.fingerprint
        binding = None if source.snapshot else source.binding
        source = source.snapshot or source.path
    cell = load_cell(source, binding=binding, fingerprint=fingerprint)
    backend = _select(cell, action, backend, install is not None or evidence is not None)
    native = backend == 'robotstudio'
    require(
        (out is not None) == (action in ('compile', 'stage', 'run') or native and action == 'audit'),
        '仅 compile、stage、run 和原生 audit 需要 --out 新目录',
    )
    require((project is not None) == (action == 'audit' and not native), '仅仿真 audit 需要 --project')
    require(
        install is None or (native and action == 'run' and evidence is None),
        '仅原生 run 可用 --install，不能与 --evidence 同用',
    )
    require(
        evidence is None or native and action in ('run', 'audit'), '--evidence 仅用于原生 run 或 audit'
    )
    require(
        not native or action == 'stage' or install is not None or evidence is not None,
        '原生执行需 --install 或 --evidence，只生成运行目录请用 stage',
    )
    require(block is None or action in ('simulate', 'preflight'), '--block 仅用于 simulate 或 preflight')
    require(block is None or 'signal/' + block in cell.graph['signals'], '--block 信号不存在')
    require(
        candidate is None or cell.family == 'abb' and action in ('simulate', 'preflight'),
        '--candidate 仅用于 ABB 工艺站推演',
    )
    require(
        not retry or (cell.family == 'platform' and action == 'run' and not native),
        '仅通用仿真 run 可用 --retry',
    )
    op = {'stage': 'build', 'preflight': 'simulate'}.get(action, action)
    mode = backend if backend in ('kinematic', 'mujoco') else None
    if native and cell.family == 'platform':
        op, mode = 'bridge', 'kinematic'
    elif native and action == 'audit':
        op = 'run'

    def path(value):
        return None if value is None else Path(value)

    args = Namespace(
        command=op,
        backend=mode,
        out=path(out),
        directory=path(project),
        install=path(install),
        evidence=path(evidence),
        timeout=None,
        block=block,
        fault=None,
        candidate=path(candidate),
        report=path(report),
        media=False,
        fps=None,
        speed=None,
        retry=retry,
        review=True,
    )
    return _envelope(cell, action, backend, _dispatch(args, cell))
