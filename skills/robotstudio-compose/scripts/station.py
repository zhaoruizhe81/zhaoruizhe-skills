"""Read ABB PIM documents without loading add-ins or resolving external paths."""
import hashlib
import math
import re
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from compile_plan import digest
from planning import require


def xml(data):
    require(b'<!DOCTYPE' not in data.replace(b'\0',b'').upper(),'不接受 DTD')
    root=ET.fromstring(data)
    for e in root.iter():
        e.tag=e.tag.split('}')[-1]
    return root


def read(z,name,mb=16):
    require(z.getinfo(name).file_size<=mb*1048576,'成员过大 '+name)
    return z.read(name)


def val(e,path,attr='Value',default=''):
    child=e.find(path)
    return child.get(attr,default) if child is not None else default


def matrix(e,tag='Transform'):
    m=e.find(tag)
    if m is None:
        return None
    rows=[[float(val(m,'Row'+i+'/'+j)) for j in 'XYZW'] for i in 'XYZT']
    require(all(math.isfinite(v) for r in rows for v in r),'无效变换')
    return rows


def product(a,b):
    return [[sum(x*y for x,y in zip(r,c)) for c in zip(*b)] for r in a]


def pim(root):
    objs={e.get('ID'):e for e in root.findall('Objects/*')}
    require(objs and len(objs)==len(root.findall('Objects/*')),'PIM 对象表缺失或重复 ID')
    docs={d.get('ID'):d.get('Location','').replace('\\','/') for d in root.findall('ReferencedDocuments/DocRef')}
    result=dict(version=root.get('SaveVersion'),dependencies=docs,objects=[],controllers={},attachments=[],tasks=[],wires=[],code=[],assets=[],unknown=[])
    def name(i):
        return val(objs[i],'Name') if i in objs else ''
    def parent(i):
        return val(objs[i],'Parent','ID') if i in objs else ''
    controllers={}
    for i,e in objs.items():
        if e.tag=='IRC5Controller':
            label=val(e,'SystemPath').replace('\\','/').split('/')[-1] or name(i)
            controllers[val(e,'UniqueId')]=label
            result['controllers'][label]=i
        if e.tag=='Attachment':
            child=val(e,'TargetObject','ID'); source=val(e,'SourceObject','ID')
            result['attachments'].append(dict(source=source,link=name(source),robot=name(parent(source)),target=child,tool=name(child),offset=matrix(e,'OffsetTransform')))
        if e.tag=='SmartComponentDef' and val(e,'CodeBehindLocation'):
            result['code'].append(val(e,'CodeBehindLocation'))
        if e.tag=='Asset':
            result['assets'].append(dict(name=name(i),stream=val(e,'Blob','StreamID')))
        if e.tag=='Station':
            for wire in e.findall('IOConnections/Element'):
                result['wires'].append([val(wire,side+'ObjectName')+'.'+val(wire,side+'Signal') for side in ('Source','Target')])
        m=matrix(e)
        if m is None and not (e.tag.endswith('Instance') or e.tag in ('Part','Assembly','Mechanism','SmartComponent','Frame')):
            continue
        doc=val(e,'Definition','DocID')
        item=dict(id=i,uid=val(e,'UniqueId'),name=name(i),type=e.tag,parent=parent(i),model=docs.get(doc,''),local=m)
        result['objects'].append(item)
        if m is None:
            result['unknown'].append([i,'transform']);continue
        seen={i}; k=parent(i)
        while k in objs and objs[k].tag not in ('AssemblyRoot','Station'):
            require(k not in seen and len(seen)<100,'父级循环或嵌套过深 '+i)
            seen.add(k)
            ancestor=matrix(objs[k])
            if ancestor is None:
                result['unknown'].append([i,'parent transform '+k]);break
            m=product(m,ancestor); k=parent(k)
        else:
            if k and k not in objs and k not in ('0','-1'):
                result['unknown'].append([i,'missing parent '+k]);continue
            item.update(world=m,xyz=[round(x*1000,6) for x in m[3][:3]],yaw=math.degrees(math.atan2(m[0][1],m[0][0])))
    for e in objs.values():
        if e.tag=='TaskSimulationConfiguration':
            cfg=objs[val(e,'Parent','ID')]
            result['tasks'].append(dict(controller=controllers.get(val(cfg,'ControllerId')),name=val(e,'_taskName'),entry=val(e,'_entryPoint'),active=val(e,'_active')=='true',auto=val(cfg,'AutoStartProgram')=='true'))
    return result


def scan(z):
    names=z.namelist()
    require(len(names)<=20000 and len(names)==len(set(n.casefold() for n in names)),'重复文件或条目过多')
    require(sum(f.file_size for f in z.infolist())<=512*1048576,'展开总量超过限制')
    require(all('..' not in n.replace('\\','/').split('/') and not n.startswith(('/','\\')) and ':' not in n for n in names),'非相对 ZIP 路径')
    return names


def station(z):
    names=scan(z)
    result=pim(xml(read(z,'PIM.xml',48)))
    for a in result['assets']:
        files=[n for n in names if a['stream'] and a['stream'] in n]
        if len(files)==1:
            blob=read(z,files[0])
            a['sha256']=hashlib.sha256(blob).hexdigest()
            if a['name']=='CellProcess.dll':
                a['plan_markers']=[x.decode('utf-16le') for x in re.findall(rb'(?:[0-9a-f]\x00){64}',blob)]
                start='RSQ2:'.encode('utf-16le')
                if start in blob:
                    # csc stores the const field and the inlined literal in separate heaps.
                    copies=blob.split(start)[1:]
                    programs={part.split(b'!\x00',1)[0] for part in copies}
                    require(len(programs)==1 and all(b'!\x00' in part for part in copies),'组件指令表损坏或副本冲突')
                    a['cell_script']='RSQ2:'+programs.pop().decode('utf-16le')+'!'
    return result


def inspect(path):
    report=dict(sha256=digest(path),backups={},stations=[])
    with ZipFile(path) as z:
        names=scan(z)
        if 'PIM.xml' in names:
            report['stations'].append(station(z))
        for n in names:
            if n.lower().endswith('.rsstn'):
                with ZipFile(BytesIO(read(z,n,96))) as sub:
                    report['stations'].append(dict(station(sub),path=n))
            parts=n.split('/')
            if len(parts)<3 or parts[0]!='Backups':
                continue
            vc=report['backups'].setdefault(parts[1],dict(modules={},signals={},rw=[]))
            if n.lower().endswith(('.mod','.sys')):
                data=read(z,n); text=data.decode('latin1')
                clean=re.sub(r'!.*|"[^"\r\n]*"','',text)
                vc['modules']['/'.join(parts[2:])]=dict(sha256=hashlib.sha256(data).hexdigest(),procedures=re.findall(r'(?im)^\s*(?:LOCAL\s+)?PROC\s+(\w+)\s*\(',clean),moves=len(re.findall(r'(?im)^\s*Move(?:AbsJ|L|J)\s',clean)))
            elif n.endswith('/EIO.cfg'):
                text=read(z,n).decode('latin1').replace('\\\r\n',' ').replace('\\\n',' ')
                vc['signals'].update(re.findall(r'-Name\s+"([^"]+)"[^\r\n]*?-SignalType\s+"(\w+)"',text))
            elif parts[2:] == ['system.xml']:
                vc['rw']=[v.get('version') for v in xml(read(z,n)).iter('Media') if v.get('name')=='RobotWare']
    require(report['stations'],'未找到 PIM.xml 或 .rsstn')
    return report


def one(report):
    require(len(report['stations'])==1,'需指定单座工作站')
    return report['stations'][0]


def find(st,key):
    items=[o for o in st['objects'] if (o['id']==key[1:] if key.startswith('@') else o['name']==key)]
    require(len(items)==1 and 'world' in items[0],key+' 对象缺失、重名或变换未知，可用 @ID')
    return items[0]
