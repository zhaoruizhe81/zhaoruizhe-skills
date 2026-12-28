"""Validate capture provenance independently of the measurements in the trace."""
from datetime import datetime
import math
from pathlib import Path, PureWindowsPath
import re

from compile_plan import digest
from planning import load, require


def started_at(value):
    # .NET DateTime.ToString("o") emits 100 ns ticks. Python 3.10 accepts six decimals.
    require(isinstance(value,str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{7}Z',value),'进程时间异常')
    return datetime.fromisoformat(value[:-2])


def fingerprints(path, mode):
    trace=Path(path)
    files=[trace,trace.parent/(mode+'.manifest.json'),trace.parent/'build.log']
    files.extend(file for file in (trace.parent/'stage.json',trace.parent/'launch.json') if file.exists())
    return {str(file):digest(file) for file in files}


def check_targets(lines, expected):
    targets={role:{} for role in expected}
    for line in lines:
        if not line.startswith(('Spray.j','Pallet.j')):
            continue
        match=re.fullmatch(r'(Spray|Pallet)\.(j\d+): (.+)',line)
        require(match,'建站关节目标日志格式异常')
        role='spray' if match[1]=='Spray' else 'pick'
        key=match[2]
        require(role in targets and key not in targets[role],line+' 关节目标重复或任务不符')
        values=[float(v) for v in match[3].split(',')]
        require(len(values)==6 and all(math.isfinite(v) for v in values),line+' 关节角无效')
        targets[role][key]=values
    require(targets==expected,'包内 RAPID 关节目标与建站求解日志不符')


def manifest(p, meta, path, data, *, historical=False):
    directory = Path(path).parent
    mode = data['mode']
    record, log = directory/(mode+'.manifest.json'), directory/'build.log'
    require(record.is_file() and log.is_file(), mode+' 缺少采集清单或 build.log')
    m = load(record)
    for key in ('mode','run','plan','package'):
        require(m[key]==data[key],mode+' 清单不符 '+key)
    require(m['trace']==digest(path) and m['log']==digest(log),mode+' 轨迹或日志摘要不符')
    require(type(m['pid']) is int and m['pid']>0 and m['station']==p['name'],mode+' 进程或站名不符')
    require(re.fullmatch(r'6\.0?8\.\d+\.\d+',m['robotstudio']) and m['robotware'] in meta['robotware'],mode+' 软件版本不符')
    started_at(m['started'])
    stage,launch=directory/'stage.json',directory/'launch.json'
    for file in (stage,launch):
        require(not file.is_symlink() and (file.is_file() or historical and not file.exists()),
                mode+' 缺少或无效会话文件 '+file.name)
    if stage.exists():
        expected={key:m[key] for key in ('run','mode','plan')}
        expected.update(package=meta['package'] if mode=='reopened' else '',
                        component=meta['component_sha256'] if mode=='reopened' else '')
        require(load(stage)==expected,mode+' 生成记录与会话不符')
    if launch.exists():
        identity=load(launch)
        require(isinstance(identity,dict) and set(identity)=={'pid','started','mode','run','stage'} and
                type(identity['pid']) is int and all(identity[k]==m[k] for k in ('pid','started','mode','run')) and
                isinstance(identity['stage'],str) and re.fullmatch('[0-9a-f]{64}',identity['stage']) and
                (not stage.exists() or identity['stage']==digest(stage)),mode+' 启动记录与会话不符')
    root = PureWindowsPath(m['workspace'])
    require(root.is_absolute() and '..' not in root.parts,mode+' 会话路径异常')
    lines = log.read_text(encoding='utf-8-sig').splitlines()
    header='Session mode={mode} run={run} pid={pid} started={started} workspace={workspace} robotstudio={robotstudio}'.format(**m)
    require(lines[:2]==['Add-in loaded.',header] and sum(line.startswith('Session mode=') for line in lines)==1,mode+' 启动日志冲突')
    require(lines[-1]==('Recorded ' if data['complete'] else 'Recorded incomplete ')+mode,mode+' 日志末态不符')
    ctrl=p['controllers']
    mappings={line for line in lines if line.startswith('MultiMove mapped ')}
    expected=set()
    if 'spray' in ctrl and ctrl['pick']['name']==ctrl['spray']['name']:
        mapping=' '.join(ctrl[r]['robot']+'='+ctrl[r]['task'] for r in ('pick','spray'))
        expected.add('MultiMove mapped '+ctrl['pick']['name']+' '+mapping)
    require(mappings==expected,mode+' MultiMove 任务映射日志不符')
    if mode=='reopened':
        active=PureWindowsPath(m['destination'])
        require(active.parent==root/'Reopened' and '..' not in active.parts,'解包目录与会话不符')
        require(f'Reopened {root / "candidate.rspag"} in {active}' in lines,'缺少独立解包记录')
        station=next((s for s in lines if s.startswith('Active unpacked station ')),'')
        file, _, sha=station.removeprefix('Active unpacked station ').rpartition(' component=')
        file=PureWindowsPath(file)
        require(file.is_relative_to(active) and '..' not in file.parts and file.name==p['name']+'.rsstn' and
                sha==meta['component_sha256'],'解包站或工艺组件与原生包不符')
    else:
        active=root/'Output'
        check_targets(lines,meta['joint_targets'])
        packed=next((PureWindowsPath(s[7:]) for s in lines if s.startswith('Packed ')),None)
        require(not m['destination'] and packed and packed.is_relative_to(active) and '..' not in packed.parts and
                packed.name==p['name']+'.rspag','建站打包日志不符')
    for name in meta['controllers']:
        rows=[s for s in lines if s.startswith(name+' system=')]
        require(len(rows)==1 and rows[0].endswith(' robotware='+m['robotware']),name+' 系统版本记录不符')
        folder=PureWindowsPath(rows[0].split(' system=',1)[1].rsplit(' robotware=',1)[0])
        require(folder.is_relative_to(active) and '..' not in folder.parts,name+' 控制器目录与会话不符')
    return m


_POINTER=re.compile(r'Range=\(([1-9]\d*),([1-9]\d*)\)-\(([1-9]\d*),([1-9]\d*)\),'
                    r'ModuleName=(\w+),RoutineName=(\w+),ChangeCount=-1',re.ASCII)


def check_pointers(p,meta,frames,rows):
    """Match async reads to the query that preceded them and to the backed-up PROC."""
    sources=meta['pointer_sources']
    ranges={key:{tuple(span) for span in src['ranges']} for key,src in sources.items()}
    picked=p['controllers']['pick']
    pick=picked['name']+'/'+picked['task']
    reads={key:set() for key in sources}
    last_line={key:0 for key in sources}
    # RobotWare can reset the pointer to PROC or its first instruction after the final handshake.
    last_ack={c['name']+'/'+c['task']:max(f['ms'] for f in frames if f['signals'][role.title()+'Done'])
              for role,c in p['controllers'].items()}
    pending=previous=None
    observations=[]
    query_log='cell_inventory' in meta or 'coat_program' in meta or any('pointer_query_ms' in f for f in frames)
    for i,f in enumerate(frames):
        ms,stamp,values=f['ms'],f.get('pointer_ms'),f.get('pointers')
        prefix=f'history[{i}] {ms} ms '
        require('pointer_ms' in f and isinstance(values,dict),prefix+'缺少 pointers 或 pointer_ms')
        if stamp is None:
            require(not values and (not previous or previous['pointer_ms'] is None) and ms<=500,
                    prefix+'程序指针读取中断')
        else:
            require(type(stamp) in (int,float) and 0<=stamp<=ms and ms-stamp<=1000 and stamp%24==0,
                    prefix+'pointer_ms 不是有效仿真查询时刻')
            require(previous and set(values)==set(sources),prefix+'程序指针任务不完整')
            if previous['pointer_ms']==stamp and previous['pointers']==values:
                # Two refreshes may have started at the very same simulator tick.
                if pending==stamp:
                    pending=None
            else:
                require(pending is not None and pending<=stamp<=pending+(0 if query_log else 75) and
                        (previous['pointer_ms'] is None or stamp>=previous['pointer_ms']),
                        prefix+'pointer_ms 与先前异步查询不符')
                pending=None
                for key,value in values.items():
                    match=_POINTER.fullmatch(value) if isinstance(value,str) else None
                    src=sources[key]
                    require(match and match[5]==src['module'] and match[6]==src['routine'],
                            prefix+key+' 程序指针模块或入口不符')
                    span=tuple(int(match[j]) for j in range(1,5))
                    require(span in ranges[key],prefix+key+' 程序指针 Range 与备份不符')
                    if src['unrolled'] and stamp<last_ack[key]:
                        require(span[0]>=last_line[key],prefix+key+' 展开程序的指针在完成前回退')
                        last_line[key]=span[0]
                    reads[key].add(span)
                    if key==pick:
                        observations.append((stamp,ms,span[0] if span[0]==span[2] else None,f))
        refresh=not previous or previous['signals']!=f['signals'] or ms-previous['task_ms']>=500
        require(f['task_ms']==(ms if refresh else previous['task_ms']),prefix+'task_ms 与读取周期不符')
        require(refresh or f['tasks']==previous['tasks'],prefix+'任务状态在缓存期间变化')
        if query_log:
            require('pointer_query_ms' in f,prefix+'缺少 pointer_query_ms')
            query=f['pointer_query_ms']
            if refresh and pending is None:
                require(type(query) in (int,float) and ms<=query<=ms+75 and query%24==0,
                        prefix+'pointer_query_ms 与刷新时刻不符')
                pending=query
            else:
                require(query is None,prefix+'重复发起程序指针查询')
        elif refresh and pending is None:
            pending=ms
        previous=f
    require(all(len(v)>=2 for v in reads.values()),'缺少程序指针推进证据')
    waits=iter(sources[pick]['waits'])
    for row in rows:
        measured=row['measured']
        for kind in ('coat_branch','grip_branch'):
            if kind not in measured:
                continue
            branch=measured[kind]
            output=branch['output']
            arms=next(waits,{})
            line=arms.get('do'+output.lower())
            prefix=row['piece']+' '+output+' '
            require(line is not None,prefix+'缺少当前分支的 WaitTime 源码位置')
            matches=[]
            for stamp,ms,ln,f in observations:
                if branch['on_ms']<=stamp<branch['off_ms']-75 and f['signals'][output]:
                    require(ln==line and f['id']==row['piece'],prefix+'高电平期间指针偏离 WaitTime')
                if ln in arms.values():
                    require(ln==line and branch['on_ms']-75<=stamp<branch['off_ms']+75,
                            prefix+'指针指向错误分支或脉冲窗口外的 WaitTime')
                    if branch['on_ms']<=stamp<branch['off_ms'] and f['signals'][output] and f['id']==row['piece']:
                        matches.append((stamp,ms))
            require(matches,prefix+'高电平期间缺少当前分支的 WaitTime 程序指针')
            branch.update(pointer_task=pick,wait_line=line,pointer_ms=matches[0][0],observed_ms=matches[0][1])
    require(next(waits,None) is None,'存在未核对的 RAPID 条件分支')
    return {k:len(v) for k,v in reads.items()}


def check_samples(p, frames):
    robots={c['robot'] for c in p['controllers'].values()}
    tasks={c['name']+'/'+c['task'] for c in p['controllers'].values()}
    previous=None
    peak={r:0 for r in robots}
    for f in frames:
        t=f['ms']
        require(not f['task_error'],f"{t} ms 任务采集异常 {f['task_error']}")
        require(isinstance(f['tasks'],dict) and set(f['tasks'])==tasks and
                all(x in ('Started','Stopped') for x in f['tasks'].values()),f'{t} ms 任务采集不完整')
        require(type(f['task_ms']) in (int,float) and f['task_ms']>=0,f'{t} ms task_ms 无效')
        require(0<=t-f['task_ms']<=500 and (previous and previous['signals']==f['signals'] or t==f['task_ms']),f'{t} ms 任务状态过期')
        require('spray' not in p['controllers'] or f.get('nozzle') is not None,f'{t} ms 缺少喷嘴 TCP')
        require(set(f['joints_deg'])==robots,f'{t} ms 机器人关节缺失')
        for robot,q in f['joints_deg'].items():
            require(len(q)==6 and all(type(x) in (float,int) and math.isfinite(x) for x in q),robot+' 关节数据异常')
            if previous:
                delta=max(abs(a-b) for a,b in zip(q,previous['joints_deg'][robot]))
                peak[robot]=max(peak[robot],delta)
                require(delta<180,f'{robot} 在 {t} ms 相邻采样关节跳变 {delta:.2f}°')
        previous=f
    return peak


def independent(a,b,first,reopened):
    require(a['run']!=b['run'],'复用运行记录')
    def observed(path):
        return [[f[k] for k in ('id','signals','part','tool','tcp','color','gun')] for f in load(path)['history']]
    require(observed(first)!=observed(reopened),'复用运行记录，仅修改时刻或标识')
    x,y=a.get('session'),b.get('session')
    if x and y:
        require(x['pid']!=y['pid'] and x['started']<y['started'] and
                PureWindowsPath(x['workspace'])!=PureWindowsPath(y['workspace']),'缺少独立进程、启动时刻或工作目录')
