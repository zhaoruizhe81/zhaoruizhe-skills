"""Continuous separation for the measured SE(3) interpolation of the ABB cell."""
from collections import Counter
from itertools import product
from math import atan2, dist, hypot, isfinite, pi, radians

from compile_plan import poses, size
from planning import require
from physical import _axes, _gun_tip, rotation_gap
from .abb import _mul, _ry, _rz, arm


def sub(a, b):
    return (a[0]-b[0], a[1]-b[1], a[2]-b[2])


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def vector(v, n):
    return isinstance(v, list) and len(v)==n and all(type(x) in (int,float) and isfinite(x) for x in v)


def spin(a, b):
    """World angular vector for the shortest quaternion arc, per unit interval."""
    w,x,y,z=a[3:]
    t,u,v,r=b[3:]
    dot=w*t+x*u+y*v+z*r
    axis=(w*u-t*x-v*z+r*y, w*v-t*y-r*x+u*z, w*r-t*z-u*y+v*x)
    length=hypot(*axis)
    require(abs(dot)>1e-8, 'continuous 旋转弧不唯一')
    scale=2*atan2(length, abs(dot))/length if length else 0
    if dot<0:
        scale=-scale
    return tuple(k*scale for k in axis)


def relative(a, b, i):
    # Freeze A by applying its time-varying inverse to both shapes. The
    # translation derivative in that frame has an affine norm bound, maximal
    # at an endpoint. The remaining angular rate is omega_B - omega_A.
    w=a.omega[i]
    d0=sub(b.rows[i],a.rows[i])
    d1=sub(b.rows[i+1],a.rows[i+1])
    delta=sub(d1,d0)
    return max(dist(delta,cross(w,d0)),dist(delta,cross(w,d1)))+dist(w,b.omega[i])*b.radius


def corners(a,b,i):
    # Maximise point velocity at the eight enclosing corners. Between ends
    # only R_b(t) is nonlinear. The linear interpolation remainder of a C2
    # function on [0,1] is bounded by max|f''|/8.
    w=a.omega[i] if a else (0,0,0)
    dw=sub(b.omega[i],w)
    d=[sub(b.rows[j],a.rows[j] if a else (0,0,0)) for j in (i,i+1)]
    delta=sub(d[1],d[0])
    peak=0
    for j in (0,1):
        center=sub(cross(w,d[j]),delta)
        peak=max(peak,*(dist(center,cross(dw,v)) for v in b.corners(i+j)))
    return peak+hypot(*dw)*hypot(*b.omega[i])**2*b.radius/8


def slab(a, b, i):
    """Exact simultaneous penetration interval for two nonrotating world-aligned boxes."""
    lo,hi=0.,1.
    for j in range(3):
        left=a.rows[i][j]-b.rows[i][j]
        step=a.rows[i+1][j]-b.rows[i+1][j]-left
        if not step:
            if left > b.dims[j] or left < -a.dims[j]:
                return None
        else:
            x=(-a.dims[j]-left)/step
            y=(b.dims[j]-left)/step
            lo,hi=max(lo,min(x,y)),min(hi,max(x,y))
        if lo>hi:
            return None
    return [lo,hi]


class Body:
    def __init__(self,p,key,world,raw,box,n):
        require(isinstance(box,list) and len(box)==2 and all(vector(v,3) for v in box) and
                all(0<a-b<1e6 for a,b in zip(box[1],box[0])), 'continuous 包围盒无效 '+key)
        require(isinstance(raw,list) and len(raw)==n,'continuous 位姿采样数量错误 '+key)
        rows=[]
        for v in raw:
            if v=='=' and rows:
                rows.append(rows[-1])
            else:
                require(vector(v,7) and abs(hypot(*v[3:])-1)<1e-7, 'continuous 位姿无效 '+key)
                rows.append(v)
        self.rows=rows
        self.box=box
        axes=_axes(dict(quat=rows[0][3:]))
        self.local=[tuple(sum(u*v for u,v in zip(axis,sub(c,rows[0]))) for axis in axes)
                    for c in product(*zip(*box))]
        self.cache={}
        self.radius=hypot(*(max(abs(a-x),abs(b-x)) for a,b,x in zip(*box,rows[0][:3])))
        self.omega=[]
        self.speed=[]
        self.dims=None
        for a,b in zip(rows,rows[1:]):
            omega=(0.,0.,0.) if a is b else spin(a,b)
            self.omega.append(omega)
            self.speed.append(0. if a is b else dist(a[:3],b[:3])+hypot(*omega)*self.radius)
        if key in world and world[key][3]==0 and isinstance(p['assets'][p['layout'][key]['asset']],list):
            dims=size(p,key)
            origin=sub(world[key],(dims[0]/2,dims[1]/2,dims[2]))
            require(dist(sub(box[1],box[0]),dims)<.001 and dist(box[0],rows[0][:3])<.001 and
                    dist(origin,rows[0][:3])<.001 and
                    all(hypot(*v[4:])<1e-12 for v in rows), 'continuous 箱体与规划不符 '+key)
            self.dims=dims

    def corners(self,i):
        if i not in self.cache:
            axes=_axes(dict(quat=self.rows[i][3:]))
            self.cache[i]=[tuple(a*x+b*y+c*z for a,b,c in zip(*axes)) for x,y,z in self.local]
        return self.cache[i]


def _clearance(encoded, runs, n, text):
    require(isinstance(encoded,list) and encoded and isinstance(encoded[0],list) and
            len(encoded[0])==2 and encoded[0][0]==0,text+' 缺起点间距')
    gaps=[]
    last=-1
    value=-2
    for row in encoded:
        require(isinstance(row,list) and len(row)==2 and all(type(v) is int for v in row) and
                last<row[0]<n and -1<=row[1]<=50000 and row[1]!=value, text+' 间距变化点无效')
        if last>=0:
            gaps.extend([value]*(row[0]-last))
        last,value=row
    gaps.extend([value]*(n-last))
    require(gaps.count(-1)==sum(b-a for a,b in runs) and all(gaps[a:b].count(-1)==b-a for a,b in runs),
            text+' 间距与原生接触区间不符')
    return gaps


def _pose(body,i,origin,rotation,key):
    actual=body.rows[i]
    axes=_axes(dict(quat=actual[3:]))
    require(dist(origin,actual[:3])<.01 and all(dist(x,y)<1e-5 for x,y in zip(axes,zip(*rotation))),
            f'continuous {key} 位姿与关节或装配不符 {i}')


def _balancer(bodies,robot,i,yaw,shoulder):
    # IRB6700: the telescoping members share an orientation. Each has a
    # separate hinge, one fixed to Link1 and the other to Link2 (base mm).
    name=robot+'/LinkD1'
    axes=_axes(dict(quat=bodies[name].rows[i][3:]))
    rotation=_mul(yaw,_ry(atan2(-axes[0][2],axes[2][2])))
    fixed,moving=(-349,0,638),(111.26,0,735.63)
    hinges=[]
    for link,key,pivot,parent in (('/Link1',name,fixed,yaw),
                                  ('/Link2',robot+'/LinkD2',moving,shoulder)):
        ref=bodies[robot+link].rows[i]
        hinge=[x+sum(u*t for u,t in zip(axis,pivot)) for x,axis in zip(ref,parent)]
        hinges.append(hinge)
        origin=[x-sum(u*t for u,t in zip(axis,pivot)) for x,axis in zip(hinge,rotation)]
        _pose(bodies[key],i,origin,rotation,key)
    # Independently constrain the common tilt by the direction of the two
    # hinges. The calibrated library uses rounded pivot coordinates in mm.
    baseline=sub(moving,fixed)
    delta=sub(hinges[1],hinges[0])
    nominal=[sum(u*t for u,t in zip(axis,baseline))/hypot(*baseline) for axis in rotation]
    length=hypot(*delta)
    require(length>0 and dist(nominal,[v/length for v in delta])<.0002,
            f'continuous {robot} 平衡杆伸缩方向与铰点不符 {i}')


def _box(body,dims,z,key):
    row=body.rows[0]
    axes=_axes(dict(quat=row[3:]))
    center=[x+z*u for x,u in zip(row,axes[2])]
    spans=[sum(abs(x)*k for x,k in zip(axis,dims)) for axis in zip(*axes)]
    lo,hi=body.box
    require(dist(sub(hi,lo),spans)<.001 and dist([(x+y)/2 for x,y in zip(lo,hi)],center)<.001,
            'continuous 原始箱体尺寸或定位不符 '+key)


def _serial(p,role,w,bodies):
    # ABB library links rotate about their joint centres, while the recorded
    # transforms reference the common, zero-angle base coordinates.
    ctrl=p['controllers'][role]
    model=arm(p,role)
    robot,tool=ctrl['robot'],ctrl['tool']
    pivot=(0,2,3,4,5,5)
    rest=model.links([0]*6)
    local=[[sum(t*x for t,x in zip(axis,sub(rest[j],model.base))) for axis in _rz(-model.yaw)] for j in pivot]
    _pose(bodies[robot+'/Base'],0,model.base,_rz(model.yaw),robot+'/Base')
    spacer=p['layout'][tool].get('spacer_mm')
    if spacer:
        _box(bodies[tool+'_spacer'],[26,26,spacer],spacer/2,tool+'_spacer')
    if role=='pick' and isinstance(p['assets'][p['layout'][tool]['asset']],list):
        dims=size(p,tool)
        _box(bodies[tool],dims,dims[2]/2,tool)
    for i,row in enumerate(w['joints_deg'][robot]):
        if row!='=':
            q=row
            a,b,c,d,e,f=map(radians,q)
            links=model.links(q)
            yaw=_rz(model.yaw+a)
            rotations=[yaw,_mul(yaw,_ry(b)),_mul(yaw,_ry(b+c))]
            wrist=_mul(_mul(rotations[2],_ry(pi/2)),_rz(d))
            bend=_mul(wrist,_ry(e))
            flange=_mul(bend,_rz(f))
            rotations.extend(_mul(t,_ry(-pi/2)) for t in (wrist,bend,flange))
            origins=[[x-sum(t*y for t,y in zip(axis,ref)) for axis,x in zip(mat,links[j])]
                     for mat,ref,j in zip(rotations,local,pivot)]
        for k,(origin,rotation) in enumerate(zip(origins,rotations),1):
            key=robot+'/Link'+str(k)
            if row!='=' or bodies[key].speed[i-1]:
                _pose(bodies[key],i,origin,rotation,key)
        if robot+'/LinkD1' in bodies:
            _balancer(bodies,robot,i,yaw,rotations[1])
        actual=bodies[tool].rows[i]
        if role=='spray':
            if spacer:
                _pose(bodies[tool+'_spacer'],i,links[-2],flange,tool+'_spacer')
            _pose(bodies[tool],i,[x+(spacer or 0)*axis[2] for x,axis in zip(links[-2],flange)],flange,tool)
            xyz=_gun_tip(dict(xyz=actual[:3],quat=actual[3:]))[0]
        else:
            _pose(bodies[tool],i,links[-1],_mul(flange,_ry(pi)),tool)
            xyz=actual[:3]
        require(dist(xyz,links[-1])<.01,f'continuous {tool} TCP 与关节不符 {i}')


def _kinematics(p,data,bodies,points):
    w=data['watch']
    grip=p['controllers']['pick']['tool']
    dims=size(p,'piece')
    for key,xyz in points.items():
        require(all(dist(v[:3],x)<1e-6 for v,x in zip(bodies[key].rows,xyz)),'continuous 与原始位置不符 '+key)
        if key==grip:
            continue
        body=bodies[key]
        if isinstance(p['assets'][p['layout']['piece']['asset']],list):
            _box(body,dims,-dims[2]/2,key)
        number=int(key.split('_')[1])-1
        for i,row in enumerate(body.rows):
            if w['cell']['vacuum'][i] and w['cell']['completed'][i]==number:
                require(any(dist(xyz[i],points[grip][j])<=1 and
                            rotation_gap(row[3:],bodies[grip].rows[j][3:])<.01 for j in (max(0,i-1),i)),
                        f'continuous {key} 真空随动姿态错误 {i}')
            else:
                require(hypot(*row[4:])<1e-5,f'continuous {key} 非吸持期姿态错误 {i}')
    if 'dispatch' in p['process']:
        for i,prep in enumerate(w['cell']['sweep']['signals']['PickPrep']):
            if prep:
                key='Panel_'+str(w['cell']['completed'][i]+1)
                require(dist(points[key][i],p['process']['feed'])<.01,'准备期提前进料 '+key)
    shuttle=p['process'].get('dispatch',{}).get('shuttle',{})
    world=poses(p)
    fixtures=set(world)-{c['robot'] for c in p['controllers'].values()}-{shuttle.get('object')}
    for key in fixtures | {name for name in bodies if name.endswith(('/Base','_stand'))}:
        require(sum(bodies[key].speed)<1e-6,'continuous 固定件发生移动 '+key)
        if key.endswith('_stand'):
            x,y,z,_=world[key[:-6]]
            _pose(bodies[key],0,[x-275,y-275,0],_rz(0),key)
            lo,hi=bodies[key].box
            require(dist(sub(hi,lo),[550,550,z])<.001 and dist(lo,bodies[key].rows[0][:3])<.001,
                    'continuous 支架尺寸或位置不符 '+key)
        elif key in fixtures:
            x,y,z,yaw=world[key]
            rot=_rz(radians(yaw))
            dims=size(p,key)
            if isinstance(dims,list):
                offset=[dims[0]/2,dims[1]/2,dims[2]]
            elif 'surface' in p['layout'][key]:
                offset=[1483.5,200,945]
            else:
                continue
            origin=[v-sum(s*t for s,t in zip(axis,offset)) for v,axis in zip((x,y,z),rot)]
            _pose(bodies[key],0,origin,rot,key)
            if 'surface' in p['layout'][key]:
                lo,hi=bodies[key].box
                require(dist(sub(hi,lo),[3033,590,945])<.001 and
                        dist([(a+b)/2 for a,b in zip(lo,hi)],[x,y,z-472.5])<.001,
                        'continuous 滚筒外廓与定位不符 '+key)
    if shuttle:
        body=bodies[shuttle['object']]
        signal=w['cell']['sweep']['signals']['PickPrep']
        strokes=0
        for i,v in enumerate(body.rows):
            if signal[i] and (not i or not signal[i-1]):
                strokes+=1
            target=(shuttle['travel_mm']*(strokes%2),0,0)
            require(dist(sub(v,body.rows[0]),target)<.001,f'continuous 拨片行程与准备信号不符 {i}')
    for role in p['controllers']:
        _serial(p,role,w,bodies)


def _contact(pair,i,a,b,exception,points,grip):
    if not any(s.startswith('Panel_') for s in pair):
        return None
    r,s=exception(pair,i),exception(pair,i+1)
    if r=='not_yet_fed':
        return r
    if r in ('vacuum','settling') and s in ('vacuum','settling'):
        return r
    # Only a short, vertical final approach or departure may touch a mating
    # plane at the boundary. Do not whitelist the pair for an entire cycle.
    if r or s:
        reason=r or s
        if reason=='roller' and all(v[2]>=points[k][0][2]-.01 and
                                   abs(v[1]-points[k][0][1])<.01 for k in pair if k in points
                                   for v in points[k][i:i+2]):
            return reason
        if max(a.speed[i],b.speed[i])<=10 and all(dist(body.rows[i][:2],body.rows[i+1][:2])<.01
                and hypot(*body.omega[i])<.00001 for body in (a,b)):
            if reason in ('settling','vacuum') and grip in pair:
                part=pair[1] if pair[0]==grip else pair[0]
                if all(points[grip][j][2]>=points[part][j][2]-.01 for j in (i,i+1)):
                    return reason
            if reason=='support':
                return reason
    return None


def _box_gaps(a,b,gaps,items):
    # The native thresholds are lower bounds. Compare them with the actual
    # distance of these two boxes at each distinct sampled placement.
    for i,gap in enumerate(gaps):
        if i and a.rows[i] is a.rows[i-1] and b.rows[i] is b.rows[i-1] and gap==gaps[i-1]:
            continue
        delta=sub(a.rows[i],b.rows[i])
        mm=hypot(*(max(0,x-w,-v-x) for x,v,w in zip(delta,a.dims,b.dims)))
        # A positive integer micrometre is evidence of separation. Allow only
        # floating-point roundoff when comparing that lower bound to the box gap.
        require(gap<=1000*mm+1e-6 and (gap>=0 or mm<.001), 'continuous 箱体间距不符 '+' ↔ '.join(items))


def audit(p,data,catalog,points,exception):
    cell=data['watch']['cell']
    times=data['watch']['ms']
    n=len(times)
    raw=cell.get('sweep')
    require(isinstance(raw,dict) and raw.get('cap_um')==50000 and
            raw.get('source')=='CollisionDetector.CheckCollision+MinimumDistance', 'continuous 缺原生间距')
    names=catalog['objects']
    require(isinstance(raw.get('poses'),dict) and isinstance(raw.get('initial_aabb_mm'),dict) and
            set(raw['poses'])==set(raw['initial_aabb_mm'])==set(names) and
            isinstance(raw.get('gaps_um'),list) and len(raw['gaps_um'])==len(cell['pairs']),
            'continuous 几何或间距清单错误')
    require(isinstance(raw.get('signals'),dict) and all(isinstance(values,list) and len(values)==n
            for values in raw['signals'].values()),'continuous 气路采样缺失')
    world=poses(p)
    bodies={k:Body(p,k,world,raw['poses'][k],raw['initial_aabb_mm'][k],n) for k in names}
    repeated=[i for i in range(n-1) if times[i]==times[i+1]]
    require(all(body.speed[i]<1e-6 for i in repeated for body in bodies.values()),'continuous 同时刻存在位姿跳变')
    channels=[cell['completed'],cell['visible'],cell['vacuum'],*raw['signals'].values()]
    require(all(values[i]==values[i+1] for values in channels for i in repeated),
            'continuous 同时刻存在工艺信号跳变')
    _kinematics(p,data,bodies,points)
    mates={(a,b):why for a,b,why in catalog['mates']}
    grip=p['controllers']['pick']['tool']
    counts,allowed=Counter(),Counter()
    problems=[]
    spans=[]
    problem_pairs=Counter()
    for j,items in enumerate(cell['pairs']):
        pair=tuple(items)
        a,b=(bodies[k] for k in pair)
        changes=raw['gaps_um'][j]
        gaps=_clearance(changes,cell['contacts'][j],n,'continuous '+' ↔ '.join(items))
        require(all(a.rows[i] is not a.rows[i-1] or b.rows[i] is not b.rows[i-1] for i,_ in changes[1:]),
                'continuous 静止刚体间距变化 '+' ↔ '.join(items))
        if pair in mates:
            allowed[mates[pair]]+=n-1
            continue
        if a.dims and b.dims:
            _box_gaps(a,b,gaps,items)
        for i in range(n-1):
            speed=a.speed[i]+b.speed[i]
            if speed==0 and gaps[i]>0 and gaps[i+1]>0:
                counts['stationary']+=1
                continue
            clearance=(max(0,gaps[i])+max(0,gaps[i+1]))/1000
            if a.dims and b.dims:
                fraction=slab(a,b,i)
                if fraction is None:
                    counts['slab']+=1
                    continue
            else:
                fraction=None
            if fraction is None and speed+.002 < clearance:
                counts['world']+=1
                continue
            why=_contact(pair,i,a,b,exception,points,grip)
            if why:
                allowed[why]+=1
                continue
            bound=min(speed,relative(a,b,i),relative(b,a,i))
            if fraction is None and bound+.002 < clearance:
                counts['relative']+=1
                continue
            bound=min(bound,corners(a,b,i),corners(b,a,i),corners(None,a,i)+corners(None,b,i))
            if fraction is None and bound+.002 < clearance:
                counts['corners']+=1
                continue
            kind='collision' if fraction else 'unresolved'
            counts[kind]+=1
            problem_pairs[' / '.join(items)]+=1
            if spans and spans[-1]['pair']==items and spans[-1]['kind']==kind and spans[-1]['stop']==i:
                spans[-1].update(stop=i+1,end_ms=times[i+1])
            else:
                spans.append(dict(kind=kind,pair=items,start=i,stop=i+1,start_ms=times[i],end_ms=times[i+1]))
            if len(problems)<100 or i<problems[-1]['index']:
                problems.append(dict(kind=kind,pair=items,index=i,ms=times[i:i+2],fraction=fraction,
                                     gaps_um=gaps[i:i+2],bound_mm=bound))
                problems.sort(key=lambda item:item['index'])
                del problems[100:]
    total=(n-1)*len(cell['pairs'])
    require(sum(counts.values())+sum(allowed.values())==total, 'continuous 区间总数不符')
    return dict(ok=not problems,scope='interpolated',interpolation='world origin linear + shortest SLERP',
                source=raw['source'],intervals=n-1,repeated=len(repeated),pair_intervals=total,
                methods=dict(counts),exclusions=dict(allowed),mates=catalog['mates'],
                initial_aabb_mm=raw['initial_aabb_mm'],radius_mm={k:v.radius for k,v in bodies.items()},
                collisions=counts['collision'],unresolved=counts['unresolved'],problems=problems,
                problem_spans=spans,problem_pairs=dict(problem_pairs))
