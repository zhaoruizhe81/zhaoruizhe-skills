import { FONT, sha } from './resources.mjs'
import { prepareFonts } from './typography.mjs'

const mix = ([x, y], [u, v], t = .5) => [x + (u - x) * t, y + (v - y) * t]
const distance = ([x, y], [u, v]) => Math.hypot(u - x, v - y)

function number(value, at, positive = false) {
  if (!Number.isFinite(value) || Math.abs(value) > 10_000_000 || (positive && value <= 0)) {
    throw new TypeError(`${at} 须为绝对值不超过 10000000 的有限${positive ? '正' : ''}数`)
  }
  return value
}

function baseline(commands, id) {
  const at = `${id}.commands`
  if (!Array.isArray(commands) || commands.length < 2 || commands.length > 65_536) {
    throw new TypeError(`${at} 须为 2 至 65536 条指令`)
  }
  const segments = []
  let length = 0, start, previous
  function add(a, d, span, b, c) {
    if (!span) return
    if (segments.length >= 65_536) throw new RangeError(`${at} 细分后超过 65536 段，请简化路径`)
    segments.push({ a, b, c, d, offset: length, span })
    length += span
  }
  function split(a, b, c, d, depth) {
    const chord = distance(a, d), polygon = distance(a, b) + distance(b, c) + distance(c, d)
    // 同时约束弧长估计和局部参数插值，避免共线回折或非匀速曲线误判为直线。
    if (polygon - chord <= .0001 && distance(b, mix(a, d, 1 / 3)) <= .002 &&
        distance(c, mix(a, d, 2 / 3)) <= .002) {
      return add(a, d, (chord + polygon) / 2, b, c)
    }
    if (!depth) throw new RangeError(`${at} 曲线细分超限，请简化路径`)
    const ab = mix(a, b), bc = mix(b, c), cd = mix(c, d)
    const left = mix(ab, bc), right = mix(bc, cd), mid = mix(left, right)
    split(a, ab, left, mid, depth - 1)
    split(mid, right, cd, d, depth - 1)
  }
  for (const [i, cmd] of commands.entries()) {
    const key = `${at}[${i}]`, op = cmd?.[0]
    if (!Array.isArray(cmd) || (i === 0 ? op !== 'M' :
      op !== 'L' && op !== 'C' && !(op === 'Z' && i === commands.length - 1))) {
      throw new TypeError(`${key} 仅支持首个 M、后续 L 或 C 和可选的末尾 Z`)
    }
    const arity = op === 'Z' ? 0 : op === 'C' ? 6 : 2
    if (cmd.length !== arity + 1) throw new TypeError(`${key} ${op} 需要 ${arity} 个坐标值`)
    for (let j = 1; j <= arity; j++) number(cmd[j], `${key}[${j}]`)
    const end = op === 'Z' ? start : cmd.slice(-2)
    if (!i) start = end
    else if (op === 'C') split(previous, cmd.slice(1, 3), cmd.slice(3, 5), end, 24)
    else add(previous, end, distance(previous, end))
    previous = end
  }
  if (!length) throw new RangeError(`${at} 路径长度为零`)

  function sample(s) {
    let low = 0, high = segments.length
    while (high - low > 1) {
      const mid = (low + high) >> 1
      if (segments[mid].offset <= s) low = mid
      else high = mid
    }
    const { a, b, c, d, offset, span } = segments[low]
    const t = Math.max(0, Math.min(1, (s - offset) / span))
    let p = a, q = d
    if (b) {
      const bc = mix(b, c, t)
      p = mix(mix(a, b, t), bc, t)
      q = mix(bc, mix(c, d, t), t)
    }
    const [x, y] = mix(p, q, t)
    if (!distance(p, q)) { p = a; q = d }
    const norm = distance(p, q)
    if (!norm) throw new RangeError(`${at} 在 ${s} pt 处没有确定的切线`)
    return { x, y, cos: (q[0] - p[0]) / norm, sin: (q[1] - p[1]) / norm }
  }
  return { length, sample }
}

/** 单位和色板解析后调用。仅产生普通组和点文字，原清单保留排版参数。 */
export function expandLettering(node) {
  const path = node?.type === 'pathText'
  if (!path && node?.type !== 'verticalText') return node
  const { id, text, size, font = FONT, fill = '#000000', commands, align = 'left', tracking = 0,
    x, y, leading = size * 1.2, ...group } = node
  if (typeof id !== 'string' || !id.trim() || id.length > 256) throw new TypeError('文字 id 须为 1 至 256 个码元')
  const fields = ['type', 'id', 'name', 'visible', 'locked', 'transform', 'boardIndex', 'text', 'size', 'font', 'fill',
    ...(path ? ['commands', 'align', 'tracking'] : ['x', 'y', 'leading'])]
  for (const key of Object.keys(node)) {
    if (!fields.includes(key)) throw new TypeError(`${id}.${key} 未知字段`)
  }
  if (typeof text !== 'string' || !text.trim() || text.length > 4096) {
    throw new TypeError(`${id}.text 须为非空白文字，最多 4096 个码元`)
  }
  number(size, `${id}.size`, true)
  if (typeof font !== 'string' || !font.trim()) throw new TypeError(`${id}.font 须为 PostScript 名`)
  if (typeof fill !== 'string' || !/^#[0-9a-f]{6}$/i.test(fill)) throw new TypeError(`${id}.fill 请使用 #RRGGBB 纯色`)
  if (!['left', 'center', 'right'].includes(align)) throw new TypeError(`${id}.align 请使用 left、center 或 right`)
  if (!path) {
    number(x, `${id}.x`)
    number(y, `${id}.y`)
    number(leading, `${id}.leading`, true)
  }
  const curve = path && baseline(commands, id)
  // 一次测完整行，缺字诊断保留原字符索引。画板越界由最终场景按实际变换另检。
  const line = { type: 'text', id, text, size, font, tracking, x: 0, y: 2 * size, rotate: 0 }
  prepareFonts({ layers: [line], board: { width: Infinity, height: Infinity }, warnings: [] })
  const glyphs = line.glyphs
  let offset = 0
  if (path) {
    const width = Math.max(...glyphs.map(g => g.x + g.advance))
    const free = curve.length - width
    if (free < -1e-8) throw new RangeError(`${id}.text 路径溢出，需 ${width.toFixed(3)} pt，路径长 ${curve.length.toFixed(3)} pt`)
    offset = Math.max(0, free) * { left: 0, center: .5, right: 1 }[align]
  }
  const prefix = id.length <= 250 ? id : sha(id).slice(0, 32)
  const children = []
  let spaces = 0
  for (const [i, glyph] of glyphs.entries()) {
    // 点文字禁止纯空白。前导空格并入首字，其余并入前字，仍按原字符占位。
    if (!text[i].trim()) {
      if (children.length) children.at(-1).text += text[i]
      else spaces += glyph.advance
      continue
    }
    const half = glyph.advance / 2, back = half + spaces
    const point = { type: 'text', id: `${prefix}~G${i + 1}`, text: children.length ? text[i] : text.slice(0, i + 1),
      size, font, fill }
    if (path) {
      const p = curve.sample(offset + glyph.x + half)
      point.x = p.x - back * p.cos
      point.y = p.y - back * p.sin
      point.transform = { rotate: Math.atan2(p.sin, p.cos) * 180 / Math.PI, origin: [point.x, point.y] }
    } else {
      point.x = x - back
      point.y = y + i * leading
    }
    children.push(point)
    spaces = 0
  }
  return { ...group, id, type: 'group', children }
}
