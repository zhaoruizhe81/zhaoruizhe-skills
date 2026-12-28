"""Replay compiled tasks, using motion bounds only during the separate preflight."""
from compile_plan import jobs
from planning import require


class Rejected(Exception):
    def __init__(self, code, reason, suggestion, **details):
        super().__init__(reason)
        self.details = dict(code=code, reason=reason, suggestion=suggestion, **details)


def replay(p, ir, block=None, fault=None, observer=None):
    if observer is None:
        # Lint shares the same wait dependencies, but makes no motion estimates.
        from motion_clock import Clock
        clock=Clock(p, lambda *args, **kwargs: None)
    queues=ir['tasks']
    parts=list(jobs(p))
    wires={}
    writers={}
    for src,dst in ir.get('io',p['io']):
        station,remote=(dst,src) if '.' in src else (src,dst)
        wires[remote]=station
        writers[station]=src.partition('.')[0] if '.' in src else 'cell'
    require(block is None or block in writers,'不存在该握手信号')
    require(fault in (None,'vacuum-loss','handoff','late-reset'),'未知故障')
    require(fault!='handoff' or 'feed' in p['process'],'没有输送交接')
    signal={s:0 for s in writers}
    pc={r:0 for r in queues}
    due={r:0 for r in queues}
    deadlines={}
    pulse={}
    support=None
    painted=set()
    now=0
    count=0
    delayed=False
    dispatcher=None
    events=[]
    times=[]
    result=dict(ok=True,kind='candidate' if 'io' in ir else 'offline',events=events,timeline=times,
                pending=['geometry','IK','motion duration','collision']+([] if 'io' in ir else ['RAPID','EIO']))
    if 'grip_check' in p['process']:
        result['grip_branches']=[]
    if 'coat_check' in p['process']:
        result['coat_branches']=[]
    if 'dispatch' in p['process']:
        from robotics.factory_dispatch import Dispatcher
        result['grants']=[]

    def failure(role,name,why,**details):
        piece,key=ir['steps'][role][pc[role]]
        err=dict(task=role,step=key,piece=f'Panel_{piece}',ms=now,signal=name,source=writers.get(name),reason=why,**details)
        return dict(result,ok=False,waiting=name,id=err['piece'],first_unmet=err)

    def local(role,s):
        return s if role=='cell' else wires[role+'.'+s]

    while True:
        active=[r for r,q in queues.items() if pc[r]<len(q)]
        if not active:
            break
        progressed=False
        for role in active:
            if due[role]>now:
                continue
            if role in pulse:
                signal[pulse.pop(role)]=0
            step=pc[role]
            piece,key=ir['steps'][role][step]
            line=queues[role][step]
            op=line[0]
            duration=0
            if op=='dispatch':
                if dispatcher is None:
                    dispatcher=Dispatcher(line,now)
                try:
                    state=dispatcher.step(signal,now,block)
                except ValueError as exc:
                    return failure(role,block or 'dispatch',str(exc),code='dispatch')
                if state.get('grant'):
                    result['grants'].append(dict(piece=piece,ms=now,**state))
                if not state.get('done'):
                    progressed |= bool(state)
                    continue
                duration=now-dispatcher.start
                dispatcher=None
            elif op=='wait':
                name=local(role,line[1])
                if signal[name]!=line[2]:
                    if len(line)>3 and (delayed or name==block and name in ('GripReady','CoatReady')):
                        deadlines.setdefault(role,now+line[3])
                    continue
                deadlines.pop(role,None)
            elif op=='set':
                name=local(role,line[1])
                if writers[name]!=role or (signal[name]==line[2] and name not in ('Stacked','Coated')):
                    return failure(role,name,'信号重复写入或未复位')
                if line[2] and name==block:
                    if name in ('GripReady','CoatReady'):
                        # Keep the input low and let the VC's WaitDI deadline expire.
                        line=['set',name,0]
                    else:
                        consumer='cell' if role!='cell' else name[:-5].lower()
                        return dict(failure(role,name,'上游信号阻断'),waiting_task=consumer)
                if not line[2] and name.endswith('Done') and fault=='late-reset' and not delayed:
                    delayed=True
                    due[role]=now+1800001
                    continue
                if line[2] and name in ('Vacuum','SprayOn'):
                    if not signal[role.title()+'Ready'] or piece!=count+1:
                        return failure(role,name,'工件未交接或资源冲突')
                    if name=='SprayOn':
                        painted.add(piece)
                if line[2] and name.endswith('Done') and signal['Vacuum' if role=='pick' else 'SprayOn']:
                    return failure(role,name,'完成应答早于工具复位')
                signal[name]=line[2]
                if signal[name]:
                    events.append([piece,name])
            elif op=='sense_stack':
                name=line[1]
                tray,slot,_=parts[piece-1]
                nx,ny,_=p['layout'][tray]['grid']
                stacked=slot>=nx*ny if observer is None else observer.sense_stack()
                if stacked is None:
                    return failure(role,name,'取件位缺件或目标下方缺少支撑')
                support=(piece,stacked)
                signal[name]=int(stacked and block!=name)
                if signal[name]: events.append([piece,name])
            elif op=='sense_coat':
                name=line[1]
                signal[name]=int(piece in painted and block!=name)
                if signal[name]: events.append([piece,name])
            elif op in ('grip_branch','coat_branch'):
                source=local(role,line[1])
                coat=op=='coat_branch'
                if coat and (not signal['CoatReady'] or signal['Vacuum'] or piece!=count+1):
                    return failure(role,source,'检色决策缺少放行或已吸附')
                if not coat and (not signal['GripReady'] or not signal['Vacuum'] or piece!=count+1):
                    return failure(role,source,'握持决策缺少放行或真空')
                high=signal[source]
                output,duration=line[2:4] if high else line[4:6]
                name=local(role,output)
                if name==block:
                    return failure(role,name,('检色' if coat else '握持')+'分支输出阻断')
                signal[name]=1
                pulse[role]=name
                events.append([piece,name])
                branch=dict(piece=piece,step=key,ms=now,input=source,value=high,output=name,hold_ms=duration)
                result[op+'es'].append(branch)
                if coat and (piece in painted)!=high:
                    return failure(role,source,'推演喷涂状态与检色分支不符',branch=branch)
                if not coat and support!=(piece,high):
                    return failure(role,source,'推演支撑与握持分支不符',branch=branch)
            elif op=='convey':
                if fault=='handoff' and line[1]==p['process']['paint']:
                    return failure(role,'transfer','滚筒交接失败')
                duration=line[3]
            elif op=='delay':
                duration=line[1]
            elif op in ('linear','joint'):
                if fault=='vacuum-loss' and signal['Vacuum'] and role=='pick':
                    return failure(role,'Vacuum','吸持途中失去真空')
            elif op=='complete':
                if piece!=count+1 or any(signal.values()):
                    return failure(role,'CompletedCount','工件占用或信号未复位')
                tray,n,color=parts[count]
                count+=1
                events.append([piece,'placed',tray,n+1,color])
            else:
                return failure(role,op,'未知指令')
            entry=dict(ms=now,task=role,step=key,piece=piece,op=op)
            if op in ('grip_branch','coat_branch'): entry.update(branch)
            if op in ('sense_stack','sense_coat'): entry.update(signal=name,value=signal[name])
            if op=='set' and name==block and name in ('GripReady','CoatReady'): entry['blocked']=True
            channel=local(role,line[1]) if op in ('wait','set') else None
            try:
                if observer is not None:
                    duration=observer.visit(entry,line,channel,duration)
                else:
                    clock.tick(entry,line,channel,duration,duration)
            except Rejected as exc:
                details=exc.details.copy()
                return failure(role,channel or op,details.pop('reason'),**details)
            if op=='dispatch':
                entry['ms']-=duration
            times.append(entry)
            pc[role]+=1
            due[role]=now if op=='dispatch' else now+duration
            progressed=True
        if progressed:
            continue
        for role,end in deadlines.items():
            if end<=now:
                pin=queues[role][pc[role]][1]
                if pin in ('diGripReady','diCoatReady'):
                    return failure(role,local(role,pin),'WaitDI '+pin+' 等待超时',code='timeout',
                                   limit_ms=queues[role][pc[role]][3])
                return failure(role,local(role,queues[role][pc[role]][1]),'等待超时')
        future=[due[r] for r in active if due[r]>now]+list(deadlines.values())
        if dispatcher is not None:
            future.extend(dispatcher.wake(now))
        if not future:
            # Report the current workpiece's outstanding handshake, not a
            # controller already waiting for the next workpiece.
            r=min(active,key=lambda r:(ir['steps'][r][pc[r]][0],r!='cell'))
            return failure(r,local(r,queues[r][pc[r]][1]),'循环等待或无上游')
        now=min(future)
    require(count==len(parts) and not any(signal.values()),'任务结束时计数不足或信号未复位')
    return dict(result,minimum_ms=max(due.values()),completed=count)
