import { link, mkdtemp, readFile, rm, stat, writeFile } from 'node:fs/promises'
import { basename, dirname, extname, join, resolve } from 'node:path'
import fontkit from '@pdf-lib/fontkit'
import { PDFDocument, PDFHexString, PDFName, PDFNumber } from 'pdf-lib'
import { fixDictionary, normalizeCff, sha } from './resources.mjs'
import { embedFonts, prepareFonts } from './typography.mjs'

const hex = /^#[0-9a-f]{6}$/i
const unit = n => Number.isFinite(n) && n >= 0 && n <= 1
const num = n => {
  if (!Number.isFinite(n)) throw new TypeError('PDF 坐标或颜色分量须为有限数值')
  return PDFNumber.of(n).toString()
}
const numbers = values => values.map(num).join(' ')

function* visible(nodes) {
  for (let i = nodes.length - 1; i >= 0; i--) {
    const node = nodes[i]
    if (node.visible === false) continue
    if (node.opacity !== undefined && node.opacity !== 1 || node.clipGroup || node.clip || node.mask ||
        node.blendMode && node.blendMode !== 'normal' || node.effects?.length) {
      throw new Error(`${node.id} 印刷暂不支持透明度、裁剪、蒙版、混合或效果`)
    }
    if (node.type == null || node.type === 'layer' || node.type === 'group') {
      yield* visible(node.children)
    } else if (node.type === 'path' || node.type === 'text') {
      yield node
    } else throw new Error(`${node.id} 印刷暂不支持 ${node.type}`)
  }
}

function palette(context, inks, profile) {
  if (inks === undefined && profile !== undefined) throw new Error('ICC 输出须用 inks 明确指定所有 CMYK 或专色')
  if (inks !== undefined && (!inks || typeof inks !== 'object' || Array.isArray(inks))) {
    throw new TypeError('inks 须为按 #RRGGBB 映射的对象')
  }
  const colors = new Map(), spots = new Map(), spaces = {}
  for (const [key, value] of Object.entries(inks ?? {})) {
    const color = key.toUpperCase()
    if (!hex.test(color) || colors.has(color)) throw new Error(`inks.${key} 色值有误或重复`)
    const entry = Array.isArray(value) ? { cmyk: value } : value
    const { cmyk, spot, tint = 1 } = entry ?? {}
    if (!Array.isArray(cmyk) || cmyk.length !== 4 || !Array.from(cmyk).every(unit) ||
        Object.keys(entry).some(k => !['cmyk', 'spot', 'tint'].includes(k))) {
      throw new Error(`inks.${key} 需要四个 0–1 的 CMYK 分量，仅支持 cmyk、spot 和 tint`)
    }
    if (spot === undefined) {
      if ('tint' in entry) throw new Error(`inks.${key} 仅专色支持 tint`)
    } else {
      if (typeof spot !== 'string' || !spot || spot.trim() !== spot || /[\x00-\x1f\x7f]/.test(spot) ||
          !spot.isWellFormed() || Buffer.byteLength(spot) > 127 || !unit(tint) ||
          /^(All|None|Cyan|Magenta|Yellow|Black)$/i.test(spot)) {
        throw new Error(`inks.${key} 专色名无效、保留或 tint 超出 0–1`)
      }
      if (spots.has(spot) && numbers(spots.get(spot).cmyk) !== numbers(cmyk)) {
        throw new Error(`${spot} 同名专色的替代 CMYK 须一致`)
      }
      if (!spots.has(spot)) spots.set(spot, { cmyk, key: `Ink${spots.size + 1}` })
    }
    colors.set(color, { cmyk, spot, tint })
  }
  function paint(id, color, stroke = false) {
    if (typeof color !== 'string' || !hex.test(color)) throw new Error(`${id} 印刷仅支持 #RRGGBB 纯色`)
    if (inks === undefined) {
      const rgb = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16) / 255)
      return `${numbers(rgb)} ${stroke ? 'RG' : 'rg'}`
    }
    const ink = colors.get(color.toUpperCase())
    if (!ink) throw new Error(`${id} 缺少 inks.${color} 的 CMYK 或专色映射`)
    if (!ink.spot) return `${numbers(ink.cmyk)} ${stroke ? 'K' : 'k'}`
    const { key, cmyk } = spots.get(ink.spot)
    if (!spaces[key]) {
      // PDF 名称按字节转义，先保护名称中原有的 #xx 字面值。
      const name = PDFName.of(Buffer.from(ink.spot).toString('latin1').replaceAll('#', '#23'))
      const fn = context.register(context.obj({ FunctionType: 2, Domain: [0, 1], C0: [0, 0, 0, 0], C1: cmyk, N: 1 }))
      spaces[key] = context.obj(['Separation', name, 'DeviceCMYK', fn])
    }
    return `/${key} ${stroke ? 'CS' : 'cs'} ${num(ink.tint)} ${stroke ? 'SCN' : 'scn'}`
  }
  return { paint, spaces, used: () => [...spots].filter(([, s]) => spaces[s.key]).map(([name]) => name) }
}

async function outputIntent(pdf, path) {
  if (path === undefined) return null
  if (typeof path !== 'string' || !path) throw new TypeError('profile 须为 ICC 文件路径')
  const info = await stat(path)
  if (!info.isFile() || info.size > 32 << 20) throw new Error('ICC 须为不超过 32 MiB 的文件')
  const data = await readFile(path)
  const sig = offset => data.toString('latin1', offset, offset + 4)
  if (data.length < 132 || data.readUInt32BE() !== data.length || sig(36) !== 'acsp' ||
      ![2, 4].includes(data[8]) || sig(12) !== 'prtr' || sig(16) !== 'CMYK' || !['XYZ ', 'Lab '].includes(sig(20))) {
    throw new Error('需要完整的 CMYK 输出设备 ICC v2/v4 文件')
  }
  const end = 132 + 12 * data.readUInt32BE(128)
  const tags = new Set()
  if (end > data.length) throw new Error('ICC 标签目录越界')
  for (let i = 132; i < end; i += 12) {
    const offset = data.readUInt32BE(i + 4), size = data.readUInt32BE(i + 8)
    if (offset < end || offset % 4 || size < 8 || offset + size > data.length) throw new Error(`ICC 标签 ${sig(i)} 越界`)
    tags.add(sig(i))
  }
  if (!tags.has('A2B0') || !tags.has('B2A0')) throw new Error('ICC 缺少 A2B0 或 B2A0 转换表')
  const { context } = pdf
  const profile = context.register(context.flateStream(data, { N: 4, Alternate: 'DeviceCMYK' }))
  const name = basename(path)
  const intent = context.register(context.obj({ Type: 'OutputIntent', S: 'GTS_PDFX',
    OutputConditionIdentifier: PDFHexString.fromText(name), Info: PDFHexString.fromText(name), DestOutputProfile: profile }))
  pdf.catalog.set(PDFName.of('OutputIntents'), context.obj([intent]))
  return { name, sha256: sha(data) }
}

const ops = new Map([['M', 'm'], ['L', 'l'], ['C', 'c'], ['Z', 'h']])
const glyphOps = new Map([['moveTo', 'm'], ['lineTo', 'l'], ['bezierCurveTo', 'c'], ['closePath', 'h']])
function segment(op, args, id) {
  if (!op || args.length !== { m: 2, l: 2, c: 6, h: 0 }[op]) throw new Error(`${id} 印刷暂不支持该路径指令`)
  return op === 'h' ? op : `${numbers(args)} ${op}`
}

function drawPath(node, paint, emit) {
  const { fill, stroke, id, fillRule = 'nonzero' } = node
  if (!['nonzero', 'evenodd'].includes(fillRule)) throw new Error(`${id} 印刷暂不支持填充规则 ${fillRule}`)
  if (fill == null && !stroke) return
  if (fill != null) emit(paint(id, fill))
  if (stroke) {
    const extra = Object.keys(stroke).find(k => !['width', 'color', 'cap', 'join', 'dash', 'dashOffset'].includes(k))
    if (extra) throw new Error(`${id} 印刷暂不支持 stroke.${extra}`)
    emit(paint(id, stroke.color, true), `${num(stroke.width)} w`)
    if (stroke.cap) emit(`${['butt', 'round', 'square'].indexOf(stroke.cap)} J`)
    if (stroke.join) emit(`${['miter', 'round', 'bevel'].indexOf(stroke.join)} j`)
    if (stroke.dash) emit(`[${numbers(stroke.dash)}] ${num(stroke.dashOffset ?? 0)} d`)
  }
  for (const path of node.subpaths ?? [node.commands]) {
    for (const [op, ...args] of path) emit(segment(ops.get(op), args, id))
  }
  emit(fill == null ? 'S' : (stroke ? 'B' : 'f') + (fillRule === 'evenodd' ? '*' : ''))
}

function glyphPath(face, glyph, node) {
  const { commands } = face.getGlyph(glyph.id).path
  let x, y
  return commands.map(({ command, args }) => {
    let op = glyphOps.get(command)
    if (command === 'quadraticCurveTo') {
      // TrueType 的二次曲线精确升阶为 PDF 三次曲线。
      const [qx, qy, endX, endY] = args
      args = [(x + 2 * qx) / 3, (y + 2 * qy) / 3, (endX + 2 * qx) / 3, (endY + 2 * qy) / 3, endX, endY]
      op = 'c'
    }
    x = args.at(-2)
    y = args.at(-1)
    if (!args.every(Number.isFinite)) throw new Error(`${node.id} 字形 ${glyph.id} 轮廓坐标无效`)
    return segment(op, args, node.id)
  }).join('\n')
}

async function textRenderer(pdf, board, texts, outline) {
  if (!texts.length) return {}
  // 只在副本上重读字体和嵌入许可。绘制位置始终来自调用方的 glyphs。
  const copies = texts.map(node => ({ ...node }))
  const fonts = prepareFonts({ layers: [{ children: copies }], board, warnings: [] })
  for (const [i, node] of texts.entries()) {
    if (node.stroke || node.runs) throw new Error(`${node.id} 印刷需要展开为无描边的点文字`)
    const { glyphs, metrics } = copies[i]
    if (node.metrics?.version !== metrics.version || glyphs.length !== node.glyphs?.length ||
        glyphs.some((g, j) => g.id !== node.glyphs[j].id)) {
      throw new Error(`${node.id} 字形与预检不一致，请重新执行 prepareFonts`)
    }
  }
  const embedded = outline ? null : await embedFonts(pdf, pdf.getPage(0), fonts, texts)
  const outlines = new Map()
  if (outline) {
    for (const [name, source] of fonts.byName) {
      const face = fontkit.create(source.bytes)
      fixDictionary(face)
      outlines.set(name, { face, cache: new Map() })
    }
  }
  function draw(node, emit) {
    const angle = (node.rotate % 360) * Math.PI / 180
    const [c, s] = [Math.cos(angle), Math.sin(angle)].map(n => node.rotate % 90 === 0 ? Math.round(n) : n)
    // 场景 y 向下，字形 y 向上。两种副本共用基线变换与逐字位置。
    emit(`${numbers([c, s, s, -c, node.x, node.y])} cm`)
    const { key, subset } = embedded?.get(node.font) ?? {}
    const { face, cache } = outlines.get(node.font) ?? {}
    const scale = outline && num(node.size / face.unitsPerEm)
    const encoded = subset?.encodeText(node.text).asBytes()
    if (embedded) emit('BT', `${key} ${num(node.size)} Tf`)
    for (const [i, glyph] of node.glyphs.entries()) {
      const offset = numbers([glyph.x, -(glyph.y ?? 0)])
      if (embedded) {
        const cid = encoded[i * 2] * 256 + encoded[i * 2 + 1]
        if (subset.embedder.subset.glyphs[cid] !== glyph.id) throw new Error(`${node.id} 子集字形与预检不一致`)
        emit(`1 0 0 1 ${offset} Tm`, `<${cid.toString(16).padStart(4, '0')}> Tj`)
      } else {
        if (!cache.has(glyph.id)) cache.set(glyph.id, glyphPath(face, glyph, node))
        const path = cache.get(glyph.id)
        if (path) emit('q', `${scale} 0 0 ${scale} ${offset} cm`, path, 'f', 'Q')
        else if (!/\s/.test(node.text[i])) throw new Error(`${node.id} 字形 ${glyph.id} 没有轮廓`)
      }
    }
    if (embedded) emit('ET')
  }
  return { draw, embedded }
}

async function publish(file, bytes, check) {
  const dir = await mkdtemp(join(dirname(file), '.aiq-print-'))
  try {
    const temp = join(dir, 'page.pdf')
    await writeFile(temp, bytes, { flag: 'wx' })
    const preflight = await check?.(temp)
    // 同目录硬链接只发布完整文件，并发创建、旧文件和悬空符号链接均不会被替换。
    await link(temp, file)
    return preflight
  } finally {
    await rm(dir, { recursive: true, force: true })
  }
}

/** 从排版后的场景另存一个 PDF。outline 只决定本次副本的文字表示。 */
export async function exportPrint(scene, options) {
  const { output, outline = false, profile, bleed = 0, inks } = options
  if (typeof output !== 'string' || extname(output).toLowerCase() !== '.pdf') throw new Error('output 须为新 .pdf 文件路径')
  if (typeof outline !== 'boolean') throw new TypeError('outline 须为布尔值')
  if (!Number.isFinite(bleed) || bleed < 0) throw new RangeError('bleed 须为非负 pt 数值')
  const boards = scene.boards ?? (Array.isArray(scene.board) ? scene.board : [scene.board])
  if (!Array.isArray(boards) || !boards.length) throw new Error('至少需要一个画板')
  const nodes = [...visible(scene.layers)]
  const pdf = await PDFDocument.create({ updateMetadata: false })
  const { context } = pdf
  const colors = palette(context, inks, profile)
  const icc = await outputIntent(pdf, profile)
  for (const { name, x = 0, y = 0, width, height } of boards) {
    const w = width + bleed * 2, h = height + bleed * 2
    if (![x, y, width, height].every(Number.isFinite) || width <= 0 || height <= 0 || w > 14400 || h > 14400) {
      throw new Error(`${name} 画板坐标或尺寸无效，含出血每边最大 14400 pt`)
    }
    const page = pdf.addPage([w, h])
    page.setTrimBox(bleed, bleed, width, height)
    page.setBleedBox(0, 0, w, h)
  }
  const text = await textRenderer(pdf, boards[0], nodes.filter(n => n.type === 'text'), outline)
  const lines = []
  let length = 0
  const emit = (...parts) => {
    for (const part of parts) {
      length += part.length + 1
      if (length > 32 << 20) throw new Error('印刷内容流超过 32 MiB，请拆分画稿')
      lines.push(part)
    }
  }
  for (const node of nodes) {
    emit('q')
    if (node.type === 'path') drawPath(node, colors.paint, emit)
    else {
      emit(colors.paint(node.id, node.fill))
      text.draw(node, emit)
    }
    emit('Q')
  }
  // 各画板是同一画布上的窗口。共享矢量内容流，仅页面坐标变换不同。
  const stream = content => context.register(context.flateStream(content + '\n'))
  const content = stream(lines.join('\n')), restore = stream('Q')
  for (const [i, page] of pdf.getPages().entries()) {
    const { x = 0, y = 0, height } = boards[i]
    if (i && text.embedded) {
      for (const { key, subset } of text.embedded.values()) page.node.setFontDictionary(key, subset.ref)
    }
    const resources = page.node.Resources()
    if (Object.keys(colors.spaces).length) resources.set(PDFName.of('ColorSpace'), context.obj(colors.spaces))
    const origin = stream(`q\n1 0 0 -1 ${numbers([bleed - x, height + bleed + y])} cm`)
    page.node.set(PDFName.Contents, context.obj([origin, content, restore]))
  }
  if (text.embedded) await normalizeCff(pdf)
  const data = await pdf.save({ useObjectStreams: false, addDefaultPage: false })
  const warnings = [...(scene.warnings ?? [])]
  if (inks === undefined) warnings.push('保留 RGB 原值，未指定印刷分色')
  else if (!icc) warnings.push('未嵌入 ICC 输出条件')
  if (bleed) warnings.push('出血区使用原画布内容，请检查边缘是否铺满及相邻画板是否串入')
  const file = resolve(output)
  const preflight = await publish(file, data, options.check)
  for (const issue of preflight?.issues ?? []) {
    if (issue.severity === 'warning' && !warnings.includes(issue.message)) warnings.push(issue.message)
  }
  return { output: file, outline, preflight, pages: boards.length, bleed, colorSpace: inks === undefined ? 'RGB' : 'CMYK',
    spots: colors.used(), profile: icc, sha256: sha(data), bytes: data.length, warnings, press: 'untested' }
}
