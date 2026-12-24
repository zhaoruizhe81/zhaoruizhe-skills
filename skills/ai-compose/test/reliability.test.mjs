import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { spawnSync } from 'node:child_process'
import { PDFDocument, rgb } from 'pdf-lib'
import { boardCheck } from '../lib/board-check.mjs'
import { compile } from '../lib/scene.mjs'
import { previewSize } from '../lib/pages.mjs'

function job(t){
  const dir=mkdtempSync(join(tmpdir(),'aiq-pages-'))
  t.after(()=>rmSync(dir,{recursive:true,force:true}))
  const path=name=>join(dir,name)
  function run(args,expected=0){
    const p=spawnSync(process.execPath,[join(import.meta.dirname,'../bin/aiq.mjs'),...args],{cwd:dir,encoding:'utf8',timeout:60000})
    assert.ifError(p.error)
    assert.equal(p.status,expected,p.stderr+p.stdout)
    if(args[0]==='export'&&expected!==0)return p.stderr
    const result=JSON.parse(p.stderr||p.stdout)
    return result.report?JSON.parse(readFileSync(result.report)):result
  }
  function build(doc,expected){writeFileSync(path('a.json'),JSON.stringify(doc));return run(['compose','a.json'],expected)}
  const verify=expected=>run(['verify','a.ai','--manifest','a.json'],expected)
  return {build,verify,run,path}
}

test('印刷副本按裁切框查空白，出血区有色也不放行，保留明确留白',t=>{
  const {path,run}=job(t), doc=pair(10)
  doc.gap=2
  doc.layers[0].children=[{...rect(80),width:20}]
  const args=['export','a.json','--bleed','9','-o','a.pdf']
  writeFileSync(path('a.json'),JSON.stringify(doc))
  assert.match(run(args,1),/画板 2.*全白/)
  assert.equal(existsSync(path('a.pdf')),false)
  doc.boards[1].allowBlank=true
  writeFileSync(path('a.json'),JSON.stringify(doc))
  assert.deepEqual(run(args).preflight.pages.map(p=>p.nonWhite),[800,0])
})
const rect=(x,boardIndex=0)=>({type:'rect',id:`rect${boardIndex}`,x,y:20,width:20,height:10,fill:'#123456',boardIndex})
function pair(x){return {version:1,gap:30,boards:['A','B'].map(name=>({name,width:100,height:100})),
  layers:[{name:'图',id:'layer',children:[rect(x),rect(10,1)]}]}}

test('局部对象落入空隙、完全串页、部分串页时停止交付，旧版保持原样',t=>{
  const {build,verify,path}=job(t)
  const good=build(pair(10)),old=readFileSync(path('a.ai'))
  assert.deepEqual(good.objects.slice(1).map(o=>o.boardIndex),[0,1])
  assert.deepEqual(good.checks.pdfRender.pages.map(p=>p.nonWhite),[800,800])
  assert.equal(verify().generation.overview.sha256,good.artifacts.overview.sha256)
  for(const [x,code] of [[105,'off-board'],[135,'cross-board'],[90,'cross-board']]){
    const doc=pair(x)
    if(x===90)doc.gap=0
    const fail=build(doc,1)
    assert.ok(fail.preflight.issues.some(i=>i.code===code&&i.id==='rect0'&&i.boardIndex===0))
    assert.deepEqual(readFileSync(path('a.ai')),old)
  }
  assert.ok(build(pair(95)).preflight.issues.some(i=>i.code==='overflow'))
})

test('空白页依据实际像素判断，显式留白仅豁免指定页',t=>{
  const {build}=job(t),doc=pair(10)
  doc.layers[0].children[1].fill='#ffffff'
  const bad=build(doc,1)
  assert.equal(bad.preflight.issues[0].code,'blank-page')
  assert.equal(bad.preflight.issues[0].boardIndex,1)
  doc.boards[1].allowBlank=true
  assert.equal(build(doc).checks.pdfRender.pages[1].blank,true)
  doc.layers[0].visible=false
  assert.match(build(doc,1).error,/画板 1.*全白/)
  doc.boards[0].allowBlank='true'
  assert.match(build(doc,1).error,/allowBlank/)
})

test('第二板嵌套文字缺字体、缺字和排版溢出均能定位，警告指向前景对象',t=>{
  const {build}=job(t), doc=pair(10)
  const node={type:'text',id:'label',x:10,y:35,size:18,text:'山海'}
  doc.layers[0].children.push({type:'group',id:'copy',boardIndex:1,children:[node]})
  const item=build(doc).preflight.issues.find(i=>i.code==='text-obscured')
  assert.deepEqual([item.id,item.otherId,item.boardIndex],['label','rect1',1])
  for(const [patch,code] of [[{font:'NotInstalled-XYZ'},'font-error'],[{text:'山\u0378'},'missing-glyph'],[{width:5},'text-layout']]){
    doc.layers[0].children.at(-1).children=[{...node,...patch}]
    const [issue]=build(doc,1).preflight.issues
    assert.deepEqual([issue.code,issue.id,issue.boardIndex],[code,'label',1])
  }
})

test('总览参与复查、打包及多板转单板，保留来历不明的同名文件',t=>{
  const {build,verify,run,path}=job(t),doc=pair(10)
  build(doc)
  const sheet=path('a.overview.png'),png=readFileSync(sheet)
  run(['package','a.ai','--manifest','a.json','-o','delivery'])
  assert.deepEqual(readFileSync(path('delivery/overview.png')),png)
  writeFileSync(sheet,'foreign')
  assert.match(verify(1).error,/总览/)
  doc.boards.pop();doc.layers[0].children.pop()
  assert.match(build(doc,1).error,/总览/)
  assert.equal(readFileSync(sheet,'utf8'),'foreign')
  writeFileSync(sheet,png)
  build(doc);verify()
  assert.equal(existsSync(sheet),false)
})

test('剪切组限制子对象范围，隐藏内容跳过，有意共享画面记录涉及的画板',async()=>{
  const doc=pair(10),mask={...rect(5),boardIndex:undefined,fill:undefined,id:'mask'}
  const img={...rect(0),boardIndex:undefined,id:'img',width:220}
  doc.layers[0].children=[{type:'group',id:'cover',boardIndex:0,clipGroup:true,children:[mask,img]},
    {...rect(135),visible:false},{...img,id:'shared'}]
  const scene=await compile(JSON.parse(JSON.stringify(doc)),'.')
  assert.equal(scene.layers[0].children[0].children[1].boardIndex,0)
  const {issues}=boardCheck(scene)
  assert.deepEqual(issues.map(i=>[i.code,i.hits]),[['shared',[0,1]]])
})

test('A1、A0 自适应，八页 A4 保留 144 dpi，改变第七页单独定位并继续验证第八页',async t=>{
  const {build,verify,run,path}=job(t)
  for(const [w,h,n] of [[594,841,1],[841,1189,1],[210,297,8]]){
    const doc=pair(10)
    doc.boards=Array.from({length:n},(_,i)=>({name:`P${i+1}`,width:w+'mm',height:h+'mm'}))
    doc.layers[0].children=doc.boards.map((_,i)=>rect(10+i,i))
    const report=build(doc),pages=report.checks.pdfRender.pages
    assert.equal(pages.length,n)
    assert.equal(new Set(pages.map(p=>p.pixelSha256)).size,n)
    assert.deepEqual(verify().checks.pdfRender.pages,pages)
    for(const p of pages){
      assert.ok(Math.abs(p.mediaBox[2]-w*72/25.4)<1e-8)
      assert.ok(n===8?p.dpi===144:p.dpi<144)
      assert.ok(p.pixels[0]*p.pixels[1]<=8_388_608)
    }
    assert.equal(run(['render','a.ai','-p',String(n),'-o',`${w}.png`]).dpi,pages[n-1].dpi)
  }
  const pdf=await PDFDocument.load(readFileSync(path('a.ai')))
  pdf.getPage(6).drawRectangle({x:12,y:24,width:20,height:20,color:rgb(1,0,0)})
  writeFileSync(path('a.ai'),await pdf.save())
  const bad=verify(1)
  assert.match(bad.error,/画板 7.*画面/)
  assert.ok(bad.checks.pdfRender.pages[7].pixelSha256)
  assert.throws(()=>previewSize(Infinity,10),/预览尺寸/)
})
