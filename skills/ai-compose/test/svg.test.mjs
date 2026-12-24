import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test, { after } from 'node:test'
import { normalize } from '../lib/manifest.mjs'
import { importSvg } from '../lib/svg.mjs'

const dir = mkdtempSync(join(tmpdir(), 'aiq-svg-'))
after(() => rmSync(dir, { recursive: true, force: true }))
function parse(xml) {
  const file = join(dir, 'source.svg')
  writeFileSync(file, xml)
  return importSvg(file)
}
const children = (content, attrs = '') => parse(`<svg ${attrs}>${content}</svg>`).layers[0].children
const ops = p => p.commands.map(c => c[0]).join('')
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-8, `${actual} ≠ ${expected}`)

test('图标示例保留嵌套组，逐层反转绘制顺序，圆环为单个带孔对象', () => {
  const file = new URL('../examples/icon.svg', import.meta.url)
  const doc = importSvg(file)
  assert.deepEqual(doc, JSON.parse(JSON.stringify(importSvg(file))))
  assert.equal(doc.version, 1)
  assert.deepEqual(doc.board, { name: '日晷', width: 192, height: 192 })
  const [dial, background] = doc.layers[0].children
  assert.equal(background.id, '底色')
  assert.equal(dial.type, 'group')
  assert.deepEqual(dial.children.map(n => n.id), ['刻度', '指针', '外环'])
  const [ticks, needle, ring] = dial.children
  assert.deepEqual(needle.children.map(n => n.id), ['轴心', '南', '北'])
  near(ticks.children[0].stroke.width, 4)
  assert.equal(ring.type, 'path')
  assert.equal(ring.fill, '#FFCB67')
  assert.equal(ring.fillRule, 'evenodd')
  assert.deepEqual(ring.commands, ring.subpaths[0])
  assert.deepEqual(ring.subpaths.map(commands => ops({ commands })), ['MCCCCZ', 'MCCCCZ'])
  near(ring.commands[0][1], 96 + 68 * Math.cos(Math.PI / 12))
  near(ring.commands[0][2], 96 - 68 * Math.sin(Math.PI / 12))
})

test('根视口、组及对象矩阵按顺序作用于手柄和描边，普通清单可归一化', () => {
  const doc = parse(`<svg width="240px" height="120" viewBox="-10 5 60 60">
    <g transform="translate(-10 5) scale(2)" stroke="navy" fill="none">
      <g transform="rotate(90, 5, 5)"><path transform="matrix(1 0 0 1 1 2)" d="M0 0 C1 0 1 1 2 1"/></g>
    </g></svg>`)
  const shape = normalize(doc).layers[0].children[0].children[0].children[0]
  assert.deepEqual(shape.commands, [['M', 92, 4], ['C', 92, 8, 88, 8, 88, 12]])
  assert.deepEqual(shape.stroke, { color: '#000080', width: 4 })
  assert.equal(shape.fill, null)
})

test('aiq import 写出 v1 的 compound 对象，磁盘回读可直接归一化', () => {
  const dest = join(dir, 'icon.json')
  const run = spawnSync(process.execPath, ['bin/aiq.mjs', 'import', 'examples/icon.svg', '-o', dest], {
    cwd: new URL('..', import.meta.url), encoding: 'utf8',
  })
  assert.equal(run.status, 0, run.stderr)
  const raw = JSON.parse(readFileSync(dest, 'utf8'))
  assert.equal(raw.layers[0].children[0].children[2].type, 'compound')
  const normalized = normalize(raw)
  assert.deepEqual(normalized.warnings, [])
  const ring = normalized.layers[0].children[0].children[2]
  assert.equal(ring.subpaths.length, 2)
  assert.equal(ring.fillRule, 'evenodd')
})

test('viewBox 缺省尺寸、对齐、slice、none 和根变换', () => {
  const rect = '<rect x="1" y="2" width="4" height="4"/>'
  const doc = parse(`<svg viewBox="1,2,10,20">${rect}</svg>`)
  assert.deepEqual(doc.board, { name: 'SVG', width: 10, height: 20 })
  assert.deepEqual(doc.layers[0].children[0].commands[0], ['M', 0, 0])
  const viewport = 'width="40" height="40" viewBox="1 2 10 20"'
  const first = extra => children(rect, `${viewport} ${extra}`)[0].commands
  assert.deepEqual(first('preserveAspectRatio="xMaxYMin meet"')[0], ['M', 20, 0])
  assert.deepEqual(first('preserveAspectRatio="xMinYMax slice"')[0], ['M', 0, -40])
  assert.deepEqual(first('preserveAspectRatio="none" transform="translate(2,1)"')[2], ['L', 18, 9])
})

test('相对、隐式、水平、垂直、二次、光滑曲线及弧按 SVG 的起点与反射规则转换', () => {
  const [p] = children('<path d="m1 2 3 0h2v3q3 6 6 0t6 0a3 3 0 0 1 6 0s4 3 6 0s4 -3 6 0z"/>')
  assert.equal(ops(p), 'MLLLCCCCCCZ')
  assert.deepEqual(p.commands.slice(0, 6), [
    ['M', 1, 2], ['L', 4, 2], ['L', 6, 2], ['L', 6, 5],
    ['C', 8, 9, 10, 9, 12, 5], ['C', 14, 1, 16, 1, 18, 5],
  ])
  near(p.commands[6][5], 21)
  near(p.commands[6][6], 2)
  assert.deepEqual(p.commands.slice(-3), [['C', 24, 5, 28, 8, 30, 5], ['C', 32, 2, 34, 2, 36, 5], ['Z']])
})

test('复合轮廓保留方向、闭合和默认 nonzero 规则，镜像同时作用于内外轮廓', () => {
  const [p] = children('<path transform="scale(-1 1)" d="M1 1h8v8h-8z m2 2v4h4v-4z"/>')
  assert.equal(p.fillRule, 'nonzero')
  assert.deepEqual(p.subpaths, [
    [['M', -1, 1], ['L', -9, 1], ['L', -9, 9], ['L', -1, 9], ['Z']],
    [['M', -3, 3], ['L', -3, 7], ['L', -7, 7], ['L', -7, 3], ['Z']],
  ])
  assert.deepEqual(p.commands, p.subpaths[0])
})

test('旋转椭圆弧保留原终点，零半径按直线处理，数值下溢报错', () => {
  const [p] = children('<path d="M5 8a6 4 37 1 0 7 3v2a0 3 0 0 1 2 2"/>')
  assert.equal(p.commands[1][0], 'C')
  assert.deepEqual(p.commands.at(-3).slice(-2), [12, 11])
  assert.deepEqual(p.commands.slice(-2), [['L', 12, 13], ['L', 14, 15]])
  assert.throws(() => children('<path d="M2 0A1e-300 1e-300 0 0 1-2 0"/>'), /弧半径/)
})

test('基础几何、圆角上限、斜切与非等比缩放的填充轮廓', () => {
  const doc = parse(`<svg>
    <rect width="20" height="10" rx="2" ry="8"/>
    <circle r="4"/><ellipse cx="10" cy="3" rx="4" ry="2" transform="scale(2,3)"/>
    <line x2="10" stroke="black"/>
    <polyline points="0,0 10,0 2,3" transform="skewX(45)"/>
    <polygon points="0,0,10,0,2,3" transform="skewY(45)"/>
  </svg>`)
  const shapes = normalize(doc).layers[0].children
  assert.deepEqual(shapes.map(ops), ['MLLZ', 'MLL', 'ML', 'MCCCCZ', 'MCCCCZ', 'MLCLCLCLCZ'])
  near(shapes[0].commands[2][2], 5)
  near(shapes[1].commands[2][1], 5)
  assert.deepEqual(shapes[3].commands[0], ['M', 28, 9])
  near(shapes[5].commands[2].at(-1), 5)
})

test('内联样式覆盖表现属性，currentColor 随子元素解析，自动 id 避开源文件标识', () => {
  const doc = parse(`<?xml version="1.0" encoding="UTF-8"?>
    <s:svg xmlns:s="http://www.w3.org/2000/svg" color="red" fill="currentColor">
      <s:desc>文字 &amp; 注释</s:desc>
      <s:g stroke="#abC" style="stroke-width:2px; stroke-linecap:round; stroke-linejoin:bevel;">
        <s:rect width="3" height="2" id="svg-1" fill="blue" style="fill:rgb(10, 64, 255)"/>
        <s:circle r="2" color="rgb(100% 50% 0%)"/>
      </s:g></s:svg>`)
  const [circle, rect] = normalize(doc).layers[0].children[0].children
  assert.equal(circle.fill, '#FF8000')
  assert.equal(rect.fill, '#0A40FF')
  assert.deepEqual(rect.stroke, { color: '#AABBCC', width: 2, cap: 'round', join: 'bevel' })
  assert.equal(rect.id, 'svg-1')
  assert.notEqual(doc.layers[0].id, rect.id)
})

test('DTD、处理指令、脚本、外部资源和未知命名空间均在本地报错', () => {
  for (const [xml, pattern] of [
    ['<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///missing">]><svg>&x;</svg>', /DTD/],
    ['<?xml-stylesheet href="https://example.invalid/a"?><svg/>', /xml-stylesheet/],
    ['<svg><script>alert(1)</script></svg>', /<script>.*脚本/],
    ['<svg onload="x"/>', /onload/],
    ['<svg><image href="file:///missing"/></svg>', /<image>.*引用/],
    ['<svg><use href="#abc"/></svg>', /<use>.*引用/],
    ['<svg xmlns:xlink="http://www.w3.org/1999/xlink"><path xlink:href="x"/></svg>', /path.*xlink:href/],
    ['<svg><g style="fill: u&#114;l(https://example.invalid/x)"/></svg>', /<g>.*引用/],
    ['<svg><g xmlns="urn:foreign"/></svg>', /命名空间/],
    ['<svg><g></svg>', /SVG 第/],
    ['<svg><g>&custom;</g></svg>', /SVG 第/],
  ]) assert.throws(() => parse(xml), pattern, xml)
})

test('未知样式、数值、变换和错误路径均定位到发生错误的元素', () => {
  for (const [content, pattern] of [
    ['<style>.a{fill:red}</style>', /<style>/], ['<text>abc</text>', /<text>/],
    ['<g id="abc" style="opacity:0.5"/>', /<g id="abc">.*opacity/],
    ['<g filter="none"/>', /filter/], ['<g style="stroke:rgba(0,0,0,0)"/>', /stroke/],
    ['<g style="fill:blue" fill="bogus"/>', /fill/], ['<g fill-rule="invalid"/>', /fill-rule/],
    ['<g transform="matrix(1 0 0)"/>', /matrix/], ['<g transform="scale(0)"/>', /退化/],
    ['<line x2="1" stroke="red" transform="scale(2,3)"/>', /非等比/],
    ['<circle r="2em"/>', /circle.*单位/], ['<polygon points="1 2 3"/>', /points/],
    ['<path d="M0 0 L1"/>', /path.*错误/], ['<path d="M0 0R1 1 2 2"/>', /未知指令/],
    ['<path d="M0 0L1e999 0"/>', /非有限/], ['<path d="M1 1z"/>', /退化/],
    ['<g id="a"/><g id="a"/>', /id 重复/],
  ]) assert.throws(() => children(content), pattern, content)
})

test('输入字节、属性、深度、节点、变换、路径及画板预算', () => {
  assert.throws(() => parse(Buffer.alloc(8 * 1024 * 1024 + 1)), /8 MiB/)
  assert.throws(() => children('<g>'.repeat(33) + '</g>'.repeat(33)), /组深度/)
  assert.throws(() => children('<g/>'.repeat(20_000)), /元素数量/)
  assert.throws(() => children(`<g ${Array.from({ length: 65 }, (_, i) => `a${i}=""`).join(' ')}/>`), /属性数量/)
  assert.throws(() => children(`<g transform="${'scale(1)'.repeat(129)}"/>`), /transform.*预算/)
  assert.throws(() => children(`<path d="M0 0 ${'1 1 '.repeat(3000)}"/>`), /隐式重复/)
  assert.throws(() => children(`<path d="M0 0${'h1'.repeat(50_000)}"/>`.repeat(4)), /指令超出预算/)
  assert.throws(() => children('<path transform="scale(2)" d="M0 0L6000000 0"/>'), /数值/)
  assert.throws(() => parse('<svg width="16384"/>'), /画板/)
  assert.equal(parse('<svg width="2000" height="2000.1"><rect width="10" height="10"/></svg>').board.height,2000.1)
  assert.throws(() => parse('<svg viewBox="0 0 0 1"/>'), /正数/)
})
