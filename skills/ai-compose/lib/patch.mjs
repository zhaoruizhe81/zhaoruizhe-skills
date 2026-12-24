import { spawnSync } from 'node:child_process'
import { createHash, randomUUID } from 'node:crypto'
import { lstatSync, mkdirSync, mkdtempSync, readFileSync, rmdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, extname, join, resolve } from 'node:path'
import { isDeepStrictEqual as equal } from 'node:util'
import { normalize } from './manifest.mjs'

const cli = resolve(import.meta.dirname, '../bin/aiq.mjs')
const { version } = JSON.parse(readFileSync(new URL('../package.json', import.meta.url)))
const sha = bytes => createHash('sha256').update(bytes).digest('hex')
const json = obj => Buffer.from(JSON.stringify(obj, null, 2) + '\n')
const parse = bytes => JSON.parse(new TextDecoder('utf8', { fatal: true }).decode(bytes))
const exists = file => lstatSync(file, { throwIfNoEntry: false })
const local = ['structure', 'privateData', 'pdfRender']

function read(file, limit) {
  const stat = exists(file)
  if (!stat?.isFile() || stat.size > limit << 20) throw Error(`需要 ${limit} MiB 以内的普通文件 ${file}`)
  return readFileSync(file)
}

function fields(obj, keys, at) {
  if (!obj || typeof obj !== 'object' || Array.isArray(obj) || !Object.keys(obj).length) throw Error(`${at} 须为非空对象`)
  for (const key of Object.keys(obj)) if (!keys.includes(key)) throw Error(`${at}.${key} 不支持修改`)
}

const geometry = {
  text: ['text', 'x', 'y', 'size'], rect: ['x', 'y', 'width', 'height', 'radius'],
  ellipse: ['cx', 'cy', 'rx', 'ry'], line: ['x1', 'y1', 'x2', 'y2'], path: [],
}

function applyChanges(doc, spec) {
  if (doc?.version !== 1) throw Error('patch 仅支持 v1 清单')
  normalize(doc)
  fields(spec, ['version', 'changes'], '$')
  if (spec.version !== 1 || !Array.isArray(spec.changes) || !spec.changes.length) throw Error('需要 version 1 和非空 changes 数组')
  const byId = new Map(), targets = new Set()
  function visit(nodes) {
    for (const node of nodes) {
      byId.set(node.id, node)
      if (node.children) visit(node.children)
    }
  }
  visit(doc.layers)
  for (const [i, change] of spec.changes.entries()) {
    const at = `$.changes[${i}]`
    fields(change, ['id', 'set'], at)
    const { id, set } = change, node = byId.get(id)
    if (!node) throw Error(`${at}.id 未找到目标 ${JSON.stringify(id)}`)
    if (targets.has(id)) throw Error(`${at}.id 重复目标 ${id}`)
    if (!Object.hasOwn(geometry, node.type)) throw Error(`${id} 仅支持修改 v1 文字或形状`)
    const allowed = [...geometry[node.type], 'fill', 'transform']
    if (node.type !== 'text') allowed.push('stroke')
    fields(set, allowed, `${at}.set`)
    for (const [key, value] of Object.entries(set)) {
      if (key === 'stroke' || key === 'transform') {
        fields(value, key === 'stroke' ? ['width', 'color'] : ['x', 'y', 'scale'], `${at}.set.${key}`)
        node[key] = { ...node[key], ...value }
      } else {
        if (key === 'fill' && typeof value !== 'string') throw Error(`${at}.set.fill 仅支持 #RRGGBB 纯色`)
        node[key] = value
      }
    }
    targets.add(id)
  }
  normalize(doc)
  return targets
}

function checkReport(report, command, ai, manifest) {
  if (report?.version !== version || report.command !== command || report.status !== 'local-passed' || report.exitCode !== 0 ||
      !/^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/i.test(report.runId) ||
      report.input?.sha256 !== manifest || report.input.aiSha256 !== ai || report.artifacts?.ai?.sha256 !== ai ||
      !Array.isArray(report.objects) || !local.every(key => report.checks?.[key]?.status === 'passed' && equal(report.checks[key].differences, []))) {
    throw Error(`${command} 报告与本工具版本、AI、清单或本地检查不匹配，保留原件`)
  }
}

function checkLink(build, verified) {
  if (verified.generation?.status !== 'linked' || verified.generation.runId !== build.runId ||
      verified.input.aiSha256 !== build.input.aiSha256 || verified.input.sha256 !== build.input.sha256) {
    throw Error('生成与复查批次未关联')
  }
  compareReports(build, verified)
}

function run(command, file, manifest) {
  const build = command === 'compose'
  const args = build ? [manifest, '-o', file] : [file, '--manifest', manifest]
  const p = spawnSync(process.execPath, [cli, command, ...args], { encoding: 'utf8', timeout: 120000, maxBuffer: 32 << 20 })
  if (p.error) throw p.error
  if (p.status !== 0) {
    let message = p.stderr.trim()
    try { message = JSON.parse(message).error ?? message } catch {}
    throw Error(`${command} 失败 ${message.slice(0, 3000)}`)
  }
  const path = file.slice(0, -3) + (build ? '.report.json' : '.verify.json')
  const report = parse(read(path, 96)), summary = JSON.parse(p.stdout)
  if (summary.runId !== report.runId || summary.report !== path) throw Error(`${command} 本轮报告不匹配`)
  checkReport(report, command, sha(read(file, 32)), sha(read(manifest, 8)))
  return report
}

function compareReports(before, after, targets = new Set()) {
  for (const key of ['board', 'boards', 'guides', 'font', 'fonts', 'assets']) {
    if (!equal(before[key], after[key])) throw Error(`画板或资源变化 ${key}`)
  }
  if (before.objects.length !== after.objects.length) throw Error('对象数量发生变化')
  const changed = new Set()
  for (const [i, row] of before.objects.entries()) {
    const next = after.objects[i]
    if (equal(row, next)) continue
    if (!targets.has(row.id)) throw Error(`非目标对象变化 ${row.id}`)
    for (const key of ['id', 'name', 'type', 'index', 'parent', 'visible', 'locked', 'font', 'rotate']) {
      if (!equal(row[key], next[key])) throw Error(`目标 ${row.id}.${key} 意外变化`)
    }
    changed.add(row.id)
  }
  for (const id of targets) if (!changed.has(id)) throw Error(`目标 ${id} 无有效变化`)
  if (!targets.size) {
    for (const key of local) {
      const { evidence: a, ...first } = before.checks[key]
      const { evidence: b, ...second } = after.checks[key]
      if (!equal(first, second)) throw Error(`${key} 复查与报告不一致`)
    }
  }
}

// verify 主要覆盖原生流和可见内容。另对照重建容器，拦截未引用的对象和文件尾附加数据。
function checkContainer(bytes, rebuilt) {
  const dates = /\/LastModified \(D:\d{14}[+-]\d{2}'\d{2}'\)/g
  const stamps = rebuilt.toString('latin1').match(dates)
  const original = bytes.toString('latin1').match(dates)
  if (stamps?.length !== 2 || stamps[0] !== stamps[1] || original?.length !== 2 || original[0] !== original[1] ||
      !bytes.equals(Buffer.from(rebuilt.toString('latin1').replace(dates, original[0]), 'latin1'))) {
    throw Error('外部文件或未知结构，原件与清单重建结果不同，停止改稿')
  }
}

function relocate(report, manifest, ai, preview) {
  report.input.manifest = manifest
  report.artifacts.ai.path = ai
  if (report.artifacts.preview) report.artifacts.preview.path = preview
  for (const key of local) report.checks[key].evidence = key === 'pdfRender' && report.command === 'compose' ? [ai, preview] : [ai]
  return json(report)
}

// 目录和每个文件均独占创建。回滚只清理本次成功写入的路径。
function publish(folder, entries) {
  mkdirSync(dirname(folder), { recursive: true })
  mkdirSync(folder, { mode: 0o700 })
  const written = []
  try {
    for (const [path, data] of entries) {
      writeFileSync(path, data, { flag: 'wx' })
      written.push(path)
    }
  } catch (error) {
    for (const path of written) rmSync(path, { force: true })
    try { rmdirSync(folder) } catch {}
    throw error
  }
}

export async function patch(file, manifest, changes, output) {
  const [ai, source, edits, dest] = [file, manifest, changes, output].map(p => resolve(p))
  if ([ai, dest].some(f => extname(f).toLowerCase() !== '.ai') || [source, edits].some(f => extname(f).toLowerCase() !== '.json')) {
    throw Error('需要 .ai 原件、.json 清单和变更、以及新目录中的 .ai 输出')
  }
  const folder = dirname(dest), stem = dest.slice(0, -3), receipt = ai.slice(0, -3) + '.report.json'
  const lock = ai.slice(0, -3) + '.aiq-lock', originalPreview = ai.slice(0, -3) + '.preview.png'
  if (exists(folder)) throw Error(`输出目录已存在，请指定新目录 ${folder}`)
  if (exists(lock)) throw Error(`原稿存在发布锁 ${lock}`)
  if (!exists(receipt)) throw Error('缺少本工具 compose 报告，外部文件仅支持只读检查')
  const bytes = read(ai, 32), raw = read(source, 8), delta = read(edits, 8), proof = read(receipt, 96)
  const report = parse(proof), doc = parse(raw), spec = parse(delta)
  checkReport(report, 'compose', sha(bytes), sha(raw))
  const png = read(originalPreview, 80)
  if (report.artifacts.ai.path !== ai || report.artifacts.preview?.path !== originalPreview || report.artifacts.preview.sha256 !== sha(png)) {
    throw Error('原稿路径或预览与生成报告不匹配')
  }
  const targets = applyChanges(doc, spec)
  const work = mkdtempSync(join(tmpdir(), 'aiq-patch-'))
  try {
    const copy = join(work, 'input.ai'), input = join(work, 'input.json'), base = join(work, 'base.ai')
    writeFileSync(input, raw)
    const rebuilt = run('compose', base, input)
    checkContainer(bytes, read(base, 32))
    compareReports(report, rebuilt)
    if (report.artifacts.preview?.sha256 !== rebuilt.artifacts.preview.sha256) throw Error('原报告预览摘要不符')
    writeFileSync(copy, bytes)
    const copiedPreview = join(work, 'input.preview.png')
    writeFileSync(copiedPreview, png)
    writeFileSync(join(work, 'input.report.json'), relocate(report, input, copy, copiedPreview))
    const before = run('verify', copy, input)
    checkLink(report, before)

    const next = join(work, 'new.ai'), updated = join(work, 'new.json'), heatmap = join(work, 'heatmap.png')
    writeFileSync(updated, JSON.stringify(doc) + '\n')
    const built = run('compose', next, updated), after = run('verify', next, updated)
    checkLink(built, after)
    compareReports(before, after, targets)
    const { diff } = await import('./visual.mjs')
    const visual = await diff(copy, next, heatmap)
    visual.left.file = ai
    visual.right.file = dest
    visual.output = stem + '.heatmap.png'
    if (visual.left.sha256 !== before.input.aiSha256 || visual.right.sha256 !== after.input.aiSha256 ||
        visual.left.pixelSha256 !== before.checks.pdfRender.pixelSha256 || visual.right.pixelSha256 !== after.checks.pdfRender.pixelSha256 ||
        visual.sizeMismatchPixels) throw Error('热图与复查画面不一致')
    const artifacts = {}, entries = []
    function add(key, path, data) {
      artifacts[key] = { path, sha256: sha(data) }
      entries.push([path, data])
    }
    const newJson = stem + '.json', preview = stem + '.preview.png'
    add('manifest', newJson, read(updated, 8))
    add('ai', dest, read(next, 32))
    add('preview', preview, read(join(work, 'new.preview.png'), 80))
    add('heatmap', visual.output, read(heatmap, 80))
    add('compose', stem + '.report.json', relocate(built, newJson, dest, preview))
    after.generation.report = artifacts.compose
    after.generation.preview = artifacts.preview
    add('verify', stem + '.verify.json', relocate(after, newJson, dest, preview))
    if (artifacts.ai.sha256 !== after.input.aiSha256 || artifacts.manifest.sha256 !== after.input.sha256 ||
        artifacts.preview.sha256 !== built.artifacts.preview.sha256 || artifacts.heatmap.sha256 !== visual.sha256) throw Error('新版产物在复查后发生变化')
    if (exists(lock)) throw Error(`原稿存在发布锁 ${lock}`)
    for (const [path, value, limit] of [[ai, bytes, 32], [source, raw, 8], [receipt, proof, 96], [edits, delta, 8], [originalPreview, png, 80]]) {
      if (!value.equals(read(path, limit))) throw Error(`改稿期间输入变化 ${path}`)
    }
    const result = { version, command: 'patch', status: 'local-passed', exitCode: 0, runId: randomUUID(),
      report: stem + '.patch.json', input: { ai, manifest: source, report: receipt, changes: edits,
        aiSha256: report.input.aiSha256, sha256: report.input.sha256, reportSha256: sha(proof), changesSha256: sha(delta) },
      targets: [...targets], changes: spec.changes, unchanged: before.objects.length - targets.size,
      checks: { sourceCompose: report.runId, sourceVerify: before.runId, outputCompose: built.runId, outputVerify: after.runId,
        nonTargets: 'passed', resources: 'passed' },
      visual, warnings: after.warnings, adobe: 'untested', artifacts }
    publish(folder, [...entries, [result.report, json(result)]])
    return result
  } finally {
    rmSync(work, { recursive: true, force: true })
  }
}
