#!/usr/bin/env node
import { randomUUID } from 'node:crypto'
import { mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { dirname, extname, join, resolve } from 'node:path'
import { arch, platform, release } from 'node:os'
import { spawnSync } from 'node:child_process'
import { parseArgs } from 'node:util'
import { createHash } from 'node:crypto'
import { runTool } from '../lib/commands.mjs'
const sha = data => createHash('sha256').update(data).digest('hex')

const pkg = JSON.parse(readFileSync(new URL('../package.json', import.meta.url)))
const help = `aiq ${pkg.version}  本地生成与复查
  aiq compose 清单.json [-o 作品.ai]
  ai-compose build 清单.json [-o 作品.ai]
  aiq verify 作品.ai --manifest 清单.json [--require-adobe]
  aiq doctor [-o 目录] | fonts | inspect 文件.ai | recover 文件.ai
  aiq render 文件.ai [-p 页码] -o 预览.png
  aiq diff 旧.ai 新.ai -o 热图.png | import 图形.svg -o 清单.json
  aiq patch 原.ai --manifest 原.json --changes 修改.json -o 新目录/新.ai
  aiq export 清单.json -o 印刷.pdf [--outline] [--bleed pt] [--profile ICC] [--inks 映射.json]
  aiq package 作品.ai --manifest 清单.json -o 新目录 [--assets]
退出码 0 本地通过，1 内容异常，2 运行异常，3 要求的外部验证未完成。`
const json = value => JSON.stringify(value, null, 2) + '\n'
const digest = path => sha(readFileSync(path))

function version(command, arg) {
  const p = spawnSync(command, [arg], { encoding: 'utf8', timeout: 10000 })
  if (p.error) throw p.error
  if (p.status !== 0) throw Error(`请检查 ${command} 安装`)
  return (p.stdout || p.stderr).split('\n')[0]
}

function parse() {
  const { positionals: [cmd, input, ...extra], values } = parseArgs({ allowPositionals: true, options: {
    output: { type: 'string', short: 'o' }, manifest: { type: 'string' }, 'require-adobe': { type: 'boolean' },
    help: { type: 'boolean', short: 'h' }, version: { type: 'boolean' },
  } })
  if (values.help || values.version) { process.stdout.write(values.version ? pkg.version + '\n' : help + '\n'); return }
  const build = ['compose', 'build'].includes(cmd)
  if ((!build && cmd !== 'verify') || !input || extra.length || (build ? values.manifest !== undefined || values['require-adobe'] : !values.manifest || values.output !== undefined)) throw Error(help)
  const manifest = resolve(build ? input : values.manifest)
  const file = resolve(build ? values.output ?? manifest.slice(0, -5) + '.ai' : input)
  if (extname(manifest).toLowerCase() !== '.json' || extname(file).toLowerCase() !== '.ai') throw Error(help)
  const stem = file.slice(0, -3)
  const preview = stem + '.preview.png', result = stem + (build ? '.report.json' : '.verify.json')
  if (['.report.json','.verify.json'].some(s => manifest.toLowerCase() === (stem+s).toLowerCase())) throw Error('报告路径与清单冲突，请指定其他文件名')
  return { build, manifest, file, preview, result, stem, requireAdobe: values['require-adobe'] }
}

function initial(opts) {
  const checks = {}
  for (const [key, basis] of Object.entries({ structure: 'ai-file 逐对象回读及清单对照', privateData: 'qpdf、独立解压、PGF 记录和重新生成的原生流',
    pdfRender: 'Poppler 逐页自适应分辨率，比较全部预览像素和文字层', visualReview: '待人工目检', webEdit: '待 Web 编辑及导出重开', desktopEdit: '待桌面编辑及另存重开' })) {
    const local = ['structure', 'privateData', 'pdfRender'].includes(key)
    checks[key] = { status: 'untested', basis, differences: [], environment: local ? 'local' : null,
      evidence: local ? [opts.file, ...(opts.build && key === 'pdfRender' ? [opts.preview] : [])] : [] }
  }
  return { version: pkg.version, runId: randomUUID(), created: new Date().toISOString(), command: opts.build ? 'compose' : 'verify',
    status: 'running', input: { manifest: opts.manifest }, environment: { local: { os: platform(), arch: arch(), release: release(), node: process.version } },
    checks, objects: [], warnings: [], artifacts: {} }
}

async function main(opts) {
  const { file, preview, result, manifest, build, stem } = opts
  const folder = dirname(file), report = initial(opts)
  let dir, tx, code = 2
  try {
    if (build) mkdirSync(folder, { recursive: true })
    const {begin} = await import('../lib/transaction.mjs')
    tx = begin(opts)
    const {compile} = await import('../lib/scene.mjs')
    const {prepareFonts,pdfBytes} = await import('../lib/pdf.mjs')
    const {nativeBytes} = await import('../lib/native.mjs')
    const {verify} = await import('../lib/verify.mjs')
    dir = mkdtempSync(join(folder, '.aiq-'))
    const env = report.environment.local
    env.qpdf = version('qpdf', '--version')
    env.poppler = version('pdftoppm', '-v')
    env.dependencies = Object.fromEntries(Object.keys(pkg.dependencies).map(name => {
      const installed = JSON.parse(readFileSync(new URL(`../node_modules/${name}/package.json`, import.meta.url)))
      if (installed.version !== pkg.dependencies[name]) throw Error(`依赖 ${name} 版本不同，请运行 npm ci`)
      return [name, installed.version]
    }))
    if (statSync(manifest).size > 8 << 20) { code = 1; throw Error('清单超过 8 MiB，请精简路径') }
    const source = readFileSync(manifest)
    report.input.sha256 = sha(source)
    code = 1
    const scene = await compile(JSON.parse(new TextDecoder('utf8', { fatal: true }).decode(source)), dirname(manifest))
    report.board = scene.board
    report.boards = scene.boards
    report.assets = scene.assets
    report.guides = scene.guides
    report.warnings = scene.warnings
    const font = prepareFonts(scene)
    if (font) report.font = font.info
    if (font?.infos) report.fonts = font.infos
    const native = nativeBytes(scene)
    const draft = build ? join(dir, 'draft.ai') : file
    const image = build ? join(dir, 'preview.png') : null
    const sheet = build && scene.boards?.length>1 ? join(dir,'overview.png') : null
    if (build) writeFileSync(draft, await pdfBytes(scene, font, native))
    if (statSync(draft).size > 32 << 20) throw Error('AI 文件超过 32 MiB 复查预算')
    report.input.aiSha256 = digest(draft)
    await verify({ file: draft, dir, scene, font, native, report, preview: image, sheet })
    if (report.input.aiSha256 !== digest(draft) || report.input.sha256 !== digest(manifest)) throw Error('复查期间文件已改变，请重新执行')
    code = 2
    const entries = []
    report.artifacts.ai = { path: file, sha256: report.input.aiSha256 }
    if (build) {
      report.artifacts.preview = { path: preview, sha256: digest(image) }
      entries.push([draft, file], [image, preview])
      if(sheet){
        const path=stem+'.overview.png'
        report.artifacts.overview={path,sha256:report.checks.pdfRender.overviewSha256}
        report.checks.pdfRender.evidence.push(path)
        entries.push([sheet,path])
      }
    }
    report.status = opts.requireAdobe ? 'review' : 'local-passed'
    report.exitCode = opts.requireAdobe ? 3 : 0
    const receipt = join(dir, 'report.json')
    writeFileSync(receipt, json(report))
    scene.checkAssets?.()
    tx.commit([...entries, [receipt, result]], report)
    process.stdout.write(json({ status: report.status, runId: report.runId, report: result, objects: report.objects.length, warnings: report.warnings, adobe: 'untested' }))
    return report.exitCode
  } catch (e) {
    if (e.code === 'AIQ_MISMATCH') code = 1
    if (e.syscall || e.code === 'ERR_CHILD_PROCESS_STDIO_MAXBUFFER') code = 2
    report.status = 'failed'
    report.exitCode = code
    report.error = e.message.slice(0, 3000)
    if (e.issue) report.preflight = { status: 'failed', issues: [e.issue] }
    report.artifacts = {}
    if (build) for (const item of Object.values(report.checks)) item.evidence = []
    const failure = `${stem}.failed-${report.runId}.json`
    try {
      writeFileSync(failure, json(report), { flag: 'wx' })
      process.stderr.write(json({ status: 'failed', report: failure, error: report.error, exitCode: code }))
    } catch { process.stderr.write(json(report)) }
    return code
  } finally {
    try { tx?.close() } finally { if (dir) rmSync(dir, { recursive: true, force: true }) }
  }
}

try {
  if (!await runTool(process.argv.slice(2),pkg)) {
    const options = parse()
    if (options) process.exitCode = await main(options)
  }
} catch (error) {
  process.stderr.write(error.message + '\n')
  process.exitCode = error.issue || error.code === 'AIQ_MISMATCH' ? 1 : 2
}
