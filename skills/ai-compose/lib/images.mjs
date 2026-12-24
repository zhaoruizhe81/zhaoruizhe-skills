import { readFileSync, realpathSync, statSync } from 'node:fs'
import { isAbsolute, relative, resolve } from 'node:path'
import { PNG } from 'pngjs'
import jpeg from 'jpeg-js'
import { degrees } from 'pdf-lib'
import { sha } from './resources.mjs'

export function assetFile(root,src) {
  if(typeof src!=='string'||!src.length||src.length>512||/[\\:\x00-\x1f]/.test(src)||isAbsolute(src)||src.split('/').some(s=>!s||s==='.'||s==='..'))throw Error('图片须为清单目录下的相对文件路径')
  const dir=realpathSync(root),file=realpathSync(resolve(dir,src))
  if(relative(dir,file).startsWith('..')||!statSync(file).isFile()||statSync(file).size>12<<20)throw Error(`${src} 越界或超过 12 MiB`)
  return file
}

function decode(bytes) {
  let image
  if(bytes.subarray(0,8).equals(Buffer.from('89504e470d0a1a0a','hex'))) {
    if(bytes.readUInt32BE(16)*bytes.readUInt32BE(20)>4000000)throw Error('PNG 超过 400 万像素')
    image=PNG.sync.read(bytes)
  } else if(bytes.readUInt16BE(0)===0xffd8) image=jpeg.decode(bytes,{maxResolutionInMP:4,maxMemoryUsageInMB:96,tolerantDecoding:false})
  else throw Error('仅支持 PNG 或 JPEG')
  const {width:w,height:h,data}=image, n=w*h
  if(!n||n>4000000)throw Error('无效图像或尺寸过大')
  const raw=Buffer.alloc(n*4)
  let alpha=0
  for(let i=0;i<n;i++){
    for(let c=0;c<3;c++)raw[i*3+c]=data[i*4+c]
    raw[n*3+i]=data[i*4+3]
    if(raw[n*3+i]!==255)alpha=1
  }
  return {w,h,alpha,raw:raw.subarray(0,n*(3+alpha)),rgbaHash:sha(data),png:PNG.sync.write({width:w,height:h,data})}
}

// 使用同一套矩形变换得到图像四角，再从四角计算 XI 矩阵和 PDF 的下左锚点。
export function images(root) {
  const cache=new Map(), sources=new Map(), refs=new Map(),assets=[]
  let pixels=0
  function expand(item) {
    const {id,name,visible,locked,transform,src,x,y,width,height,fit='contain',linked=false,align=[.5,.5],type,...extra}=item
    if(Object.keys(extra).length||typeof linked!=='boolean'||!['cover','contain','stretch'].includes(fit)||!Array.isArray(align)||align.length!==2||!align.every(a=>Number.isFinite(a)&&a>=0&&a<=1)||![x,y,width,height].every(Number.isFinite)||width<=0||height<=0)throw Error(`${id} 图片字段、适配或尺寸错误 ${Object.keys(extra)}`)
    let img
    try {
      if(!sources.has(src)) {
        const file=assetFile(root,src),bytes=readFileSync(file),hash=sha(bytes)
        if(!cache.has(hash))cache.set(hash,{...decode(bytes),hash})
        sources.set(src,cache.get(hash))
      }
      img=sources.get(src)
    } catch(e) {throw Error(`${id}.src ${src} 读取失败，请重新定位图片。${e.message}`)}
    pixels+=img.w*img.h
    if(pixels>5500000)throw Error(`${id} 原生图片累计超过 550 万像素`)
    const k=(fit==='cover'?Math.max:Math.min)(width/img.w,height/img.h)
    const w=fit==='stretch'?width:img.w*k,h=fit==='stretch'?height:img.h*k
    const rect={type:'rect',x:x+(width-w)*align[0],y:y+(height-h)*align[1],width:w,height:h}
    const base={id,name,visible,locked,transform}
    const key=fit==='cover'?`${id}/image`:id
    refs.set(key,{src,linked,img})
    if(fit!=='cover')return {...rect,...base}
    return {...base,type:'group',clipGroup:true,children:[{type:'rect',id:`${id}/mask`,x,y,width,height},{...rect,id:key}]}
  }
  function bind(scene) {
    function visit(o) {
      if(o.children)return o.children.forEach(visit)
      if(!refs.has(o.id))return
      const {src,linked,img}=refs.get(o.id),{w,h}=img
      const [[,x,y],[,x1,y1],,[,x2,y2]]=o.commands
      const matrix=[(x1-x)/w,(y-y1)/w,(x-x2)/h,(y2-y)/h,x,-y]
      const dpi=[72/Math.hypot(matrix[0],matrix[1]),72/Math.hypot(matrix[2],matrix[3])]
      assets.push({id:o.id,src,linked,sha256:img.hash,pixels:[w,h],dpi})
      if(Math.min(...dpi)<150)scene.warnings.push(`${o.id} 图片有效分辨率低于 150 dpi`)
      Object.assign(o,{type:'raster',linked,src,img,matrix})
      delete o.commands
    }
    scene.layers.forEach(visit)
    scene.assets=assets
    scene.checkAssets=()=>{ for(const [src,img] of sources)if(sha(readFileSync(assetFile(root,src)))!==img.hash)throw Error(`素材已变化 ${src}`) }
  }
  return {expand,bind}
}

export function rasterArt(o,string) {
  const {w,h,raw,alpha}=o.img
  const m=`[ ${o.matrix.map(x=>Number(x.toFixed(12))).join(' ')} ]`
  return ['%AI5_File:','%AI5_BeginRaster',`${string(o.linked?o.src:'')} ${+o.linked} XG`,'/DeviceRGB XN',`${m} ${w} ${h} 0 Xh`,
    `${m} 0 0 ${w} ${h} ${w} ${h} 8 3 ${alpha} 17 1 0 4 4 0 0`,`%%BeginData: ${3*w*h+3}`,
    `XI\n${raw.toString('latin1')}%%EndData`,'XH','%AI17_Begin_Content_if_version_gt:24 17','72 72 Xr','%AI17_End_Versioned_Content','%AI5_EndRaster','N'].join('\r')
}

export async function drawImage(page,node,height,cache) {
  const {img,matrix:[a,b,c,d,x,y]}=node
  if(!cache.has(img.hash))cache.set(img.hash,await page.doc.embedPng(img.png))
  page.drawImage(cache.get(img.hash),{x:x-c*img.h,y:height+y-d*img.h,width:Math.hypot(a,b)*img.w,height:Math.hypot(c,d)*img.h,rotate:degrees(Math.atan2(b,a)*180/Math.PI)})
}
