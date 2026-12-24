// 字形在字体坐标中只展开一次。画稿路径和字形共用绕数判断，保留孔洞。
const empty = () => ({ left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity })
function include(box, x, y) {
  box.left = Math.min(box.left, x)
  box.top = Math.min(box.top, y)
  box.right = Math.max(box.right, x)
  box.bottom = Math.max(box.bottom, y)
}
const intersects = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top
const contains = (b, x, y) => x >= b.left && x <= b.right && y >= b.top && y <= b.bottom

function outline(paths, steps, limit) {
  const box = empty(), edges = []
  let x, y, startX, startY
  function line(u, v, stroke = true) {
    if (u !== x || v !== y) {
      edges.push(x, y, u, v, +stroke)
      include(box, u, v)
      x = u
      y = v
    }
  }
  for (const path of paths) {
    let open = false
    for (const cmd of path) {
      if (edges.length / 5 >= limit) return null
      const op = cmd.command ?? cmd[0], args = cmd.args ?? cmd.slice(1)
      if (op === 'M' || op === 'moveTo') {
        if (open) line(startX, startY, false)
        x = startX = args[0]
        y = startY = args[1]
        include(box, x, y)
        open = true
      } else if (op === 'L' || op === 'lineTo') line(...args)
      else if (op === 'Z' || op === 'closePath') {
        line(startX, startY)
        open = false
      } else {
        const [a, b, c, d, e, f] = args, x0 = x, y0 = y
        for (let k = 1; k <= steps; k++) {
          const t = k / steps, s = 1 - t
          if (op === 'quadraticCurveTo') {
            line(s*s*x0 + 2*s*t*a + t*t*c, s*s*y0 + 2*s*t*b + t*t*d)
          } else {
            line(s**3*x0 + 3*s*s*t*a + 3*s*t*t*c + t**3*e, s**3*y0 + 3*s*s*t*b + 3*s*t*t*d + t**3*f)
          }
        }
      }
    }
    // PDF 填充会隐式闭合，开放路径的描边没有这条边。
    if (open) line(startX, startY, false)
  }
  return { ...box, edges }
}

function inside(shape, x, y, budget) {
  if (!contains(shape, x, y)) return false
  const { edges, radius = 0 } = shape
  if ((budget.edges -= edges.length / 5) < 0) return false
  let winding = 0
  for (let i = 0; i < edges.length; i += 5) {
    const a = edges[i], b = edges[i+1], c = edges[i+2], d = edges[i+3]
    if ((b > y) !== (d > y) && x < a + (c-a)*(y-b)/(d-b)) winding += d > b ? 1 : -1
    if (radius && edges[i+4]) {
      const dx = c-a, dy = d-b, t = ((x-a)*dx + (y-b)*dy) / (dx*dx + dy*dy)
      if (t >= 0 && t <= 1 && (x-a-t*dx)**2 + (y-b-t*dy)**2 <= radius**2) return true
    }
  }
  return shape.fill !== false && (shape.evenodd ? winding % 2 !== 0 : winding !== 0)
}

function boardBox({ x = 0, y = 0, width, height }) {
  return { left: x, top: y, right: x + width, bottom: y + height }
}

function fits(box, board) {
  return box.left >= board.left - .01 && box.top >= board.top - .01 &&
    box.right <= board.right + .01 && box.bottom <= board.bottom + .01
}

function nearest(boards, x, y) {
  let index = 0, best = Infinity
  for (const [i, b] of boards.entries()) {
    const distance = Math.max(0, b.left-x, x-b.right)**2 + Math.max(0, b.top-y, y-b.bottom)**2
    if (distance < best) { best = distance; index = i }
  }
  return index
}

// 与印刷转曲共用基线方向。字体 y 向上，画板 y 向下。
function place(ink, x, y, a, b) {
  const box = empty()
  for (const u of [ink.left, ink.right]) for (const v of [ink.top, ink.bottom]) {
    include(box, x + a*u + b*v, y + b*u - a*v)
  }
  return { ...box, ink, x, y, a, b, area: (ink.right-ink.left)*(ink.bottom-ink.top)*(a*a+b*b) }
}

function rotatedBounds({ ink, x, y, a, b }) {
  const box = empty()
  for (let i = 0; i < ink.edges.length; i += 5) {
    const u = ink.edges[i], v = ink.edges[i+1]
    include(box, x + a*u + b*v, y + b*u - a*v)
  }
  return box
}

export function inkBounds(geometry) {
  if (!geometry || geometry.limited) return null
  return geometry.boxes.map(box => {
    const b = box.a && box.b ? rotatedBounds(box) : box
    return [b.left, b.top, b.right, b.bottom]
  })
}

export function textFailure(error, id, boardIndex) {
  const label = boardIndex == null ? '全局坐标' : `画板 ${boardIndex + 1}`
  const message = `${label} 的文字对象 ${id}，${error.message}`
  const code = /缺字|字形缺失/.test(error.message) ? 'missing-glyph'
    : /\.font|\.weight/.test(error.message) ? 'font-error' : 'text-layout'
  error.message = message
  error.issue = {severity:'error', code, id, boardIndex:boardIndex ?? null, message}
  return error
}

/** prepareFonts 内调用。独立于 Txt2 字形数组，避免改变原生文件和 PDF。 */
export function measureText(node, face, cache, budget, pages) {
  const boards = pages.map(boardBox), boardIndex = boards.length === 1 ? 0 : node.boardIndex
  const allowed = boardIndex === undefined ? boards : [boards[boardIndex]]
  const angle = (node.rotate % 360) * Math.PI / 180, scale = node.size / face.unitsPerEm
  const cos = Math.cos(angle), sin = Math.sin(angle), boxes = []
  let overflow, limited = false
  for (const [index, glyph] of node.glyphs.entries()) {
    if (!node.text[index].trim()) continue
    if (!cache.has(glyph.id)) {
      if (budget.remaining <= 0) { limited = true; continue }
      let shape
      try { shape = outline([face.getGlyph(glyph.id).path.commands], 8, budget.remaining) }
      catch { limited = true; cache.set(glyph.id, null); continue }
      budget.remaining = shape ? budget.remaining - shape.edges.length / 5 : 0
      cache.set(glyph.id, shape)
    }
    const ink = cache.get(glyph.id)
    if (!ink?.edges.length) { limited = true; continue }
    const box = place(ink, node.x + glyph.x*cos, node.y + glyph.x*sin, scale*cos, scale*sin)
    box.index = index
    boxes.push(box)
    if (overflow || allowed.some(b => fits(box, b))) continue
    if (node.rotate % 90) {
      const bounds = rotatedBounds(box)
      if (allowed.some(b => fits(bounds, b))) continue
    }
    const page = boardIndex ?? nearest(boards, box.x, box.y)
    overflow = { code: 'text-overflow', id: node.id, boardIndex: page, index,
      message: `${node.id}.text[${index}] 字形超出画板 ${page + 1}，请检查基线、字号和旋转角度` }
  }
  return { boxes, overflow, limited }
}

function vector(node, budget) {
  const shape = outline(node.subpaths ?? [node.commands], 16, budget.paths)
  if (!shape) { budget.paths = 0; return null }
  budget.paths -= shape.edges.length / 5
  const radius = node.stroke && !node.stroke.dash ? node.stroke.width / 2 : 0
  shape.left -= radius
  shape.right += radius
  shape.top -= radius
  shape.bottom += radius
  return Object.assign(shape, { radius, fill: !!(node.clip || node.fill), evenodd: node.fillRule === 'evenodd' })
}

function raster({ matrix: [a,b,c,d,x,y], img: { w,h,alpha,raw } }) {
  const box = empty()
  for (const u of [0,w]) for (const v of [0,h]) include(box, x + a*u - c*v, -y - b*u + d*v)
  box.opaque = (px, py) => {
    const det = a*d - b*c
    const col = Math.floor((d*(px-x) + c*(py+y)) / det), row = Math.floor((b*(px-x) + a*(py+y)) / det)
    return col >= 0 && row >= 0 && col < w && row < h && (!alpha || raw[3*w*h + row*w + col] >= 192)
  }
  return box
}

// 平衡包围盒树。叶子只保留少量对象，查询时另限访问次数以处理大量同位对象。
function tree(items) {
  const box = empty()
  for (const item of items) {
    include(box, item.left, item.top)
    include(box, item.right, item.bottom)
  }
  if (items.length <= 8) return { ...box, items }
  const horizontal = box.right - box.left > box.bottom - box.top
  items.sort(horizontal ? (a,b) => a.left-b.left : (a,b) => a.top-b.top)
  const mid = items.length >> 1
  return { ...box, first: tree(items.slice(0, mid)), last: tree(items.slice(mid)) }
}

function query(branch, target, budget, visit) {
  if (--budget.visits < 0 || !intersects(branch, target)) return
  if (branch.items) {
    for (const item of branch.items) {
      if (item.order >= target.order || !intersects(target, item)) continue
      if (--budget.visits < 0 || budget.edges < 0) return
      visit(item)
    }
  } else {
    query(branch.first, target, budget, visit)
    query(branch.last, target, budget, visit)
  }
}

// 在字形局部坐标均匀采样，按墨迹面积计比例，缓存常用字，忽略空格和字腔。
function samples(ink, budget) {
  if (!budget.samples.has(ink)) {
    const points = []
    for (let i = 0; i < 20; i++) for (let j = 0; j < 20; j++) {
      const x = ink.left + (ink.right-ink.left)*(i+.5)/20, y = ink.top + (ink.bottom-ink.top)*(j+.5)/20
      if (inside(ink, x, y, budget)) points.push(x, y)
    }
    budget.samples.set(ink, points)
  }
  return budget.samples.get(ink)
}

function hit(item, x, y, budget) {
  if (!contains(item, x, y)) return false
  if (item.opaque) return item.opaque(x, y)
  if (!item.ink) return inside(item, x, y, budget)
  const { a, b } = item, dx = x-item.x, dy = y-item.y, det = a*a + b*b
  return inside(item.ink, (a*dx+b*dy)/det, (b*dx-a*dy)/det, budget)
}

function coverage(target, other, boards, budget) {
  const [small, large] = other?.area < target.area ? [other, target] : [target, other]
  const points = samples(small.ink, budget)
  const clipped = new Map()
  let count = 0, boardIndex, mask, most = 0
  for (let i = 0; i < points.length; i += 2) {
    const u = points[i], v = points[i+1]
    const x = small.x + small.a*u + small.b*v, y = small.y + small.b*u - small.a*v
    if (budget.edges < 0 || --budget.points < 0) return null
    if (large && !hit(large, x, y, budget)) continue
    const clip = target.clips.find(m => !inside(m, x, y, budget))
    if (!other && !clip) continue
    if (other && (clip || other.clips.some(m => !inside(m, x, y, budget)))) continue
    const page = boards.findIndex(b => contains(b, x, y))
    if (page < 0) continue
    if (clip) {
      const n = (clipped.get(clip) ?? 0) + 1
      clipped.set(clip, n)
      if (n > most) { most = n; mask = clip.node; boardIndex = page }
    }
    boardIndex ??= page
    count++
  }
  if (!count || budget.edges < 0) return null
  return { ratio: count * 2 / points.length, boardIndex, mask }
}

/** 只返回预检提示。字体、缺字和排版限制由 expandText / prepareFonts 严格检查。 */
export function checkText(scene, font) {
  if (!font?.textGeometry?.size) return []
  const boards = (scene.boards ?? [scene.board]).map(boardBox)
  const budget = { paths: 500_000, visits: 6_000_000, edges: 40_000_000, points: 4_000_000, samples: new Map() }
  const issues = [], items = [], texts = [], seen = new Set()
  let incomplete, remaining = font.textGeometry.size
  function visit(nodes, clips) {
    for (const node of nodes) {
      // 清单从前向后排列。最后一段文字之后的背景不参与遮挡。
      if (!remaining) return
      if (node.visible === false || node.clip || node.opacity === 0) continue
      if (node.children) {
        if (!node.clipGroup) visit(node.children, clips)
        else {
          const mask = node.children[0], shape = vector(mask, budget)
          if (!shape) { incomplete ??= mask; continue }
          visit(node.children.slice(1), [...clips, { ...shape, node: mask }])
        }
      } else if (node.type === 'text') {
        remaining--
        const { boxes, overflow, limited } = font.textGeometry.get(node.id)
        if (limited) incomplete ??= node
        if (overflow && issues.length < 256) issues.push(overflow)
        else if (overflow) incomplete ??= node
        for (const box of boxes) {
          const item = { ...box, node, clips, order: items.length }
          items.push(item)
          texts.push(item)
        }
      } else if (node.type === 'raster' || ((node.fill || (node.stroke && !node.stroke.dash)) &&
          (node.opacity ?? 1) >= .75 && (node.blendMode ?? 'normal') === 'normal')) {
        const shape = node.type === 'raster' ? raster(node) : vector(node, budget)
        if (!shape) { incomplete ??= node; continue }
        items.push({ ...shape, node, clips, order: items.length })
      }
    }
  }
  visit(scene.layers, [])
  const root = tree(items)
  for (const text of texts) {
    const { node, index } = text
    function compare(other) {
      if (issues.length >= 256 || budget.points < 0) return
      if (other?.node === node && !(node.tracking < 0)) return
      const key = JSON.stringify([node.id, other?.node.id])
      if (seen.has(key)) return
      const result = coverage(text, other, boards, budget)
      if (!result || result.ratio < (!other ? .1 : other.ink ? .12 : .25)) return
      const { ratio, boardIndex, mask } = result, otherId = (mask ?? other.node).id
      const [code, detail] = !other ? ['text-clipped', `可能被蒙版 ${otherId} 裁切`]
        : other.ink ? ['text-overlap', `可能与 ${otherId}.text[${other.index}] 重叠`]
        : ['text-obscured', `可能被上方对象 ${otherId} 遮挡`]
      issues.push({ code, id: node.id, boardIndex, otherId, index, ratio,
        message: `画板 ${boardIndex + 1} 的 ${node.id}.text[${index}] ${detail}，请复核预览` })
      seen.add(key)
    }
    if (text.clips.length) compare(null)
    query(root, text, budget, compare)
    if (issues.length >= 256 || budget.visits < 0 || budget.edges < 0 || budget.points < 0) {
      incomplete ??= node
      break
    }
  }
  if (incomplete) issues.push({ code: 'text-check-limit', id: incomplete.id, boardIndex: incomplete.boardIndex ?? (boards.length === 1 ? 0 : null),
    message: `${incomplete.id} 附近的文字预检达到上限或缺少可用轮廓，部分内容未检查，请逐页复核` })
  return issues
}
