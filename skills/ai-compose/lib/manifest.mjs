import polygonClipping from 'polygon-clipping'
import {knownFont} from './typography.mjs'
import {textFailure} from './text-check.mjs'

const FONT = 'SourceHanSansCN-Regular'
const MAX_NODES = 20_000
const MAX_COMMANDS = 200_000
const MAX_TEXT = 100_000
const MAX_DEPTH = 32
const MAX_NUMBER = 10_000_000
const common = ['id', 'name', 'visible', 'locked']
const geometry = {
  group: ['children', 'clipGroup'],
  rect: ['x', 'y', 'width', 'height', 'radius'],
  ellipse: ['cx', 'cy', 'rx', 'ry'],
  line: ['x1', 'y1', 'x2', 'y2'],
  path: ['commands'],
  compound: ['subpaths'],
  boolean: ['operation', 'operands'],
  text: ['x', 'y', 'text', 'font', 'size', 'fill','tracking'],
}

function fail(path, hint) {
  throw new TypeError(`${path}：${hint}`)
}

function record(value, path) {
  if (!value || typeof value !== 'object' || ![Object.prototype, null].includes(Object.getPrototypeOf(value))) {
    fail(path, '请提供 JSON 对象')
  }
}

function fields(value, path, allowed) {
  record(value, path)
  for (const key of Object.keys(value)) {
    if (!allowed.includes(key)) fail(`${path}.${key}`, '未知字段，请删除或检查拼写')
  }
}

function list(value, path, max) {
  if (!Array.isArray(value)) fail(path, '请提供数组')
  if (value.length > max) fail(path, `超出预算，请将数组缩减到 ${max} 项以内`)
}

function singleLine(value, path, max = 256) {
  if (typeof value !== 'string' || value.length > max || !value.trim() ||
      /[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]/u.test(value)) {
    fail(path, `请使用非空单行字符串，最多 ${max} 个 UTF-16 码元，去除控制字符和孤立代理项`)
  }
  return value
}

function flag(value, path, fallback) {
  if (value === undefined) return fallback
  if (typeof value !== 'boolean') fail(path, '请使用 true 或 false')
  return value
}

function number(value, path) {
  if (!Number.isFinite(value) || Math.abs(value) > MAX_NUMBER) {
    fail(path, `请使用绝对值不超过 ${MAX_NUMBER} 的有限数值，检查坐标及累积变换`)
  }
  return value
}

function positive(value, path, max = MAX_NUMBER) {
  if (!Number.isFinite(value) || value <= 0 || value > max) fail(path, `请使用不超过 ${max} 的有限正数`)
  return value
}

function color(value, path) {
  if (typeof value !== 'string' || !/^#[0-9a-f]{6}$/i.test(value)) fail(path, '请使用 #RRGGBB 纯色')
  return value.toUpperCase()
}

function choice(value, path, options) {
  if (!options.includes(value)) fail(path, `请选择 ${options.join('、')}`)
  return value
}

function fraction(value, path) {
  if (!Number.isFinite(value) || value < 0 || value > 1) fail(path, '请使用 0 到 1 之间的数值')
  return value
}

// 屏幕坐标下复数 a + bi 表示顺时针旋转及等比缩放。
const identity = { a: 1, b: 0, x: 0, y: 0, scale: 1, rotate: 0 }

function point(t, x, y) {
  return [t.a * x - t.b * y + t.x, t.b * x + t.a * y + t.y]
}

function compose(parent, value, path) {
  if (value === undefined) return parent
  fields(value, path, ['x', 'y', 'rotate', 'scale', 'origin'])
  const { x = 0, y = 0, rotate = 0, scale = 1, origin = [0, 0] } = value
  if (!Array.isArray(origin) || origin.length !== 2) fail(`${path}.origin`, '请使用 [x, y]')
  const ox = number(origin[0], `${path}.origin[0]`)
  const oy = number(origin[1], `${path}.origin[1]`)
  const [px, py] = point(parent, ox + number(x, `${path}.x`), oy + number(y, `${path}.y`))
  const angle = parent.rotate + number(rotate, `${path}.rotate`)
  const factor = positive(parent.scale * positive(scale, `${path}.scale`), `${path}.scale`)
  const radians = (angle % 360) * Math.PI / 180
  // 直角旋转保持整数轴精确，避免边界噪声。
  const cos = Math.cos(radians), sin = Math.sin(radians)
  const a = factor * (angle % 90 === 0 ? Math.round(cos) : cos)
  const b = factor * (angle % 90 === 0 ? Math.round(sin) : sin)
  return { a, b, rotate: angle, scale: factor, x: px - a * ox + b * oy, y: py - b * ox - a * oy }
}

const K = 4 * (Math.SQRT2 - 1) / 3

function rectangle(node, path) {
  const x = number(node.x, `${path}.x`), y = number(node.y, `${path}.y`)
  const w = positive(node.width, `${path}.width`), h = positive(node.height, `${path}.height`)
  const { radius = 0 } = node
  const radii = Array.isArray(radius) ? radius : Array(4).fill(radius)
  if (radii.length !== 4) fail(`${path}.radius`, '请按左上、右上、右下、左下提供四个半径')
  const [a, b, c, d] = Array.from(radii, (r, i) => number(r, `${path}.radius[${i}]`))
  if (Math.min(a, b, c, d) < 0 || a+b > w || c+d > w || b+c > h || d+a > h) {
    fail(`${path}.radius`, '半径须非负，相邻两角半径和不得超过对应边长')
  }
  const right = x + w, bottom = y + h
  const k = 1 - K
  const commands = [['M', x + a, y]]
  if (w > a + b) commands.push(['L', right - b, y])
  if (b) commands.push(['C', right - k*b, y, right, y + k*b, right, y + b])
  if (h > b + c) commands.push(['L', right, bottom - c])
  if (c) commands.push(['C', right, bottom - k*c, right - k*c, bottom, right - c, bottom])
  if (w > c + d) commands.push(['L', x + d, bottom])
  if (d) commands.push(['C', x + k*d, bottom, x, bottom - k*d, x, bottom - d])
  if (a && h > d + a) commands.push(['L', x, y + a])
  if (a) commands.push(['C', x, y + k*a, x + k*a, y, x + a, y])
  commands.push(['Z'])
  return commands
}

function ellipse(node, path) {
  const x = number(node.cx, `${path}.cx`), y = number(node.cy, `${path}.cy`)
  const rx = positive(node.rx, `${path}.rx`), ry = positive(node.ry, `${path}.ry`)
  const dx = K * rx, dy = K * ry
  return [
    ['M', x + rx, y],
    ['C', x + rx, y + dy, x + dx, y + ry, x, y + ry],
    ['C', x - dx, y + ry, x - rx, y + dy, x - rx, y],
    ['C', x - rx, y - dy, x - dx, y - ry, x, y - ry],
    ['C', x + dx, y - ry, x + rx, y - dy, x + rx, y], ['Z'],
  ]
}

function localCommands(node, path) {
  switch (node.type) {
    case 'rect': return rectangle(node, path)
    case 'ellipse': return ellipse(node, path)
    case 'line': return [
      ['M', number(node.x1, `${path}.x1`), number(node.y1, `${path}.y1`)],
      ['L', number(node.x2, `${path}.x2`), number(node.y2, `${path}.y2`)],
    ]
    case 'path': return node.commands
  }
}

function bake(commands, path, t, explicit) {
  if (commands.length < 2) fail(path, '请以 M 起笔并至少绘制一段 L 或 C')
  const result = []
  let moved = false
  for (const [i, cmd] of commands.entries()) {
    const at = explicit ? `${path}[${i}]` : path
    if (!Array.isArray(cmd)) fail(at, '请提供指令数组')
    const op = cmd[0]
    const segment = op === 'L' || op === 'C' || (op === 'Z' && i === commands.length - 1)
    if (i === 0 ? op !== 'M' : !segment) {
      fail(at, '仅支持一条路径，请使用首个 M、后续 L 或 C 和可选的末尾 Z')
    }
    const arity = op === 'Z' ? 0 : op === 'C' ? 6 : 2
    if (cmd.length !== arity + 1) fail(at, `${op} 需要 ${arity} 个坐标值`)
    const out = [op]
    for (let j = 1; j < cmd.length; j += 2) {
      const xPath = explicit ? `${at}[${j}]` : `${at}.transform`
      const yPath = explicit ? `${at}[${j + 1}]` : `${at}.transform`
      const [x, y] = point(t, number(cmd[j], xPath), number(cmd[j + 1], yPath))
      out.push(number(x, xPath), number(y, yPath))
      if (i && (x !== result[0][1] || y !== result[0][2])) moved = true
    }
    result.push(out)
  }
  if (!moved) fail(path, '路径退化为一点，请设置不同的端点或曲线手柄')
  return result
}

// 求一维三次贝塞尔的内部极值。手柄越界时曲线本身仍可能完全在画板内。
function curveExtrema(p0, p1, p2, p3, extend) {
  if (p1 >= Math.min(p0,p3) && p1 <= Math.max(p0,p3) && p2 >= Math.min(p0,p3) && p2 <= Math.max(p0,p3)) return
  const a = p3 - 3 * p2 + 3 * p1 - p0, b = p2 - 2 * p1 + p0, c = p1 - p0
  const delta = b * b - a * c
  if (delta <= 0) return
  const q = -b - Math.sign(b || 1) * Math.sqrt(delta)
  const roots = a === 0 ? [c / q] : [q / a, c / q]
  for (const t of roots) {
    if (t > 0 && t < 1) {
      const value = ((a * t + 3 * b) * t + 3 * c) * t + p0
      extend(value)
    }
  }
}

export function pathBounds(commands, stroke) {
  let left=Infinity, top=Infinity, right=-Infinity, bottom=-Infinity
  const extendX=v=>{left=Math.min(left,v);right=Math.max(right,v)}
  const extendY=v=>{top=Math.min(top,v);bottom=Math.max(bottom,v)}
  let x, y
  for (const cmd of commands) {
    if (cmd[0] === 'Z') break
    const endX = cmd.at(-2), endY = cmd.at(-1)
    extendX(endX);extendY(endY)
    if (cmd[0] === 'C') {
      curveExtrema(x, cmd[1], cmd[3], endX, extendX)
      curveExtrema(y, cmd[2], cmd[4], endY, extendY)
    }
    x = endX
    y = endY
  }
  const pad=(stroke?.width??0)/2
  return [left-pad,top-pad,right+pad,bottom+pad]
}

function outside(commands, board, stroke) {
  const [x,y,r,b]=pathBounds(commands,stroke)
  return x < -1e-8 || y < -1e-8 || r > board.width+1e-8 || b > board.height+1e-8
}

function singlePath(node, path, t, state) {
  const local = localCommands(node, path)
  const at = node.type === 'path' ? `${path}.commands` : path
  list(local, at, MAX_COMMANDS - state.commands)
  state.commands += local.length
  return bake(local, at, t, node.type === 'path')
}

function contour(value, path, t, state) {
  let commands
  if (Array.isArray(value)) {
    list(value, path, MAX_COMMANDS - state.commands)
    state.commands += value.length
    commands = bake(value, path, t, true)
  } else {
    record(value, path)
    const type = choice(value.type, `${path}.type`, ['rect', 'ellipse', 'path'])
    fields(value, path, ['type', 'transform', ...geometry[type]])
    commands = singlePath(value, path, compose(t, value.transform, `${path}.transform`), state)
  }
  if (commands.at(-1)[0] !== 'Z') fail(path, '子路径须以 Z 闭合')
  return commands
}

const halfway = ([x,y], [u,v]) => [(x+u)/2, (y+v)/2]

// 在画板坐标下细分。控制点到有限弦段的距离也能识别共线回折的曲线。
function flatEnough([x,y], [u,v], [px,py]) {
  const dx = u-x, dy = v-y, len2 = dx*dx + dy*dy
  const t = len2 ? Math.max(0, Math.min(1, ((px-x)*dx + (py-y)*dy) / len2)) : 0
  return Math.hypot(px-x-t*dx, py-y-t*dy) <= .01
}

function booleanPaths(node, path, t, state) {
  const op = choice(node.operation, `${path}.operation`, ['union', 'intersection', 'difference', 'xor'])
  const at = `${path}.operands`
  list(node.operands, at, 64)
  if (node.operands.length < 2) fail(at, '布尔运算至少需要两个闭合轮廓')
  let count = 0, curved = false
  const polygons = Array.from(node.operands, (value, i) => {
    const key = `${at}[${i}]`, ring = []
    function add(p) {
      if (++count > 2048) fail(key, '一次布尔运算展开后最多使用 2048 个顶点，请简化轮廓')
      ring.push(p)
    }
    function split(a, b, c, d, depth) {
      if (flatEnough(a, d, b) && flatEnough(a, d, c)) return add(d)
      if (!depth) fail(key, '曲线细分超限，请简化轮廓')
      const ab = halfway(a,b), bc = halfway(b,c), cd = halfway(c,d)
      const left = halfway(ab,bc), right = halfway(bc,cd), mid = halfway(left,right)
      split(a, ab, left, mid, depth-1)
      split(mid, right, cd, d, depth-1)
    }
    for (const cmd of contour(value, key, t, state)) {
      if (cmd[0] === 'C') {
        curved = true
        split(ring.at(-1), cmd.slice(1,3), cmd.slice(3,5), cmd.slice(5), 20)
      } else if (cmd[0] !== 'Z') add(cmd.slice(1))
    }
    if (ring.length < 3) fail(key, '请使用至少三个顶点的闭合轮廓')
    return [ring]
  })
  let result
  try {
    result = polygonClipping[op](...polygons)
  } catch (error) {
    fail(at, `布尔运算失败，请简化轮廓。${error.message}`)
  }
  if (!result.length) fail(at, `${op} 结果为空，请检查相切、相离或完全覆盖的轮廓`)
  if (curved) state.warnings.push(`${path} (${node.id}) 布尔运算已将曲线按 0.01 pt 弦差阈值细分为直线`)
  // 外环与内环方向相反，展平到同一复合路径时保留绕向。
  return result.flat().map(ring => {
    state.commands += ring.length
    if (state.commands > MAX_COMMANDS) fail(at, '布尔结果超出指令预算，请简化轮廓')
    const ops = ring.slice(0,-1).map(([x,y], i) => [i ? 'L' : 'M', number(x, at), number(y, at)])
    return [...ops, ['Z']]
  })
}

function fillPaint(value, path, t) {
  if (value == null) return null
  if (typeof value === 'string') return color(value, path)
  record(value, path)
  const type = choice(value.type, `${path}.type`, ['linear', 'radial'])
  fields(value, path, ['type', 'stops', ...(type === 'linear' ? ['from','to'] : ['center','radius'])])
  list(value.stops, `${path}.stops`, 64)
  if (value.stops.length < 2) fail(`${path}.stops`, '至少需要两个色标')
  const stops = Array.from(value.stops, (stop, i) => {
    const at = `${path}.stops[${i}]`
    fields(stop, at, ['offset','color'])
    const offset = fraction(stop.offset, `${at}.offset`)
    if ((!i && offset !== 0) || (i && offset <= value.stops[i-1].offset) ||
        (i === value.stops.length-1 && offset !== 1)) fail(`${at}.offset`, '色标须从 0 严格递增至 1')
    return { offset, color: color(stop.color, `${at}.color`) }
  })
  function anchor(key) {
    const p = value[key], at = `${path}.${key}`
    if (!Array.isArray(p) || p.length !== 2) fail(at, '请使用 [x, y]')
    return point(t, number(p[0], `${at}[0]`), number(p[1], `${at}[1]`)).map(n => number(n, at))
  }
  if (type === 'linear') {
    const from = anchor('from'), to = anchor('to')
    if (from[0] === to[0] && from[1] === to[1]) fail(`${path}.to`, '渐变起点与终点须不同')
    return { type, from, to, stops }
  }
  const radius = positive(value.radius, `${path}.radius`)
  return { type, center: anchor('center'), radius: positive(radius * t.scale, `${path}.radius`), stops }
}

function strokePaint(value, path, scale) {
  if (value === undefined) return null
  fields(value, path, ['color', 'width', 'cap', 'join', 'dash', 'dashOffset'])
  const width = positive(value.width, `${path}.width`)
  const stroke = { color: color(value.color, `${path}.color`), width: positive(width * scale, `${path}.width`) }
  if (value.cap !== undefined) stroke.cap = choice(value.cap, `${path}.cap`, ['butt','round','square'])
  if (value.join !== undefined) stroke.join = choice(value.join, `${path}.join`, ['miter','round','bevel'])
  if (value.dash !== undefined) {
    list(value.dash, `${path}.dash`, 6)
    stroke.dash = Array.from(value.dash, (v, i) => {
      const at = `${path}.dash[${i}]`
      if (number(v, at) < 0) fail(at, '虚线长度须非负')
      return number(v * scale, at)
    })
    if (!stroke.dash.some(n => n > 0)) fail(`${path}.dash`, '请至少设置一段正长度')
  }
  if (value.dashOffset !== undefined) {
    const at = `${path}.dashOffset`
    if (!stroke.dash || number(value.dashOffset, at) < 0) fail(at, '须同时设置 dash，偏移量须非负')
    stroke.dashOffset = number(value.dashOffset * scale, at)
  }
  return stroke
}

function shape(node, path, t, state) {
  const fill = fillPaint(node.fill, `${path}.fill`, t)
  const stroke = strokePaint(node.stroke, `${path}.stroke`, t.scale)
  let paths
  if (node.type === 'compound') {
    list(node.subpaths, `${path}.subpaths`, MAX_NODES)
    if (node.subpaths.length < 2) fail(`${path}.subpaths`, '复合路径至少需要两个闭合轮廓')
    paths = Array.from(node.subpaths, (p, i) => contour(p, `${path}.subpaths[${i}]`, t, state))
  } else if (node.type === 'boolean') paths = booleanPaths(node, path, t, state)
  else paths = [singlePath(node, path, t, state)]
  const commands = paths[0]
  if (!fill && !stroke && commands.at(-1)[0] !== 'Z') fail(`${path}.stroke`, '无填充开放路径请指定描边颜色和宽度')
  if (paths.some(p => outside(p, state.board, stroke))) state.warnings.push(`${path} (${node.id}) 路径或描边可能超出画板，请检查位置及线宽`)
  const item = { type: 'path', commands, fill, stroke }
  if (paths.length > 1) item.subpaths = paths
  if (node.fillRule !== undefined) item.fillRule = choice(node.fillRule, `${path}.fillRule`, ['nonzero','evenodd'])
  if (node.blendMode !== undefined) {
    if (!fill && !stroke) fail(`${path}.blendMode`, '混合模式需要可见的绘制属性')
    item.blendMode = choice(node.blendMode, `${path}.blendMode`, ['normal','multiply','screen','darken','lighten'])
  }
  if (node.opacity !== undefined) {
    if (!fill && !stroke) fail(`${path}.opacity`, '不透明度须作用于有填充或描边的路径')
    item.opacity = fraction(node.opacity, `${path}.opacity`)
  }
  return item
}

function textItem(node, path, t, state) {
  const { font = FONT, fill = '#000000' } = node
  if (font !== FONT && !knownFont(font)) fail(`${path}.font`, `${node.id} 字体未配置，请指定 ${FONT} 或通过 AI_FONTS 加载 ${font}`)
  if (node.tracking !== undefined && (!Number.isInteger(node.tracking)||node.tracking < -1000||node.tracking>10000)) fail(`${path}.tracking`,'请指定 −1000 到 10000 的整数')
  const text = singleLine(node.text, `${path}.text`, 4096)
  state.text += text.length
  if (state.text > MAX_TEXT) fail(`${path}.text`, `文字超出预算，请将全文缩减到 ${MAX_TEXT} 个 UTF-16 码元以内`)
  const [x, y] = point(t, number(node.x, `${path}.x`), number(node.y, `${path}.y`))
  const size = positive(node.size, `${path}.size`)
  return { type: 'text', x: number(x, `${path}.x`), y: number(y, `${path}.y`), text, font,
    ...(node.tracking===undefined?{}:{tracking:node.tracking}),
    size: positive(size * t.scale, `${path}.size`), rotate: t.rotate, fill: color(fill, `${path}.fill`) }
}

/** 校验 v1 JSON，保留面板次序，将局部几何烘焙到画板左上角坐标系。 */
export function normalize(input,owner) {
  fields(input, '$', ['version', 'board', 'layers'])
  if (input.version !== 1) fail('$.version', '请使用清单版本 1（数字）')
  fields(input.board, '$.board', ['name', 'width', 'height'])
  const board = { name: singleLine(input.board.name, '$.board.name'),
    width: positive(input.board.width, '$.board.width', 16383),
    height: positive(input.board.height, '$.board.height', 16383) }
  list(input.layers, '$.layers', 1024)
  if (!input.layers.length) fail('$.layers', '请至少提供一个图层')
  const ids = new Map()
  const state = { board, commands: 0, text: 0, warnings: [] }

  function visit(node, path, parent, depth, boardIndex) {
    const layer = depth === 0
    const type = layer ? 'layer' : node?.type
    if (layer) fields(node, path, [...common, 'children'])
    else {
      if (typeof type !== 'string' || !Object.hasOwn(geometry, type)) {
        record(node, path)
        fail(`${path}.type`, `请选择 ${Object.keys(geometry).join('、')}`)
      }
      const paint = type === 'text' || type === 'group' ? [] : ['fill', 'stroke', 'fillRule', 'opacity', 'blendMode']
      fields(node, path, [...common, 'type', 'transform', ...geometry[type], ...paint])
    }
    const id = singleLine(node.id, `${path}.id`)
    if(depth===1 && typeof owner==='function')boardIndex=owner(id)
    if (ids.has(id)) fail(`${path}.id`, `标识 ${id} 与 ${ids.get(id)}.id 重复，请设置全局唯一标识`)
    if (ids.size >= MAX_NODES) fail(path, `超出预算，请将图层和对象总数缩减到 ${MAX_NODES} 以内`)
    ids.set(id, path)
    const name = !layer && node.name === undefined ? id : singleLine(node.name, `${path}.name`)
    const base = { id, name, visible: flag(node.visible, `${path}.visible`, true),
      locked: flag(node.locked, `${path}.locked`, false) }
    const t = compose(parent, node.transform, `${path}.transform`)
    if (layer || type === 'group') {
      if (depth > MAX_DEPTH) fail(path, `请将嵌套组缩减到 ${MAX_DEPTH} 层以内`)
      list(node.children, `${path}.children`, MAX_NODES - ids.size)
      const children = Array.from(node.children, (child, i) => visit(child, `${path}.children[${i}]`, t, depth + 1, boardIndex))
      if (!layer && flag(node.clipGroup, `${path}.clipGroup`, false)) {
        if (children.length < 2) fail(`${path}.children`, '剪切组须有首项蒙版和至少一个内容对象')
        const mask = children[0]
        if (mask.type !== 'path' || mask.commands.at(-1)[0] !== 'Z' || mask.fill || mask.stroke || !mask.visible) {
          fail(`${path}.children[0]`, '剪切蒙版须为可见、闭合且无填充描边的路径')
        }
        mask.clip = true
        return { type, ...base, clipGroup: true, children }
      }
      return layer ? { ...base, children } : { type, ...base, children }
    }
    if(type!=='text')return {...base,...shape(node,path,t,state)}
    try { return {...base,...textItem(node,path,t,state)} }
    catch(error){throw owner?textFailure(error,id,boardIndex):error}
  }

  const layers = Array.from(input.layers, (layer, i) => visit(layer, `$.layers[${i}]`, identity, 0))
  return { board, layers, warnings: state.warnings }
}
