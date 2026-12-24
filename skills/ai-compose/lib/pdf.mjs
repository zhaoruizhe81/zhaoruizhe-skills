import {
  PDFDocument, PDFName, appendBezierCurve, beginText, closePath, endText, fill, fillAndStroke,
  lineTo, moveTo, popGraphicsState, pushGraphicsState, setFillingRgbColor, setFontAndSize,
  setLineWidth, setStrokingRgbColor, setTextMatrix, showText, stroke,
} from 'pdf-lib'
import { copyPrivateData, embedSubset, fontMetrics, normalizeCff, FONT, readFontFace } from './resources.mjs'

// fontkit 会向 features 写入排版状态。每次预检和每份 PDF 都用新对象。
const features = () => ({ kern: false, liga: false, clig: false })
const fontKey = PDFName.of('F1')

function* leaves(nodes, visibleOnly) {
  for (const node of nodes) {
    if (visibleOnly && !node.visible) continue
    if (node.children) yield* leaves(node.children, visibleOnly)
    else yield node
  }
}

function rotation(degrees) {
  const angle = (degrees % 360) * Math.PI / 180
  const pair = [Math.cos(angle), Math.sin(angle)]
  return degrees % 90 === 0 ? pair.map(Math.round) : pair
}

function overflows({ x, y, rotate, metrics, glyphs }, board) {
  const [cos, sin] = rotation(rotate)
  const last = glyphs.at(-1)
  for (const dx of [0, last.x + last.advance]) {
    for (const dy of [-metrics.ascent, metrics.descent]) {
      const px = x + dx * cos - dy * sin
      const py = y + dx * sin + dy * cos
      if (px < -1e-8 || py < -1e-8 || px > board.width + 1e-8 || py > board.height + 1e-8) return true
    }
  }
  return false
}

function layout(face, node) {
  const { id, text, size } = node
  if (!text || /[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]/.test(text)) {
    throw new Error(`${id}.text 须为非空单行 BMP 文字`)
  }
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i)
    if (!face.hasGlyphForCodePoint(code)) {
      throw new Error(`${id}.text[${i}] ${node.font} 缺字 ${text[i]} (U+${code.toString(16).padStart(4, '0').toUpperCase()})`)
    }
  }
  const { glyphs, positions } = face.layout(text, features())
  if (glyphs.length !== text.length) throw new Error(`${id}.text 须一字一形，请检查合字或组合字符`)
  const scale = size / face.unitsPerEm
  let x = 0
  node.glyphs = glyphs.map((glyph, i) => {
    const pos = positions[i]
    if (!glyph.id || glyph.codePoints.length !== 1 || glyph.codePoints[0] !== text.charCodeAt(i) ||
        pos.xOffset || pos.yOffset || pos.yAdvance || pos.xAdvance !== glyph.advanceWidth) {
      throw new Error(`${id}.text[${i}] 字形缺失或无法按原字符和字宽逐字定位，请替换 ${text[i]}`)
    }
    const advance = pos.xAdvance * scale
    const item = { id: glyph.id, x, advance }
    x += advance
    return item
  })
  node.metrics = fontMetrics(face, size)
}

export function prepareFonts(scene) {
  const texts = [...leaves(scene.layers, false)].filter(node => node.type === 'text')
  if (!texts.length) return null
  for (const node of texts) {
    if (node.font !== FONT) throw new Error(`${node.id}.font 请指定 ${FONT}`)
  }
  let font
  try {
    font = readFontFace()
    const { face } = font
    if (face['CFF ']?.version !== 1 || !face['CFF '].isCIDFont || !face.version?.trim()) {
      throw new Error('需要含版本信息的 CID CFF1 字体')
    }
    if (!face.hasGlyphForCodePoint(32)) throw new Error('段尾空格缺字 U+0020')
  } catch (cause) {
    throw new Error(`${texts[0].id}.font 请用 AI_FONT 指定本地 ${FONT} OTF 文件，${cause.message}`, { cause })
  }
  const previous = new Set(scene.warnings)
  for (const node of texts) {
    layout(font.face, node)
    const warning = `${node.id}.text 文字度量框超出画板，请检查基线、字号和旋转角度`
    if (overflows(node, scene.board) && !previous.has(warning)) scene.warnings.push(warning)
  }
  return { bytes: font.bytes, info: font.info }
}

const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
const commands = { M: moveTo, L: lineTo, C: appendBezierCurve, Z: closePath }

function drawPath(page, node, height) {
  const { fill: color, stroke: pen } = node
  if (!color && !pen) return
  if (color) page.pushOperators(setFillingRgbColor(...rgb(color)))
  if (pen) page.pushOperators(setStrokingRgbColor(...rgb(pen.color)), setLineWidth(pen.width))
  for (const [op, ...coords] of node.commands) {
    page.pushOperators(commands[op](...coords.map((v, i) => i % 2 ? height - v : v)))
  }
  page.pushOperators(color ? (pen ? fillAndStroke() : fill()) : stroke())
}

function drawText(page, node, height, embedded) {
  const encoded = embedded.encodeText(node.text)
  const bytes = encoded.asBytes()
  const { subset } = embedded.embedder
  if (bytes.length !== node.glyphs.length * 2 || node.glyphs.some(({ id }, i) =>
    subset.glyphs[bytes[2 * i] * 256 + bytes[2 * i + 1]] !== id)) {
    throw new Error(`${node.id}.text PDF 子集字形与预检不一致`)
  }
  const [cos, sin] = rotation(node.rotate)
  page.pushOperators(beginText(), setFillingRgbColor(...rgb(node.fill)), setFontAndSize(fontKey, node.size),
    setTextMatrix(cos, -sin, sin, cos, node.x, height - node.y), showText(encoded), endText())
}

export async function pdfBytes(scene, font, native) {
  const { width, height } = scene.board
  const pdf = await PDFDocument.create({ updateMetadata: false })
  const page = pdf.addPage([width, height])
  // 反转深度优先展开后的叶节点，同时反转层序、组序和每组内部的绘制顺序。
  const visible = [...leaves(scene.layers, true)].reverse()
  const texts = visible.filter(node => node.type === 'text')
  let embedded
  if (texts.length) {
    if (!font) throw new Error(`${texts[0].id}.font 请先执行 prepareFonts`)
    const seed = JSON.stringify([font.info.sha256, ...texts.map(node => node.text)])
    embedded = await embedSubset(pdf, font, texts.flatMap(node => node.glyphs), seed, features())
    page.node.setFontDictionary(fontKey, embedded.ref)
  }
  for (const node of visible) {
    page.pushOperators(pushGraphicsState())
    if (node.type === 'text') drawText(page, node, height, embedded)
    else drawPath(page, node, height)
    page.pushOperators(popGraphicsState())
  }
  if (embedded) await normalizeCff(pdf)
  // 最后复制私有数据，纯 PDF 与 AI 中的资源、内容流由相同的对象编号引用。
  if (native != null) await copyPrivateData(pdf, page, native)
  return pdf.save({ useObjectStreams: false, addDefaultPage: false })
}
