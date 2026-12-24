const FONT = 'SourceHanSansCN-Regular'
const MAX_NODES = 20_000
const MAX_COMMANDS = 200_000
const MAX_TEXT = 100_000
const MAX_DEPTH = 32
const MAX_NUMBER = 10_000_000
const common = ['id', 'name', 'visible', 'locked']
const geometry = {
  group: ['children'],
  rect: ['x', 'y', 'width', 'height', 'radius'],
  ellipse: ['cx', 'cy', 'rx', 'ry'],
  line: ['x1', 'y1', 'x2', 'y2'],
  path: ['commands'],
  text: ['x', 'y', 'text', 'font', 'size', 'fill'],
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
  const r = node.radius === undefined ? 0 : number(node.radius, `${path}.radius`)
  if (r < 0 || 2 * r > Math.min(w, h)) fail(`${path}.radius`, '请使用 0 到短边一半之间的圆角半径')
  const right = x + w, bottom = y + h
  if (!r) return [['M', x, y], ['L', right, y], ['L', right, bottom], ['L', x, bottom], ['Z']]
  const d = (1 - K) * r
  const commands = [['M', x + r, y]]
  if (w > 2 * r) commands.push(['L', right - r, y])
  commands.push(['C', right - d, y, right, y + d, right, y + r])
  if (h > 2 * r) commands.push(['L', right, bottom - r])
  commands.push(['C', right, bottom - d, right - d, bottom, right - r, bottom])
  if (w > 2 * r) commands.push(['L', x + r, bottom])
  commands.push(['C', x + d, bottom, x, bottom - d, x, bottom - r])
  if (h > 2 * r) commands.push(['L', x, y + r])
  commands.push(['C', x, y + d, x + d, y, x + r, y], ['Z'])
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
function curveOutside(p0, p1, p2, p3, low, high) {
  if (p1 >= low && p1 <= high && p2 >= low && p2 <= high) return false
  const a = p3 - 3 * p2 + 3 * p1 - p0, b = p2 - 2 * p1 + p0, c = p1 - p0
  const delta = b * b - a * c
  if (delta <= 0) return false
  const q = -b - Math.sign(b || 1) * Math.sqrt(delta)
  const roots = a === 0 ? [c / q] : [q / a, c / q]
  for (const t of roots) {
    if (t > 0 && t < 1) {
      const value = ((a * t + 3 * b) * t + 3 * c) * t + p0
      if (value < low || value > high) return true
    }
  }
  return false
}

function outside(commands, board, stroke) {
  const low = (stroke?.width ?? 0) / 2 - 1e-8
  const right = board.width - low, bottom = board.height - low
  let x, y
  for (const cmd of commands) {
    if (cmd[0] === 'Z') break
    const endX = cmd.at(-2), endY = cmd.at(-1)
    if (endX < low || endX > right || endY < low || endY > bottom) return true
    if (cmd[0] === 'C' && (curveOutside(x, cmd[1], cmd[3], endX, low, right) ||
        curveOutside(y, cmd[2], cmd[4], endY, low, bottom))) return true
    x = endX
    y = endY
  }
  return false
}

function shape(node, path, t, state) {
  const fill = node.fill == null ? null : color(node.fill, `${path}.fill`)
  let stroke = null
  if (node.stroke !== undefined) {
    fields(node.stroke, `${path}.stroke`, ['color', 'width'])
    const width = positive(node.stroke.width, `${path}.stroke.width`)
    stroke = { color: color(node.stroke.color, `${path}.stroke.color`),
      width: positive(width * t.scale, `${path}.stroke.width`) }
  }
  const local = localCommands(node, path)
  const at = node.type === 'path' ? `${path}.commands` : path
  list(local, at, MAX_COMMANDS - state.commands)
  state.commands += local.length
  const commands = bake(local, at, t, node.type === 'path')
  if (!fill && !stroke && commands.at(-1)[0] !== 'Z') fail(`${path}.stroke`, '无填充开放路径请指定描边颜色和宽度')
  if (outside(commands, state.board, stroke)) state.warnings.push(`${path} (${node.id}) 路径或描边可能超出画板，请检查位置及线宽`)
  return { type: 'path', commands, fill, stroke }
}

function textItem(node, path, t, state) {
  const { font = FONT, fill = '#000000' } = node
  if (font !== FONT) fail(`${path}.font`, `仅支持 ${FONT}`)
  const text = singleLine(node.text, `${path}.text`, 4096)
  state.text += text.length
  if (state.text > MAX_TEXT) fail(`${path}.text`, `文字超出预算，请将全文缩减到 ${MAX_TEXT} 个 UTF-16 码元以内`)
  const [x, y] = point(t, number(node.x, `${path}.x`), number(node.y, `${path}.y`))
  const size = positive(node.size, `${path}.size`)
  return { type: 'text', x: number(x, `${path}.x`), y: number(y, `${path}.y`), text, font,
    size: positive(size * t.scale, `${path}.size`), rotate: t.rotate, fill: color(fill, `${path}.fill`) }
}

/** 校验 v1 JSON，保留面板次序，将局部几何烘焙到画板左上角坐标系。 */
export function normalize(input) {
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

  function visit(node, path, parent, depth) {
    const layer = depth === 0
    const type = layer ? 'layer' : node?.type
    if (layer) fields(node, path, [...common, 'children'])
    else {
      if (typeof type !== 'string' || !Object.hasOwn(geometry, type)) {
        record(node, path)
        fail(`${path}.type`, `请选择 ${Object.keys(geometry).join('、')}`)
      }
      const paint = type === 'text' || type === 'group' ? [] : ['fill', 'stroke']
      fields(node, path, [...common, 'type', 'transform', ...geometry[type], ...paint])
    }
    const id = singleLine(node.id, `${path}.id`)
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
      const children = Array.from(node.children, (child, i) => visit(child, `${path}.children[${i}]`, t, depth + 1))
      return layer ? { ...base, children } : { type, ...base, children }
    }
    const item = type === 'text' ? textItem(node, path, t, state) : shape(node, path, t, state)
    return { ...base, ...item }
  }

  const layers = Array.from(input.layers, (layer, i) => visit(layer, `$.layers[${i}]`, identity, 0))
  return { board, layers, warnings: state.warnings }
}
