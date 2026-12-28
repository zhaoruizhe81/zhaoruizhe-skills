"""Read back a saved station and recompute acceptance from the raw captures."""
import hashlib
import math
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

from actions import compile_actions
from compare import angle
from compile_plan import cell_script, digest, jobs, poses
from evidence import check_pointers, check_samples, fingerprints, independent, manifest
from physical import check_piece, check_stack, slot_error
from planning import AIR, COAT, GRIP, load, physical_port, require
from rapid import verify_programs
from station import find, inspect, one


def _readback(p, package, ir, st, *, motion=False, sources=None):
    ctrl=p['controllers']
    # The inverse kinematics model admits only a vertical base with a Z yaw.
    # Inspect all rows, including Z, before using a planar transform.
    world=poses(p)
    for task in ctrl.values():
        robot=task['robot']
        base=find(st,robot)
        x,y,z,yaw=world[robot]
        c,s=math.cos(math.radians(yaw)),math.sin(math.radians(yaw))
        expected_axes=[[c,s,0],[-s,c,0],[0,0,1]]
        require(all(math.dist(row[:3],axis)<math.radians(.01) for row,axis in zip(base['world'],expected_axes)),
                robot+' 基座旋转矩阵不符，需直立安装并匹配规划偏航')
        require(math.dist(base['xyz'],[x,y,z])<=1,robot+' 基座坐标不符')
    ports={physical_port(p,key):key for pair in p['io'] for key in pair}
    def port(key):
        require(key in ports,'未知 I/O 端点 '+key)
        return ports[key]
    wires=[[port(a),port(b)] for a,b in st['wires']]
    require(sorted(p['io'])==sorted(wires),'I/O 连接不符 '+str([w for w in p['io'] if w not in wires]))
    expected={role:ir['tasks'][role] for role in ctrl}
    assets=[a for a in st['assets'] if a['name']=='CellProcess.dll']
    require(len(assets)==1 and st['code']==['SprayPallet.CellProcess, CellProcess.dll'],'工艺组件缺失或冲突')
    script=assets[0].get('cell_script')
    if motion or {'grip_check','coat_check'} & p['process'].keys() or p.get('watch',{}).get('full_cell'):
        require(script,'缺少可回读的站级工艺指令，需重新生成')
    programs,targets,tools=verify_programs(p,package,expected,include_tools=True,sources=sources)
    if motion:
        # RAPID identifiers are case-insensitive. Normalize only after operand verification.
        for role, steps in programs.items():
            targets[role]={key.lower():q for key,q in targets[role].items()}
            require(targets[role].keys()==ir['points'][role].keys(),role+' 关节目标与规划点集不符')
            for step, goal in zip(steps,expected[role]):
                if step[0] in ('joint','linear','set','wait'):
                    step[1]=goal[1]
    else:
        # Static verification uses the declared transform only. Motion preflight
        # reports a mismatch at the first instruction using the tool instead.
        from robotics.abb import expected_tcp, same_tcp
        for role,frame in tools.items():
            wanted=expected_tcp(p,role)
            require(not wanted or same_tcp(frame,wanted),role+' RAPID 工具 TCP 与规划不符')
    if script:
        require(script==cell_script(ir['tasks']['cell']),'包内工艺指令不符')
        rows=[]
        for row in script[5:-1].split(';'):
            op,*params=row.split(',')
            if op=='convey':
                rows.append([op,list(map(float,params[:3])),list(map(float,params[3:6])),int(params[6])])
            elif op in ('wait','set','sense_stack','sense_coat'):
                rows.append([op,params[0],*map(int,params[1:])])
            else:
                rows.append([op,*map(int,params)])
        programs['cell']=rows
    return dict(ir,tasks=programs,io=wires,joint_targets=targets,tools=tools),assets[0]


def from_package(p,package,ir):
    actual,_=_readback(p,package,ir,one(inspect(package)),motion=True)
    return actual


def verify(plan,p,package,*,include_ir=False):
    report=inspect(package)
    st=one(report)
    ctrl=p['controllers']
    names=sorted({v['name'] for v in ctrl.values()})
    require(st['version'].startswith('6.8.'),'PIM 版本不匹配')
    require(sorted(st['controllers'])==sorted(report['backups'])==names,'控制器或备份不匹配')
    require(len(st['tasks'])==len(ctrl),'任务数量')
    versions=set()
    for role,c in ctrl.items():
        name=c['name']
        rw={v for v in report['backups'][name]['rw'] if v.startswith('6.08.')}
        require(len(rw)==1,name+' RobotWare 版本')
        versions.update(rw)
        require(dict(controller=name,name=c['task'],entry=c['entry'],active=True,auto=True) in st['tasks'],name+' 仿真入口')
        require(any(a['robot']==c['robot'] and a['tool']==c['tool'] for a in st['attachments']),name+' 工具未绑定')
    sources={}
    actual,asset=_readback(p,package,compile_actions(p),st,motion=include_ir,sources=sources)
    sha=digest(plan)
    require(asset.get('plan_markers')==[sha],'组件或内嵌规划指纹不匹配')
    total=sum(b['count'] for b in p['process']['batches'])
    require(sum(o['name'].startswith('Panel_') for o in st['objects'])==total,'工件数量不符')
    for n in range(total):
        obj=find(st,'Panel_'+str(n+1))
        require(math.dist(obj['xyz'],p['process'].get('feed',p['process']['pick']))<1,'工件初始位置错误')
    world=poses(p)
    pending=['collision','continuous joints','controller playback']
    if 'cell' not in actual['tasks']:
        pending.extend(['缺少站级工艺指令','缺少独立会话和关节采样，需重新采集'])
    for k,item in p['layout'].items():
        if k=='piece':continue
        obj=find(st,k)
        src=p['assets'][item['asset']]
        if isinstance(src,str):
            require(obj['model']=='%ABBLIBRARY%/'+src+'.rslib',k+' 库件不符')
        if k not in world:continue
        x,y,z,yaw=world[k]
        require(abs(angle(obj['yaw']-yaw))<.01,k+' 朝向错误')
        # RobotStudio stores box origins at a bottom corner and uses a model-specific roller origin.
        if isinstance(src,list):offset=[src[0]/2,src[1]/2,src[2]]
        elif 'surface' in item:offset=[1483.5,200,945]
        elif isinstance(src,str) and src.startswith('Robots/'):offset=[0,0,0]
        else:
            pending.append(k+' CAD geometry');continue
        measured=[org+sum(offset[i]*obj['world'][i][j] for i in range(3)) for j,org in enumerate(obj['xyz'])]
        require(math.dist([x,y,z],measured)<=1,k+' 坐标不符 '+str(measured))
    require(digest(package)==report['sha256'],'回读期间候选包变化')
    meta=dict(ok=True,plan=sha,package=report['sha256'],controllers=names,robotware=sorted(versions),parts=total,
                joint_targets=actual['joint_targets'],pointer_sources=sources,
                wires=len(actual['io']),component_sha256=asset['sha256'],legacy='cell' not in actual['tasks'],
                instructions={role:len(lines) for role,lines in actual['tasks'].items()},pending=pending)
    if 'grip_check' in p['process']:
        meta['grip_program']=[step for step in actual['tasks']['pick']
                              if step[0]=='grip_branch' or step[:2]==['wait','diGripReady']]
    if 'coat_check' in p['process']:
        meta['coat_program']=[step for step in actual['tasks']['pick']
                              if step[0]=='coat_branch' or step[:2]==['wait','diCoatReady']]
    if p.get('watch',{}).get('full_cell'):
        from cell_watch import inventory
        meta['cell_inventory']=inventory(p,st)
    return (meta,actual) if include_ir else meta


def _group(p,data,ids):
    grouped={i:[] for i in ids}
    channels={'PickReady','Vacuum','PickDone','CompletedCount'}
    if 'spray' in p['controllers']:channels.update(('SprayReady','SprayOn','SprayDone'))
    if 'grip_check' in p['process']:channels.update(s for pair in GRIP for s in pair if '.' not in s)
    if 'coat_check' in p['process']:channels.update(s for pair in COAT for s in pair if '.' not in s)
    if 'dispatch' in p['process']:channels.update(s for pair in AIR for s in pair if '.' not in s)
    last=-1
    count=0
    for i,f in enumerate(data['history']):
        where=f'history[{i}] Panel_{count+1}'
        require(type(f['ms']) in (int,float) and f['ms']>=max(last,0) and count<len(ids) and f['id']==ids[count],where+' 时序、工件或提前计数错误')
        if not grouped[f['id']]:
            require(f['ms']-max(last,0)<=500,where+' 工件开始前采样缺失')
        last=f['ms']
        signals=f['signals']
        require(set(signals)==channels and type(signals['CompletedCount']) is int,where+' 信号缺失或计数无效')
        require(all(type(v) is int and v in (0,1) for k,v in signals.items() if k!='CompletedCount'),where+' 数字量无效')
        require(signals['CompletedCount'] in (count,count+1),where+' 计数跳变')
        count=signals['CompletedCount']
        grouped[f['id']].append(f)
    return grouped,count,last


def accept(p,meta,path,mode=None,*,historical=False):
    original=digest(path)
    data=load(path)
    require(data['mode'] in ['first','reopened'] and (not mode or data['mode']==mode),'运行阶段不匹配')
    require(data['plan']==meta['plan'] and data['package']==meta['package'],'候选包或规划指纹不匹配')
    require(re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',data['run']),'运行标识异常')
    require(sorted(data['controllers'])==meta['controllers'],'控制器不符')
    panels={a['id']:a for a in data['panels']}
    ids=['Panel_'+str(i+1) for i in range(meta['parts'])]
    rows=[]
    pending=[k for k in meta['pending'] if k!='controller playback']
    if historical:
        pending.append('显式历史复判，仅供查阅，交付需两轮完整生成与启动记录')
    result=dict(ok=False,mode=data['mode'],run=data['run'],plan=data['plan'],package=data['package'],sha256=original,
                historical=historical or meta['legacy'],
                completed=0,checks=rows,pending=pending,last=data['history'][-1]['signals'] if data['history'] else None)
    try:
        require(set(ids)==set(panels) and len(data['panels'])==len(ids),'缺件或重名')
        asset=p['assets'][p['layout']['piece']['asset']]
        if isinstance(asset,dict) and not meta['legacy']:
            bounds=data.get('geometry')
            require(isinstance(bounds,dict) and set(bounds)==set(ids),'缺少 STEP 工件包围盒')
            for key,box in bounds.items():
                require(math.dist(box['size_mm'],asset['size'])<=0.1,key+' STEP 尺寸不符')
                require(math.dist(box['top_mm'],p['process'].get('feed',p['process']['pick']))<=0.1,key+' STEP 顶面中心错误')
            result['geometry']=bounds
        grouped,count,last=_group(p,data,ids)
        result.update(completed=count,elapsed_ms=last)
        world=poses(p)
        release=next(c for c in p['cases'] if c['expect']=='release')
        if not meta['legacy']:
            result['peak_joint_step_deg']=check_samples(p,data['history'])
        for key,(tray,n,color) in zip(ids,jobs(p)):
            frames=grouped[key]
            for case in sorted(p['cases'],key=lambda c:c['expect']!='spray'):
                row=dict(piece=key,case=case['id'],expect=case,evidence=f'{path}#history/{key}',status='pending')
                rows.append(row)
                if frames:
                    try:
                        measured=check_piece(p,world,tray,n,color,panels[key],frames,case,release,
                                             legacy=meta['legacy'],panels=panels)
                        row['measured']=measured
                        for item in measured.get('pending',[]):
                            if item not in pending:pending.append(item)
                        require(measured['elapsed_ms']<=case['timeout_ms'],'仿真超时')
                        row['status']='pass'
                    except ValueError as exc:
                        row.update(status='fail',reason=str(exc))
        result['first_unmet']=next((r for r in rows if r['status']!='pass'),None)
        if result['first_unmet']:
            return result
        require(rows and data['complete'] is True and count==len(ids),'运行未完成或计数不符')
        result['stack']=check_stack(p,world,panels)
        if 'watch' in p:
            from watch import check_watch
            result['watch']=check_watch(p,data,catalog=meta.get('cell_inventory'))
            if 'full_cell' in result['watch']:
                full=result['watch']['full_cell']
                if 'dispatch' in p['process']:
                    from robotics.factory_dispatch import audit_dispatch
                    result['dispatch']=audit_dispatch(p,data,meta)
                if p['watch'].get('continuous'):
                    sweep=full['sweep']
                    if not sweep['ok']:
                        problem=sweep['problems'][0]
                        reason='区间内碰撞' if problem['kind']=='collision' else '区间间距未证实'
                        result['first_unmet']=dict(status='fail',reason=reason+' '+' ↔ '.join(problem['pair']),**problem)
                    else:
                        pending[:]=['actual RobotWare path between samples' if k=='collision' else k for k in pending]
                else:
                    pending[:]=['between-sample collision' if k=='collision' else k for k in pending]
        if not meta['legacy']:
            result['pointer_ranges']=check_pointers(p,meta,data['history'],rows)
            missing=[str(Path(path).parent/name) for name in ('stage.json','launch.json')
                     if not (Path(path).parent/name).is_file()]
            if missing:
                result['missing']=missing
                if not historical:
                    result['first_unmet']=dict(status='pending',missing=missing,reason='缺少生成或启动记录 '+'、'.join(missing))
                    return result
            files=fingerprints(path,data['mode'])
            result['session']=manifest(p,meta,path,data,historical=historical)
            require(files[str(Path(path))]==original and files==fingerprints(path,data['mode']),'复判期间采集文件变化')
            result.update(trace_file=str(Path(path)),files=files)
        result['ok']=result['first_unmet'] is None
    except (ValueError,KeyError,IndexError,TypeError,OSError) as exc:
        result['first_unmet']=dict(status='fail',reason=str(exc))
    return result


def diff(p,meta,first,reopened,*,historical=False):
    a=accept(p,meta,first,'first',historical=historical)
    b=accept(p,meta,reopened,'reopened',historical=historical)
    if a['run']==b['run'] or a['ok'] and b['ok']:
        independent(a,b,first,reopened)
    if a['ok'] and b['ok'] and p.get('watch',{}).get('continuous'):
        left,right=(row['watch']['full_cell']['sweep']['initial_aabb_mm'] for row in (a,b))
        for key in left:
            require(all(math.dist(u,v)<.001 for u,v in zip(left[key],right[key])),
                    'continuous 首跑与复开初始包围盒不符 '+key)
    return dict(ok=a['ok'] and b['ok'],first=a,reopened=b,historical=historical or meta['legacy'],
                first_unmet=a['first_unmet'] or b['first_unmet'])


def package(p,meta,results,candidate,dest):
    if not results['ok']:
        return dict(ok=False,first_unmet=results['first_unmet'])
    if meta['legacy'] or results.get('historical') or not all(results[m].get('session') and
            not results[m].get('historical') for m in ('first','reopened')):
        return dict(ok=False,first_unmet=dict(status='pending',reason='历史复判仅供查阅，归档需站级指令和两轮完整独立会话的严格验收'))
    require(digest(candidate)==meta['package'] and all(results[m]['package']==meta['package'] and
            results[m]['plan']==meta['plan'] for m in ('first','reopened')),'归档前指纹变化')
    def unchanged():
        for mode in ('first','reopened'):
            files=results[mode]['files']
            require(files==fingerprints(results[mode]['trace_file'],mode),mode+' 归档时采集文件变化')
    unchanged()
    note='使用 RobotStudio 6.08 和 RobotWare 6.08，将 .rspag 解包到新目录。\r\n核对来源后允许内嵌 SprayPalletProcess 本次运行，等待 '+', '.join(meta['controllers'])+' 全部就绪并保持至少 12 秒，再点击仿真播放。\r\n'
    note+='计划搬运 '+str(meta['parts'])+' 件。仅用于虚拟仿真，未做全程关节和碰撞认证。\r\n'
    if 'spray' in p['controllers']:note+='喷涂通过工件颜色变化表示。\r\n'
    if 'coat_check' in p['process']:note+='检色读取工件颜色，固化由 Cure 脉冲及程序等待表示。\r\n'
    if p.get('watch',{}).get('continuous'):
        note+='全站检查含刚体原点线性、姿态短弧插补，配合和工艺接触见验收报告。实际控制器采样间路径仍待验证。\r\n'
    elif p.get('watch',{}).get('full_cell'):note+='全站碰撞检查只覆盖仿真采样时刻，采样间碰撞仍待验证。\r\n'
    name=p['name']+'.rspag'
    with Path(dest).open('xb') as out:
        try:
            with ZipFile(out,'w',compression=ZIP_DEFLATED) as z:
                z.write(candidate,name)
                z.writestr('打开说明.txt',note.encode('utf-8-sig'))
            out.flush()
            with ZipFile(dest) as z:
                require(not z.testzip() and hashlib.sha256(z.read(name)).hexdigest()==meta['package'],'归档指纹错误')
            unchanged()
        except Exception:
            out.close()
            Path(dest).unlink(missing_ok=True)
            raise
    return dict(ok=True,file=str(dest),sha256=digest(dest),candidate=meta['package'])
