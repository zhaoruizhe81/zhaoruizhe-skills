import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import { getValue, readAiBytes } from 'ai-file'
import { normalize } from '../lib/manifest.mjs'
import { nativeBytes } from '../lib/native.mjs'
import { pdfBytes } from '../lib/pdf.mjs'

const rect = { type: 'rect', x: 10, y: 10, width: 40, height: 40 }
const disk = { type: 'ellipse', cx: 30, cy: 30, rx: 10, ry: 10 }
const stops = [{ offset: 0, color: '#FF0000' }, { offset: .25, color: '#00FF00' }, { offset: 1, color: '#0000FF' }]
const linear = { type: 'linear', from: [0, 0], to: [40, 0], stops }
const scene = (...children) => normalize({ version: 1, board: { name: '测试', width: 100, height: 100 },
  layers: [{ id: 'layer', name: '图层', children }] })
const item = node => scene({ id: 'path', ...node }).layers[0].children[0]
const ai = s => pdfBytes(s, null, nativeBytes(s))
const id = node => getValue(node.dictionary, 'ai-compose:id')

// 直接采样产物。预期色值、坐标及孔洞位置不依赖生成器重绘。
function pixels(bytes, width = 100, height = 100) {
  const { error, status, stdout, stderr } = spawnSync('pdftoppm', ['-singlefile', '-r', '72', '-'],
    { input: bytes, timeout: 15000, maxBuffer: 4 << 20 })
  if (error) throw error
  assert.equal(status, 0, stderr.toString())
  assert.equal(stderr.length, 0, stderr.toString())
  const header = Buffer.from(`P6\n${width} ${height}\n255\n`)
  assert.deepEqual(stdout.subarray(0, header.length), header)
  assert.equal(stdout.length, header.length + 3 * width * height)
  return (x, y, expected, tolerance = 1) => {
    const at = header.length + (y * width + x) * 3
    const actual = [...stdout.subarray(at, at + 3)]
    const rgb = Buffer.from(expected, 'hex')
    assert.ok(actual.every((n, i) => Math.abs(n - rgb[i]) <= tolerance), `${x},${y} 实际 ${actual}，预期 ${[...rgb]}`)
  }
}

test('路径混合模式写入 Xy 与 PDF，重叠区颜色按通道核对',async()=>{
  for(const [blendMode,color] of Object.entries({normal:'8040FF',multiply:'402080',screen:'C0A0FF',darken:'804080',lighten:'8080FF'})){
    const s=scene({...rect,id:'top',blendMode,fill:'#8040FF'},{...rect,id:'bottom',fill:'#808080'})
    const data=await ai(s)
    assert.equal(readAiBytes(data).document.layers[0].children[1].style.blend.mode,blendMode)
    pixels(data)(20,20,color,1)
  }
})

test('四角独立且不产生零长度边，旧版标量半径及外观结构保持不变', () => {
  const odd = item({ ...rect, radius: [0, 30, 10, 0] })
  assert.deepEqual(odd.commands.map(cmd => cmd.slice(-2)), [[10,10],[20,10],[50,40],[40,50],[10,50],['Z']])
  assert.deepEqual(item({ ...rect, radius: 20 }), item({ ...rect, radius: [20,20,20,20] }))
  assert.deepEqual(Object.keys(item(rect)).sort(), ['commands','fill','id','locked','name','stroke','type','visible'])
  for (const radius of [-1, 21, [0,1], [0,1,2,-1], [1,40,0,0], [0,0,0,NaN]]) {
    assert.throws(() => item({ ...rect, radius }), /children\[0\]\.radius/)
  }
})

test('两个独立剪切层级，移动蒙版或移动内容时仅目标锚点变化，组外恢复裁框', async () => {
  async function variant(maskX, contentX) {
    const s = scene({ ...rect, id: 'other', x: 80, width: 10, fill: '#00FF00' },
      { id: 'outer', type: 'group', clipGroup: true, children: [
        { ...rect, id: 'outerMask', width: 60 },
        { id: 'inner', type: 'group', clipGroup: true, children: [
          { ...rect, id: 'mask', x: maskX, y: 20, height: 40 },
          { ...rect, id: 'content', x: contentX, y: 20, fill: '#FF0000' },
        ] },
      ] })
    const bytes = await ai(s), { document: d } = readAiBytes(bytes)
    const [outer, other] = d.layers[0].children, [inner, outerMask] = outer.children
    const [content, mask] = inner.children
    assert.deepEqual([outer.clipGroup, inner.clipGroup, mask.clip, outerMask.clip, content.clip], [true,true,true,true,false])
    assert.deepEqual([id(other), id(outerMask), id(mask), id(content)], ['other','outerMask','mask','content'])
    assert.deepEqual([mask.segments[0].x, content.segments[0].x], [maskX,contentX])
    const pick = pixels(bytes)
    pick(85, 25, '00ff00')
    pick(38, 55, 'ffffff')
    pick(38, 25, 'ff0000')
    return pick
  }
  const base = await variant(10, 20), mask = await variant(30, 20), content = await variant(10, 0)
  base(24, 25, 'ff0000')
  mask(24, 25, 'ffffff')
  mask(55, 25, 'ff0000')
  content(14, 25, 'ff0000')
  content(45, 25, 'ffffff')
})

test('同向复合轮廓在奇偶和非零规则下有不同的中心颜色，下一对象不继承外观', async () => {
  const shape = { type: 'compound', subpaths: [rect, disk], fill: '#0000FF' }
  const bytes = await ai(scene({ ...shape, id: 'solid', transform: { x: 45 } },
    { ...shape, id: 'hole', locked: true, fillRule: 'evenodd', opacity: .5 }))
  const [hole, solid] = readAiBytes(bytes).document.layers[0].children
  assert.deepEqual([hole.type, id(hole), hole.locked, hole.children.length], ['compound','hole',true,2])
  assert.deepEqual(hole.children.map(p => [p.closed,p.segments[0].x,p.style.fillRule,p.style.blend.opacity]),
    [[true,10,'evenodd',.5],[true,40,'evenodd',.5]])
  assert.equal(solid.children[0].style.blend.opacity, 1)
  assert.equal(solid.children[0].style.fillRule, 'nonzero')
  const pick = pixels(bytes)
  pick(30,30,'ffffff')
  pick(15,30,'8080ff')
  pick(75,30,'0000ff')
})

test('复合剪切蒙版保留两条剪切标记和奇偶孔洞，描边虚实、线帽与连接可独立辨认', async () => {
  const line = { type: 'line', x1: 10, x2: 90, y1: 65, y2: 65 }
  const stroke = { color: '#000000', width: 8 }
  const corner = { type: 'path', commands: [['M',60,40],['L',60,15],['L',85,15]] }
  const bytes = await ai(scene(
    { type: 'group', id: 'maskGroup', clipGroup: true, children: [
      { type: 'compound', id: 'mask', fillRule: 'evenodd', subpaths: [rect,disk] },
      { ...rect, id: 'patch', fill: '#000000' },
    ] },
    { ...corner, id: 'bevel', stroke: { ...stroke, join: 'bevel' } },
    { ...line, id: 'dashes', stroke: { ...stroke, cap: 'butt', dash: [12,8], dashOffset: 5 } },
    { ...line, id: 'round', transform: { y: 15 }, stroke: { ...stroke, cap: 'round' } },
    { ...line, id: 'square', transform: { y: 30 }, stroke: { ...stroke, cap: 'square' } },
  ))
  const mask = readAiBytes(bytes).document.layers[0].children.at(-1).children.at(-1)
  assert.deepEqual(mask.children.map(p => [p.clip, p.paintOp]), [[true,'n'],[true,'n']])
  const pick = pixels(bytes)
  pick(15,30,'000000')
  pick(30,30,'ffffff')
  pick(56,11,'ffffff')
  pick(60,15,'000000')
  pick(8,65,'ffffff')
  pick(14,65,'000000')
  pick(20,65,'ffffff')
  pick(27,65,'000000')
  pick(8,80,'000000')
  pick(6,76,'ffffff')
  pick(6,91,'000000')
})

test('四种布尔运算生成结果路径，保留孔洞，区分相切与空结果，曲线细分显式告警', async () => {
  const right = { ...rect, x: 30 }
  const op = (operation, other = right) => ({ type: 'boolean', id: 'b', operation, operands: [rect, other], fill: '#000000' })
  for (const [operation, expected] of [['union','111'], ['intersection','010'], ['difference','100'], ['xor','101']]) {
    const pick = pixels(await ai(scene(op(operation))))
    for (const [i,x] of [20,40,60].entries()) pick(x,30,expected[i] === '1' ? '000000' : 'ffffff')
  }
  const hole = scene(op('difference', disk))
  assert.match(hole.warnings[0], /0\.01 pt/)
  const bytes = await ai(hole)
  assert.equal(readAiBytes(bytes).document.layers[0].children[0].type, 'compound')
  pixels(bytes)(30,30,'ffffff')
  const tangent = { ...rect, x: 50 }
  assert.equal(item(op('union',tangent)).commands.length, 5)
  for (const empty of [op('intersection', tangent), op('intersection', { ...rect, x: 54 }), op('difference',rect), op('xor',rect)]) {
    assert.throws(() => item(empty), /operands.*结果为空/)
  }
})

test('旋转缩放同步作用于渐变轴、径向半径、色标与虚线，原生子路径逐一回读', async () => {
  const s = scene({ type: 'group', id: 'g', transform: { x: 90, y: 10, rotate: 90, scale: 2 }, children: [
    { type: 'compound', id: 'linear', subpaths: [{ ...rect, x: 0, y: 0, height: 20 }, { ...disk, cy: 10, rx: 2, ry: 2 }],
      fillRule: 'evenodd', fill: linear, stroke: { color: '#444444', width: 1, dash: [3,4], dashOffset: 2, cap: 'square', join: 'bevel' } },
    { ...disk, id: 'radial', cx: 20, fill: { type: 'radial', center: [20,30], radius: 10, stops } },
  ] })
  const bytes = await ai(s), { document: d } = readAiBytes(bytes)
  assert.deepEqual(d.warnings, [])
  const [radial, compound] = d.layers[0].children[0].children
  for (const { style } of compound.children) {
    assert.deepEqual(style.fill.matrix, [0,-80,80,0,90,-10])
    assert.equal(style.fill.unitVector, true)
    const def = d.gradients.get(style.fill.name)
    assert.equal(def.type, 'linear')
    assert.deepEqual(def.stops.map(({ offset, color: c }) => [offset,c.r,c.g,c.b]), [[0,1,0,0],[.25,0,1,0],[1,0,0,1]])
    assert.deepEqual(style.strokeStyle, { width: 2, cap: 'square', join: 'bevel', miterLimit: 10, dash: [6,8], dashOffset: 4 })
  }
  assert.equal(d.gradients.get(radial.style.fill.name).type, 'radial')
  assert.deepEqual(radial.style.fill.matrix, [20,0,0,20,30,-50])
  const pick = pixels(bytes)
  pick(70,30,'00ff00',7)
  pick(70,60,'008080',7)
  pick(30,50,'ff0000',10)
  // 半径 12 pt 处位于绿、蓝之间，避开半径 5 pt 色标交界的像素混色。
  pick(42,50,'008877',10)
})

test('半透明描边在填色内外覆盖一次，独立透明对象交叠时按层序合成', async () => {
  const bytes = await ai(scene({ ...rect, id: 'top', fill: linear, stroke: { color: '#FF0000', width: 10 }, opacity: .5 },
    { ...rect, id: 'bottom', x: 35, fill: '#0000FF', opacity: .5 }))
  const pick = pixels(bytes)
  pick(7,30,'ff8080')
  pick(12,30,'ff8080')
  pick(47,30,'bf407f',2)
  pick(65,30,'8080ff')
})

test('剪切、子轮廓、渐变及外观严格定位错误，未实现的效果不降级', () => {
  const fill = '#123456', stroke = { color: fill, width: 2 }
  const group = { type: 'group', clipGroup: true, children: [{ ...rect, id: 'a', fill }, { ...rect, id: 'b', fill }] }
  for (const [bad, field] of [
    [group, /children\[0\].*蒙版/], [{ ...group, children: [] }, /剪切组/],
    [{ type: 'compound', subpaths: [rect, [['M',0,0],['L',1,1]]] }, /subpaths\[1\].*闭合/],
    [{ type: 'boolean', operation: 'union', operands: [rect,{ ...disk, fill }] }, /operands\[1\].fill/],
    [{ ...rect, fill: { ...linear, to: [0,0] } }, /fill.to/],
    [{ ...rect, fill: { ...linear, stops: [stops[0],stops[0],stops[2]] } }, /stops\[1\].offset/],
    [{ ...rect, fill: { type: 'radial', center: [0,0], radius: 0, stops } }, /fill.radius/],
    [{ ...rect, fill, opacity: 2 }, /opacity/], [{ ...rect, fillRule: 'odd' }, /fillRule/],
    [{ ...rect, stroke: { ...stroke, dash: [0,0] } }, /stroke.dash/],
    [{ ...rect, stroke: { ...stroke, dashOffset: 2 } }, /stroke.dashOffset/],
    [{ ...rect, stroke: { ...stroke, cap: 'flat' } }, /stroke.cap/],
    [{ ...rect, stroke: { ...stroke, join: 'flat' } }, /stroke.join/],
    [{ ...rect, fill: { type: 'pattern' } }, /fill.type/],
    ...['blendMode','shadow','blur','outerGlow'].map(key => [{ ...rect, [key]: true }, new RegExp(key)]),
  ]) assert.throws(() => item(bad), field)
})

test('潮汐轨道样本保留剪切顺序、渐变、纸色与海平线，连续生成的原生流一致', async () => {
  const input = JSON.parse(readFileSync(new URL('../examples/vector.json', import.meta.url)))
  const s = normalize(input)
  assert.deepEqual(s.warnings, [])
  const bytes = await ai(s), { document: doc, container } = readAiBytes(bytes)
  assert.deepEqual(doc.warnings, [])
  assert.equal(doc.gradients.size, 3)
  assert.deepEqual(container.stream, readAiBytes(nativeBytes(normalize(input))).container.stream)
  const window = doc.layers[1].children[0]
  assert.deepEqual(window.children.map(id), ['sky','orbit','spark','ring','sun','haze','capes','sea','reflection','shore','frame'])
  assert.equal(window.children.at(-1).clip, true)
  assert.equal(window.children[8].children.at(-1).clip, true)
  const pick = pixels(bytes,480,320)
  pick(30,30,'f6eedc')
  pick(440,30,'352d61',3)
  pick(234,143,'fff8d5',4)
  pick(325,173,'263153')
  pick(200,283,'102337')
})
