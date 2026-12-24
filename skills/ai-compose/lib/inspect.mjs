// 独立检查 PDF 容器与首页私有流。paths 只用于 M1 对照。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { inflateSync, zstdDecompressSync } from 'node:zlib'

export function unpack(blocks) {
  const bytes = Buffer.concat(blocks)
  for (const [tag, decode] of [['%AI24_ZStandard_Data', zstdDecompressSync], ['%AI12_CompressedData', inflateSync]]) {
    if (bytes.subarray(0, tag.length).toString() === tag) {
      return { tag, pgf: decode(bytes.subarray(tag.length), { maxOutputLength: 32 << 20 }) }
    }
  }
  assert.equal(bytes.subarray(0, 4).toString(), '%!PS', '未知私有块编码')
  return { tag: 'plain', pgf: bytes }
}

export function inspect(file) {
  const check = execFileSync('qpdf', ['--check', file], { encoding: 'utf8',timeout:30000 })
  const json = JSON.parse(execFileSync('qpdf', ['--json', '--json-stream-data=inline', file], { maxBuffer: 32 << 20,timeout:30000 }))
  assert.ok(json.pages.length && json.pages.length<=32,'页数超出预算')
  const objects = json.qpdf[1]
  const deref = x => typeof x === 'string' ? objects[`obj:${x}`]?.value : x
  const stream = ref => Buffer.from(objects[`obj:${ref}`].stream.data, 'base64')
  const page = deref(json.pages[0].object)
  const piece = deref(page['/PieceInfo'])
  const priv = deref(deref(piece?.['/Illustrator'])?.['/Private'])
  if(piece?.['/Illustrator'])assert.ok(priv,'Illustrator 私有字典缺失')
  const refs = new Set()
  if (priv) {
    const keys = Object.keys(priv).filter(k => k.startsWith('/AIPrivateData'))
    assert.ok(keys.length && keys.length === priv['/NumBlock'], '私有块数量不符')
    for (let i = 1; i <= keys.length; i++) {
      const ref = priv[`/AIPrivateData${i}`]
      assert.ok(ref && !refs.has(ref), `私有块 ${i} 缺失或引用重复`)
      refs.add(ref)
    }
  }
  const data = priv ? unpack([...refs].map(stream)) : {}
  if (priv) {
    assert.equal(data.pgf.subarray(0, 4).toString(), '%!PS')
    assert.ok(data.pgf.toString('latin1').trimEnd().endsWith('%%EOF'))
  }
  // 包含未引用的 PDF 对象、可选内容组、元数据和所有解码后非 PGF 流。
  const other = []
  for (const [key, obj] of Object.entries(objects)) {
    if (refs.has(key.slice(4))) continue
    other.push(JSON.stringify(obj.stream?.dict ?? obj.value))
    if (obj.stream) other.push(stream(key.slice(4)).toString('latin1'))
  }
  const outside = other.join('\n')
  if (!priv) assert.doesNotMatch(outside, /AIPrivateData|AIMetaData|\/Illustrator|%AI24_ZStandard_Data|%AI12_CompressedData|%AI5_BeginLayer/,'Illustrator 私有块缺失')
  const contents = json.pages[0].contents.map(ref => stream(ref).toString('latin1')).join('\n')
  return { ...data, pages:json.pages.length, outside, contents, mediaBox: page['/MediaBox'], blocks: refs.size, check }
}

export function paths(pgf) {
  const layers = []
  let layer, path, color, depth = 0
  for (const line of pgf.toString('latin1').split(/\r\n?|\n/)) {
    const fields = line.split(' ')
    const op = fields.pop()
    const args = fields.map(Number)
    switch (op) {
      case 'Lb':
        layer = { visible: args[0] === 1, paths: [] }
        layers.push(layer)
        break
      case 'Ln': {
        const raw = line.slice(1, -4).replace(/\\([0-7]{3})/g, (_, n) => String.fromCharCode(parseInt(n, 8)))
        layer.name = Buffer.from(raw, 'latin1').toString('utf8')
        break
      }
      case 'u': depth++; break
      case 'U': assert.ok(depth-- > 0); break
      case 'Xa': color = args.slice(-3); break
      case 'm':
        assert.ok(layer && !path && color && args.length === 2 && args.every(Number.isFinite))
        path = { depth, color, anchors: [args], curves: [] }
        break
      case 'L':
        assert.ok(path && args.length === 2 && args.every(Number.isFinite))
        path.anchors.push(args)
        break
      case 'c':
        assert.ok(path && args.length === 6 && args.every(Number.isFinite))
        path.anchors.push(args.slice(-2))
        path.curves.push(args.slice(0, 4))
        break
      case 'f':
        assert.ok(path && depth === path.depth && path.anchors.length >= 3)
        layer.paths.push(path)
        path = null
        break
    }
  }
  assert.equal(depth, 0)
  assert.ok(!path)
  return layers
}

function ascii85(s) {
  const bytes = []
  let value = 0, n = 0
  function flush(count) {
    assert.ok(value <= 0xffffffff)
    for (let i = 0; i < count; i++) bytes.push((value >>> (24 - i * 8)) & 255)
    value = n = 0
  }
  for (const ch of s) {
    if (ch === 'z' && !n) { flush(4); continue }
    const digit = ch.charCodeAt(0) - 33
    assert.ok(digit >= 0 && digit < 85, '非法 ASCII85 编码')
    value = value * 85 + digit
    if (++n === 5) flush(4)
  }
  assert.notEqual(n, 1)
  if (n) {
    for (let i = n; i < 5; i++) value = value * 85 + 84
    flush(n - 1)
  }
  return Buffer.from(bytes)
}

export function textPayload(pgf) {
  const body = pgf.toString('latin1').replace(/\r\n?/g, '\n')
  const payload = body.match(/\/AI11TextDocument\s*:\s*\/ASCII85Decode\s*,\s*\n([\s\S]*?)~>/)
  assert.ok(payload, '缺少 AI11TextDocument')
  return ascii85(payload[1].replace(/^%/gm, '').replace(/\s/g, ''))
}
