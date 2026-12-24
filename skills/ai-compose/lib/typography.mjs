import { statSync } from 'node:fs'
import { delimiter, resolve } from 'node:path'
import {
  PDFName, beginText, endText, setCharacterSpacing, setFillingRgbColor, setFontAndSize,
  setTextMatrix, showText,
} from 'pdf-lib'
import { FONT, checkFont, defaultFontPath, embedSubset, fontMetrics, openFont, readFontFace, sha } from './resources.mjs'
import { measureText, textFailure } from './text-check.mjs'

const extras = () => [...new Set((process.env.AI_FONTS || '').split(delimiter).filter(Boolean)
  .map(path => resolve(path)))].filter(path => path !== resolve(defaultFontPath()))
const family = face => face.name.records.preferredFamily?.en || face.familyName
const weight = face => face['OS/2'].usWeightClass

function inspectFont(path, primary) {
  let font
  try {
    font = openFont(path)
    checkFont(font, primary ? FONT : undefined)
    if (!primary && font.info.name === FONT) throw new Error(`${FONT} 请只用 AI_FONT 配置`)
    return { path, font }
  } catch (cause) {
    return { path, font, error: cause.message }
  }
}

function additionalFonts(paths) {
  const rows = paths.map(path => inspectFont(path, false))
  const seen = new Map()
  for (const row of rows) {
    if (row.error) continue
    const { name } = row.font.info
    if (seen.has(name)) row.error = seen.get(name).error = `AI_FONTS 中的 PostScript 名 ${name} 重复`
    else seen.set(name, row)
  }
  return rows
}

/** 只枚举显式配置的文件。错误条目仍保留位置和能读取的授权标志。 */
export function fonts() {
  return [inspectFont(resolve(defaultFontPath()), true), ...additionalFonts(extras())].map(({ path, font, error }) => {
    const row = { path, available: !error, postScriptName: font?.info.name, ...font?.info }
    if (error) return { ...row, error }
    const { face } = font
    let bmp = 0, han = 0, ascii = 0
    for (const code of face.characterSet) {
      if (code > 0xffff || !face.hasGlyphForCodePoint(code)) continue
      bmp++
      if (code >= 32 && code <= 126) ascii++
      if (code >= 0x4e00 && code <= 0x9fff) han++
    }
    return { ...row, family: family(face), weight: weight(face), format: face['CFF '] ? 'CFF1' : 'TrueType',
      coverage: { glyphs: face.numGlyphs, bmp, ascii, han } }
  })
}

// normalize 会逐节点询问。只缓存名称，实际写入始终重读字体与权限。
let known
export function knownFont(name) {
  if (name === FONT) return true
  const paths = extras()
  const signature = JSON.stringify(paths.map(path => {
    const stat = statSync(path, { throwIfNoEntry: false })
    return [path, stat?.size, stat?.mtimeMs, stat?.ctimeMs]
  }))
  if (known?.signature !== signature) {
    const names = additionalFonts(paths).filter(row => !row.error).map(row => row.font.info.name)
    known = { signature, names: new Set(names) }
  }
  return known.names.has(name)
}

function registry() {
  let primary, others, fallback
  const additional = () => others ??= additionalFonts(extras())
  function lookup(name, at) {
    if (name === FONT) {
      try { return primary ??= readFontFace() }
      catch (cause) { throw new Error(`${at}.font 请用 AI_FONT 指定本地 ${FONT} OTF 文件，${cause.message}`, { cause }) }
    }
    const found = additional().find(row => row.font?.info.name === name && !row.error)
    if (found) return found.font
    const errors = additional().filter(row => row.error).map(row => `${row.path} ${row.error}`)
    throw new Error(`${at}.font 缺少 ${name}，请用 AI_FONTS 指定字体文件或使用 ${FONT}。${errors.join('，')}`)
  }
  return (name, at, target) => {
    const font = lookup(name, at)
    if (target === undefined || weight(font.face) === target) return font
    const candidates = additional().filter(row => !row.error).map(row => row.font)
    if (name !== FONT) {
      const regular = fallback ??= inspectFont(defaultFontPath(), true)
      if (!regular.error) candidates.push(regular.font)
    }
    const matches = candidates.filter(({ face }) => family(face) === family(font.face) &&
      face.italicAngle === font.face.italicAngle && weight(face) === target)
    if (matches.length !== 1) throw new Error(`${at}.weight ${name} 未匹配到唯一字重 ${target}，请配置 AI_FONTS 或直接指定字体名`)
    return matches[0]
  }
}

function checkTracking(value, at) {
  if (!Number.isInteger(value) || value < -1000 || value > 10000) {
    throw new TypeError(`${at}.tracking 须为 -1000 到 10000 之间的整数`)
  }
}

// fontkit 会把本轮排版状态写回 features，预检和每个 PDF 子集各用新对象。
const features = () => ({ kern: false, liga: false, clig: false })

function shape(face, text, size, tracking, at) {
  if (!text || /[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]/.test(text)) {
    throw new Error(`${at}.text 须为非空单行 BMP 文字`)
  }
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i)
    if (!face.hasGlyphForCodePoint(code)) {
      throw new Error(`${at}.text[${i}] ${face.postscriptName} 缺字 ${text[i]} (U+${code.toString(16).padStart(4, '0').toUpperCase()})`)
    }
  }
  const { glyphs, positions } = face.layout(text, features())
  if (glyphs.length !== text.length) throw new Error(`${at}.text 须一字一形，请检查合字或组合字符`)
  const scale = size / face.unitsPerEm, spacing = tracking * size / 1000
  let x = 0
  return glyphs.map((glyph, i) => {
    const pos = positions[i]
    if (!glyph.id || glyph.codePoints.length !== 1 || glyph.codePoints[0] !== text.charCodeAt(i) ||
        pos.xOffset || pos.yOffset || pos.yAdvance || pos.xAdvance !== glyph.advanceWidth) {
      throw new Error(`${at}.text[${i}] 字形缺失或无法按原字符和字宽逐字定位，请替换 ${text[i]}`)
    }
    const advance = pos.xAdvance * scale
    if (advance + spacing < 0) throw new Error(`${at}.tracking 使 ${text[i]} 的推进量为负`)
    const item = { id: glyph.id, x, advance }
    x += advance + spacing
    return item
  })
}

function length(value, at, positive = true) {
  if (!Number.isFinite(value) || Math.abs(value) > 10_000_000 || (positive && value <= 0)) {
    throw new TypeError(`${at} 须为绝对值不超过 10000000 的有限${positive ? '正' : ''}数`)
  }
  return value
}

function styleOf(source, at, base = {}) {
  const { font = base.font ?? FONT, size = base.size, fill = base.fill ?? '#000000',
    weight = source.font === undefined ? base.weight : undefined, tracking = base.tracking ?? 0 } = source
  if (typeof font !== 'string' || !font.trim()) throw new TypeError(`${at}.font 须为 PostScript 名`)
  if (typeof fill !== 'string' || !/^#[0-9a-f]{6}$/i.test(fill)) throw new TypeError(`${at}.fill 请使用 #RRGGBB 纯色`)
  if (weight !== undefined && (!Number.isInteger(weight) || weight < 1 || weight > 1000)) {
    throw new TypeError(`${at}.weight 须为 1 到 1000 之间的整数字重`)
  }
  checkTracking(tracking, at)
  return { font, size: length(size, `${at}.size`), fill: fill.toUpperCase(), weight, tracking }
}

// 换行前先度量每个样式段。分行后 prepareFonts 重新排每个点文字，不沿用旧字形缓存。
function paragraphs(node, lookup, budget) {
  const { id, text, runs } = node
  const base = styleOf(node, id)
  if (runs !== undefined && (text !== undefined || !Array.isArray(runs) || !runs.length || runs.length > 4096)) {
    throw new TypeError(`${id}.runs 须为 1 至 4096 个样式段，与 text 二选一`)
  }
  let count = 0, largest = 0
  const rows = [{ cells: [] }]
  let afterCR = false
  for (const [i, run] of (runs ?? [{ text }]).entries()) {
    const at = runs ? `${id}.runs[${i}]` : id
    if (!run || typeof run.text !== 'string' || !run.text) throw new TypeError(`${at}.text 请提供非空字符串`)
    for (const key of Object.keys(run)) {
      if (!['text', 'font', 'size', 'weight', 'fill', 'tracking'].includes(key)) throw new TypeError(`${at}.${key} 未知字段`)
    }
    count += run.text.length
    budget.chars += run.text.length
    if (count > 4096 || budget.chars > 100_000) throw new RangeError(`${at}.text 文字超出预算，单对象最多 4096 码元，全文最多 100000`)
    const { font, size, fill, tracking, weight } = styleOf(run, at, base)
    const { face } = lookup(font, at, weight)
    const metrics = fontMetrics(face, size)
    const style = { font: face.postscriptName, size, fill, ...(tracking && { tracking }) }
    largest = Math.max(size, largest)
    const content = afterCR ? run.text.replace(/^\n/, '') : run.text
    afterCR = run.text.endsWith('\r')
    for (const [line, part] of content.split(/\r\n|[\r\n\u2028\u2029]/).entries()) {
      if (line) rows.push({ cells: [] })
      const row = rows.at(-1)
      row.metrics ??= metrics
      if (!part) continue
      const glyphs = shape(face, part, size, tracking, at)
      for (const [j, { advance }] of glyphs.entries()) {
        row.cells.push({ char: part[j], style, advance, spacing: size * tracking / 1000, metrics })
      }
    }
  }
  return { rows, largest }
}

// 当行首放不下完整英文长词时才在词内断开。每个字符（含空格）只归属一行。
function* wrap(row, width, id) {
  if (!row.length) { yield []; return }
  let start = 0
  const word = char => /[a-z0-9_]/i.test(char)
  while (start < row.length) {
    let x = 0, end = start, cut = start, hasText = false
    for (; end < row.length; end++) {
      const { char, advance, spacing } = row[end]
      if (x + advance > width + 1e-8) break
      x += advance + spacing
      if (char.trim()) hasText = true
      const next = row[end + 1]?.char
      if (!hasText || !next || (word(char) && word(next))) continue
      if (!/[（《「『【“‘]/.test(char) && !/[、，。！？：；）》」』】”’]/.test(next)) cut = end + 1
    }
    if (end === start) throw new RangeError(`${id}.width 区域溢出，第 ${start + 1} 字「${row[start].char}」宽于 ${width} pt`)
    if (end < row.length && cut > start) end = cut
    yield row.slice(start, end)
    start = end
  }
}

function layoutBlock(node, lookup, budget) {
  const { id, text, runs, x, y, size, font, weight, tracking, fill, leading, align = 'left',
    width, height, maxLines, ...common } = node
  if (typeof id !== 'string' || !id.trim() || id.length > 256) throw new TypeError('文字 id 须为 1 至 256 个码元')
  if (Object.hasOwn(node, 'children') || Object.hasOwn(node, 'clipGroup')) throw new TypeError(`${id} 文字不接受 children 或 clipGroup`)
  length(x, `${id}.x`, false)
  length(y, `${id}.y`, false)
  if (width !== undefined) length(width, `${id}.width`)
  if (height !== undefined) length(height, `${id}.height`)
  if (maxLines !== undefined && (!Number.isSafeInteger(maxLines) || maxLines <= 0)) throw new TypeError(`${id}.maxLines 须为正整数`)
  if (!['left', 'center', 'right'].includes(align)) throw new TypeError(`${id}.align 请使用 left、center 或 right`)
  const { rows, largest } = paragraphs(node, lookup, budget)
  const step = leading === undefined ? 1.5 * largest : length(leading, `${id}.leading`)
  const factor = { left: 0, center: 0.5, right: 1 }[align]
  const pieces = []
  let line = 0, top = Infinity, bottom = -Infinity
  for (const row of rows) for (const cells of wrap(row.cells, width ?? Infinity, id)) {
    const baseline = y + line * step
    line++
    if (maxLines !== undefined && line > maxLines) throw new RangeError(`${id}.maxLines 区域溢出，第 ${line} 行超过 ${maxLines} 行限制`)
    const ascent = cells.length ? Math.max(...cells.map(c => c.metrics.ascent)) : row.metrics.ascent
    const descent = cells.length ? Math.max(...cells.map(c => c.metrics.descent)) : row.metrics.descent
    top = Math.min(top, baseline - ascent)
    bottom = Math.max(bottom, baseline + descent)
    if (height !== undefined && bottom - top > height + 1e-8) throw new RangeError(`${id}.height 区域溢出，第 ${line} 行所需高度 ${(bottom - top).toFixed(2)} pt 超过 ${height} pt`)
    if (!cells.length) continue
    const extent = cells.reduce((total, c) => total + c.advance + c.spacing, 0) - cells.at(-1).spacing
    let left = x + ((width ?? 0) - extent) * factor
    let current, segment = 0
    for (const cell of cells) {
      const prev = current?.style, next = cell.style
      if (!prev || prev.font !== next.font || prev.size !== next.size || prev.fill !== next.fill || prev.tracking !== next.tracking) {
        current = { style: cell.style, x: left, y: baseline, text: '', line, segment: ++segment }
        pieces.push(current)
      }
      current.text += cell.char
      left += cell.advance + cell.spacing
    }
  }
  if (!pieces.length) throw new TypeError(`${id}.text 请提供非空白文字`)
  const point = ({ style, text, x, y, line }) => {
    if (!text.trim()) throw new TypeError(`${id}.text 第 ${line} 行出现纯空白样式段，请把空格并入相邻文字或用换行留空`)
    return { type: 'text', text, x, y, ...style }
  }
  if (pieces.length === 1) return { ...common, id, ...point(pieces[0]) }
  budget.nodes += pieces.length
  if (budget.nodes > 20_000) throw new RangeError(`${id} 排版后超出 20000 个节点预算`)
  const prefix = id.length <= 230 ? id : sha(id).slice(0, 32)
  const children = pieces.map(piece => ({ ...point(piece), id: `${prefix}~L${piece.line}R${piece.segment}` }))
  return { ...common, id, type: 'group', children }
}

/** 在 normalize 前使用。字体的相对路径始终以进程工作目录为准，清单不指定磁盘路径。 */
export function expandText(input, baseDir, owner) {
  if (!Array.isArray(input?.layers)) return input
  const lookup = registry(), budget = { nodes: 0, chars: 0 }
  function visit(node, depth, boardIndex) {
    if (depth === 1 && owner) boardIndex = owner(node?.id)
    if (++budget.nodes > 20_000 || depth > 33) throw new RangeError('文字展开前对象数量或嵌套深度超出预算')
    if (node?.type === 'text' && depth > 0) {
      if (['runs', 'weight', 'leading', 'align', 'width', 'height', 'maxLines', 'tracking'].some(key => Object.hasOwn(node, key)) ||
          (typeof node.text === 'string' && /[\r\n\u2028\u2029]/.test(node.text))) {
        try { return layoutBlock(node, lookup, budget) }
        catch (error) { throw owner ? textFailure(error, node.id, boardIndex) : error }
      }
      if (typeof node.text === 'string') budget.chars += node.text.length
    }
    if (!Array.isArray(node?.children)) return node
    return { ...node, children: node.children.map(child => visit(child, depth + 1, boardIndex)) }
  }
  return { ...input, layers: input.layers.map(layer => visit(layer, 0)) }
}

function rotation(degrees) {
  const angle = (degrees % 360) * Math.PI / 180
  const pair = [Math.cos(angle), Math.sin(angle)]
  return degrees % 90 === 0 ? pair.map(Math.round) : pair
}

export function prepareFonts(scene) {
  const used = new Map(), lookup = registry(), warnings = new Set(scene.warnings)
  const textGeometry = new Map(), outlines = new Map(), budget = { remaining: 500_000 }
  function visit(nodes, visible = true) {
    for (const node of nodes) {
      const shown = visible && node.visible !== false
      if (node.children) visit(node.children, shown)
      if (node.type !== 'text') continue
      let face
      try {
        const font = lookup(node.font, node.id)
        face = font.face
        if (!used.has(node.font)) used.set(node.font, { bytes: font.bytes, info: font.info })
        const { tracking = 0 } = node
        checkTracking(tracking, node.id)
        node.glyphs = shape(face, node.text, node.size, tracking, node.id)
        node.metrics = fontMetrics(face, node.size)
      } catch (error) { throw textFailure(error, node.id, node.boardIndex) }
      if (!shown) continue
      if (!outlines.has(node.font)) outlines.set(node.font, new Map())
      const geometry = measureText(node, face, outlines.get(node.font), budget, scene.boards ?? [scene.board])
      textGeometry.set(node.id, geometry)
      const warning = geometry.overflow?.message
      if (warning && !warnings.has(warning)) {
        warnings.add(warning)
        scene.warnings.push(warning)
      }
    }
  }
  visit(scene.layers)
  if (!used.size) return null
  return { ...used.values().next().value, byName: used, infos: Array.from(used.values(), entry => entry.info), textGeometry }
}

/** texts 按 PDF 绘制顺序传入，只含可见点文字。最后一页画完后由调用方 normalizeCff(pdf)。 */
export async function embedFonts(pdf, page, font, texts) {
  if (!texts.length) return null
  const embedded = new Map()
  for (const [name, nodes] of Map.groupBy(texts, node => node.font)) {
    const source = font?.byName?.get(name) ?? (font?.info.name === name ? font : null)
    if (!source) throw new Error(`${nodes[0].id}.font 请先执行 prepareFonts`)
    const seed = JSON.stringify([source.info.sha256, ...nodes.map(node => node.text)])
    const subset = await embedSubset(pdf, source, nodes.flatMap(node => node.glyphs), seed, features())
    const key = PDFName.of(`F${embedded.size + 1}`)
    page.node.setFontDictionary(key, subset.ref)
    embedded.set(name, { key, subset })
  }
  return embedded
}

export function drawText(page, node, height, embedded) {
  const entry = embedded?.get(node.font)
  if (!entry) throw new Error(`${node.id}.font 缺少 ${node.font} 的 PDF 子集`)
  const encoded = entry.subset.encodeText(node.text)
  const bytes = encoded.asBytes()
  const { subset } = entry.subset.embedder
  if (bytes.length !== node.glyphs.length * 2 || node.glyphs.some(({ id }, i) =>
    subset.glyphs[bytes[2 * i] * 256 + bytes[2 * i + 1]] !== id)) {
    throw new Error(`${node.id}.text PDF 子集字形与预检不一致`)
  }
  const [cos, sin] = rotation(node.rotate)
  const rgb = [1, 3, 5].map(i => parseInt(node.fill.slice(i, i + 2), 16) / 255)
  page.pushOperators(beginText(), setFillingRgbColor(...rgb), setFontAndSize(entry.key, node.size))
  if (node.tracking) page.pushOperators(setCharacterSpacing(node.tracking * node.size / 1000))
  page.pushOperators(setTextMatrix(cos, -sin, sin, cos, node.x, height - node.y), showText(encoded))
  if (node.tracking) page.pushOperators(setCharacterSpacing(0))
  page.pushOperators(endText())
}
