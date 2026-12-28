#!/usr/bin/env python3
"""Command line for offline checks and RobotStudio batch directories."""
import argparse
import io
import json
import os
from pathlib import Path
import sys
import unittest

import compare
from compile_plan import ROOT
from planning import load, require
from station import inspect

REPLAYABLE = ('control', 'dynamics', 'topology', 'morphology', 'mining', 'coupled',
              'fabrication', 'compliance', 'quality', 'invent', 'factory')
EXPERIMENTS = tuple(op for key in REPLAYABLE for op in (key, 'audit-' + key))
TRIALS = ('trial-lock', 'trial', 'audit-trial', 'exam-lock', 'exam', 'audit-exam')


def parser():
    cli = argparse.ArgumentParser(prog='rsq', description='机器人任务编排、仿真与 RobotStudio 6.08 工作站复验')
    commands = cli.add_subparsers(dest='command', required=True)
    for name in ('capabilities','discover','model','execute','certify','ability',*EXPERIMENTS,*TRIALS,'design','audit-design','compile','audit','inspect','equipment','requirements','judge','rubric','examine','batch-lock','batch','bridge','compare','lint','simulate','preflight','doctor','build','reopen','verify','accept','diff','package','patch','probe','replan','run','selfcheck'):
        cmd = commands.add_parser(name)
        cmd.add_argument('--report', type=Path, help='写入新的 JSON 文件')
        if name=='discover':
            cmd.add_argument('key',nargs='?')
            cmd.add_argument('--kind',choices=['arm','gantry','mobile','assembly'])
            cmd.add_argument('--module',type=Path,action='append',help='加载并列出 v3 控制能力包')
            cmd.add_argument('--schema',action='store_true')
            cmd.add_argument('--unified',action='store_true',help='列出统一模型的后端和可用操作')
            continue
        if name=='capabilities':
            cmd.add_argument('key',nargs='?')
            continue
        if name in TRIALS:
            cmd.add_argument('source', type=Path)
            if not name.endswith('-lock'):
                cmd.add_argument('submissions', type=Path)
                cmd.add_argument('--fingerprint', required=True)
            if name.startswith('audit-'):
                cmd.add_argument('directory', type=Path)
            else:
                cmd.add_argument('--out', type=Path, required=True)
            continue
        if name in ('batch-lock','batch'):
            cmd.add_argument('source',type=Path)
            cmd.add_argument('--out',type=Path,required=True)
            if name=='batch':
                cmd.add_argument('submissions',type=Path)
                cmd.add_argument('--fingerprint',required=True)
                cmd.add_argument('--prior',type=Path)
            continue
        if name in ('patch','probe'):
            cmd.add_argument('source',type=Path)
            cmd.add_argument('changes',type=Path)
            if name=='probe':
                cmd.add_argument('candidate',type=Path)
                mode=cmd.add_mutually_exclusive_group(required=True)
                mode.add_argument('--out',type=Path)
                mode.add_argument('--evidence',type=Path)
            else:
                cmd.add_argument('--out',type=Path)
            continue
        if name == 'selfcheck':
            cmd.add_argument('--native', type=Path, help='复判三套原生样例的证据目录')
            continue
        if name in ('inspect','equipment'):
            cmd.add_argument('file', type=Path)
            continue
        if name in ('requirements','judge','rubric','examine'):
            cmd.add_argument('brief',type=Path)
            if name in ('requirements','rubric'):
                cmd.add_argument('--rules',type=Path,required=name=='rubric')
                cmd.add_argument('--out',type=Path,required=True)
            else:
                cmd.add_argument('contract',type=Path)
                cmd.add_argument('plan',type=Path)
                cmd.add_argument('project',type=Path)
                cmd.add_argument('--fingerprint',required=name=='examine',help='出题时另行留存的冻结要求 SHA-256')
            continue
        if name == 'compare':
            cmd.add_argument('reference', type=Path)
            cmd.add_argument('candidate', type=Path)
            cmd.add_argument('--object', action='append', required=True, help='名称、@ID 或 参考名=待核名')
            cmd.add_argument('--anchor', action='append', default=[])
            cmd.add_argument('--mm', type=float, default=1)
            cmd.add_argument('--deg', type=float, default=1)
            cmd.add_argument('--svg', type=Path)
            continue
        cmd.add_argument('plan', type=Path)
        if name=='ability':
            cmd.add_argument('--store',type=Path,required=True)
            cmd.add_argument('--out',type=Path)
            continue
        if name in EXPERIMENTS:
            if name.startswith('audit-'):
                cmd.add_argument('directory',type=Path)
            else:
                cmd.add_argument('--out',type=Path,required=True)
            if name=='control':
                inp=cmd.add_mutually_exclusive_group()
                inp.add_argument('--inputs',type=Path)
                inp.add_argument('--stream',action='store_true',help='标准输入逐周期读取 JSON，逐行返回状态与输出')
                cmd.add_argument('--realtime',action='store_true',help='使用本机单调时钟按周期执行')
            continue
        if name in ('model','execute'):
            cmd.add_argument('--out',type=Path)
            cmd.add_argument('--binding',type=Path)
            cmd.add_argument('--fingerprint',help='核对另行保留的统一模型 SHA-256')
            if name=='model':
                cmd.add_argument('--changes',type=Path,help='按对象 ID 修改参数或向任务前置动作')
            else:
                from robotics.execution import ACTIONS, BACKENDS
                cmd.add_argument('--action',choices=ACTIONS,default='simulate')
                cmd.add_argument('--backend',choices=BACKENDS,default='auto')
                cmd.add_argument('--project',type=Path)
                cmd.add_argument('--candidate',type=Path)
                cmd.add_argument('--block')
                cmd.add_argument('--retry',action='store_true')
                mode=cmd.add_mutually_exclusive_group()
                mode.add_argument('--install',type=Path)
                mode.add_argument('--evidence',type=Path)
            continue
        if name=='certify':
            cmd.add_argument('--block',action='append',required=True,help='分别屏蔽各指定输出信号，验证模块的局部判据')
            cmd.add_argument('--out',type=Path,required=True)
            cmd.add_argument('--backend',choices=['kinematic','mujoco'],default='mujoco')
            continue
        if name=='audit-design':
            cmd.add_argument('directory',type=Path)
            cmd.add_argument('--control',type=Path,help='复验在入选机构上重新编排的控制规划，仅允许变更 program 和 modules')
            cmd.add_argument('--evidence',type=Path,help='另用原生实测的关节、工具和信号核验原始需求')
            cmd.add_argument('--fingerprint',help='独立保存的原始需求 SHA-256')
            cmd.add_argument('--backend',choices=['kinematic','mujoco'])
            continue
        if name=='design':
            cmd.add_argument('--out',type=Path,required=True)
            cmd.add_argument('--backend',choices=['kinematic','mujoco'],default='mujoco')
            continue
        if name=='preflight':
            cmd.add_argument('--out',type=Path,required=True)
            cmd.add_argument('--try-clear',type=float,nargs='+',metavar='MM',help='比较原值及全部备选撤离高度')
            cmd.add_argument('--search',type=Path,help='候选基座位姿、路径点、速度及净空 JSON')
        if name=='bridge':
            cmd.add_argument('binding',type=Path)
            cmd.add_argument('--out',type=Path,required=True)
            cmd.add_argument('--backend',choices=('kinematic','mujoco'),default='kinematic')
            mode=cmd.add_mutually_exclusive_group()
            mode.add_argument('--install',type=Path)
            mode.add_argument('--evidence',type=Path)
        if name=='audit':
            cmd.add_argument('directory',type=Path)
        if name=='compile':
            cmd.add_argument('--out',type=Path,required=True)
        if name in ('run','simulate','audit'):
            cmd.add_argument('--backend',choices=['kinematic','mujoco'])
        if name == 'simulate':
            fault=cmd.add_mutually_exclusive_group()
            fault.add_argument('--block')
            fault.add_argument('--fault',choices=('handoff','vacuum-loss','late-reset'))
            cmd.add_argument('--candidate',type=Path)
        if name=='run':
            cmd.add_argument('--out',type=Path,required=True)
            cmd.add_argument('--media',action='store_true',help='同时输出 MP4、图证和 Word')
            cmd.add_argument('--fps',type=int)
            cmd.add_argument('--speed',type=float,help='视频播放倍率')
            cmd.add_argument('--retry',action='store_true',help='只尝试规划预先声明的 strategies')
            mode=cmd.add_mutually_exclusive_group()
            mode.add_argument('--install',type=Path)
            mode.add_argument('--evidence',type=Path)
            cmd.add_argument('--timeout',type=int,help='ABB 进程墙钟上限，默认 1800 秒')
        if name=='replan':
            cmd.add_argument('candidate',type=Path)
            cmd.add_argument('revised',type=Path)
            cmd.add_argument('--out',type=Path)
        if name in ('verify','accept','diff','package','reopen'):
            cmd.add_argument('candidate', type=Path)
        if name in ('doctor','build','reopen'):
            cmd.add_argument('--out', type=Path, required=True, help='全新的运行目录')
            cmd.add_argument('--install', type=Path, help='在 Windows 交互桌面执行 run.ps1')
        if name in ('accept','diff'):
            cmd.add_argument('--historical',action='store_true',help='仅复判 ABB 历史记录，保留缺证项')
        if name == 'accept':
            cmd.add_argument('trace', type=Path)
        if name in ('diff','package'):
            cmd.add_argument('first', type=Path)
            cmd.add_argument('reopened', type=Path)
        if name == 'package':
            cmd.add_argument('--out', type=Path, required=True)
    return cli


def selfcheck(native):
    if native:
        os.environ['RSQ_TEST_NATIVE'] = str(native.resolve())
    stream = io.StringIO()
    suite = unittest.defaultTestLoader.discover(str(ROOT/'tests'))
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    return dict(ok=result.wasSuccessful() and result.testsRun>len(result.skipped),
                tests=result.testsRun, skipped=len(result.skipped), log=stream.getvalue(),
                native='saved traces' if native else 'not requested')


def dispatch(a):
    op=a.command
    if op in TRIALS:
        if 'exam' in op:
            from robotics import openexam as trials
        else:
            from robotics import trials
        directory = a.directory if op.startswith('audit-') else a.out
        if a.report:
            require(all(not a.report.resolve().is_relative_to(root.resolve()) for root in
                        (directory,a.source,getattr(a,'submissions',None)) if root), '报告应放在试卷目录外')
        if op.endswith('-lock'):
            return trials.freeze(a.source, directory)
        action = trials.audit if op.startswith('audit-') else trials.run
        return action(a.source, a.submissions, directory, fingerprint=a.fingerprint)
    if op in ('batch-lock','batch'):
        from robotics import batch
        if a.report:
            require(all(not a.report.resolve().is_relative_to(root.resolve()) for root in
                        (a.out,a.source,getattr(a,'submissions',None)) if root), '报告应放在批次目录外')
        if op=='batch-lock':
            return batch.freeze(a.source,a.out)
        return batch.run(a.source,a.submissions,a.out,fingerprint=a.fingerprint,prior=a.prior)
    if op in ('rubric','examine'):
        from robotics import challenge
        if op=='rubric':
            require(not a.report or a.report.resolve()!=a.out.resolve(),'报告和冻结要求须用不同文件')
            return challenge.freeze(a.brief,a.rules,a.out)
        require(not a.report or not a.report.resolve().is_relative_to(a.project.resolve()),'报告应放在证据目录外')
        return challenge.judge(a.brief,a.contract,a.plan,a.project,fingerprint=a.fingerprint)
    if op=='ability':
        from robotics.skillshelf import execute
        if a.report:
            require(all(not a.report.resolve().is_relative_to(d.resolve()) for d in (a.out,a.store) if d),'报告应放在能力库和输出目录之外')
        return execute(a.plan, a.store, a.out)
    if op in EXPERIMENTS:
        from importlib import import_module
        family=op.removeprefix('audit-')
        module=import_module('robotics.'+('feedback' if family=='control' else family))
        directory=a.directory if op.startswith('audit-') else a.out
        if a.report:
            require(not a.report.resolve().is_relative_to(directory.resolve()),'报告应放在运行目录外')
        if op.startswith('audit-'):
            return module.audit(a.plan,directory)
        if op=='control':
            return module.run(a.plan,directory,inputs=a.inputs,realtime=a.realtime,stream=a.stream)
        return module.run(a.plan,directory)
    if op=='selfcheck':
        return selfcheck(a.native)
    if op=='capabilities':
        from capabilities import capabilities
        result=capabilities(a.key)
        if not a.key:
            result['platform']=dict(version=2,discover='rsq discover',units=['m','s','rad'])
        return result
    if op=='discover':
        if a.unified:
            from robotics.execution import discover
            require(not (a.key or a.kind or a.schema or a.module),'--unified 单独使用')
            return dict(discover(), experiments={key:dict(run=key, audit='audit-'+key) for key in REPLAYABLE})
        if a.kind=='assembly' or a.module:
            from robotics.behaviors import discover
            require(a.kind in (None,'assembly') and not a.schema and a.key is None,'使用 discover --kind assembly [--module 文件]')
            return discover(a.module)
        from robotics.catalog import discover
        return discover(a.key,a.kind,a.schema)
    if op=='audit-design':
        from robotics.machine import audit_design
        if a.report:
            require(not a.report.resolve().is_relative_to(a.directory.resolve()),'将 --report 放在设计目录外')
        return audit_design(a.plan,a.directory,a.backend,a.fingerprint,a.evidence,control=a.control)
    if op=='design':
        from robotics.machine import design
        if a.report:
            require(not a.report.resolve().is_relative_to(a.out.resolve()),'将 --report 放在设计目录外')
        return design(a.plan,a.out,a.backend)
    if op=='equipment':
        if a.file.is_dir():
            from robotics.library import index
            return index(a.file)
        from robotics.equipment import extract
        return extract(a.file)
    if op=='requirements':
        from robotics.requirements import freeze
        return freeze(a.brief,a.out,a.rules)
    if op=='judge':
        from robotics.requirements import judge
        if a.report:
            require(not a.report.resolve().is_relative_to(a.project.resolve()),'把 --report 放在复验目录外')
        return judge(a.brief,a.contract,a.plan,a.project,fingerprint=a.fingerprint)
    if op=='model':
        from robotics.workcell import load_cell
        require(not a.changes or a.out, '--changes 需要 --out 新目录')
        cell=load_cell(a.plan,binding=a.binding,fingerprint=a.fingerprint)
        if a.report:
            for root in (a.out,cell.snapshot and cell.snapshot.parent):
                require(not root or not a.report.resolve().is_relative_to(root.resolve()),'将报告写在模型目录外')
        if a.out:
            changes=load(a.changes) if a.changes else None
            require(not a.changes or isinstance(changes,dict),'--changes 需要 JSON 对象')
            cell=cell.save(a.out,changes)
        return dict(ok=True,status='saved' if a.out else 'loaded',**cell.document)
    if op=='execute':
        from robotics.execution import execute
        return execute(a.plan,**{k:v for k,v in vars(a).items() if k not in ('command','plan')})
    if op=='patch':
        from repair import patch
        return patch(a.source,a.changes,a.out)
    if op=='probe':
        from probe import probe
        return probe(a.source,a.changes,a.candidate,a.out,a.evidence)
    if op=='inspect':
        return dict(inspect(a.file),ok=True)
    if op=='compare':
        result=compare.compare(inspect(a.reference),inspect(a.candidate),a.object,a.anchor,a.mm,a.deg)
        if a.svg:
            compare.svg(result,a.svg)
        return result
    from robotics.execution import legacy
    return legacy(a)


def main():
    a=parser().parse_args()
    try:
        if a.report:
            require(not a.report.exists(),'报告已存在')
        result=dispatch(a)
        text=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)
        if a.report:
            with a.report.open('x',encoding='utf-8') as f:
                f.write(text+'\n')
            print(json.dumps(dict(ok=result['ok'],report=str(a.report)),ensure_ascii=False))
        elif getattr(a,'stream',False):
            print(json.dumps(dict(type='result',**result),ensure_ascii=False,allow_nan=False),flush=True)
        else:
            print(text)
        return 0 if result['ok'] else 1
    except Exception as exc:
        print(json.dumps(dict(ok=False,command=a.command,error=type(exc).__name__,detail=str(exc)),ensure_ascii=False),file=sys.stderr)
        return 2


if __name__=='__main__':
    sys.exit(main())
