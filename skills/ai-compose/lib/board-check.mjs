import { pathBounds } from './manifest.mjs'
import { inkBounds } from './text-check.mjs'

const eps=1e-8
function intersect(a,b){
  if(!b)return a
  const box=[Math.max(a[0],b[0]),Math.max(a[1],b[1]),Math.min(a[2],b[2]),Math.min(a[3],b[3])]
  return box[2]-box[0]>eps && box[3]-box[1]>eps ? box : null
}
function bounds(o){
  if(o.type==='path')return (o.subpaths??[o.commands]).map(path=>pathBounds(path,o.stroke))
  let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity
  function point(x,y){
    left=Math.min(left,x);top=Math.min(top,y);right=Math.max(right,x);bottom=Math.max(bottom,y)
  }
  if(o.type==='raster'){
    const [a,b,c,d,x,y]=o.matrix
    for(const u of [0,o.img.w])for(const v of [0,-o.img.h])point(x+a*u+c*v,-y-b*u-d*v)
  }else{
    const angle=o.rotate*Math.PI/180, s=Math.sin(angle), c=Math.cos(angle), last=o.glyphs.at(-1)
    for(const u of [0,last.x+last.advance])for(const v of [-o.metrics.ascent,o.metrics.descent])point(o.x+c*u-s*v,o.y+s*u+c*v)
  }
  return [[left,top,right,bottom]]
}

export function boardCheck(scene,font) {
  const boards=scene.boards??[scene.board]
  const rects=boards.map(({x=0,y=0,width,height})=>[x,y,x+width,y+height])
  const issues=[],pages=boards.map(({name},boardIndex)=>({name,boardIndex,candidates:0}))
  function visit(o,mask) {
    if(!o.visible || o.opacity===0)return
    if(o.children){
      if(o.clipGroup){
        const clipped=intersect(bounds(o.children[0])[0],mask)
        if(!clipped)return
        for(const child of o.children.slice(1))visit(child,clipped)
      }else for(const child of o.children)visit(child,mask)
      return
    }
    if(o.type==='path'&&!o.stroke&&!o.fill)return
    const ink=o.type==='text'?inkBounds(font?.textGeometry.get(o.id)):null
    const boxes=(ink??bounds(o)).map(b=>intersect(b,mask)).filter(Boolean)
    if(!boxes.length)return
    const hits=[]
    for(const [i,rect] of rects.entries())if(boxes.some(b=>intersect(b,rect))){hits.push(i);pages[i].candidates++}
    const assigned=o.boardIndex, index=assigned??hits[0]
    const label=assigned==null?o.id:`画板 ${assigned+1}「${boards[assigned].name}」的 ${o.id}`
    function issue(code,message,severity='error'){
      issues.push({code,severity,id:o.id,boardIndex:index??null,hits,message:`${label} ${message}`})
    }
    if(!hits.length)return issue('off-board','完全落在画板外或板间空隙')
    if(assigned!=null && hits.some(i=>i!==assigned)){
      issue('cross-board',`边界串入画板 ${hits.filter(i=>i!==assigned).map(i=>i+1).join('、')}，请检查 boardIndex 或使用全局坐标`)
    }else if(hits.length>1){
      issue('shared','按全局坐标跨板，涉及画板 '+hits.map(i=>i+1).join('、'),'info')
    }else if(boards.length>1){
      const [x,y,r,b]=rects[index]
      if(boxes.some(([l,t,u,v])=>l<x-eps||t<y-eps||u>r+eps||v>b+eps))issue('overflow',`边界超出画板 ${index+1}，请确认裁切或出血`,'warning')
    }
  }
  scene.layers.forEach(o=>visit(o,null))
  return {pages,issues}
}
