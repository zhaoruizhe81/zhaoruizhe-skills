import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { tmpdir } from 'node:os'
import { join,resolve } from 'node:path'
import { copyFileSync, existsSync, mkdtempSync, readFileSync, renameSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { PNG } from 'pngjs'
import { compile, points } from '../lib/scene.mjs'
import { assetFile } from '../lib/images.mjs'

const root=resolve(import.meta.dirname,'..'), examples=join(root,'examples')
const read=file=>JSON.parse(readFileSync(file))
function job(t){
  const dir=mkdtempSync(join(tmpdir(),'aiq-scene-'))
  t.after(()=>rmSync(dir,{recursive:true,force:true}))
  const path=name=>join(dir,name)
  const run=(args,status=0,env={})=>{
    const r=spawnSync(process.execPath,[join(root,'bin/aiq.mjs'),...args],{cwd:dir,encoding:'utf8',env:{...process.env,...env}})
    assert.equal(r.status,status,r.stderr||r.stdout)
    return r.stdout?JSON.parse(r.stdout):r.stderr
  }
  return {path,run}
}

test('环境诊断包含修复建议，单页 PDF 和损坏文件只读分类',t=>{
  const {path,run}=job(t)
  assert.ok(run(['doctor']).ok)
  const bad=run(['doctor','-o','absent'],2,{AI_FONT:path('missing.otf')})
  for(const key of ['AI_FONT','output'])assert.ok(bad.checks.some(c=>c.name===key&&!c.ok&&c.fix))
  run(['export',join(examples,'minimal.json'),'-o','flat.pdf'])
  assert.equal(run(['inspect','flat.pdf']).kind,'pdf-only')
  writeFileSync(path('bad.ai'),'not an AI')
  assert.equal(run(['inspect','bad.ai'],1).kind,'damaged')
  run(['compose',join(examples,'minimal.json'),'-o','orig.ai'])
  const bytes=readFileSync(path('orig.ai'),'latin1')
  for(const [before,after,kind] of [['/RoundtripVersion 24','/RoundtripVersion 98','unknown-version'],['/AIPrivateData1','/AIPrivateData0','missing-private']]){
    assert.ok(bytes.includes(before))
    writeFileSync(path('probe.ai'),bytes.replace(before,after),'latin1')
    assert.equal(run(['inspect','probe.ai'],1).kind,kind)
  }
})

test('嵌入 PNG 和 JPEG，资源复制需显式开启，脱离原件仍可渲染及从搬迁包复查',t=>{
  const {path,run}=job(t)
  for(const name of ['images.json','compass.png','bay.jpg'])copyFileSync(join(examples,name),path(name))
  run(['compose','images.json'])
  const report=read(path('images.report.json'))
  assert.equal(report.assets.length,2)
  assert.ok(report.assets.every(a=>a.dpi.every(n=>n>150)&&!a.linked))
  assert.ok(report.objects.find(o=>o.id==='photo').clipGroup)
  const pack=['package','images.ai','--manifest','images.json','-o']
  assert.equal(run([...pack,'no-assets']).omitted.length,2)
  assert.ok(!existsSync(path('no-assets/bay.jpg')))
  run([...pack,'supplied','--assets'])
  renameSync(path('supplied'),path('relocated'))
  for(const name of ['compass.png','bay.jpg'])renameSync(path(name),path('moved-'+name))
  assert.equal(run(['inspect','images.ai']).kind,'illustrator')
  run(['render','images.ai','-o','detached.png'])
  const pixels=name=>PNG.sync.read(readFileSync(path(name))).data
  assert.deepEqual(pixels('detached.png'),pixels('images.preview.png'))
  run(['verify','relocated/design.ai','--manifest','relocated/design.json'])
  assert.equal(read(path('relocated/design.verify.json')).generation.status,'unlinked')
  run(['compose','relocated/design.json','-o','again.ai'])
  assert.deepEqual(pixels('again.preview.png'),pixels('detached.png'))
  const copy=read(path('again.report.json'))
  copy.assets.push({...copy.assets[0],src:'unrelated.png'})
  writeFileSync(path('again.report.json'),JSON.stringify(copy))
  assert.match(run(['package','again.ai','--manifest','relocated/design.json','--assets','-o','unsafe'],2),/报告素材/)
  assert.ok(!existsSync(path('unsafe')))
})

test('链接路径受限，重定位后两次引用共用解码缓存，替换一个实例不影响另一个',async t=>{
  const {path,run}=job(t)
  symlinkSync(join(examples,'bay.jpg'),path('outside.jpg'))
  assert.throws(()=>assetFile(path(''),'outside.jpg'),/越界/)
  const doc=read(join(examples,'images.json')),a=doc.layers[0].children[0]
  a.linked=true
  doc.layers[0].children=[a,{...a,id:'copy',fit:'stretch',x:140}]
  await assert.rejects(compile(doc,path('')),/重新定位/)
  copyFileSync(join(examples,a.src),path('new.png'))
  for(const c of doc.layers[0].children)c.src='new.png'
  const one=await compile(doc,path(''))
  assert.equal(one.layers[0].children[0].img,one.layers[0].children[1].img)
  writeFileSync(path('linked.json'),JSON.stringify(doc))
  run(['compose','linked.json'])
  assert.ok(read(path('linked.report.json')).assets.every(o=>o.linked))
  copyFileSync(join(examples,'bay.jpg'),path('new.jpg'))
  a.src='new.jpg'
  const two=await compile(doc,path(''))
  assert.notEqual(two.assets[0].sha256,one.assets[0].sha256)
  assert.equal(two.assets[1].sha256,one.assets[1].sha256)
})

test('不同画板尺寸和跨板路径，导出逐页，参考线不绘制',t=>{
  const {path,run}=job(t)
  const doc={version:1,gap:0,boards:[{name:'A',width:90,height:50},{name:'B',width:120,height:90}],
    guides:{x:[20],y:[20],grid:10,safe:5,bleed:2},layers:[{id:'l',name:'跨板',children:[{type:'rect',id:'r',x:80,y:0,width:20,height:20,fill:'#110000'}]}]}
  writeFileSync(path('pair.json'),JSON.stringify(doc))
  run(['compose','pair.json'])
  const meta=run(['inspect','pair.ai'])
  assert.equal(meta.layers[0].children.length,1)
  assert.deepEqual(meta.boards.map(b=>b.name),['A','B'])
  run(['render','pair.ai','-p','2','-o','back.png'])
  for(const [file,w,h,x] of [['pair.preview.png',180,100,170],['back.png',240,180,10]]){
    const png=PNG.sync.read(readFileSync(path(file)))
    assert.deepEqual([png.width,png.height],[w,h])
    assert.equal(png.data.readUInt32BE(4*(w*10+x)),0x110000ff)
    assert.equal(png.data.readUInt32BE(4*(w*40+40)),0xffffffff)
  }
})

test('单位换算、间距、组件与公共色板联动',async()=>{
  for(const n of ['25.4mm','2.54cm','1in','72pt','96px'])assert.ok(Math.abs(points(n)-72)<1e-9)
  assert.equal(points('300px',300),72)
  const doc=read(join(examples,'boards.json'))
  doc.swatches.sun='#000099'
  const rect={type:'rect',width:10,height:5,fill:'#ffffff'}
  doc.layers[0].children.push({type:'group',id:'arrange',layout:{span:50,align:'end'},children:[{...rect,id:'a'},{...rect,id:'b',height:10}]})
  const scene=await compile(doc,examples),children=scene.layers[0].children
  assert.deepEqual(children.slice(0,2).map(c=>c.children.map(o=>o.fill)),[['#000099','#FFF3D9'],['#143849','#000099']])
  assert.deepEqual(children.at(-1).children.map(c=>c.commands[0]),[['M',0,5],['M',40,0]])
  doc.components.mark=[{type:'instance',id:'loop',component:'mark'}]
  await assert.rejects(compile(doc,examples),/循环/)
})
