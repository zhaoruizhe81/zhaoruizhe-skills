"""Audit native 6.08 contacts and the optional all-pair interval certificates."""
from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import combinations
from math import dist, isfinite

from compile_plan import jobs, poses, size
from planning import require
from robotics.abb import arm


_SERIAL = ('Base', 'Link1', 'Link2', 'Link3', 'Link4', 'Link5', 'Link6')
_LINKS = {
    'Robots/IRB6700_200_260__04': _SERIAL + ('LinkD1', 'LinkD2'),
    'Robots/IRB2600_12_165_C_01': _SERIAL,
}


def inventory(p, station=None):
    """Only direct mechanical mates can touch unconditionally. Never omit those pairs."""
    world = poses(p)
    robots = {c['robot'] for c in p['controllers'].values()}
    objects = set(p['layout']) - {'piece'} - robots
    objects.update(f'Panel_{i}' for i, _ in enumerate(jobs(p), 1))
    top = objects | robots | {'SprayPalletProcess'}
    links, attachments, mates = {}, [], {}

    def mate(a, b, reason):
        mates[tuple(sorted((a, b)))] = reason

    for role, c in p['controllers'].items():
        robot, tool = c['robot'], c['tool']
        model = size(p, robot)
        require(model in _LINKS and arm(p, role) is not None, 'full_cell 尚未校准 '+robot+' 或 '+tool)
        links[robot] = _LINKS[model]
        objects.update(robot+'/'+s for s in links[robot])
        for a, b in zip(_SERIAL, _SERIAL[1:]):
            mate(robot+'/'+a, robot+'/'+b, 'joint')
        if 'LinkD1' in links[robot]:
            for a, b in [('Link1','LinkD1'), ('Link2','LinkD2'), ('LinkD1','LinkD2')]:
                mate(robot+'/'+a, robot+'/'+b, 'linkage')
        if world[robot][2] > 0:
            top.add(robot+'_stand')
            objects.add(robot+'_stand')
            mate(robot+'/Base', robot+'_stand', 'base')
        attachments.append((robot, tool))
        if role == 'spray':
            links[tool] = ('ECCO_70AS_2_03',)
        if 'spacer_mm' in p['layout'][tool]:
            spacer = tool+'_spacer'
            objects.add(spacer)
            top.add(spacer)
            attachments.append((robot, spacer))
            mate(robot+'/Link6', spacer, 'flange')
            mate(spacer, tool, 'spacer')
        else:
            mate(robot+'/Link6', tool, 'flange')
    require(len(objects) <= 64, 'full_cell 检测对象超过 64 个')
    if station is not None:
        _station(p, station, top, links, attachments, world)
    return dict(objects=sorted(objects), mates=[[*pair, reason] for pair, reason in sorted(mates.items())])


def _station(p, station, top, links, attachments, world):
    from station import find, product
    all_objects = station['objects']
    parent = find(station, p['controllers']['pick']['robot'])['parent']
    roots = [o for o in all_objects if o['parent'] == parent]
    require(sorted(o['name'] for o in roots) == sorted(top), 'full_cell 站内对象缺失、重复或额外')
    require(all('world' in o for o in roots), 'full_cell 存在无定位的站内对象')
    for name, expected in links.items():
        obj = find(station, name)
        actual = [o for o in all_objects if o['parent'] == obj['id']]
        require(obj['type'] == 'MechanismInstance' and sorted(o['name'] for o in actual) == sorted(expected)
                and all(o['type']=='MechanismLinkInstance' and o['model']==obj['model'] for o in actual),
                'full_cell '+name+' 库件连杆清单不符')
    require(sorted((a['robot'],a['tool']) for a in station['attachments']) == sorted(attachments),
            'full_cell 站内工具或垫块绑定不符')
    for a in station['attachments']:
        robot, name = a['robot'], a['tool']
        link = next(o for o in all_objects if o['parent']==find(station,robot)['id'] and o['name']=='Link6')
        tool=find(station,name)
        require(a['source']==link['id'] and a['target']==tool['id'], name+' 非法兰装配')
        require(a['offset'] and all(dist(expected,measured)<1e-6 for expected,measured in
                zip(product(a['offset'],link['world']),tool['world'])), name+' 法兰装配与站内位姿不符')
    for c in p['controllers'].values():
        robot = c['robot']
        x,y,z,_ = world[robot]
        if z > 0:
            base = find(station,robot+'_stand')
            require(dist(base['xyz'],[x-275,y-275,0]) < .01, robot+' 支架位置不符')
    spray = p['controllers'].get('spray')
    if spray and 'spacer_mm' in p['layout'][spray['tool']]:
        gun = spray['tool']
        mounts = {a['tool']:a['offset'] for a in station['attachments']}
        a,b = mounts[gun+'_spacer'], mounts[gun]
        z = p['layout'][gun]['spacer_mm']/1000
        require(a and b and a[:3]==b[:3] and dist(b[3][:3],[a[3][i]+z*a[2][i] for i in range(3)]) < 1e-6,
                '喷枪垫块安装偏移不符')


def _points(samples, n, name):
    require(isinstance(samples,list) and len(samples)==n, name+' 的位置采样缺失')
    points=[]
    for v in samples:
        if v=='=' and points:
            points.append(points[-1])
        else:
            require(isinstance(v,list) and len(v)==3 and all(type(x) in (float,int) and isfinite(x) for x in v),
                    name+' 的位置样本无效')
            points.append(v)
    return points


def _exceptions(p, data, cell, points, panels, mates):
    from physical import CONTACT_MM, check_stack
    world = poses(p)
    grip = p['controllers']['pick']['tool']
    final = {v['id']:v for v in data['panels']}
    supports = {v['piece']:v['support'] for v in check_stack(p,world,final)['contacts']}
    panel_index = {key:i for i,key in enumerate(panels)}
    surfaces = {name:item['surface'] for name,item in p['layout'].items() if 'surface' in item}
    w,d,h = size(p,'piece')
    times = data['watch']['ms']
    holds = [i for i,v in enumerate(cell['vacuum']) if not i or v!=cell['vacuum'][i-1]]
    # Only the settle periods adjacent to an actual vacuum edge can include
    # a stationary touch. During transfer _motion also checks flange following.
    touching = set()
    for edge in holds[1:]:
        step = -1 if cell['vacuum'][edge] else 1
        i = edge-1 if step<0 else edge
        j = cell['completed'][edge]
        if j==len(panels):
            continue
        key=panels[j]
        while 0<=i<len(times) and cell['completed'][i]==j and not cell['vacuum'][i]:
            if dist(points[key][i],points[grip][i])>CONTACT_MM or dist(points[key][i],points[key][edge])>CONTACT_MM:
                break
            touching.add(i)
            i+=step

    def exception(pair, i):
        if pair in mates:
            return mates[pair]
        names = [name for name in pair if name in panel_index]
        if not names:
            return None
        if any(panel_index[key]>=cell['visible'][i] for key in names):
            return 'not_yet_fed'
        key = max(names,key=panel_index.get)
        other = pair[1] if pair[0]==key else pair[0]
        point = points[key][i]
        if other==grip and cell['completed'][i]==panel_index[key]:
            if cell['vacuum'][i]:
                return 'vacuum'
            if i in touching:
                return 'settling'
        if other==supports[key] and dist(point,final[key]['pose']['xyz'])<=CONTACT_MM:
            if other not in panel_index or dist(points[other][i],final[other]['pose']['xyz'])<=CONTACT_MM:
                return 'support'
        if other in surfaces:
            x,y,z = point
            a,b = world[other][:2]
            if (abs(x-a)<=1516.5+w/2 and abs(y-b)+d/2<=200 and abs(z-h-surfaces[other])<=CONTACT_MM):
                return 'roller'
        return None
    return exception


def audit(p, data, catalog):
    watch = data['watch']
    cell, times = watch.get('cell'), watch['ms']
    require(isinstance(cell,dict) and cell.get('source')=='CollisionDetector.CheckCollision' and
            cell.get('detectable')=='Ignore' and cell.get('exclude_invisible') is False,
            'full_cell 缺少全站碰撞原始记录或检测选项不符')
    require(times[0]==0 and times[-1]==data['history'][-1]['ms'] and
            all(b-a in (0,24) for a,b in zip(times,times[1:])), 'full_cell 起止或 24 ms 采样序列不完整')
    require(catalog==inventory(p) and cell.get('objects')==catalog['objects'], 'full_cell 对象清单与站内几何不符')
    pairs = list(combinations(catalog['objects'],2))
    require(cell.get('pairs')==[list(pair) for pair in pairs], 'full_cell 全站对象对缺失、额外或顺序错误')
    for name in ('checks','hits','contacts'):
        require(isinstance(cell.get(name),list) and len(cell[name])==len(pairs),'full_cell '+name+' 数量不符')
    n = len(times)
    panels = [f'Panel_{i}' for i,_ in enumerate(jobs(p),1)]
    points = _motion(p,data,cell,times,panels)
    mates = {(a,b):reason for a,b,reason in catalog['mates']}
    exception = _exceptions(p,data,cell,points,panels,mates)
    totals, contacts, first = [0]*n, [], None
    for pair,checks,hits,runs in zip(pairs,cell['checks'],cell['hits'],cell['contacts']):
        label='full_cell '+' ↔ '.join(pair)
        require(type(checks) is int and checks==n, label+' 逐对检查次数错误')
        require(type(hits) is int and 0<=hits<=n and isinstance(runs,list), label+' 命中采样无效')
        reasons, previous, count = Counter(), -1, 0
        for run in runs:
            require(isinstance(run,list) and len(run)==2 and all(type(x) is int for x in run) and
                    previous<run[0]<run[1]<=n, label+' 碰撞区间越界、重复或未合并')
            a,previous=run
            count+=previous-a
            for i in range(a,previous):
                totals[i]+=1
                reason=exception(pair,i)
                if reason is None and (first is None or i<first[0]):
                    first=(i,label)
                reasons[reason]+=1
        require(count==hits,label+' 碰撞次数与区间不符')
        if hits:
            contacts.append(dict(pair=list(pair),hits=hits,first_ms=times[runs[0][0]],allowed=dict(reasons)))
    if first is not None:
        i,label=first
        raise ValueError(f'{label} 在 {times[i]} ms（样本 {i}）发生未许可碰撞')
    counts=cell.get('contact_counts')
    require(isinstance(counts,list) and all(type(v) is int for v in counts) and counts==totals,
            'full_cell 逐帧碰撞数与逐对区间不一致')
    report=dict(scope='sampled',source=cell['source'],objects=catalog['objects'],pairs=len(pairs),samples=n,
                checks=n*len(pairs),raw_contacts=sum(totals),contacts=contacts,collisions=0,
                interpolated=False,continuous=False)
    if p['watch'].get('continuous'):
        from robotics.abb_sweep import audit as sweep
        result=sweep(p,data,catalog,points,exception)
        report.update(scope='interpolated',interpolated=True,continuous=result['ok'],sweep=result,
                      collisions=result['collisions'])
    return report


def _edges(times, values):
    return [(t, v) for i,(t,v) in enumerate(zip(times,values)) if not i or v!=values[i-1]]


def _motion(p, data, cell, times, panels):
    history = data['history']
    grip = p['controllers']['pick']['tool']
    xyz = cell.get('xyz_mm')
    require(isinstance(xyz,dict) and set(xyz)=={grip,*panels}, 'full_cell 工件、吸具位置列表不符')
    points = {name:_points(raw,len(times),name) for name,raw in xyz.items()}
    for key,limit in [('completed',len(panels)), ('visible',len(panels)), ('vacuum',1)]:
        raw = cell.get(key)
        require(isinstance(raw,list) and len(raw)==len(times) and all(type(v) is int and 0<=v<=limit for v in raw),
                'full_cell '+key+' 采样缺失或无效')
    for key,channel in [('completed','CompletedCount'),('vacuum','Vacuum')]:
        measured = _edges(times,cell[key])
        expected = _edges([f['ms'] for f in history],[f['signals'][channel] for f in history])
        require(len(measured)==len(expected) and all(a==b and abs(t-u)<=24 for (t,a),(u,b) in zip(measured,expected)),
                'full_cell '+channel+' 边沿与 history 不符')
    for f in history:
        ms, key = f['ms'],f['id']
        rows = range(max(0,bisect_left(times,ms)-1), min(len(times),bisect_right(times,ms)+1))
        for name,pose in [(key,'part'),(grip,'tool')]:
            require(any(dist(points[name][i],f[pose]['xyz'])<.001 for i in rows),
                    f'full_cell {name} 在 {ms} ms 与 history 位置不符')
    models = {role:arm(p,role) for role in p['controllers']}
    for role,model in models.items():
        name = p['controllers'][role]['robot']
        tip = 'tcp' if role=='pick' else 'nozzle'
        for f in history:
            require(dist(f[tip]['xyz'],model.forward(f['joints_deg'][name])) < .01,
                    f"full_cell {name} 在 {f['ms']} ms 的关节与 TCP 不符")
    q = data['watch']['joints_deg'][p['controllers']['pick']['robot']]
    pro = p['process']
    initial = pro.get('feed',pro['pick'])
    final = {o['id']:o['pose']['xyz'] for o in data['panels']}
    speed = max(((pro[a][0]-pro[b][0])/duration for a,b,duration in
                 zip(('feed','paint'),('paint','pick'),pro.get('travel_ms',[]))),default=0)
    picked = set()
    for i,ms in enumerate(times):
        if q[i]!='=':
            tip=models['pick'].forward(q[i])
        require(dist(points[grip][i],tip)<.01, f'full_cell {grip} 在 {ms} ms 与六轴位置不符')
        done = cell['completed'][i]
        require(cell['visible'][i]==min(done+1,len(panels)),f'full_cell {ms} ms 可见工件数错误')
        for j,name in enumerate(panels):
            point=points[name][i]
            if j!=done:
                require(dist(point,final[name] if j<done else initial)<.01,
                        f'full_cell {name} 在 {ms} ms 非当前件发生移动')
            elif cell['vacuum'][i]:
                picked.add(name)
                # The SmartComponent may follow the preceding flange read by one Tick.
                require(min(dist(point,points[grip][k]) for k in (max(i-1,0),i))<=1,
                        f'full_cell {name} 在 {ms} ms 真空随动偏离吸具')
            elif name not in picked:
                prior=points[name][i-1] if i else initial
                dt=ms-times[i-1] if i else 0
                require(dist(point[1:],initial[1:])<.01 and point[0]>=pro['pick'][0]-.01 and
                        -.01<=prior[0]-point[0]<=speed*dt+.01,
                        f'full_cell {name} 在 {ms} ms 取件前偏离输送轨迹')
            elif i>=2 and not any(cell['vacuum'][i-2:i]):
                # The component can process a falling edge one Tick after the signal read.
                require(dist(point,points[name][i-1])<.01,f'full_cell {name} 在 {ms} ms 释放后发生移动')
    return points
