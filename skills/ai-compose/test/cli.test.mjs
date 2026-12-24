import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, readFileSync, writeFileSync, existsSync, rmSync, chmodSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { resolve, join } from 'node:path'
import { PDFDocument, PDFName, rgb } from 'pdf-lib'
import { publish } from '../lib/publish.mjs'
import { inspect } from '../lib/inspect.mjs'
import { sha } from '../lib/resources.mjs'

const root = resolve(import.meta.dirname, '..')
const json = file => JSON.parse(readFileSync(file))
function fixture(t, name) {
  const dir = mkdtempSync(join(tmpdir(), 'aiq-test-'))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  const input = json(join(root, `examples/${name}.json`))
  const manifest = join(dir, '输入 文档.json'), file = join(dir, 'out.ai')
  const save = () => writeFileSync(manifest, JSON.stringify(input))
  save()
  function run(code, ...args) {
    const p = spawnSync(process.execPath, [join(root, 'bin/aiq.mjs'), ...args], { cwd: dir, encoding:'utf8', timeout: 60000 })
    assert.equal(p.status, code, p.error?.message ?? (p.stderr + p.stdout))
    const summary = JSON.parse(p.stderr || p.stdout)
    const result = summary.report ? json(summary.report) : summary
    assert.equal(result.exitCode, code)
    return result
  }
  const build = (code = 0) => run(code, 'build', manifest, '-o', file)
  const verify = (code = 0, ...args) => run(code, 'verify', file, '--manifest', manifest, ...args)
  return { dir, input, file, manifest, build, verify, save }
}

test('活动卡重复构建及磁盘复查，外部验收未执行', t => {
  const { build, verify, dir, file } = fixture(t, 'poster')
  const first = build(), second = build(), checked = verify()
  assert.notEqual(first.runId, second.runId)
  assert.equal(checked.artifacts.ai.sha256, sha(readFileSync(file)))
  assert.equal(second.artifacts.preview.sha256, sha(readFileSync(join(dir, 'out.preview.png'))))
  for (const r of [first, second, checked]) {
    assert.equal(r.objects.length, 42)
    assert.equal(r.checks.privateData.pgfSha256, first.checks.privateData.pgfSha256)
    assert.equal(r.checks.pdfRender.pixelSha256, first.checks.pdfRender.pixelSha256)
    assert.equal(r.checks.privateData.texts, 9)
    assert.equal(r.checks.privateData.paths, 24)
    assert.equal(r.checks.privateData.states, '773')
    assert.equal(r.checks.visualReview.status, 'untested')
    assert.equal(r.checks.desktopEdit.status, 'untested')
    assert.equal(r.checks.webEdit.status, 'untested')
    assert.equal(r.warnings.length, 3)
  }
  assert.equal(verify(3, '--require-adobe').status, 'review')
})

test('从活动卡清单分别重建四种修改，其他 41 个节点保持一致', t => {
  const { input, save, build, verify } = fixture(t, 'poster')
  const original = structuredClone(input.layers)
  const baseline = build()
  const changes = {
    decor: node => { node.visible = false },
    sun: node => { node.cx += 20 },
    wave: node => { node.commands[1][6] -= 10 },
    title: node => { node.text = '山海之间 2027' },
  }
  for (const [id, edit] of Object.entries(changes)) {
    input.layers = structuredClone(original)
    const [copy, landscape] = input.layers
    const [decor] = landscape.children
    edit([decor, ...decor.children, ...copy.children].find(o => o.id === id))
    save()
    const fresh = build(), result = verify()
    assert.equal(result.artifacts.ai.sha256, fresh.artifacts.ai.sha256)
    assert.notEqual(result.checks.pdfRender.pixelSha256, baseline.checks.pdfRender.pixelSha256)
    assert.notEqual(result.checks.privateData.pgfSha256, baseline.checks.privateData.pgfSha256)
    assert.equal(result.objects.length, 42)
    for (const [i, row] of result.objects.entries()) {
      const before = baseline.objects[i]
      if (before.id !== id) assert.deepEqual(row, before)
      else if (id === 'title') assert.deepEqual(row, { ...before, text: '山海之间 2027' })
      else if (id === 'decor') assert.deepEqual(row, { ...before, visible: false })
      else {
        assert.notEqual(row.geometrySha256, before.geometrySha256)
        assert.deepEqual(row, { ...before, geometrySha256: row.geometrySha256 })
      }
    }
  }
})

test('隐藏子组、同名对象、负坐标、旋转及长标题', t => {
  const { input, save, build } = fixture(t, 'title')
  const items = input.layers[0].children
  items[0].transform = { origin:[14,90], rotate: -9 }
  items.push({ id: 'clipped', type: 'text', name: '主标题', x:-5, y:142, size:18, text:'山海之间 2027 '.repeat(6) })
  save()
  const pre = build()
  assert.ok(pre.warnings.some(w => w.includes('clipped')))
  items.unshift({type:'group', id:'g', children:[{type:'group',id:'hidden',visible:false,children:[
    {type:'rect',id:'block',x:0,y:0,width:240,height:160,fill:'#000000'},
  ]}]})
  save()
  const post = build()
  assert.equal(pre.checks.pdfRender.pixelSha256, post.checks.pdfRender.pixelSha256)
  assert.notEqual(pre.checks.privateData.pgfSha256, post.checks.privateData.pgfSha256)
})

test('无效重跑不替换上一轮文件，缺少写权限返回 2', t => {
  const { dir, input, save, build } = fixture(t, 'minimal')
  const ok = build()
  const hashes = () => ['out.ai','out.preview.png','out.report.json'].map(f => sha(readFileSync(join(dir,f))))
  const previous = hashes()
  input.layers[0].children[0].opacity = 1.8
  save()
  const failed = build(1)
  assert.notEqual(failed.runId, ok.runId)
  assert.deepEqual(failed.artifacts, {})
  assert.match(failed.error, /opacity/)
  assert.deepEqual(hashes(), previous)
  if (process.getuid?.() > 0) {
    chmodSync(dir, 0o500)
    try { assert.match(build(2).error, /EACCES|EPERM/) } finally { chmodSync(dir, 0o700) }
    assert.deepEqual(hashes(), previous)
  }
})

test('中断发生在第二个重命名时回滚第一份产物', t => {
  const { dir, file } = fixture(t, 'minimal')
  const draft = join(dir, 'draft'), lock = join(dir,'lock')
  writeFileSync(file,'previous')
  writeFileSync(draft,'new')
  assert.throws(() => publish([[draft,file], [draft,join(dir,'absent')]],lock), /ENOENT/)
  assert.equal(readFileSync(file,'utf8'), 'previous')
  assert.ok(!existsSync(lock))
})

test('只更新 PDF 或只更新 PGF 均按来源报错', async t => {
  const { file, input, save, build, verify } = fixture(t, 'minimal')
  build()
  const pdf = await PDFDocument.load(readFileSync(file))
  pdf.getPage(0).drawRectangle({ x: 2, y: 3, width: 30, height: 20, color: rgb(0,0,0) })
  writeFileSync(file, await pdf.save())
  const a = verify(1)
  assert.equal(a.checks.pdfRender.status, 'failed')
  assert.equal(a.checks.privateData.status, 'passed')
  input.layers[0].children[0].locked = true
  save()
  build()
  input.layers[0].children[0].locked = false
  save()
  const b = verify(1)
  assert.equal(b.checks.pdfRender.status, 'passed')
  assert.equal(b.checks.privateData.status, 'failed')
  assert.match(b.error, /sun.locked/)
})

test('多私有块正确拼接，缺失、乱序和截断分别失败', async t => {
  const { input, save, file, build, verify } = fixture(t,'path')
  input.layers[0].children[0].commands = Array.from({length: 5600}, (_, i) =>
    [i ? 'L' : 'M', (Math.sin(i+1)+1)*56, (Math.cos(i)+1)*37])
  save()
  assert.ok(build().checks.privateData.blocks >= 2)
  const orig = readFileSync(file)
  assert.ok(inspect(file).blocks >= 2)
  for (const kind of ['delete', 'swap', 'truncate']) {
    const pdf = await PDFDocument.load(orig)
    const get = PDFName.of
    const priv = pdf.getPage(0).node.lookup(get('PieceInfo')).lookup(get('Illustrator')).lookup(get('Private'))
    const a = get('AIPrivateData1'), b = get('AIPrivateData2')
    if (kind === 'delete') priv.delete(a)
    if (kind === 'swap') {
      const tmp = priv.get(b)
      priv.set(b, priv.get(a)); priv.set(a, tmp)
    }
    if (kind === 'truncate') pdf.context.assign(priv.get(b), pdf.context.stream(priv.lookup(b).getContents().slice(0, 4)))
    writeFileSync(file, await pdf.save({useObjectStreams:false}))
    const fail = verify(1)
    assert.equal(fail.checks.privateData.status, 'failed', kind)
    assert.equal(fail.checks.pdfRender.status, 'passed', kind)
  }
})
