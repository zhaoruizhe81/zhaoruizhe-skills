"""Planar registration from PIM object origins, never from screen coordinates."""
import math
from xml.etree import ElementTree as ET

from planning import require
from station import find, one


def angle(deg):
    return (deg+180)%360-180


def pair(spec):
    a,sep,b=spec.partition('=')
    return a,b if sep else a


def frame(st,anchors):
    if not anchors:
        return [0,0,0],0,None
    origin=find(st,anchors[0])
    if len(anchors)==1:
        return origin['xyz'],origin['yaw'],None
    x,y,_=[v-u for u,v in zip(origin['xyz'],find(st,anchors[1])['xyz'])]
    require(math.hypot(x,y)>1e-6,'重合的 XY 锚点')
    return origin['xyz'],math.degrees(math.atan2(y,x)),math.hypot(x,y)


def relative(obj,basis):
    origin,degrees,length=basis
    c,s=math.cos(math.radians(degrees)),math.sin(math.radians(degrees))
    x,y,z=[v-u for u,v in zip(origin,obj['xyz'])]
    yaw=angle(obj['yaw']-degrees)
    x,y=x*c+y*s,y*c-x*s
    m=obj['world']
    det=sum(m[0][i]*(m[1][(i+1)%3]*m[2][(i+2)%3]-m[1][(i+2)%3]*m[2][(i+1)%3]) for i in range(3))
    require(abs(det)>1e-9 and math.hypot(*m[0][:2])>1e-9,'对象变换退化或前向轴垂直')
    item=dict(xyz=[x,y,z],yaw=yaw,model=obj['model'],type=obj['type'],mirrored=det<0)
    if length is not None:
        item['past_end_mm']=x-length
        item['toward_end_mm']=(length-x)*math.cos(math.radians(yaw))-y*math.sin(math.radians(yaw))
    return item


def compare(left,right,objects,anchors=(),mm=1,deg=1):
    require(objects and len(anchors)<=2 and 0<=mm<1e6 and 0<=deg<180,'需指定对象、0–2 个锚点及有效容差')
    stations=one(left),one(right)
    bases=[frame(st,[pair(k)[i] for k in anchors]) for i,st in enumerate(stations)]
    rows=[]
    for spec in objects:
        a,b=[relative(find(st,key),base) for st,key,base in zip(stations,pair(spec),bases)]
        distance=math.dist(a['xyz'],b['xyz'])
        turn=angle(b['yaw']-a['yaw'])
        side_swap=bool(anchors and a['xyz'][1]*b['xyz'][1]<0 and min(abs(a['xyz'][1]),abs(b['xyz'][1]))>mm)
        changed=(a['model'],a['type'])!=(b['model'],b['type'])
        rows.append(dict(object=spec,reference=a,candidate=b,delta_mm=distance,delta_deg=turn,
            opposite=abs(turn)>=180-deg,side_swap=side_swap,model_changed=changed,
            ok=distance<=mm and abs(turn)<=deg and not changed and a['mirrored']==b['mirrored']))
    return dict(ok=all(r['ok'] for r in rows),anchors=anchors,frames=bases,rows=rows,
                sources=[left['sha256'],right['sha256']],units=['mm','deg'],scope='XY yaw and XYZ model origins, library paths only')


def svg(report,path):
    rows=report['rows']
    h=555+26*len(rows)
    root=ET.Element('svg',xmlns='http://www.w3.org/2000/svg',viewBox=f'0 0 1200 {h}',width='1200',height=str(h))
    def tag(name,**attrs):
        return ET.SubElement(root,name,{k:str(v) for k,v in attrs.items()})
    def text(x,y,value,color='#142d46'):
        tag('text',x=x,y=y,fill=color,style='font:16px sans-serif').text=value
    tag('rect',width=1200,height=h,fill='white')
    keys=['reference','candidate']
    xs,ys=zip(*(r[k]['xyz'][:2] for r in rows for k in keys))
    scale=min(490/max(1,max(xs)-min(xs)),365/max(1,max(ys)-min(ys)))
    for j,key in enumerate(keys):
        off=600*j
        color=['#125080','#ab4c18'][j]
        text(off+28,35,['参考站','待核站'][j]+'    +X →    +Y ↑    箭头表示基座或模型的局部 +X',color)
        tag('rect',x=off+15,y=55,width=570,height=455,fill='#f3f6f9')
        for n,r in enumerate(rows,1):
            item=r[key]
            x=off+300+(item['xyz'][0]-(max(xs)+min(xs))/2)*scale
            y=280-(item['xyz'][1]-(max(ys)+min(ys))/2)*scale
            tag('path',d='M0 0 H31 M23 -6 L31 0 L23 6',transform=f'translate({x} {y}) rotate({-item["yaw"]})',fill='none',stroke=color,style='stroke-width:3')
            tag('circle',cx=x,cy=y,r=5,fill=color)
            text(x-7,y-13,str(n))
    for n,r in enumerate(rows,1):
        text(30,524+n*26,f'{n}   {r["object"]}')
        text(610,524+n*26,f'{r["delta_mm"]:.2f} mm     {r["delta_deg"]:+.2f}°    '+('库件或类型变化' if r['model_changed'] else ''),'#197351' if r['ok'] else '#ab3018')
    with open(path,'xb') as stream:
        ET.ElementTree(root).write(stream,encoding='utf-8')
