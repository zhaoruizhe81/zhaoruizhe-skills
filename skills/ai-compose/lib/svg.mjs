import { closeSync, constants, fstatSync, openSync, readSync } from 'node:fs'
import { SaxesParser } from 'saxes'
import svgpath from 'svgpath'

const MAX_BYTES = 8 * 1024 * 1024
const MAX_COMMANDS = 200_000
const MAX_DATA = 256 * 1024
const SVG = 'http://www.w3.org/2000/svg'
const identity = [1, 0, 0, 1, 0, 0]
const numberSyntax = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i
const attributes = {
  svg: ['width', 'height', 'viewBox', 'preserveAspectRatio', 'version'],
  g: [], path: ['d'], rect: ['x', 'y', 'width', 'height', 'rx', 'ry'],
  circle: ['cx', 'cy', 'r'], ellipse: ['cx', 'cy', 'rx', 'ry'],
  line: ['x1', 'y1', 'x2', 'y2'], polygon: ['points'], polyline: ['points'],
  title: [], desc: [],
}
const keywords = {
  'fill-rule': ['nonzero', 'evenodd'], 'stroke-linecap': ['butt', 'round', 'square'],
  'stroke-linejoin': ['miter', 'round', 'bevel'],
}
const defaults = { color: '#000000', fill: '#000000', stroke: null, 'stroke-width': 1,
  'fill-rule': 'nonzero', 'stroke-linecap': 'butt', 'stroke-linejoin': 'miter' }
const colors = {
  black: '000000', silver: 'C0C0C0', gray: '808080', grey: '808080', white: 'FFFFFF',
  maroon: '800000', red: 'FF0000', purple: '800080', fuchsia: 'FF00FF', green: '008000',
  lime: '00FF00', olive: '808000', yellow: 'FFFF00', navy: '000080', blue: '0000FF',
  teal: '008080', aqua: '00FFFF', orange: 'FFA500', cyan: '00FFFF', magenta: 'FF00FF',
}

function fail(message) { throw new TypeError(message) }

function readSvg(file) {
  const fd = openSync(file, constants.O_RDONLY | constants.O_NONBLOCK)
  try {
    const stat = fstatSync(fd)
    if (!stat.isFile() || stat.size > MAX_BYTES) fail('SVG 需要 8 MiB 预算内的普通文件')
    const bytes = Buffer.alloc(stat.size + 1)
    let offset = 0
    while (offset < bytes.length) {
      const count = readSync(fd, bytes, offset, bytes.length - offset)
      if (!count) break
      offset += count
    }
    if (offset !== stat.size) fail('SVG 读取期间文件大小变化')
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes.subarray(0, offset))
  } finally {
    closeSync(fd)
  }
}

function bounded(n) {
  if (!Number.isFinite(n) || Math.abs(n) > 10_000_000) fail('数值非有限或超出 10000000 预算')
  return n === 0 ? 0 : n
}

function number(s) {
  if (!numberSyntax.test(s)) fail(`无效数值或单位 ${String(s).slice(0, 40)}`)
  return bounded(Number(s))
}

function length(s) { return number(s?.trim().replace(/px$/, '')) }

function positive(n) {
  if (!(n > 0)) fail('尺寸或半径应为正数')
  return n
}

function list(s) { return s.trim().split(/,\s*|\s+,?\s*/).map(number) }

function multiply([a, b, c, d, e, f], [u, v, w, z, x, y]) {
  const m = [a*u + c*v, b*u + d*v, a*w + c*z, b*w + d*z, a*x + c*y + e, b*x + d*y + f].map(bounded)
  if (m[0]*m[3] === m[1]*m[2]) fail('变换矩阵退化')
  return m
}

function operation(name, args) {
  const [x, y = 0, z = 0] = args
  if (name === 'matrix' && args.length === 6) return args
  if (name === 'translate' && args.length <= 2) return [1, 0, 0, 1, x, y]
  if (name === 'scale' && args.length <= 2) return [x, 0, 0, args[1] ?? x, 0, 0]
  const angle = (x % 360) * Math.PI / 180
  if (name === 'rotate' && [1, 3].includes(args.length)) {
    const c = x % 90 === 0 ? Math.round(Math.cos(angle)) : Math.cos(angle)
    const s = x % 90 === 0 ? Math.round(Math.sin(angle)) : Math.sin(angle)
    return [c, s, -s, c, y - c*y + s*z, z - s*y - c*z]
  }
  if (args.length === 1 && name === 'skewX') return [1, 0, Math.tan(angle), 1, 0, 0]
  if (args.length === 1 && name === 'skewY') return [1, Math.tan(angle), 0, 1, 0, 0]
  fail(`不支持的 transform 或参数个数错误 ${name}`)
}

function transform(parent, value) {
  if (value === undefined) return parent
  const text = value.trim()
  const pattern = /([a-zA-Z]+)\s*\(([^()]*)\)\s*,?\s*/y
  if (!text || text.endsWith(',')) fail('无效 transform')
  let result = parent, count = 0
  while (pattern.lastIndex < text.length) {
    const match = pattern.exec(text)
    if (!match) fail('无效 transform')
    if (++count > 128) fail('transform 超出 128 项预算')
    result = multiply(result, operation(match[1], list(match[2])))
  }
  return result
}

function viewport(attrs) {
  const box = attrs.viewBox === undefined ? null : list(attrs.viewBox)
  if (box && box.length !== 4) fail('viewBox 需要四个数值')
  const width = attrs.width === undefined ? box?.[2] ?? 300 : length(attrs.width)
  const height = attrs.height === undefined ? box?.[3] ?? 150 : length(attrs.height)
  if (positive(width) > 16383 || positive(height) > 16383) fail('画板超出 16383 pt 预算')
  if (Math.ceil(width * 2) * Math.ceil(height * 2) > 16_000_000) fail('画板预览超出 1600 万像素预算')
  const [x, y, w, h] = box ?? [0, 0, width, height]
  let sx = width / positive(w), sy = height / positive(h)
  const aspect = (attrs.preserveAspectRatio ?? 'xMidYMid').trim()
  const match = /^x(Min|Mid|Max)Y(Min|Mid|Max)(?:\s+(meet|slice))?$/.exec(aspect)
  let dx = 0, dy = 0
  if (match) {
    sx = sy = match[3] === 'slice' ? Math.max(sx, sy) : Math.min(sx, sy)
    const align = { Min: 0, Mid: 0.5, Max: 1 }
    dx = (width - w*sx) * align[match[1]]
    dy = (height - h*sy) * align[match[2]]
  } else if (aspect !== 'none') fail('不支持的 preserveAspectRatio')
  const matrix = multiply(transform(identity, attrs.transform), [sx, 0, 0, sy, dx - x*sx, dy - y*sy])
  return { board: { name: attrs.id ?? 'SVG', width, height }, matrix }
}

function paint(value, key) {
  if (value === 'none' && key !== 'color') return null
  if (value === 'currentcolor') return value
  if (Object.hasOwn(colors, value)) return '#' + colors[value]
  if (/^#[0-9a-f]{3}$/.test(value)) return value.replace(/[0-9a-f]/g, '$&$&').toUpperCase()
  if (/^#[0-9a-f]{6}$/.test(value)) return value.toUpperCase()
  const rgb = /^rgb\(([^()]*)\)$/.exec(value)
  if (rgb) {
    const parts = rgb[1].trim().split(/,\s*|\s+,?\s*/)
    if (parts.length !== 3) fail(`${key} 的 rgb 需要三个分量`)
    return '#' + parts.map(part => {
      const percent = part.endsWith('%')
      const n = percent ? number(part.slice(0, -1)) * 255 / 100 : number(part)
      if (n < 0 || n > 255) fail(`${key} 的 rgb 分量越界`)
      return Math.round(n).toString(16).padStart(2, '0').toUpperCase()
    }).join('')
  }
  fail(`不支持的 ${key} 颜色 ${value.slice(0, 64)}`)
}

function style(parent, attrs) {
  const result = { ...parent }
  function set(key, raw) {
    if (!Object.hasOwn(defaults, key)) fail(`不支持的样式 ${key}`)
    const value = raw.trim().toLowerCase()
    if (value === 'inherit' || (key === 'color' && value === 'currentcolor')) result[key] = parent[key]
    else if (key === 'stroke-width') {
      result[key] = length(value)
      if (result[key] < 0) fail('stroke-width 应为非负数')
    } else if (Object.hasOwn(keywords, key)) {
      if (!keywords[key].includes(value)) fail(`不支持的 ${key}`)
      result[key] = value
    } else result[key] = paint(value, key)
  }
  for (const key of Object.keys(defaults)) if (key in attrs) set(key, attrs[key])
  for (const declaration of (attrs.style ?? '').split(';')) {
    if (!declaration.trim()) continue
    const colon = declaration.indexOf(':')
    if (colon < 1) fail('无效 style 声明')
    set(declaration.slice(0, colon).trim().toLowerCase(), declaration.slice(colon + 1))
  }
  return result
}

function geometry(tag, attrs) {
  if (tag === 'path') return attrs.d ?? ''
  if (tag === 'polygon' || tag === 'polyline') {
    const points = list(attrs.points ?? '')
    if (points.length < 4 || points.length % 2) fail('points 需要至少两对坐标')
    const commands = []
    for (let i = 0; i < points.length; i += 2) commands.push(`${i ? 'L' : 'M'}${points[i]} ${points[i + 1]}`)
    return commands.join('') + (tag === 'polygon' ? 'Z' : '')
  }
  const get = key => length(attrs[key] ?? '0')
  if (tag === 'line') return `M${get('x1')} ${get('y1')}L${get('x2')} ${get('y2')}`
  if (tag === 'circle' || tag === 'ellipse') {
    const x = get('cx'), y = get('cy')
    const rx = positive(get(tag === 'circle' ? 'r' : 'rx')), ry = tag === 'circle' ? rx : positive(get('ry'))
    const arc = `A${rx} ${ry} 0 0 1 `
    return `M${x + rx} ${y}${arc}${x - rx} ${y}${arc}${x + rx} ${y}Z`
  }
  const x = get('x'), y = get('y'), w = positive(get('width')), h = positive(get('height'))
  const rx = Math.min(w / 2, length(attrs.rx ?? attrs.ry ?? '0'))
  const ry = Math.min(h / 2, length(attrs.ry ?? attrs.rx ?? '0'))
  if (rx < 0 || ry < 0) fail('圆角半径应为非负数')
  if (!rx || !ry) return `M${x} ${y}H${x + w}V${y + h}H${x}Z`
  const arc = `A${rx} ${ry} 0 0 1 `
  return `M${x + rx} ${y}H${x + w - rx}${arc}${x + w} ${y + ry}` +
    `V${y + h - ry}${arc}${x + w - rx} ${y + h}H${x + rx}${arc}${x} ${y + h - ry}V${y + ry}${arc}${x + rx} ${y}Z`
}

// 保留原始终点，避免弧近似的浮点误差传给后续水平线、垂线或闭合边。
function arcSegments(x, y, [op, rx, ry, rotation, large, sweep, u, v]) {
  if (!rx || !ry || (x === u && y === v)) return [['L', u, v]]
  const arc = svgpath(`M${x} ${y}${op}${rx} ${ry} ${rotation} ${large} ${sweep} ${u} ${v}`)
  const curves = arc.unarc().segments.slice(1)
  const last = curves.at(-1)
  if (last?.[0] !== 'C' || Math.hypot(last[5] - u, last[6] - v) > 1e-6 * Math.max(1, Math.hypot(u - x, v - y))) {
    fail('弧半径或端点超出可靠的数值范围')
  }
  last[5] = u
  last[6] = v
  return curves
}

function contours(data, [a, b, c, d, e, f], state) {
  // svgpath 2.6 对同一指令的隐式重复参数反复从数组头部 splice，限制单次处理量。
  if (data.length > MAX_DATA) fail('路径参数超出预算')
  if (!data.trim() || /[^MmZzLlHhVvCcSsQqTtAaEe0-9.,+\s-]/.test(data)) fail('无效路径 d 或未知指令')
  let start = 0
  for (const match of data.matchAll(/[MmZzLlHhVvCcSsQqTtAa]|$/g)) {
    if (match.index - start > 8192) fail('单条指令的隐式重复参数超出预算')
    start = match.index + 1
  }
  const path = svgpath(data)
  if (path.err) fail(`路径 d 错误 ${path.err}`)
  if (path.segments.length + state.commands > MAX_COMMANDS) fail('路径指令超出预算')
  for (const segment of path.segments) {
    for (let i = 1; i < segment.length; i++) bounded(segment[i])
  }
  const result = []
  let commands
  function emit(op, ...coords) {
    if (++state.commands > MAX_COMMANDS) fail('展开路径指令超出预算')
    const cmd = [op]
    for (let i = 0; i < coords.length; i += 2) {
      const x = coords[i], y = coords[i + 1]
      cmd.push(bounded(a*x + c*y + e), bounded(b*x + d*y + f))
    }
    if (op === 'M') {
      if (result.length >= 20_000) fail('子路径数量超出预算')
      commands = []
      result.push(commands)
    }
    commands.push(cmd)
  }
  // 在展开弧之前恢复 S/T 的反射手柄，避免把弧误当作前一段 C。
  path.abs().unshort().iterate((segment, i, px, py) => {
    const [op, u, v, x, y, x2, y2] = segment
    if (op !== 'M' && commands.at(-1)[0] === 'Z') emit('M', px, py)
    switch (op) {
      case 'M': case 'L': emit(op, u, v); break
      case 'H': emit('L', u, py); break
      case 'V': emit('L', px, u); break
      case 'Q': emit('C', (px + 2*u)/3, (py + 2*v)/3, (x + 2*u)/3, (y + 2*v)/3, x, y); break
      case 'C': emit('C', u, v, x, y, x2, y2); break
      case 'A': for (const curve of arcSegments(px, py, segment)) emit(...curve); break
      case 'Z': emit('Z'); break
      default: fail(`未知路径指令 ${op}`)
    }
  })
  for (const part of result) {
    if (!part.some(cmd => cmd.some((n, j) => j && n !== part[0][j % 2 ? 1 : 2]))) fail('路径退化为一点')
  }
  return result
}

function shape(tag, attrs, matrix, styles, state) {
  const subpaths = contours(geometry(tag, attrs), matrix, state)
  const resolve = value => value === 'currentcolor' ? styles.color : value
  const node = { type: 'path', commands: subpaths[0], fill: resolve(styles.fill) }
  if (subpaths.length > 1) node.subpaths = subpaths
  if (subpaths.length > 1 || styles['fill-rule'] === 'evenodd') node.fillRule = styles['fill-rule']
  if (styles.stroke && styles['stroke-width']) {
    const [a, b, c, d] = matrix
    const scale = Math.hypot(a, b)
    if (Math.abs(scale - Math.hypot(c, d)) > scale * 1e-10 || Math.abs(a*c + b*d) > scale*scale * 1e-10) {
      fail('不支持非等比缩放或倾斜后的描边')
    }
    node.stroke = { color: resolve(styles.stroke), width: positive(bounded(scale * styles['stroke-width'])) }
    if (styles['stroke-linecap'] !== 'butt') node.stroke.cap = styles['stroke-linecap']
    if (styles['stroke-linejoin'] !== 'miter') node.stroke.join = styles['stroke-linejoin']
    if (tag === 'line') node.fill = null
  }
  if (!node.fill && !node.stroke && subpaths.some(p => p.at(-1)[0] !== 'Z')) fail('无填充开放路径需要描边')
  return node
}

function checkAttributes(tag, values) {
  const attrs = Object.create(null)
  for (const { name, value, prefix, local } of Object.values(values)) {
    if (name === 'xmlns' || prefix === 'xmlns') continue
    if (local === 'href' || local === 'src' || /url\s*\(/i.test(value)) fail(`禁止外部资源或引用 ${name}`)
    if (/^on/i.test(local)) fail(`禁止事件脚本 ${name}`)
    if (!attributes[tag].includes(name) && !Object.hasOwn(defaults, name) && !['id', 'style', 'transform'].includes(name)) {
      fail(`不支持的属性或样式 ${name}`)
    }
    if (value.length > (['d', 'points'].includes(name) ? MAX_DATA : 8192)) fail(`${name} 属性超出预算`)
    attrs[name] = value
  }
  return attrs
}

/** 只读取给定的本地 SVG，返回清单输入对象，坐标和线宽已转换到画板空间。 */
export function importSvg(file) {
  const xml = readSvg(file)
  const parser = new SaxesParser({ xmlns: true })
  const stack = [], ids = new Set(), unnamed = []
  const state = { commands: 0 }
  let doc, count = 0, attrCount = 0, namespace
  parser.on('xmldecl', ({ encoding }) => {
    if (encoding && !/^utf-8$/i.test(encoding)) fail('只支持 UTF-8')
  })
  parser.on('doctype', () => fail('禁止 DTD / DOCTYPE'))
  parser.on('processinginstruction', ({ target }) => fail(`禁止处理指令 ${target}`))
  parser.on('opentagstart', () => { attrCount = 0 })
  parser.on('attribute', () => { if (++attrCount > 64) fail('元素属性数量超出预算') })
  parser.on('opentag', element => {
    const { local: tag, uri, attributes: values } = element
    const parent = stack.at(-1)
    try {
      if (++count > 20_000 || (tag === 'g' && stack.length > 32)) fail('元素数量或组深度超出预算')
      if (!parent) namespace = uri
      if (uri !== namespace || (uri && uri !== SVG)) fail('不支持的命名空间')
      if (tag === 'script') fail('禁止脚本')
      if (['image', 'use', 'a'].includes(tag)) fail('禁止外部资源或引用')
      if (!parent && tag !== 'svg') fail('根元素必须是 svg')
      if (!Object.hasOwn(attributes, tag) || (parent && tag === 'svg')) fail('不支持的元素')
      if (parent && !parent.node?.children && !['title', 'desc'].includes(tag)) fail('图形内不支持嵌套元素')
      if (parent?.metadata) fail('标题或描述仅支持纯文本')
      const attrs = checkAttributes(tag, values)
      const id = attrs.id
      if (id !== undefined) {
        if (!id || id.length > 256 || /[\s\x00-\x1f\x7f-\x9f]/.test(id) || ids.has(id)) fail('id 重复、过长或包含空白或控制字符')
        ids.add(id)
      }
      if (tag === 'title' || tag === 'desc') {
        if (Object.keys(attrs).some(key => key !== 'id')) fail('标题或描述只允许 id')
        stack.push({ metadata: true })
        return
      }
      const styles = style(parent?.styles ?? defaults, attrs)
      let node, matrix
      if (tag === 'svg') {
        const view = viewport(attrs)
        matrix = view.matrix
        node = { name: view.board.name, children: [] }
        doc = { version: 1, board: view.board, layers: [node] }
      } else {
        matrix = transform(parent.matrix, attrs.transform)
        node = tag === 'g' ? { type: 'group', children: [] } : shape(tag, attrs, matrix, styles, state)
        parent.node.children.push(node)
      }
      if (id) node.id = id
      else unnamed.push(node)
      stack.push({ node, styles, matrix })
    } catch (error) {
      const id = values.id?.value.slice(0, 64)
      fail(`<${element.name}${id ? ` id=${JSON.stringify(id)}` : ''}> ${error.message}`)
    }
  })
  parser.on('closetag', () => {
    // SVG 按绘制顺序存放，清单按面板从上到下存放。
    stack.pop().node?.children?.reverse()
  })
  const text = value => {
    if (value.trim() && !stack.at(-1)?.metadata) fail('仅 title 和 desc 允许文本')
  }
  parser.on('text', text)
  parser.on('cdata', text)
  try {
    parser.write(xml).close()
  } catch (error) {
    fail(`SVG 第 ${parser.line} 行第 ${parser.column} 列 ${error.message}`)
  }
  let serial = 0
  for (const node of unnamed) {
    do { node.id = `svg-${++serial}` } while (ids.has(node.id))
  }
  if (Buffer.byteLength(JSON.stringify(doc)) > MAX_BYTES) fail('SVG 展开后的清单超出 8 MiB 预算')
  return doc
}
