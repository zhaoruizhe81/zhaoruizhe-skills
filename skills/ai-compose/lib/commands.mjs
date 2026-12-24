import { execFileSync, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, writeFileSync, mkdtempSync, rmSync, statSync, mkdirSync, copyFileSync } from 'node:fs'
import { dirname, resolve, join, extname } from 'node:path'
import { parseArgs } from 'node:util'
import { previewSize } from './pages.mjs'

const read = file => JSON.parse(readFileSync(file, 'utf8'))
const digest = file => createHash('sha256').update(readFileSync(file)).digest('hex')
const json = value => JSON.stringify(value,null,2)+'\n'
function need(value,message) { if (!value) throw Error(message) }

async function doctor(pkg,dir) {
  const checks = []
  function check(name,action,fix) {
    try { checks.push({name,ok:true,value:action()}) }
    catch (e) { checks.push({name,ok:false,error:e.message.slice(0,220),fix}) }
  }
  check('node',()=>{ need(+process.versions.node.split('.')[0]>=24,'版本过低'); return process.version },'安装 Node.js 24 或更高版本')
  for (const [name,v] of Object.entries(pkg.dependencies)) check(name,()=>{
    const installed = read(new URL(`../node_modules/${name}/package.json`,import.meta.url)).version
    need(installed===v,`期望 ${v}，当前 ${installed}`); return v
  },'在技能目录运行 npm ci --ignore-scripts')
  for (const [pkgName,tools,arg] of [['qpdf',['qpdf'],'--version'],['poppler',['pdftoppm','pdftotext','pdffonts','pdfinfo'],'-v'],['netpbm',['pnmtopng','pngtopam','ppmtoppm','pamdepth'],'-version'],['librsvg',['rsvg-convert'],'--version']]) {
    for (const tool of tools) check(tool,()=>{
      const p=spawnSync(tool,[arg],{encoding:'utf8',timeout:5000})
      if(p.error) throw p.error
      need(p.status===0,p.stderr); return (p.stdout||p.stderr).split('\n')[0]
    },`安装 ${pkgName} 并检查 PATH`)
  }
  try {
    const {fonts}=await import('./typography.mjs')
    for(const [i,font] of fonts().entries())check(i?'AI_FONTS':'AI_FONT',()=>{
      need(font.available,font.error); return font.postScriptName
    },i?'检查 AI_FONTS 的文件及嵌入权限':'用 AI_FONT 指定思源黑体 CN Regular 的 OTF 文件')
  } catch(e) { checks.push({name:'fonts',ok:false,error:e.message,fix:'确认字体和依赖已安装'}) }
  check('output',()=>{ const d=mkdtempSync(join(dir,'.aiq-check-')); rmSync(d,{recursive:true}); return dir },'选择存在且允许写入的目录')
  return {ok:checks.every(c=>c.ok),checks}
}

async function describe(file) {
  const {inspect} = await import('./inspect.mjs')
  const {readAiBytes,getValue} = await import('ai-file')
  const info={file}
  try {
    need(statSync(file).size<=32<<20,'文件超过 32 MiB 预算')
    info.sha256=digest(file)
    const data=inspect(file)
    if(!data.pgf) return {...info,kind:'pdf-only',pages:data.pages}
    const {document:doc,container}=readAiBytes(readFileSync(file))
    const version=container.privateInfo?.roundtripVersion
    function walk(o) {
      return {type:o.type,name:o.layerName??o.name,id:o.dictionary&&getValue(o.dictionary,'ai-compose:id'),
        segments:o.segments?.length,clip:o.clip,clipGroup:o.clipGroup,children:o.children?.map(walk),
        image:o.type==='raster'?{width:o.width,height:o.height,linked:o.linked}:undefined}
    }
    return {...info,kind:version>24?'unknown-version':'illustrator',version,pages:data.pages,blocks:data.blocks,compression:data.tag,
      boards:doc.artboards,fonts:doc.header.documentFonts,layers:doc.layers.map(walk),warnings:doc.warnings,writeback:false}
  } catch (e) {
    if(e.syscall) throw e
    return {...info,kind:/缺失|私有块数量|重复/.test(e.message)?'missing-private':/未知/.test(e.message)?'unknown-version':'damaged',error:e.message.slice(0,350)}
  }
}

function render(file,output,page) {
  need(Number.isSafeInteger(page)&&page>=1,'页码从 1 开始')
  const meta=execFileSync('pdfinfo',['-f',String(page),'-l',String(page),file],{encoding:'utf8',timeout:10000})
  const size=meta.match(/size:\s+([\d.]+) x ([\d.]+) pts/)
  need(size,'预览尺寸无效')
  const {dpi}=previewSize(+size[1],+size[2])
  const args=['-f',String(page),'-l',String(page),'-singlefile','-png','-r',String(dpi)]
  const png=execFileSync('pdftoppm',[...args,file],{maxBuffer:70<<20,timeout:30000})
  need(png.subarray(1,4).toString()==='PNG','渲染未返回 PNG')
  writeFileSync(output,png,{flag:'wx'})
  return {output,page,dpi,sha256:digest(output)}
}

async function pack(file,manifest,output,allow) {
  need(/\.ai$/i.test(file),'需要 AI 原稿')
  const stem=file.slice(0,-3),preview=stem+'.preview.png',report=stem+'.report.json'
  const stamp=digest(report),r=read(report)
  need(!existsSync(stem+'.aiq-lock')&&r.command==='compose'&&r.status==='local-passed'&&r.input.sha256===digest(manifest)&&r.artifacts.ai.path===file&&r.artifacts.preview.path===preview&&r.input.aiSha256===r.artifacts.ai.sha256&&r.artifacts.ai.sha256===digest(file)&&r.artifacts.preview.sha256===digest(preview),'请用同批次已验证的清单、原稿、预览及生成报告打包')
  const { fonts }=await import('./typography.mjs')
  const available=fonts().filter(o=>o.available).map(o=>o.postScriptName)
  const missingFonts=[...new Set(r.objects.map(o=>o.font).filter(n=>n&&!available.includes(n)))]
  const assets=r.assets??[], files=[['design.ai',file],['design.json',manifest],['preview.png',preview]]
  if(r.boards?.length>1){
    const path=stem+'.overview.png', item=r.artifacts.overview
    need(item?.path===path && item.sha256===r.checks.pdfRender.overviewSha256 && digest(path)===item.sha256,'多画板总览缺失或与报告不符')
    files.push(['overview.png',path])
  }
  if(allow){
    const {compile}=await import('./scene.mjs')
    const source=await compile(read(manifest),dirname(manifest))
    need(JSON.stringify(source.assets)===JSON.stringify(assets),'报告素材与清单或磁盘内容不符')
  }
  const included=new Set()
  for(const a of assets) if(allow && !included.has(a.src)) {
    need(!files.some(([name])=>name===a.src)&&a.src!=='package.json','素材与交付文件同名，请重命名素材')
    included.add(a.src)
    const {assetFile}=await import('./images.mjs')
    const source=assetFile(dirname(manifest),a.src)
    need(digest(source)===a.sha256,`${a.src} 已变化`); files.push([a.src,source])
  }
  mkdirSync(output)
  const summary={output,runId:r.runId,missingFonts,fontsIncluded:false,omitted:allow?[]:assets.map(a=>a.src),files:[]}
  try {
    for(const [name,source] of files) {
      const dest=join(output,name); mkdirSync(dirname(dest),{recursive:true}); copyFileSync(source,dest,1)
      const hash=digest(dest)
      const expected=name==='design.ai'?r.artifacts.ai.sha256:name==='design.json'?r.input.sha256:name==='preview.png'?r.artifacts.preview.sha256:name==='overview.png'&&r.artifacts.overview?r.artifacts.overview.sha256:assets.find(a=>a.src===name).sha256
      need(hash===expected,'打包时输入变化'); summary.files.push({name,sha256:hash})
    }
    need(!existsSync(stem+'.aiq-lock')&&digest(report)===stamp,'打包期间生成批次发生变化')
    writeFileSync(join(output,'package.json'),json({...summary,output:undefined}),{flag:'wx'})
    return summary
  } catch(e) { rmSync(output,{recursive:true,force:true}); throw e }
}

export async function runTool([cmd,...args],pkg) {
  const flags={doctor:['output'],fonts:[],inspect:[],recover:[],render:['output','page'],diff:['output'],import:['output'],patch:['manifest','changes','output'],export:['output','outline','profile','bleed','inks'],package:['manifest','output','assets']}
  if(!Object.hasOwn(flags,cmd))return false
  const options=Object.fromEntries(flags[cmd].map(key=>{
    const short=({output:'o',page:'p'})[key]
    return [key,{type:['assets','outline'].includes(key)?'boolean':'string',...(short?{short}:{})}]
  }))
  const {values:v,positionals:a}=parseArgs({args,allowPositionals:true,options})
  need(a.length===(['doctor','fonts'].includes(cmd)?0:cmd==='diff'?2:1),'参数数量错误，参见 aiq --help')
  const file=a.length?resolve(a[0]):null, out=v.output&&resolve(v.output)
  if(flags[cmd].includes('output')&&cmd!=='doctor')need(out&&!existsSync(out),'请用 -o 指定新文件或新目录')
  const ext=({render:'.png',diff:'.png',import:'.json',patch:'.ai',export:'.pdf'})[cmd]
  if(ext)need(extname(out).toLowerCase()===ext,`输出应为 ${ext}`)
  if(flags[cmd].includes('manifest'))need(v.manifest,'请指定 --manifest')
  let result
  switch(cmd){
    case 'doctor':result=await doctor(pkg,out||process.cwd()); if(!result.ok)process.exitCode=2; break
    case 'fonts':result=await (await import('./typography.mjs')).fonts();break
    case 'recover':result=(await import('./transaction.mjs')).recover(file);break
    case 'inspect':result=await describe(file); if(!['illustrator','pdf-only'].includes(result.kind))process.exitCode=1;break
    case 'render':result=render(file,out,Number(v.page??1));break
    case 'diff':result=await (await import('./visual.mjs')).diff(file,resolve(a[1]),out);break
    case 'import':{
      const design=(await import('./svg.mjs')).importSvg(file)
      function contours(o){
        if(o.type==='path'&&o.subpaths){o.type='compound';delete o.commands}
        o.children?.forEach(contours)
      }
      design.layers.forEach(contours)
      ;(await import('./manifest.mjs')).normalize(design)
      const data=JSON.stringify(design)+'\n'
      need(Buffer.byteLength(data)<=8<<20,'SVG 导入结果超过 8 MiB 清单预算')
      writeFileSync(out,data,{flag:'wx'});result={output:out};break
    }
    case 'patch':need(v.changes,'请指定 --changes'); result=await (await import('./patch.mjs')).patch(file,resolve(v.manifest),resolve(v.changes),out);break
    case 'export':{
      const scene=await (await import('./scene.mjs')).compile(read(file),dirname(file))
      const font=(await import('./pdf.mjs')).prepareFonts(scene)
      const {checkPrint}=await import('./verify.mjs')
      const check=path=>checkPrint(path,scene,font)
      result=await (await import('./print.mjs')).exportPrint(scene,{check,output:out,outline:!!v.outline,profile:v.profile,bleed:Number(v.bleed??0),inks:v.inks&&read(v.inks)});break
    }
    case 'package':result=await pack(file,resolve(v.manifest),out,v.assets);break
  }
  process.stdout.write(json(result));return true
}
