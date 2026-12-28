"""Stage the ABB line and independently replay the calendar or native evidence."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import checks
from compile_plan import PreflightFailure, digest, stage
from pipeline import EVIDENCE_ERRORS
from planning import AIR, load, read_plan, require, simulate


def _plan(path,*,check_schedule=True):
    mark=digest(path)
    p=read_plan(path,check_schedule=check_schedule)
    require('dispatch' in p['process'], 'factory 需要 process.dispatch')
    return p,mark


def _summary(p,mark,directory):
    prepared=load(directory/'first/preflight.json')
    blocked={}
    for name in sorted(s for wire in AIR for s in wire if '.' not in s):
        result=simulate(p,block=name)
        require(not result['ok'] and result['first_unmet']['signal']==name and
                not any(e[1]=='placed' for e in result['events']),name+' 阻断后仍有产出')
        blocked[name]=result['first_unmet']
    orders=prepared['schedule']
    require(prepared['plan']==mark and len(orders)==len(p['process']['dispatch']['orders']), '排程与规划不符')
    return dict(ok=True,status='staged',delivered=False,plan=mark,orders=orders,
                estimate_ms=prepared['estimate_ms'],minimum_ms=prepared['minimum_ms'],
                warnings=prepared['warnings'],blocked=blocked,scenario='nominal TCP speed, ideal digital flow',
                launch='first/run.ps1',pending=prepared['pending'])


def run(plan,out):
    p,mark=_plan(plan,check_schedule=False)
    root=Path(out)
    root.mkdir(parents=True,exist_ok=False)
    try:
        stage(plan,p,root/'first')
        report=_summary(p,mark,root)
    except PreflightFailure as exc:
        report=exc.report
    require(digest(plan)==mark,'排程期间规划变化')
    with (root/'schedule.json').open('x',encoding='utf8') as stream:
        json.dump(report,stream,ensure_ascii=False,indent=2,allow_nan=False)
    return report


def _staged(plan,p,mark,root):
    first=root/'first'
    entries={x.name for x in root.iterdir()}
    with TemporaryDirectory() as tmp:
        check=Path(tmp)/'first'
        try:
            generated=stage(plan,p,check)
        except PreflightFailure as exc:
            require(entries=={'schedule.json'} and load(root/'schedule.json')==exc.report,'阻断结果与独立推演不符')
            return dict(exc.report,replayed=True)
        require(entries=={'first','schedule.json'}, '准备目录缺文件或含额外文件')
        actual=load(first/'stage.json')
        require(isinstance(actual,dict) and isinstance(actual.get('run'),str) and
                str(UUID(actual['run'],version=4))==actual['run'], '准备目录运行标识无效')
        require(actual==dict(load(check/'stage.json'),run=actual['run']), '首跑标识或规划指纹变化')
        def files(path):
            return {x.relative_to(path) for x in path.rglob('*') if x.is_file()}
        require(files(first)==files(check),'首跑目录文件缺失或额外')
        for key in files(check):
            if str(key)=='stage.json':
                continue
            if str(key)=='Recipe.cs':
                expected=(check/key).read_bytes().replace(generated['run'].encode(),actual['run'].encode())
                require((first/key).read_bytes()==expected,'首跑 Recipe.cs 不符')
            else:
                require(digest(check/key)==digest(first/key),'首跑文件变化 '+str(key))
        report=_summary(p,mark,check.parent)
    require(load(root/'schedule.json')==report,'排程与独立推演不符')
    return dict(report,replayed=True)


def _native(plan,p,mark,root):
    candidate=root/(p['name']+'.rspag')
    if (root/'plan.json').exists():
        require(digest(root/'plan.json')==mark,'原生目录规划与题面指纹不符')
    require(candidate.is_file(),'缺少原生站包 '+candidate.name)
    meta=checks.verify(plan,p,candidate)
    paths=[root/m/(m+'.json') for m in ('first','reopened')]
    if all(x.is_file() for x in paths):
        result=checks.diff(p,meta,*paths)
    else:
        missing=[str(x) for x in paths if not x.is_file()]
        result=dict(ok=False,first_unmet=dict(status='pending',missing=missing,reason='缺少独立双轮记录'))
        for path in paths:
            if path.is_file():
                row=checks.accept(p,meta,path,path.stem)
                result[path.stem]=row
                if not row['ok']:
                    result['first_unmet']=row['first_unmet']
    require(meta['plan']==mark and digest(candidate)==meta['package'],'复判期间原生输入变化')
    return dict(result,status='accepted' if result['ok'] else 'blocked',delivered=False,
                plan=mark,package=meta['package'],component=meta['component_sha256'],controllers=meta['controllers'])


def audit(plan,directory):
    root=Path(directory)
    staged=(root/'schedule.json').is_file() and not (root/'first/first.json').is_file()
    p,mark=_plan(plan,check_schedule=not staged)
    try:
        require(root.is_dir() and not root.is_symlink() and not any(x.is_symlink() for x in root.rglob('*')),
                '复判需要独立的普通目录和文件')
        read=_staged if staged else _native
        report=read(plan,p,mark,root)
        require(digest(plan)==mark,'复判期间规划变化')
        return report
    except EVIDENCE_ERRORS as exc:
        return dict(ok=False,delivered=False,status='blocked',plan=mark,first_unmet=dict(reason=str(exc)))
