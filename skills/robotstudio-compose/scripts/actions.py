"""Resolve task actions to bounded, addressed instructions in world millimetres."""
from compile_plan import jobs, poses, size, transform
from planning import require


FIELDS = dict(repeat='count actions', when='spray actions', transfer='from to', joint='point speed',
              linear='point speed', grip='', release='', wait='signal value', set='signal value',
              delay='ms', convey='segment', exchange='task', complete='')


def expand(actions, spray, prefix='', depth=0, budget=None):
    require(depth<8,'actions 嵌套超过 8 层')
    budget = [4096] if budget is None else budget
    ids = set()
    for item in actions:
        budget[0]-=1
        require(budget[0]>=0,'单件动作展开超过 4096')
        op, key = item['op'], prefix+item['id']
        require(key not in ids, key+' 步骤 ID 重复')
        ids.add(key)
        fields = set(item)-{'op','id'}
        if op in ('wait','exchange'):
            fields.discard('timeout_ms')
        require(fields==set(FIELDS[op].split()),key+' '+op+' 参数需为 '+FIELDS[op])
        if op=='repeat':
            for i in range(item['count']):
                yield from expand(item['actions'],spray,f'{key}.{i+1}.',depth+1,budget)
        elif op=='when':
            branch=list(expand(item['actions'],spray,key+'.',depth+1,budget))
            if item['spray']==spray:
                yield from branch
        else:
            yield key,item


def defaults(role):
    if role=='cell':
        return [dict(id='take',op='exchange',task='pick'),dict(id='finish',op='complete')]
    core=[dict(id='move',op='transfer',**{'from':'pick','to':'slot'})] if role=='pick' else [
        dict(id='clear',op='joint',point='above',speed=500),dict(id='start',op='joint',point='start',speed=200),
        dict(id='open',op='set',signal='doSpray',value=1),dict(id='coat',op='linear',point='end',speed=150),
        dict(id='close',op='set',signal='doSpray',value=0),dict(id='exit',op='joint',point='above',speed=400)]
    return [dict(id='ready',op='wait',signal='diPart',value=1),*core,
            dict(id='done',op='set',signal='doDone',value=1),dict(id='settle',op='delay',ms=250),
            dict(id='ack',op='wait',signal='diPart',value=0),dict(id='reset',op='set',signal='doDone',value=0)]


def points(p,world,tray,n):
    pro=p['process']
    nx,ny,_=p['layout'][tray]['grid']
    dx,dy=p['layout'][tray]['pitch']
    height=size(p,'piece')[2]
    offset=[(n%nx-(nx-1)/2)*dx,(n//nx%ny-(ny-1)/2)*dy,(n//(nx*ny)+1)*height,0]
    out={'pick':pro['pick'],'slot':transform(world[tray],offset)[:3]}
    if 'paint' in pro:
        x,y,z=pro['paint']
        z+=pro['gap']
        half=pro['stroke']/2
        out.update(start=[x+half,y,z],end=[x-half,y,z],above=[x+half,y,z+pro['lift']])
    for name,pose in world.items():
        if isinstance(size(p,name),list) and 'grid' not in p['layout'][name]:
            require(name not in out,'点位与设备重名 '+name)
            out[name]=[pose[0],pose[1],pose[2]+height]
    for name,point in p.get('points',{}).items():
        frame=point['frame']
        require(name not in out and (frame in world or frame=='world'),'points.'+name+' 重名或参考设备不存在')
        out[name]=transform(world.get(frame,[0]*4),point['xyz']+[0])[:3]
    for name,xyz in list(out.items()):
        require(name+'_clear' not in out,'点位冲突 '+name+'_clear')
        out[name+'_clear']=xyz[:2]+[pro['clear']]
    return out


def motion(role, steps, pts, via, grip_check=None, coat_check=None):
    location=held=None
    route=[]
    active=painted=done=False
    ready=permitted=guarded=False
    inspected=False
    hold=(['grip_branch','diStacked','doStackHold',grip_check['stack_ms'],'doDeckHold',grip_check['deck_ms']]
          if grip_check else ['delay',150])
    for key,a in steps:
        op=a['op']
        require(not done or op in ('delay','wait','set'),key+' 完成应答后仍有作业')
        if coat_check and not inspected and op in ('joint','linear','transfer'):
            require(ready,key+' 检色前须等待 diPart')
            yield key+'.0.1',['wait','diCoatReady',1,coat_check['timeout_ms']]
            yield key+'.0.2',['coat_branch','diCoated','doCure',coat_check['coated_ms'],'doBypass',coat_check['bare_ms']]
            inspected=True
        if grip_check and ready and not permitted and op in ('joint','linear','transfer'):
            yield key+'.0',['wait','diGripReady',1,grip_check['timeout_ms']]
            permitted=True
        if op=='transfer':
            src,dst=a['from'],a['to']
            require(role=='pick' and not held and src in pts and dst in pts and src+'_clear' in pts and dst+'_clear' in pts,
                    key+' 取放点或持有关系无效')
            if grip_check:
                require(ready and permitted and not guarded and (src,dst)==('pick','slot'),key+' grip_check 需先等待 diPart 再从 pick 直接搬运至 slot')
                guarded=True
            for i,line in enumerate([['joint',src+'_clear',500],['linear',src,150],['set','doVac',1],hold,
                                     ['linear',src+'_clear',200],['joint',dst+'_clear',500],['linear',dst,150],
                                     ['set','doVac',0],['delay',150],['linear',dst+'_clear',200]],1):
                yield key+'.'+str(i),line
            route.append((src,dst))
            location=dst+'_clear'
        elif op in ('linear','joint'):
            location=a['point']
            require(location in pts,key+' 未知点位 '+location)
            yield key,[op,location,a['speed']]
        elif op=='delay':
            yield key,[op,a['ms']]
        elif op=='wait':
            require(a['signal']=='diPart',key+' 任务只能等待 DI')
            ready=bool(a['value'])
            yield key,[op,'diPart',a['value']]+([a['timeout_ms']] if 'timeout_ms' in a else [])
        else:
            require(op in ('set','grip','release'),key+' 控制器不支持 '+op)
            sig,val=(a['signal'],a['value']) if op=='set' else ('doVac',int(op=='grip'))
            require(sig in ('doDone','doVac' if role=='pick' else 'doSpray'),key+' 非本任务输出 '+sig)
            if sig=='doVac':
                require(location and bool(held)!=bool(val),key+' 工件持有冲突或无定位')
                if val:
                    held=location
                else:
                    route.append((held,location))
                    held=None
            if sig=='doSpray':
                require(not painted and active!=bool(val) and location==('start' if val else 'end'),key+' 喷涂开关位置不符')
                active=bool(val)
                painted=not active
            if sig=='doDone' and val:
                require(not done and not held and not active and (painted if role=='spray' else route and route[-1][1]=='slot'),
                        key+' 未完成作业或重复应答')
                done=True
            yield key,['set',sig,val]
            if grip_check and sig=='doVac' and val:
                require(ready and permitted and not guarded and held=='pick',key+' grip_check 需先等待 diPart 并到达 pick')
                guarded=True
                yield key+'.1',hold
    require(not held and not active and done,role+' 工具未复位或缺少完成应答')
    if role=='pick':
        require(not coat_check or inspected,'coat_check 缺少检色决策')
        require(not grip_check or guarded,'grip_check 缺少握持决策')
        require(route==list(zip(['pick']+via,via+['slot'])),'pick 吸放路径与 release.via 不符 '+str(route))


def cell(steps, pro, spray, limits):
    at='feed' if 'feed' in pro else 'pick'
    coated=False
    for key,a in steps:
        op=a['op']
        require(at!='complete',key+' 计数后仍有站级动作')
        if op=='delay':
            yield key,[op,a['ms']]
        elif op=='convey':
            segment=a['segment']
            require('travel_ms' in pro,key+' 缺少输送段')
            start,end,i=('feed','paint',0) if segment=='feed' else ('paint','pick',1)
            require(at==start and (i==0 or coated==spray),key+' 输送起点或喷涂交接不符')
            at=end
            yield key,[op,pro[start],pro[end],int(pro['travel_ms'][i])]
        elif op=='exchange':
            role=a['task']
            require(role in limits,key+' 无此任务 '+role)
            if role=='spray':
                require(spray and not coated and at=='paint',key+' 喷涂工件或停位不符')
                coated=True
            else:
                require(at=='pick',key+' 工件尚未到取件位或重复取件')
                at='slot'
            ready,done=role.title()+'Ready',role.title()+'Done'
            ms=a.get('timeout_ms',limits[role])
            exchange=[['wait',done,0,ms],['set',ready,1]]
            guarded=role=='pick' and 'grip_check' in pro
            inspect=role=='pick' and 'coat_check' in pro
            if inspect:
                exchange.append(['sense_coat','Coated'])
            if guarded:
                exchange.append(['sense_stack','Stacked'])
            if guarded or inspect:
                exchange.append(['delay',150])
            if inspect:
                exchange.append(['set','CoatReady',1])
            if guarded:
                exchange.append(['set','GripReady',1])
            exchange.append(['wait',done,1,ms])
            if inspect:
                exchange.extend([['set','CoatReady',0],['set','Coated',0]])
            if guarded:
                exchange.extend([['set','GripReady',0],['set','Stacked',0]])
            exchange.extend([['set',ready,0],['wait',done,0,ms]])
            for i,line in enumerate(exchange,1):
                yield key+'.'+str(i),line
        else:
            require(op=='complete',key+' 站级不支持 '+op)
            require(at=='slot',key+' 完成计数早于最终落位')
            at='complete'
            yield key,[op]
    require(at=='complete','process.actions 未完成，工件停在 '+at)


def prepare(role, spec, order):
    """Both VCs request air at rest. The station chooses the next owner after each pulse."""
    name=role.title()
    limit=spec['timeout_ms']
    yield 'prep.wait',['wait','di'+name+'Prep',1]
    speed=400 if role=='pick' else spec.get('spray_speed',400)
    yield 'prep.move',['joint','pick_clear' if role=='pick' else 'above',speed]
    yield 'prep.request',['set','do'+name+'Request',1]
    for i in range(order[role]):
        prefix='prep.'+str(i+1)+'.'
        yield prefix+'grant',['wait','di'+name+'Grant',1,limit]
        yield prefix+'on',['set','do'+name+'Flow',1]
        yield prefix+'pulse',['delay',spec['quantum_ms']]
        yield prefix+'off',['set','do'+name+'Flow',0]
        if i+1==order[role]:
            yield prefix+'release',['set','do'+name+'Request',0]
        yield prefix+'reset',['wait','di'+name+'Grant',0,limit]
    yield 'prep.exit',['wait','di'+name+'Prep',0,limit]


def compile_actions(p):
    from itertools import chain
    pro=p['process']
    world=poses(p)
    ctrl=p['controllers']
    limits={('pick' if c['expect']=='release' else 'spray'):c['timeout_ms'] for c in p['cases']}
    via=next(c for c in p['cases'] if c['expect']=='release').get('via',[])
    flags=[b.get('spray','spray' in ctrl) for b in pro['batches'] for _ in range(b['count'])]
    instructions={role:[] for role in [*ctrl,'cell']}
    targets={role:{} for role in ctrl}
    labels={r:[] for r in instructions}
    for index,(tray,n,color) in enumerate(jobs(p),1):
        painted=flags[index-1]
        pts=points(p,world,tray,n)
        for role,lines in instructions.items():
            if role=='spray' and not painted:
                continue
            if role=='cell':
                auto=[]
                if 'feed' in pro:
                    auto.append(dict(id='infeed',op='convey',segment='feed'))
                    if painted:
                        auto.append(dict(id='paint',op='exchange',task='spray'))
                    auto.append(dict(id='outfeed',op='convey',segment='transfer'))
                steps=cell(expand(pro.get('actions',auto+defaults(role)),painted),pro,painted,limits)
            else:
                steps=motion(role,expand(ctrl[role].get('actions',defaults(role)),painted),pts,via,
                             pro.get('grip_check') if role=='pick' else None,
                             pro.get('coat_check') if role=='pick' else None)
            if 'dispatch' in pro:
                spec=pro['dispatch']
                order=spec['orders'][index-1]
                if role=='cell':
                    dispatch=['dispatch',int(order['priority']=='spray'),order['pick'],order['spray'],
                              spec['quantum_ms'],spec['timeout_ms'],order['due_ms'],spec.get('join_ms',4000)]
                    steps=chain([('prep.dispatch',dispatch)],steps)
                else:
                    steps=chain(prepare(role,spec,order),steps)
            for key,line in steps:
                if line[0] in ('linear','joint'):
                    xyz=pts[line[1]]
                    table=targets[role]
                    ref=next((j for j,v in table.items() if v==xyz),'j'+str(len(table)+1))
                    table[ref]=xyz
                    line[1]=ref
                lines.append(line)
                labels[role].append([index,key])
                require(len(lines)<=12000,role+' 动作展开超限')
    return dict(tasks=instructions,points=targets,steps=labels,painted=flags)
