import json
import math
import re
from pathlib import Path

from compile_plan import ROOT, digest, jobs, poses, size

PICK = [('PickReady','pick.diPart'), ('pick.doVac','Vacuum'), ('pick.doDone','PickDone')]
SPRAY = [('SprayReady','spray.diPart'), ('spray.doSpray','SprayOn'), ('spray.doDone','SprayDone')]
GRIP = [('GripReady','pick.diGripReady'), ('Stacked','pick.diStacked'),
        ('pick.doDeckHold','DeckHold'), ('pick.doStackHold','StackHold')]
COAT = [('CoatReady','pick.diCoatReady'), ('Coated','pick.diCoated'),
        ('pick.doCure','Cure'), ('pick.doBypass','Bypass')]
AIR = [(role.title()+name,role+'.di'+role.title()+name) if direction=='di' else
       (role+'.do'+role.title()+name,role.title()+name)
       for role in ('pick','spray') for name,direction in
       [('Prep','di'),('Request','do'),('Grant','di'),('Flow','do')]]
RESERVED = set('alias and backward case compact connect const default do else elseif endfor endfunc endif endmodule endproc endrecord endtest endtrap endwhile error exit exitcycle false for from func goto if inout interrupt local module nostep not noview or pers proc raise readonly record retry return step sysmodule test then to trap true try_next trynext undo var viewonly while with xor bool num string jointtarget robtarget tooldata tsuction tspray dipart dodone dovac dospray dipaint dopaintdone waitdi setdo waittime moveabsj movel movej calcrobt palletcycle spraycycle'.split())


def bind_tasks(p):
    devices = p['controllers']
    if 'tasks' not in p:
        require(set(devices) in ({'pick'}, {'pick','spray'}) and all('task' in c for c in devices.values()),'controllers 需绑定 tasks')
        return p
    bound = {}
    for key, task in p['tasks'].items():
        ref = task['controller']
        require(ref in devices and set(devices[ref])=={'name'}, 'tasks.'+key+'.controller 引用错误或重复声明')
        bound[key] = dict(task, name=devices[ref]['name'])
    require(set(devices)=={v['controller'] for v in bound.values()},'存在未绑定任务的控制器')
    require(len({c['name'].lower() for c in devices.values()})==len(devices),'控制器名称重复')
    shared=len(bound)>len(devices)
    for key,c in bound.items():
        expected='T_ROB2' if shared and key=='spray' else 'T_ROB1'
        require(c['task']==expected,'tasks.'+key+'.task 应为 '+expected)
    if shared:
        require(bound['pick']['entry'].lower()!=bound['spray']['entry'].lower(),'共享控制器入口重名')
    return dict(p, controllers=bound)


def physical_port(p, port):
    role,dot,pin=port.partition('.')
    if not dot:return 'SprayPalletProcess.'+port
    ctrl=p['controllers']
    if role=='spray' and ctrl['spray']['name']==ctrl['pick']['name']:
        pin={'diPart':'diPaint','doDone':'doPaintDone'}.get(pin,pin)
    return ctrl[role]['name']+'.'+pin


def unique(pairs):
    out = {}
    for k,v in pairs:
        if k in out:
            raise ValueError('重复字段 '+k)
        out[k] = v
    return out


def load(path):
    obj = json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    json.dumps(obj, allow_nan=False)
    return obj


def require(test, message):
    if not test:
        raise ValueError(message)


def validate(p, base, *, check_schedule=True):
    from jsonschema import Draft202012Validator
    schema = Draft202012Validator(load(ROOT/'plan.schema.json'))
    for err in schema.iter_errors(p):
        raise ValueError(err.json_path+' '+err.message[:250])
    # JSON Schema accepts e.g. 3.0 as an integer. RAPID and Int32.Parse need 3.
    def numbers(value):
        if isinstance(value,dict):return {k:numbers(v) for k,v in value.items()}
        if isinstance(value,list):return [numbers(v) for v in value]
        return int(value) if isinstance(value,float) and value.is_integer() else value
    p = bind_tasks(numbers(p))
    layout, ctrl, pro = p['layout'], p['controllers'], p['process']
    dual = 'spray' in ctrl
    require('world' not in p['frames'], 'frames.world 保留')
    for role,c in ctrl.items():
        entry=c['entry'].lower()
        require(entry not in RESERVED and not re.fullmatch(r'j\d+|v\d+|z\d+',entry),f'controllers.{role}.entry RAPID 保留名')
    names = list(layout)+[v['name'] for v in ctrl.values() if v['task']=='T_ROB1']+['SprayPalletProcess']
    require(len(set(k.lower() for k in names))==len(names), 'layout/controllers 名称重复')
    require(not any(k.lower().startswith('panel_') or k.lower().endswith('_stand') or k.lower() in {'world','completedcount','cellprocess','station'} for k in names),'世界坐标、站、组件、Panel_* 和 *_stand 保留')
    for key, obj in layout.items():
        require(obj['asset'] in p['assets'], f'layout.{key}.asset 引用不存在')
        if isinstance(p['assets'][obj['asset']],dict):
            require(key in ('piece',ctrl['pick']['tool']),f'layout.{key} 只支持为工件或吸具导入 STEP')
        frame = obj.get('frame','world')
        require(frame=='world' or frame in p['frames'],f'layout.{key}.frame 缺少 {frame}')
        if 'tcp' in obj:
            require(key in {v['tool'] for v in ctrl.values()},f'layout.{key}.tcp 仅用于工具')
        if 'spacer_mm' in obj:
            require(dual and key==ctrl['spray']['tool'] and size(p,key)=='Tools/ECCO_70AS__03' and
                    ctrl['spray']['robot'] in layout and layout[ctrl['spray']['robot']]['asset'] in p['assets'] and
                    size(p,ctrl['spray']['robot'])=='Robots/IRB2600_12_165_C_01',
                    f'layout.{key}.spacer_mm 仅适配 IRB2600 和 ECCO 喷枪')
            require((key+'_spacer').lower() not in {v.lower() for v in names},key+'_spacer 名称冲突')
        if 'grid' in obj:
            require(key in {v['tray'] for v in pro['batches']} and isinstance(size(p,key),list),f'layout.{key}.grid/pitch 仅用于托盘')
        if 'surface' in obj:
            require(p['assets'][obj['asset']]=='Equipment/Conveyor Guide 400', f'layout.{key}.surface 未适配该库件')
    for k,asset in p['assets'].items():
        if isinstance(asset,dict):
            path=(base/asset['step']).resolve()
            require(path.is_relative_to(base.resolve()) and path.is_file() and digest(path)==asset['sha256'],f'assets.{k}.step 路径或指纹不符')
    world = poses(p)
    require(set(layout['piece'])=={'asset'} and isinstance(size(p,'piece'),list),'layout.piece 需要箱体或 STEP，初始位置由工序指定')
    refs=[]
    for role,c in ctrl.items():
        robot,tool=c['robot'],c['tool']
        refs.extend([robot,tool])
        require(robot in world and str(size(p,robot)).startswith('Robots/'), f'controllers.{role}.robot 需要有位姿的机器人库件')
        require(tool in layout and set(layout[tool])-{'spacer_mm'}=={'asset','tcp'},f'controllers.{role}.tool 缺少 TCP 或重复定位')
        tcp=layout[tool]['tcp']
        if role=='pick':
            require(isinstance(size(p,tool),list) and tcp==size(p,tool)[2], f'layout.{tool}.tcp 必须等于吸具高度')
        else:
            require(tcp=='library' and str(size(p,tool)).startswith('Tools/'),f'layout.{tool}.tcp 应取库中 TCP')
    require(len(set(refs))==len(refs),'controllers 重复使用机器人或工具')
    require(set(layout)==set(world)|set(refs)|{'piece'},'layout 存在无定位物体')
    expected=PICK+(SPRAY if dual else [])
    if 'dispatch' in pro:
        spec=pro['dispatch']
        require(dual and 'steps' in pro and p.get('watch',{}).get('continuous') and
                all(b.get('spray',True) for b in pro['batches']), 'dispatch 需双臂、steps、全批喷涂和连续检测')
        require(len(spec['orders'])==sum(b['count'] for b in pro['batches']), 'dispatch 订单数与批次不匹配')
        require(all(o['due_ms']>0 and (i==0 or o['due_ms']>spec['orders'][i-1]['due_ms'])
                    for i,o in enumerate(spec['orders'])), 'dispatch 订单交期须严格递增')
        pins={s.split('.')[1].lower() for pair in AIR for s in pair if '.' in s}
        require(all(c['entry'].lower() not in pins for c in ctrl.values()),'RAPID 入口与调度信号重名')
        expected+=AIR
        if 'shuttle' in spec:
            obj=spec['shuttle']['object']
            require(obj in world and set(layout[obj])=={'frame','pose','asset'} and
                    isinstance(p['assets'][layout[obj]['asset']],list) and world[obj][3]==0,
                    'shuttle 需单独的轴对齐箱体')
    if 'grip_check' in pro:
        check=pro['grip_check']
        require(check['stack_ms']>check['deck_ms'],'grip_check.stack_ms 应大于 deck_ms')
        pins={port.split('.')[1].lower() for pair in GRIP for port in pair if '.' in port}
        require(all(c['entry'].lower() not in pins for c in ctrl.values()),'RAPID 入口与握持信号重名')
        expected+=GRIP
    if 'coat_check' in pro:
        check=pro['coat_check']
        require(dual and check['coated_ms']>check['bare_ms'],'coat_check 需喷涂任务且 coated_ms 大于 bare_ms')
        pins={port.split('.')[1].lower() for pair in COAT for port in pair if '.' in port}
        require(all(c['entry'].lower() not in pins for c in ctrl.values()),'RAPID 入口与检色信号重名')
        expected+=COAT
    require(len(set(b for a,b in p['io']))==len(p['io']),'io 多重写入同一端口')
    for i,pair in enumerate(p['io']):
        require(tuple(pair) in expected,f'io[{i}] 方向或端口错误 {pair}')
    require(len(p['io'])==len(expected),'io 缺少握手 '+str(set(expected)-set(map(tuple,p['io']))))
    if 'steps' in pro:
        require(pro['steps']==(['feed','spray','transfer'] if dual else [])+['pick','place'],'process.steps 工序先后不满足握手，可能死等')
    extras={'feed','paint','gap','lift','stroke','travel_ms'}
    require(extras.intersection(pro)==(extras if dual else set()),'process 双机参数缺失或单机多余')
    cases=p['cases']
    require(len(set(c['id'] for c in cases))==len(cases),'cases.id 重复')
    require(sorted(c['expect'] for c in cases)==(['release','spray'] if dual else ['release']),'cases 需逐项覆盖工序')
    release=next(c for c in cases if c['expect']=='release')
    require('grip_check' not in pro or not release.get('via'),'grip_check 仅支持从 pick 直接搬运至 slot')
    require('mm' in release and 'deg' in release and release['deg']<180,'cases.release 缺少有效 mm/deg')
    w,d,h=size(p,'piece')
    surfaces=[k for k,v in layout.items() if 'surface' in v]
    require(dual or not surfaces,'surface 需输送任务')
    for k in release.get('via',[]):
        require(k in world and isinstance(size(p,k),list) and 'grid' not in layout[k] and world[k][3]%90==0,'cases.release.via 中转台错误 '+k)
        dims = [d,w] if world[k][3]%180 else [w,d]
        require(all(a<=b for a,b in zip(dims,size(p,k))) and world[k][2]+h<pro['clear'],k+' 中转台尺寸或净空不足')
    spray_flags=[b.get('spray',dual) for b in pro['batches'] for _ in range(b['count'])]
    require(any(spray_flags)==dual,'喷涂任务与批次不符')
    if dual:
        spray_case=next(c for c in cases if c['expect']=='spray')
        require(not {'mm','deg','via'}.intersection(spray_case),'cases.spray 不接收 mm/deg/via，停位沿用 release.mm')
        require(all(float(ms).is_integer() for ms in pro['travel_ms']) and sum(pro['travel_ms'])<spray_case['timeout_ms'],'cases.spray.timeout_ms 不足以完成两段输送，travel_ms 需整数')
        line=[pro[k] for k in ('feed','paint','pick')]
        require(len(surfaces)==2 and all(k in world and world[k][3]%180==0 for k in surfaces),'layout 需两段沿 X 的滚筒')
        require(line[0][0]>line[1][0]>line[2][0] and all(v[1:]==line[0][1:] for v in line),'process 仅支持沿负 X 的等高直线')
        xs=sorted(world[k][0] for k in surfaces)
        joint=sum(xs)/2
        require(line[0][0]-w/2>=xs[1]-1516.5 and line[2][0]+w/2<=xs[0]+1516.5 and abs(line[1][0]-joint)<=w/2,'process 进料、交接或取件未覆盖两段滚筒')
        require(3033<=xs[1]-xs[0]<=3033+min(50,w/2) and xs[0]-1516.5+w/2<=line[2][0] and line[0][0]<=xs[1]+1516.5-w/2,'layout 滚筒接缝或走料范围不符')
        for k in surfaces:
            require(abs(world[k][1]-line[0][1])+d/2<=200 and abs(layout[k]['surface']+h-line[0][2])<=1 and abs(world[k][2]-170-layout[k]['surface'])<=1,f'layout.{k}.surface 顶面、工件底面或宽度不符')
    require(pro['clear']>pro['pick'][2],'process.clear 未高于取件点')
    occupied=[]
    for i,(name,n,color) in enumerate(jobs(p),1):
        label=f'process.batches 工件 Panel_{i} → layout.{name}'
        require(i<=32 and name in world and 'grid' in layout[name],label+' 未定义托盘或超过32件')
        require(spray_flags[i-1] == (color.upper()!='#D3D3D3'),label+' 喷涂色须异于底色，未喷涂须为灰件')
        nx,ny,nz=layout[name]['grid']
        dx,dy=layout[name]['pitch']
        require(n<nx*ny*nz,label+'.grid 超容量')
        require(world[name][2]+h*(n//(nx*ny)+1)<pro['clear'],label+' 撤离高度过低')
        require(world[name][3]%90==0 and isinstance(size(p,name),list),label+' 需直角托盘和有效尺寸')
        a,b=(d,w) if world[name][3]%180 else (w,d)
        for count,pitch,span,limit in zip((nx,ny),(dx,dy),(a,b),size(p,name)):
            require((count==1 or pitch>=span) and (count-1)*pitch+span<=limit,label+'.pitch 重叠或越界')
        # Also check slots on different trays in the shared world frame.
        x,y,z,yaw=world[name]
        c,s=round(math.cos(math.radians(yaw))),round(math.sin(math.radians(yaw)))
        u,v=(n%nx-(nx-1)/2)*dx,(n//nx%ny-(ny-1)/2)*dy
        top=(x+c*u-s*v,y+s*u+c*v,z+h*(1+n//(nx*ny)))
        for j,other in enumerate(occupied,1):
            require(any(abs(r-t)>=span-1e-6 for r,t,span in zip(top,other,(w,d,h))),label+f' 与 Panel_{j} 落位重叠')
        occupied.append(top)
    if 'watch' in p:
        from watch import validate_watch
        validate_watch(p)
    if check_schedule:
        from actions import compile_actions
        from scheduler import replay
        result=replay(p,compile_actions(p))
        require(result['ok'],'任务联锁或超时 '+str(result.get('first_unmet')))
    return p


def read_plan(path, *, check_schedule=True):
    return validate(load(path),Path(path).parent,check_schedule=check_schedule)


def simulate(p,block=None,fault=None,candidate=None):
    from actions import compile_actions
    from preflight import evaluate
    ir=compile_actions(p)
    if candidate:
        from checks import from_package
        ir=from_package(p,candidate,ir)
    return evaluate(p,ir,block,fault)
