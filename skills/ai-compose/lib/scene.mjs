import { normalize } from './manifest.mjs'
import { images } from './images.mjs'

export function points(value,ppi=96){
  if(typeof value==='number'&&Number.isFinite(value))return value
  const m=typeof value==='string'&&value.match(/^(-?(?:\d+\.?\d*|\.\d+))(mm|cm|in|pt|px)$/)
  if(!m||!Number.isFinite(ppi)||ppi<=0)throw Error(`尺寸无效 ${value}`)
  return Number(m[1])*({pt:1,px:72/ppi,mm:72/25.4,cm:72/2.54,in:72})[m[2]]
}

const lengths=new Set('x y cx cy rx ry x1 x2 y1 y2 width height size leading radius dashOffset stepX stepY'.split(' '))
const arrays=new Set('origin from to center radius dash'.split(' '))
function units(o,pt) {
  for(const [key,v] of Object.entries(o)){
    if(lengths.has(key)&&typeof v==='string')o[key]=pt(v)
    if(arrays.has(key)&&Array.isArray(v))o[key]=v.map(pt)
    if(key==='commands'&&Array.isArray(v))o[key]=v.map(([op,...coords])=>[op,...coords.map(pt)])
    if(['subpaths','operands'].includes(key)&&Array.isArray(v))o[key]=v.map(path=>{
      if(Array.isArray(path))return path.map(([op,...coords])=>[op,...coords.map(pt)])
      units(path,pt);return path
    })
    if(['transform','stroke','fill','layout'].includes(key)&&v&&typeof v==='object')units(v,pt)
  }
}

function arrange(o,pt){
  if(!o.layout)return
  const {axis='x',gap=0,align='start',span,...other}=o.layout
  if(Object.keys(other).length||!['x','y'].includes(axis)||!['start','center','end'].includes(align)||!Array.isArray(o.children)||!o.children.length)throw Error(`${o.id}.layout 无效`)
  const [a,b]=axis==='x'?['width','height']:['height','width']
  if(o.children.some(c=>!['rect','image'].includes(c.type)||c.transform))throw Error(`${o.id}.layout 需要无变换的矩形或图像`)
  const extent=Math.max(...o.children.map(c=>c[b])),used=o.children.reduce((s,c)=>s+c[a],0)
  const delta=span===undefined?pt(gap):(pt(span)-used)/Math.max(1,o.children.length-1)
  if(!(delta>=0))throw Error(`${o.id}.layout 间距不足`)
  let offset=0
  for(const c of o.children){
    c[axis]=offset;c[axis==='x'?'y':'x']=(extent-c[b])*({start:0,center:.5,end:1})[align];offset+=c[a]+delta
  }
  delete o.layout
}

export async function compile(input,root) {
  const {expandLettering}=await import('./text-path.mjs')
  const {expandPattern}=await import('./pattern.mjs')
  const {boards,components={},swatches={},guides,ppi=96,gap=20,...m}=structuredClone(input)
  if(!Number.isFinite(ppi)||ppi<=0||ppi>10000)throw Error('ppi 无效')
  const pt=v=>points(v,ppi), img=images(root)
  const owners=new Map(), blank=new Set()
  function blankPolicy(board,i){
    if(!Object.hasOwn(board,'allowBlank'))return
    if(typeof board.allowBlank!=='boolean')throw Error(`画板 ${i+1} 的 allowBlank 须为布尔值`)
    if(board.allowBlank)blank.add(i)
    delete board.allowBlank
  }
  let view, count=0
  if(boards!==undefined){
    if(m.board||!Array.isArray(boards)||!boards.length||boards.length>32||pt(gap)<0)throw Error('boards 须为 1–32 项，与 board 互斥')
    let x=0
    view=boards.map((b,i)=>{
      blankPolicy(b,i)
      const {name,width,height,...extra}=b
      if(Object.keys(extra).length||typeof name!=='string'||!name.trim()||name.length>256||/[\x00-\x1f]/.test(name)||pt(width)<=0||pt(height)<=0)throw Error(`boards[${i}] 无效`)
      const board={name,width:pt(width),height:pt(height),x,y:0}; x+=board.width+pt(gap);return board
    })
    m.board={name:view[0].name,width:view.at(-1).x+view.at(-1).width,height:Math.max(...view.map(b=>b.height))}
  }else if(m.board) { blankPolicy(m.board,0); units(m.board,pt) }
  if(!m.board||!Array.isArray(m.layers))throw Error('清单需要 board 或 boards 以及 layers')
  const swatch=color=>{
    if(typeof color!=='string'||!color.startsWith('$'))return color
    const key=color.slice(1)
    if(!Object.hasOwn(swatches,key))throw Error(`缺少色板 ${key}`)
    return swatches[key]
  }
  function visit(node,depth,prefix='') {
    if(depth>32||++count>20000)throw Error('组件循环或超过展开预算')
    if(node.type==='instance') {
      const {component,overrides={},...rest}=node
      if(!Object.hasOwn(components,component)||!Array.isArray(components[component]))throw Error(`${node.id} 未定义组件 ${component}`)
      const children=structuredClone(components[component]),seen=new Set()
      function edit(child){
        if(Object.hasOwn(overrides,child.id)){
          const changes=overrides[child.id]
          if(Object.keys(changes).some(k=>!['fill','text','size','stroke','visible','src'].includes(k)))throw Error(`${child.id} 不支持该覆盖项`)
          seen.add(child.id);Object.assign(child,changes)
        }
        child.children?.forEach(edit)
      }
      children.forEach(edit)
      if(seen.size!==Object.keys(overrides).length)throw Error(`${node.id} 未找到覆盖目标`)
      node={...rest,type:'group',children};prefix=node.id+'/'
    }
    units(node,pt)
    if(node.fill)node.fill=swatch(node.fill)
    for(const run of node.runs??[]){ units(run,pt); if(run.fill)run.fill=swatch(run.fill) }
    for(const stop of node.fill?.stops??[])stop.color=swatch(stop.color)
    if(node.stroke)node.stroke.color=swatch(node.stroke.color)
    if(['pattern','pathText','verticalText'].includes(node.type)) {
      for(const tile of node.tile??[])units(tile,pt)
      const {boardIndex,...item}=node
      node=item.type==='pattern'?expandPattern(item):expandLettering(item)
      if(boardIndex!==undefined)node.boardIndex=boardIndex
      prefix=''
    }
    if(Array.isArray(node.children)) {
      for(const c of node.children)units(c,pt)
      arrange(node,pt)
      node.children=node.children.map(c=>{
        if(prefix&&typeof c.id==='string')c.id=prefix+c.id
        return visit(c,depth+1,prefix)
      })
    }
    if(node.boardIndex!==undefined) {
      const b=view?.[node.boardIndex]
      if(!Number.isInteger(node.boardIndex)||!b||depth!==1)throw Error(`${node.id}.boardIndex 仅供顶层对象使用`)
      owners.set(node.id,node.boardIndex)
      node.transform={...node.transform,x:(node.transform?.x??0)+b.x};delete node.boardIndex
    }
    return node.type==='image'?img.expand(node):node
  }
  m.layers=m.layers.map(l=>visit(l,0))
  const {expandText}=await import('./typography.mjs')
  const owner=id=>view?.length>1?owners.get(id):0
  const scene=normalize(await expandText(m,root,owner),owner)
  function assign(node,index){
    if(index!==undefined)node.boardIndex=index
    for(const child of node.children??[])assign(child,index)
  }
  for(const layer of scene.layers)for(const item of layer.children)assign(item,owner(item.id))
  for(const i of blank)(view??[scene.board])[i].allowBlank=true
  if(view)scene.boards=view
  if(guides!==undefined){
    const result={}
    for(const [k,v] of Object.entries(guides)){
      if(['x','y'].includes(k)&&Array.isArray(v))result[k]=v.map(pt)
      else if(['grid','safe','bleed'].includes(k)&&pt(v)>=0)result[k]=pt(v)
      else throw Error(`guides.${k} 无效`)
    }
    scene.guides=result
  }
  img.bind(scene)
  return scene
}
