const shapes = new Set(['rect', 'ellipse', 'line', 'path'])
const groupFields = new Set(['type', 'id', 'name', 'visible', 'locked', 'transform', 'boardIndex'])

function checkId(id, at) {
  if (typeof id !== 'string' || !id.trim() || id.length > 256 || /[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]/u.test(id)) {
    throw new TypeError(`${at}.id 须为非空单行标识，最多 256 个码元`)
  }
}

function cells(length, step) {
  const ratio = length / step
  // 2.1 / 0.3 等整倍数可能向上偏一个浮点间隔，避免多出一列。
  return Math.max(1, Math.ceil(ratio - Number.EPSILON * ratio))
}

/** 只展开当前节点。外层 visit 继续处理单位、色板、变换和全篇预算。 */
export function expandPattern(node) {
  if (node?.type !== 'pattern') return node
  const { x, y, width, height, radius, stepX, stepY, tile, ...group } = node
  const { id } = group
  checkId(id, 'pattern')
  for (const key of Object.keys(group)) {
    if (!groupFields.has(key)) throw new TypeError(`${id}.${key} 图案未知字段`)
  }
  for (const key of ['x', 'y', 'width', 'height', 'stepX', 'stepY']) {
    const value = node[key]
    if (!Number.isFinite(value) || Math.abs(value) > 10_000_000 || (key !== 'x' && key !== 'y' && value <= 0)) {
      throw new TypeError(`${id}.${key} 须为有效 pt 数值，宽高和步距须为正数`)
    }
  }
  if (!Array.isArray(tile) || !tile.length) throw new TypeError(`${id}.tile 须为非空图形数组`)
  const cols = cells(width, stepX), rows = cells(height, stepY), count = cols * rows
  if (!Number.isSafeInteger(count) || count > 4096 || 2 + count * (1 + tile.length) > 20_000) {
    throw new RangeError(`${id} 图案超出预算，最多 4096 格、20000 个节点`)
  }

  const ids = new Set(), last = `${id}/r${rows - 1}c${cols - 1}`
  let commands = 0
  for (const [i, item] of tile.entries()) {
    const at = `${id}.tile[${i}]`
    if (!shapes.has(item?.type) || Object.hasOwn(item, 'children')) {
      throw new TypeError(`${at} 只接受无子节点的 rect、ellipse、line 或 path`)
    }
    checkId(item.id, at)
    if (ids.has(item.id)) throw new TypeError(`${at}.id 重复 ${item.id}`)
    ids.add(item.id)
    checkId(`${last}/${item.id}`, at)
    if (item.type === 'path') {
      if (!Array.isArray(item.commands)) throw new TypeError(`${at}.commands 须为数组`)
      commands += item.commands.length
    }
  }
  // 先检查复制量，避免单个超大路径、样式或无效附加数据被整批深拷贝。
  if (commands * count > 200_000 || JSON.stringify(tile).length * count > 8 * 1024 * 1024) {
    throw new RangeError(`${id}.tile 超出图案复制预算，请简化图形或增大步距`)
  }

  const mask = { type: 'rect', id: `${id}/mask`, x, y, width, height }
  if (radius !== undefined) mask.radius = structuredClone(radius)
  const children = [mask]
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const key = `${id}/r${row}c${col}`
      const objects = structuredClone(tile)
      for (const item of objects) item.id = `${key}/${item.id}`
      children.push({ type: 'group', id: key, children: objects,
        transform: { x: x + col * stepX, y: y + row * stepY } })
    }
  }
  return { ...structuredClone(group), type: 'group', clipGroup: true, children }
}
