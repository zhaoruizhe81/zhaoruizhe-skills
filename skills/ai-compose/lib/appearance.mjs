import {
  PDFDict, PDFName, PDFOperator, appendBezierCurve, clip, clipEvenOdd, closePath,
  drawObject, endPath, fill, fillAndStroke, lineTo, moveTo, popGraphicsState, pushGraphicsState,
  setDashPattern, setFillingRgbColor, setGraphicsState, setLineCap, setLineJoin,
  setLineWidth, setStrokingRgbColor, stroke,
} from 'pdf-lib'

const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
const commands = { M: moveTo, L: lineTo, C: appendBezierCurve, Z: closePath }

function trace(emit, node, height) {
  for (const path of node.subpaths ?? [node.commands]) {
    for (const [op, ...coords] of path) {
      emit(commands[op](...coords.map((v, i) => i % 2 ? height - v : v)))
    }
  }
}

function restrict(emit, node, height) {
  trace(emit, node, height)
  emit(node.fillRule === 'evenodd' ? clipEvenOdd() : clip(), endPath())
}

/** 调用方在组外保存、恢复图形状态。剪切路径自身不着色。 */
export function clipVector(page, mask, height) {
  restrict((...ops) => page.pushOperators(...ops), mask, height)
}

function shading(paint, height) {
  const { stops } = paint
  const segments = stops.slice(1).map((stop, i) => ({
    FunctionType: 2, Domain: [0, 1], C0: rgb(stops[i].color), C1: rgb(stop.color), N: 1,
  }))
  const fn = segments.length === 1 ? segments[0] : {
    FunctionType: 3, Domain: [0, 1], Functions: segments,
    Bounds: stops.slice(1, -1).map(stop => stop.offset), Encode: segments.flatMap(() => [0, 1]),
  }
  const point = ([x, y]) => [x, height - y]
  const radial = paint.type === 'radial'
  const coords = radial ? [...point(paint.center), 0, ...point(paint.center), paint.radius]
    : [...point(paint.from), ...point(paint.to)]
  return { ShadingType: radial ? 3 : 2, Coords: coords, ColorSpace: 'DeviceRGB', Function: fn, Extend: [true, true] }
}

function paintPath(emit, node, height, shade) {
  const { fill: color, stroke: pen } = node
  if (shade) {
    emit(pushGraphicsState())
    restrict(emit, node, height)
    emit(PDFOperator.of('sh', [shade]), popGraphicsState())
    if (!pen) return
  } else if (color) emit(setFillingRgbColor(...rgb(color)))
  if (pen) {
    emit(setStrokingRgbColor(...rgb(pen.color)), setLineWidth(pen.width))
    if (pen.cap) emit(setLineCap(['butt', 'round', 'square'].indexOf(pen.cap)))
    if (pen.join) emit(setLineJoin(['miter', 'round', 'bevel'].indexOf(pen.join)))
    if (pen.dash) emit(setDashPattern(pen.dash, pen.dashOffset ?? 0))
  }
  trace(emit, node, height)
  if (shade || !color) emit(stroke())
  else if (node.fillRule === 'evenodd') emit(PDFOperator.of(pen ? 'B*' : 'f*'))
  else emit(pen ? fillAndStroke() : fill())
}

// 表单沿用画稿坐标。多画板时页面外层另有平移，不能用从零起算的页面裁框。
function formBounds(node, height) {
  let left = Infinity, bottom = Infinity, right = -Infinity, top = -Infinity
  for (const path of node.subpaths ?? [node.commands]) {
    for (const cmd of path) {
      for (let i = 1; i < cmd.length; i += 2) {
        const x = cmd[i], y = height - cmd[i + 1]
        left = Math.min(left, x)
        right = Math.max(right, x)
        bottom = Math.min(bottom, y)
        top = Math.max(top, y)
      }
    }
  }
  const padding = 5 * node.stroke.width + 1 // 斜接上限为 10 倍半线宽。
  return [left - padding, bottom - padding, right + padding, top + padding]
}

/** 调用方为每个叶子包裹 q/Q，资源只在本页或本对象内注册。 */
export function drawVector(page, node, height) {
  const { fill, stroke, opacity = 1 } = node
  if (node.clip || (!fill && !stroke)) return
  const ctx = page.doc.context
  const mode = node.blendMode ?? 'normal'
  const composite = opacity < 1 || mode !== 'normal'
  const isolate = composite && fill && stroke
  const resources = isolate ? ctx.obj({}) : page.node.normalizedEntries().Resources
  let shade
  if (fill && typeof fill === 'object') {
    const key = PDFName.of('Shading')
    const dict = resources.lookupMaybe(key, PDFDict) ?? ctx.obj({})
    const ref = ctx.register(ctx.obj(shading(fill, height)))
    shade = PDFName.of(`Sh${ref.objectNumber}`)
    dict.set(shade, ref)
    resources.set(key, dict)
  }
  if (composite) {
    const state = ctx.obj({ Type: 'ExtGState', CA: opacity, ca: opacity, BM:mode[0].toUpperCase()+mode.slice(1) })
    page.pushOperators(setGraphicsState(page.node.newExtGState('Alpha', state)))
  }
  // 先合成填色和描边再应用一次对象不透明度，避免描边内缘重复叠色。
  if (isolate) {
    const ops = []
    paintPath((...args) => ops.push(...args), node, height, shade)
    const form = ctx.formXObject(ops, { BBox: formBounds(node, height), Resources: resources,
      Group: { S: 'Transparency', I: true, CS: 'DeviceRGB' } })
    page.pushOperators(drawObject(page.node.newXObject('Shape', ctx.register(form))))
  } else paintPath((...ops) => page.pushOperators(...ops), node, height, shade)
}
