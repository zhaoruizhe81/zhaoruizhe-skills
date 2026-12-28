"""Shared pneumatic supply. Predict events offline and independently check two VC traces."""
from math import dist

from planning import require

ROLES = ('Pick', 'Spray')
RESET_MS = 150


def forecast(spec, order, arrivals):
    """Calendar in ms, assuming immediate flow at grant and ideal pulse length."""
    remaining={r:order[r.lower()] for r in ROLES}
    turn=order['priority'].title()
    due=min(max(arrivals.values()),min(arrivals.values())+spec.get('join_ms',4000))
    grants=[]
    while any(remaining.values()):
        due=max(due,min(arrivals[r] for r in ROLES if remaining[r]))
        queue=[r for r in ROLES if remaining[r] and arrivals[r]<=due]
        owner=turn if turn in queue else queue[0]
        remaining[owner]-=1
        end=due+spec['quantum_ms']
        grants.append(dict(role=owner,grant_ms=due,release_ms=end,queue=queue,remaining=remaining.copy()))
        turn='Pick' if owner=='Spray' else 'Spray'
        due=end+RESET_MS
    return dict(request_ms=arrivals.copy(),grants=grants,end_ms=due)


class Dispatcher:
    def __init__(self, row, now):
        _, self.next, a, b, self.quantum, limit, self.due, self.join = row
        self.start = self.resume = now
        self.deadline = now + limit
        self.remaining = [a, b]
        self.first = self.owner = self.on = None
        self.started = False

    def wake(self, now):
        times = [self.deadline + 1, self.resume]
        if self.first is not None:
            times.append(self.first + self.join)
        return (t for t in times if t > now)

    def step(self, signal, now, block=None):
        if now > self.deadline:
            raise ValueError('气路等待超时，剩余脉冲 '+str(self.remaining))
        if not self.started:
            self.started = True
            for role in ROLES:
                signal[role+'Prep'] = int(role+'Prep' != block)
            return {'start': True}
        if now < self.resume:
            return {}
        if self.owner is not None:
            i = self.owner
            name = ROLES[i]
            if signal[name+'Flow']:
                if self.on is None:
                    self.on = now
                return {}
            if self.on is None:
                return {}
            if now-self.on != self.quantum:
                raise ValueError(name+'Flow 时长错误')
            self.remaining[i] -= 1
            signal[name+'Grant'] = 0
            self.owner = self.on = None
            self.next = 1-i
            self.resume = now+RESET_MS
            return {'release': name}
        if not any(self.remaining):
            if any(signal[r+'Request'] for r in ROLES):
                return {}
            for role in ROLES:
                signal[role+'Prep'] = 0
            return {'done': True}
        ready = [j for j in (self.next, 1-self.next) if self.remaining[j] and signal[ROLES[j]+'Request']]
        if not ready:
            return {}
        if self.first is None:
            self.first = now
        if len(ready) == 1 and now < self.first+self.join and all(self.remaining) and self.on is None and self.resume == self.start:
            return {}
        self.owner = ready[0]
        role = ROLES[self.owner]
        signal[role+'Grant'] = int(role+'Grant' != block)
        return {'grant': role, 'queue': [ROLES[j] for j in ready], 'remaining': self.remaining.copy()}


def _windows(values):
    edges=[i for i,x in enumerate(values) if i and x!=values[i-1]]
    require(not values[0] and not values[-1], '气路未从零启动或未复位')
    return list(zip(edges[::2],edges[1::2],strict=True))


def _read(p,data,meta):
    from cell_watch import _edges
    w,history=data['watch'],data['history']
    ts=w['ms']
    raw=w['cell']['sweep']['signals']
    names={r+k for r in ROLES for k in ('Prep','Request','Grant','Flow')}
    require(set(raw)==names,'气路信号清单不符')
    windows={}
    for key,v in raw.items():
        require(isinstance(v,list) and len(v)==len(ts) and all(type(x) is int and x in (0,1) for x in v),
                '气路非法采样 '+key)
        measured=_edges(ts,v)
        # history awaits the VC queries. A transition is bracketed by its last
        # old and first new read, allowing one Tick for callback order.
        expected=[]
        old=previous=0
        for f in history:
            x=f['signals'][key]
            if x!=old:
                expected.append((previous,f['ms'],x))
            old,previous=x,f['ms']
        require(len(measured)==1+len(expected) and all(x==y and a-24<=t<=b+24 and b-t<=75
                for (t,x),(a,b,y) in zip(measured[1:],expected)),
                key+' 边沿与 history 不符')
        windows[key]=_windows(v)
    require(raw['PickPrep']==raw['SprayPrep'], '双臂准备不同步')
    motion=[]
    for role in ROLES:
        task=role.lower()
        name=p['controllers'][task]['robot']
        # The first motion in every dispatched task is the generated preparation target.
        target=meta['joint_targets'][task]['j1']
        moving=set()
        for i,q in enumerate(w['joints_deg'][name]):
            if q=='=':
                q=prev
            if i and dist(q,prev)>.001:
                moving.add(i)
            prev=q
            prep,request,grant,flow=(raw[role+s][i] for s in ('Prep','Request','Grant','Flow'))
            require(prep or not (request or grant or flow), f'{role} 准备期外占用气路 {ts[i]} ms')
            require(not flow or request and grant, f'{role} 未获许可供气 {ts[i]} ms')
            require(not (request or grant) or dist(q,target)<.01,f'{role} 请求期间未到准备位 {ts[i]} ms')
        motion.append(moving)
    require(not any(a and b for a,b in zip(raw['PickGrant'],raw['SprayGrant'])), '双臂气路授权重叠')
    return windows,motion[0]&motion[1]


def _pulses(p,data,meta,windows):
    from evidence import _POINTER
    ts=data['watch']['ms']
    pulses=[]
    spec=p['process']['dispatch']
    for role in ROLES:
        c=p['controllers'][role.lower()]
        task=c['name']+'/'+c['task']
        lines=meta['pointer_sources'][task]['flow_lines']
        grants,flows=windows[role+'Grant'],windows[role+'Flow']
        require(len(grants)==len(flows)==len(lines)==sum(o[role.lower()] for o in spec['orders']),
                role+' 授权或脉冲数量不符')
        for (a,b),(on,off),line in zip(grants,flows,lines):
            require(a<=on<off<=b and ts[on]-ts[a]<=72 and ts[b]-ts[off]<=48 and
                    abs(ts[off]-ts[on]-spec['quantum_ms'])<=75,role+' 授权窗口或反馈脉宽不符')
            seen=[]
            for f in data['history']:
                stamp=f['pointer_ms']
                if stamp is None or not ts[on]<=stamp<ts[off]-75 or not f['signals'][role+'Flow']:
                    continue
                span=_POINTER.fullmatch(f['pointers'][task])
                require(span and int(span[1])==int(span[3])==line,role+' 流量脉冲指针与 WaitTime 不符')
                seen.append(stamp)
            require(seen,role+' 流量脉冲缺少 WaitTime 指针')
            pulses.append(dict(role=role,start=a,end=b,off=off,grant_ms=ts[a],release_ms=ts[b],
                               flow_ms=[ts[on],ts[off]],wait_line=line,pointer_ms=seen[0]))
    return sorted(pulses,key=lambda row:row['start'])


def audit_dispatch(p,data,meta):
    """Reconstruct decisions from measured requests, independently of the scheduling loop."""
    spec=p['process']['dispatch']
    w=data['watch']
    ts=w['ms']
    windows,moving=_read(p,data,meta)
    pulses=_pulses(p,data,meta,windows)
    edges=[i for i,x in enumerate(w['cell']['completed']) if i and w['cell']['completed'][i-1]!=x]
    orders=spec['orders']
    require(len(edges)==len(orders)==len(windows['PickPrep'])==len(windows['PickRequest'])==len(windows['SprayRequest']),
            '准备、请求或完成次数与订单不符')
    rows=[]
    for j,(order,(start,stop),done) in enumerate(zip(orders,windows['PickPrep'],edges)):
        previous=edges[j-1] if j else 0
        require(previous<=start<stop<done and ts[start]-ts[previous]<=48 and
                ts[stop]-ts[start]<=spec['timeout_ms']+24,'准备期与订单不同步或已超时')
        require(ts[done]<=order['due_ms'], f'Panel_{j+1} 交期 {order["due_ms"]} ms，实际 {ts[done]} ms')
        requests={r:windows[r+'Request'][j] for r in ROLES}
        require(all(start<=a<b<=stop for a,b in requests.values()),'气路请求跨订单')
        arrival={r:ts[a] for r,(a,_) in requests.items()}
        remaining={r:order[r.lower()] for r in ROLES}
        turn=order['priority'].title()
        ready_at=min(max(arrival.values()),min(arrival.values())+spec.get('join_ms',4000))
        grants=[v for v in pulses if start<=v['start']<stop]
        require(len(grants)==sum(remaining.values()), '气路脉冲跨订单')
        last_owner=None
        for v in grants:
            r=v['role']
            queue=[k for k in sorted(ROLES,key=lambda x:x!=turn) if remaining[k] and
                   requests[k][0]<=v['start']<requests[k][1]]
            require(queue and r==queue[0],f'{v["grant_ms"]} ms 轮换次序或请求状态错误')
            expected=max(ready_at,min(arrival[k] for k in ROLES if remaining[k]))
            require(-24<=v['grant_ms']-expected<=72 and v['end']<=stop,'授权延迟或提前')
            remaining[r]-=1
            if not remaining[r]:
                require(0<=ts[requests[r][1]]-ts[v['off']]<=48,r+' 未在最后脉冲结束后复位')
            v.update(queue=queue,remaining=remaining.copy(),preempted=last_owner in queue and last_owner!=r)
            last_owner=r
            ready_at=v['release_ms']+RESET_MS
            turn='Pick' if r=='Spray' else 'Spray'
        require(not any(remaining.values()) and -24<=ts[stop]-ready_at<=72, '订单脉冲不足或准备结束时刻异常')
        overlap=sum(ts[i]-ts[i-1] for i in moving if start<i<stop)
        rows.append(dict(piece=j+1,prep_ms=[ts[start],ts[stop]],request_ms=arrival,priority=order['priority'],
                         grants=grants,concurrent_motion_ms=overlap,completed_ms=ts[done],
                         due_ms=order['due_ms'],slack_ms=order['due_ms']-ts[done]))
    overlap=sum(row['concurrent_motion_ms'] for row in rows)
    require(overlap>0,'实测双臂缺少同时进位')
    return dict(orders=rows,pulses=len(pulses),concurrent_motion_ms=overlap,
                preemptions=sum(v['preempted'] for v in pulses),busy_ms=sum(v['flow_ms'][1]-v['flow_ms'][0] for v in pulses))
