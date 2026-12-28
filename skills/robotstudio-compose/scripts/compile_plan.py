import hashlib
import json
import math
import shutil
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with open(path, 'rb') as src:
        sha = hashlib.sha256()
        for chunk in iter(lambda: src.read(1048576), b''):
            sha.update(chunk)
        return sha.hexdigest()


def transform(base, local):
    x, y, z, a = base
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return [x+c*local[0]-s*local[1], y+s*local[0]+c*local[1], z+local[2], a+local[3]]


def poses(plan):
    frames = {'world': [0]*4}
    todo = dict(plan['frames'])
    while todo:
        ready = [k for k, v in todo.items() if v['parent'] in frames]
        if not ready:
            raise ValueError('frames 循环或缺少父坐标系 '+str(list(todo)))
        for k in ready:
            f = todo.pop(k)
            frames[k] = transform(frames[f['parent']], f['pose'])
    return {k: transform(frames[v['frame']], v['pose']) for k, v in plan['layout'].items() if 'pose' in v}


def size(plan, name):
    value = plan['assets'][plan['layout'][name]['asset']]
    return value['size'] if isinstance(value, dict) else value


def jobs(plan):
    counters = {}
    for batch in plan['process']['batches']:
        name = batch['tray']
        for _ in range(batch['count']):
            slot = counters.get(name, 0)
            yield name, slot, batch['color'].upper()
            counters[name] = slot+1


def vector(point):
    return 'new Vector3('+','.join(format(n/1000,'.12g') for n in point[:3])+')'


def strings(seq):
    return 'new string[]{'+','.join(map(json.dumps,seq))+'}'


def cell_script(steps):
    def row(step):
        if step[0]=='convey':
            step=[step[0],*step[1],*step[2],step[3]]
        return ','.join(map(str,step))
    return 'RSQ2:'+';'.join(map(row,steps))+'!'


def controller_fields(ir):
    for role,table in ir['points'].items():
        name=role.title()
        vectors=','.join(vector(pt) for pt in table.values())
        code=','.join(strings(list(map(str,line))) for line in ir['tasks'][role])
        yield 'public static readonly Vector3[] '+name+'Targets={'+vectors+'};'
        yield 'public static readonly string[][] '+name+'Program={'+code+'};'


class PreflightFailure(ValueError):
    def __init__(self, report):
        super().__init__(report['first_unmet']['reason'])
        self.report = report


def stage(path, plan, dest, package=None, *, before_build=None):
    from actions import compile_actions
    from planning import read_plan,require
    path, dest = Path(path), Path(dest)
    original=digest(path)
    require(read_plan(path,check_schedule=bool(package))==plan,'规划与待编译数据不一致')
    ir=compile_actions(plan)
    meta=dict(mode='reopened' if package else 'first',run=str(uuid.uuid4()),plan=original,package='',component='')
    if package:
        from station import inspect,one
        report=inspect(package)
        assets=[a for a in one(report)['assets'] if a['name']=='CellProcess.dll']
        require(len(assets)==1 and assets[0].get('plan_markers')==[original],'候选包与规划不匹配')
        meta.update(package=report['sha256'],component=assets[0]['sha256'])
    else:
        from preflight import evaluate
        report = dict(evaluate(plan,ir), plan=original)
        if not report['ok']:
            raise PreflightFailure(report)
        if before_build:
            before_build(report)
    world, pro, ctrl = poses(plan), plan['process'], plan['controllers']
    pick, spray = ctrl['pick'], ctrl.get('spray', {})
    spacer=plan['layout'][spray['tool']].get('spacer_mm',0) if spray else 0
    slots, colors, fixtures, models, libraries = [], [], [], [], []
    height = size(plan,'piece')[2]
    for name, n, color in jobs(plan):
        tray = plan['layout'][name]
        nx, ny, _ = tray['grid']
        dx, dy = tray['pitch']
        slots.append(vector(transform(world[name], [(n%nx-(nx-1)/2)*dx, (n//nx%ny-(ny-1)/2)*dy, (n//(nx*ny)+1)*height,0])))
        colors.append('unchecked((int)0xff'+color[1:]+')')
    dest.mkdir(parents=True, exist_ok=False)
    if not package:
        (dest/'preflight.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf8')
    for src in (ROOT/'scripts/rs608').iterdir():
        if package and src.name in ('Motion.cs','CellProcess.cs'):
            continue
        if src.suffix in {'.cs','.ps1','.rsaddin'}:
            shutil.copyfile(src,dest/src.name)
    for name, item in plan['layout'].items():
        src = plan['assets'][item['asset']]
        where = world.get(name,[0]*4)
        dims = [0]*3
        if isinstance(src,dict):
            model = (path.parent/src['step']).resolve()
            if not model.is_relative_to(path.parent.resolve()) or digest(model)!=src['sha256']:
                raise ValueError('STEP 路径或指纹不符 '+name)
            dims, src = src['size'], 'Assets/'+name+'.stp'
            if not package:
                (dest/'Assets').mkdir(exist_ok=True)
                shutil.copyfile(model,dest/src)
                require(digest(dest/src)==plan['assets'][item['asset']]['sha256'],'STEP 复制期间指纹变化 '+name)
        elif isinstance(src,list):
            dims, src = src,'box'
        else:
            libraries.append(src+'.rslib')
        models.append('{'+json.dumps(name)+',new Item{Source='+json.dumps(src)+',Size='+vector(dims)+',Position='+vector(where)+',Yaw='+str(math.radians(where[3]))+',Surface='+str(item.get('surface',0)/1000)+'}}')
        if 'pose' in item and name not in [c['robot'] for c in ctrl.values()]:
            fixtures.append(name)
    paint = pro.get('paint',pro['pick'])
    x,y,z = paint
    z += pro.get('gap',0)
    half = pro.get('stroke',0)/2
    targets = dict(Feed=pro.get('feed',pro['pick']),PickPoint=pro['pick'],Paint=paint,Start=[x+half,y,z],End=[x-half,y,z],Above=[x+half,y,z+pro.get('lift',0)])
    fields = dict(Name=plan['name'],Hash=original,Mode=meta['mode'],Run=meta['run'],Candidate=meta['package'],Pick=pick['robot'],Tool=pick['tool'],Spray=spray.get('robot',''),Gun=spray.get('tool',''),PickEntry=pick['entry'],SprayEntry=spray.get('entry',''))
    lines=['using System.Collections.Generic;','using ABB.Robotics.Math;', 'namespace SprayPallet { internal static class Recipe {',
           'internal class Item {public string Source; public Vector3 Position,Size; public double Yaw,Surface;}',
           'public static readonly Dictionary<string,Item> Objects=new Dictionary<string,Item>{'+',\n'.join(models)+'};']
    lines += ['public const string '+k+'='+json.dumps(v)+';' for k,v in fields.items()]
    lines += ['public static readonly bool GripCheck='+str('grip_check' in pro).lower()+';']
    lines += ['public static readonly bool CoatCheck='+str('coat_check' in pro).lower()+';']
    shuttle=pro.get('dispatch',{}).get('shuttle',{})
    lines += ['public static readonly bool Continuous='+str(plan.get('watch',{}).get('continuous',False)).lower()+';',
              'public static readonly string Shuttle='+json.dumps(shuttle.get('object',''))+';',
              'public static readonly double Stroke='+str(shuttle.get('travel_mm',0)/1000)+';']
    if not package:
        lines += ['public const string CellScript='+json.dumps(cell_script(ir['tasks']['cell']))+';']
        decks=','.join(str(world[tray][2]/1000) for tray,_,_ in jobs(plan))
        lines += ['public static readonly double[] DeckZ={'+decks+'};']
        lines += list(controller_fields(ir))
        if not spray:
            lines += ['public static readonly Vector3[] SprayTargets={};','public static readonly string[][] SprayProgram={};']
    lines += ['public static readonly Vector3 '+k+'='+vector(v)+';' for k,v in targets.items()]
    names=list(dict.fromkeys(ctrl[r]['name'] for r in ('pick','spray') if r in ctrl))
    lines += ['public static readonly bool Dual='+str(bool(spray)).lower()+';',
              'public static readonly bool Shared='+str(len(names)<len(ctrl)).lower()+';',
              'public static readonly bool Watch='+str('watch' in plan).lower()+';',
              'public static readonly bool FullCell='+str(plan.get('watch',{}).get('full_cell',False)).lower()+';',
              'public static readonly double Spacer='+str(spacer/1000)+';',
              'public static readonly string[][] Pairs={'+','.join(map(strings,plan.get('watch',{}).get('pairs',[])))+'};',
              'public const double Tcp='+str(plan['layout'][pick['tool']]['tcp']/1000)+', Clear='+str(pro['clear']/1000)+';',
              'public const int WallSeconds='+str(min(1800,120+(240 if plan.get('watch',{}).get('continuous') else 90)*len(slots)))+';',
              'public static readonly Vector3[] Slots={'+','.join(slots)+'};',
              'public static readonly int[] Colors={'+','.join(colors)+'};',
              'public static readonly double[] Travel='+json.dumps(pro.get('travel_ms',[0,0])).replace('[','{').replace(']','}')+';',
              'public static readonly string[] Fixtures='+strings(fixtures)+';',
              'public static readonly string[] Controllers='+strings(names)+';',
              'public static readonly string[][] Wires={'+','.join(map(strings,plan['io']))+'};','}}']
    (dest/'Recipe.cs').write_text('\n'.join(lines),encoding='ascii')
    (dest/'libraries.txt').write_text('\n'.join(sorted(set(libraries))),encoding='utf8')
    shutil.copyfile(path,dest/'plan.json')
    require(digest(dest/'plan.json')==original,'规划在生成过程中已变化')
    if package:
        shutil.copyfile(package,dest/'candidate.rspag')
        require(digest(dest/'candidate.rspag')==meta['package'],'候选包在生成过程中已变化')
    (dest/'actions.json').write_text(json.dumps(ir,indent=2),encoding='utf8')
    (dest/'stage.json').write_text(json.dumps(meta,indent=2),encoding='ascii')
    info=dict(meta,directory=str(dest),jobs=len(slots))
    if not package:
        info.update(preflight='preflight.json',warnings=len(report['warnings']),pending=report['pending'])
    return info
