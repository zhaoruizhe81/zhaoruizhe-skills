import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { copyFileSync, existsSync, linkSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { PDFDocument } from 'pdf-lib'
import { normalize } from '../lib/manifest.mjs'
import { nativeBytes } from '../lib/native.mjs'
import { pdfBytes, prepareFonts } from '../lib/pdf.mjs'
import { sha } from '../lib/resources.mjs'
import { diff } from '../lib/visual.mjs'

const root = join(import.meta.dirname, '..')
const baselines = join(import.meta.dirname, 'baselines')
const index = JSON.parse(readFileSync(join(baselines, 'v1.json')))
const expected = name => join(baselines, `${name}.preview.png`)
const example = name => join(root, 'examples', `${name}.json`)
const manifest = name => JSON.parse(readFileSync(example(name)))

function scratch(t) {
  const dir = mkdtempSync(join(tmpdir(), 'aiq-visual-'))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  return name => join(dir, name)
}

function pixels(file, width, height) {
  const maxBuffer = 8 << 20
  const input = execFileSync('pngtopam', [file], { maxBuffer })
  const data = execFileSync('ppmtoppm', [], { input, maxBuffer })
  const header = `P6\n${width} ${height}\n255\n`
  assert.equal(data.toString('ascii', 0, header.length), header)
  const rgb = data.subarray(header.length)
  assert.equal(rgb.length, width * height * 3)
  return (x, y) => rgb.readUIntBE((y * width + x) * 3, 3)
}

for (const [name, entry] of Object.entries(index.images)) {
  test(`${name} 固定基准、关键像素、新生成 AI 和独立 SVG`, async t => {
    const file = scratch(t), baseline = expected(name)
    assert.equal(sha(readFileSync(baseline)), entry.pngSha256)
    assert.equal(sha(readFileSync(example(name))), entry.manifestSha256)
    const rgb = pixels(baseline, ...entry.size)
    for (const [x, y, color] of entry.samples) assert.equal(rgb(x, y), parseInt(color, 16))
    const scene = normalize(manifest(name)), font = prepareFonts(scene)
    const ai = file(`${name}.ai`)
    writeFileSync(ai, await pdfBytes(scene, font, nativeBytes(scene)))
    const exact = diff(ai, baseline, file('固定.png'))
    assert.equal(exact.right.pixelSha256, entry.pixelSha256)
    if (name === 'poster') {
      // 保留旧版缺字的原始基准，只接受修正字典后恢复的间隔号。
      assert.equal(exact.changedPixels, 44)
      assert.equal(exact.significantPixels, 44)
      assert.deepEqual(exact.bbox, { x:731, y:825, width:8, height:7 })
      assert.equal(exact.left.pixelSha256, '58cae8dc04cfb82a728c34778b0977f409d2e7afc778806091028832b553a210')
    } else {
      assert.equal(exact.changedPixels, 0, JSON.stringify(exact))
      assert.equal(exact.bbox, null)
    }
    assert.equal(exact.antialiasBbox, null)
    const svg = diff(baseline, example(name), file('对照.png'))
    assert.deepEqual([svg.width, svg.height], entry.size)
    assert.equal(svg.right.renderer, 'rsvg-convert')
    if (name === 'poster' || name === 'title') assert.equal(svg.right.fontSha256, index.font.sha256)
    assert.equal(svg.sizeMismatchPixels, 0)
    assert.ok(svg.antialiasPixels > 0 && svg.antialiasBbox)
    assert.equal(svg.changedPixels, svg.antialiasPixels + svg.significantPixels)
    assert.ok(svg.significantPixels <= (name === 'poster' ? 3200 : 0), JSON.stringify(svg))
    assert.equal(svg.sha256, sha(readFileSync(svg.output)))
    t.diagnostic(`${name} 显著 ${svg.significantPixels}，疑似抗锯齿 ${svg.antialiasPixels}`)
  })
}

const faults = [
  ['整体平移', 'minimal', m => { m.layers[0].children[0].transform = { x: 12, y: 6 } }, [144, 64, 216, 204], 10000],
  ['错色', 'minimal', m => { m.layers[0].children[0].fill = '#1199AF' }, [144, 64, 192, 192], 28000],
  ['漏字', 'title', m => { m.layers[0].children[0].text = '山海 202' }, [201, 147, 21, 34], 300],
  ['层序反转', 'path', m => {
    const [wave, back] = m.layers[0].children
    m.layers = [wave, back].map(node => ({ id: `layer-${node.id}`, name: node.name, children: [node] })).reverse()
  }, [40, 110, 400, 100], 4000],
]
for (const [label, name, inject, [x, y, width, height], minimum] of faults) {
  test(`注入${label}，定位显著差异且保留热图`, t => {
    const file = scratch(t), m = manifest(name)
    inject(m)
    writeFileSync(file('错误.json'), JSON.stringify(m))
    const result = diff(expected(name), file('错误.json'), file('差异.png'))
    assert.deepEqual(result.bbox, { x, y, width, height })
    assert.ok(result.significantPixels >= minimum)
    assert.ok(result.antialiasPixels > 0)
    const pixel = pixels(result.output, 480, 320)
    assert.equal(pixel(0, 0), 0)
    if (label === '错色' || label === '层序反转') assert.ok(pixel(240, 160) >> 16)
    t.diagnostic(`${label} ${JSON.stringify(result.bbox)}，显著 ${result.significantPixels}`)
  })
}

test('注入 PDF CropBox 裁切错误，纯白缺失区域也须标记', async t => {
  const file = scratch(t), scene = normalize(manifest('minimal'))
  const pdf = await PDFDocument.load(await pdfBytes(scene, null, null))
  pdf.getPage(0).setCropBox(0, 0, 211, 160)
  writeFileSync(file('裁切.pdf'), await pdf.save())
  const result = diff(expected('minimal'), file('裁切.pdf'), file('差异.png'))
  assert.equal(result.right.width, 422)
  assert.equal(result.sizeMismatchPixels, 58 * 320)
  assert.equal(result.significantPixels, result.sizeMismatchPixels)
  assert.deepEqual(result.bbox, { x: 422, y: 0, width: 58, height: 320 })
  const rgb = pixels(result.output, 480, 320)
  assert.equal(rgb(421, 319), 0)
  assert.equal(rgb(422, 319), 0xff00ff)
  t.diagnostic(`裁切 ${JSON.stringify(result.bbox)}，显著 ${result.significantPixels}`)
})

test('SVG 按组内旋转、缩放、平移和显隐绘制日轮', t => {
  const file = scratch(t), m = manifest('minimal')
  const [sun] = m.layers[0].children
  m.layers[0].children = [
    { type: 'group', id: 'hidden', visible: false, children: [{ ...sun, id: 'moon', fill: '#00FF00' }] },
    { type: 'group', id: 'orbit', transform: { rotate: 90, scale: 2, origin: [100, 80] },
      children: [{ ...sun, cx: 100, cy: 80, rx: 24, ry: 24, transform: { y: -10 } }] },
  ]
  writeFileSync(file('组.json'), JSON.stringify(m))
  const result = diff(expected('minimal'), file('组.json'), file('差异.png'))
  assert.equal(result.significantPixels, 0)
  assert.ok(result.antialiasPixels > 0)
})

test('透明 PNG 铺白，实色相差一级仍算显著，过渡色归入疑似抗锯齿', t => {
  const file = scratch(t)
  function make(name, hex, args = []) {
    const input = Buffer.concat([Buffer.from('P6\n5 1\n255\n'), Buffer.from(hex, 'hex')])
    writeFileSync(file(name), execFileSync('pnmtopng', args, { input }))
  }
  make('透明.png', 'ff0000ffffff888888000000000000', ['-transparent', '=#ff0000'])
  make('白底.png', 'ffffffffffff777777000000000001')
  const result = diff(file('透明.png'), file('白底.png'), file('热图.png'))
  assert.equal(result.changedPixels, 2)
  assert.equal(result.significantPixels, 1)
  assert.deepEqual(result.bbox, { x: 4, y: 0, width: 1, height: 1 })
  assert.deepEqual(result.antialiasBbox, { x: 2, y: 0, width: 1, height: 1 })
  const pixel = pixels(result.output, 5, 1)
  assert.equal(pixel(0, 0), 0)
  assert.ok(pixel(2, 0) > 0 && pixel(2, 0) < 256)
  assert.ok(pixel(4, 0) >> 16)
})

test('v2、隐藏对象上的扩展字段、未知类型和超预算画板明确失败，热图不落盘', t => {
  const file = scratch(t), input = file('输入.json'), out = file('差异.png')
  for (const [edit, reason] of [
    [m => { m.version = 2 }, /v2/],
    [m => { m.layers[0].visible = false; m.layers[0].children[0].opacity = .5 }, /sun.*opacity/],
    [m => { m.layers[0].children[0].type = 'image' }, /sun.*image/],
    [m => { m.layers[0].children[0].fill = { type: 'linear' } }, /sun.*fill/],
    [m => { m.layers[0].children[0].stroke = { dash: [1, 2] } }, /sun.*stroke.dash/],
    [m => { m.layers[0].children[0] = { ...manifest('title').layers[0].children[0], tracking: 50 } }, /title.*tracking/],
    [m => { m.board.width = m.board.height = 4000 }, /1600 万/],
  ]) {
    const m = manifest('minimal')
    edit(m)
    writeFileSync(input, JSON.stringify(m))
    assert.throws(() => diff(expected('minimal'), input, out), reason)
    assert.equal(existsSync(out), false)
  }
  assert.throws(() => diff(input, expected('minimal'), out), /右侧/)
})

test('保护左右输入、现有热图及软硬链接，重复对比同一 PNG 为零差异', t => {
  const file = scratch(t), left = file('左.png'), right = file('右.png')
  copyFileSync(expected('title'), left)
  copyFileSync(expected('path'), right)
  symlinkSync(left, file('软.png'))
  linkSync(right, file('硬.png'))
  const result = diff(left, left, file('热图.png'))
  assert.equal(result.changedPixels, 0)
  for (const out of [left, right, file('软.png'), file('硬.png'), result.output]) {
    const before = sha(readFileSync(out))
    assert.throws(() => diff(left, right, out), /禁止覆盖/)
    assert.equal(sha(readFileSync(out)), before)
  }
  assert.throws(() => diff(left, right, file('错误.pdf')), /png/)
})
