import { emptyStreamText, parseAiStream, saveAiFile } from 'ai-file'
import { textArt, textSection } from './point-text.mjs'
import {rasterArt} from './images.mjs'

// PGF 括号串存 UTF-8 字节。非 ASCII 字节写三位八进制，避免与紧跟的数字合并。
function string(value) {
  const raw = Buffer.from(value, 'utf8').toString('latin1')
  return '(' + raw.replace(/[()\\]/g, '\\$&').replace(/[^ -~]/g,
    ch => '\\' + ch.charCodeAt(0).toString(8).padStart(3, '0')) + ')'
}

function dictionary(out, node) {
  out.push('%_/ArtDictionary :',
    `%_${string(node.id)} /UnicodeString (ai-compose:id) ,`,
    `%_/XMLUID : ${string(node.name)} ; (AI10_ArtUID) ,`, '%_;')
}

// 极小的坐标（如旋转后的零点）也不能使用指数记法。
function decimal(n) {
  if (!Number.isFinite(n)) throw new RangeError('PGF 数值须为有限数')
  return n && Math.abs(n) < 1e-6 ? n.toFixed(20).replace(/0+$/, '').replace(/\.$/, '') : String(n)
}

const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)

function color(values, op) {
  // Xa、XA 在 RGB 分量前还带一组兼容用的 CMYK 值。
  const max = Math.max(...values)
  const cmy = values.map(v => max ? 1 - v / max : 0)
  return [...cmy, 1 - max, ...values].map(decimal).join(' ') + ' ' + op
}

function gradientDefinition(fill, name) {
  const radial = fill.type === 'radial'
  // Illustrator 的线性色标逆序存放，径向从中心向外。
  const stops = radial ? fill.stops : fill.stops.toReversed()
  const out = [`%AI5_BeginGradient: ${name}`, `${name} ${+radial} ${stops.length} Bd`, '[',
    color(rgb(stops[0].color), '4 %_Br'), '[']
  for (const stop of stops) {
    const values = color(rgb(stop.color), `2 1 6 50 ${decimal(stop.offset * 100)}`)
    out.push(`${values} %_BS`, `%_${values} Bs`)
  }
  out.push('BD', '%AI5_EndGradient')
  return out.join('\r')
}

function gradientAxis(out, fill, name) {
  const [x, y] = fill.from ?? fill.center
  const dx = fill.to ? fill.to[0] - x : fill.radius
  const dy = fill.to ? y - fill.to[1] : 0
  const vector = [x, -y, Math.atan2(dy, dx) * 180 / Math.PI, Math.hypot(dx, dy)]
  // Xm 将单位向量直接映射到画稿，不再应用 Bg 的定位参数。
  out.push('Bb', `1 ${name} ${vector.map(decimal).join(' ')} 1 0 0 1 0 0 1 Bg`,
    [dx, dy, -dy, dx, x, -y].map(decimal).join(' ') + ' Xm')
}

function contour(out, { id, fill, stroke, clip }, commands, gradient) {
  const closed = commands.at(-1)[0] === 'Z'
  for (const [op, ...coords] of commands) {
    if (op === 'Z') break
    if (op !== 'M' && op !== 'L' && op !== 'C') throw new Error(`${id} 的路径指令 ${op} 未支持`)
    const points = coords.map((v, i) => decimal(i % 2 ? -v : v))
    out.push(points.join(' ') + ' ' + (op === 'M' ? 'm' : op))
  }
  // Adobe 闭合路径显式回到起点，最后一段曲线已经回到起点时保留其手柄。
  if (closed) {
    const [, x, y] = commands[0], last = commands.at(-2)
    if (x !== last.at(-2) || y !== last.at(-1)) out.push(`${decimal(x)} ${decimal(-y)} L`)
  }
  if (gradient) gradientAxis(out, fill, gradient)
  if (clip) out.push('h', 'W')
  const paint = fill ? (stroke ? 'b' : 'f') : (stroke ? 's' : 'n')
  out.push(closed ? paint : paint.toUpperCase())
  if (gradient) out.push('0 BB')
}

function path(out, node, gradients) {
  const { fill, stroke, subpaths, opacity = 1, fillRule } = node
  let gradient
  if (fill && typeof fill === 'object') {
    gradient = string(`aiq-${gradients.length + 1}`)
    gradients.push(gradientDefinition(fill, gradient))
  }
  if (subpaths) out.push('*u')
  if (fill) out.push('0 O', color(rgb(gradient ? fill.stops[0].color : fill), 'Xa'))
  if (stroke) {
    const { width, cap = 'butt', join = 'miter', dash = [], dashOffset = 0 } = stroke
    const ends = ['butt', 'round', 'square'].indexOf(cap)
    const corners = ['miter', 'round', 'bevel'].indexOf(join)
    out.push('0 R', color(rgb(stroke.color), 'XA'),
      `${ends} J ${corners} j ${decimal(width)} w 10 M [${dash.map(decimal).join(' ')}]${decimal(dashOffset)} d`)
  }
  if (fillRule === 'evenodd') out.push('1 XR')
  const mode = {normal:0,multiply:1,screen:2,darken:8,lighten:9}[node.blendMode ?? 'normal']
  if (opacity !== 1 || mode) out.push(`${mode} ${decimal(opacity)} 0 0 0 Xy`)
  for (const commands of subpaths ?? [node.commands]) {
    if (subpaths) out.push('0 D') // 绕向由实际锚点顺序给出，无额外反转。
    contour(out, node, commands, gradient)
  }
  if (subpaths) out.push('*U')
  // PGF 外观状态会跨对象、组和图层延续。
  if (opacity !== 1 || mode) out.push('0 1 0 0 0 Xy')
  if (fillRule === 'evenodd') out.push('0 XR')
}

function children(out, texts, nodes, gradients) {
  for (const node of nodes.toReversed()) {
    // 显式复位前一对象的锁定和隐藏状态，保留父组与子对象各自的属性。
    out.push(`${+node.locked} A`, `${+!node.visible} Xw`)
    if (node.type === 'group') {
      out.push(node.clipGroup ? 'q' : 'u')
      children(out, texts, node.children, gradients)
      out.push(node.clipGroup ? 'Q' : 'U')
    } else if (node.type === 'path') {
      path(out, node, gradients)
    } else if (node.type === 'raster') {
      out.push(rasterArt(node,string))
    } else if (node.type === 'text') {
      const values = rgb(node.fill)
      out.push('0 O', color(values, 'Xa'), textArt(texts.length))
      texts.push({ ...node, rgb: values })
    } else {
      throw new Error(`${node.id} 的对象类型 ${node.type} 未支持`)
    }
    dictionary(out, node)
  }
}

/** 共用全局对象树，每个画板只记录裁切范围。 */
export function nativeBytes({ board, boards, layers }) {
  const body = [], texts = [], gradients = []
  for (const [i, layer] of layers.toReversed().entries()) {
    const visible = +layer.visible
    body.push('%AI5_BeginLayer', `${visible} 1 ${+!layer.locked} 1 0 0 ${visible} ${i} 79 128 255 0 50 0 Lb`,
      `${string(layer.name)} Ln`)
    dictionary(body, layer)
    children(body, texts, layer.children, gradients)
    body.push('LB', '%AI5_EndLayer--')
  }

  // 视图头按面板从上往下记录可见、预览、可编辑三位，画稿区则从下往上绘制。
  const view = layers.map(layer => 2 + Number(layer.visible) + (layer.locked ? 0 : 4)).join('')
  const gap=boards?.length>1?boards[1].x-boards[0].width:0
  const template = emptyStreamText({ artboards: boards??[board],gap }).split('\r')
  const at = line => {
    const index = template.indexOf(line)
    if (index < 0) throw new Error(`原生空文档缺少 ${line}`)
    return index
  }
  const begin = at('%AI5_BeginLayer'), end = at('%AI5_EndLayer--')
  template.splice(begin, end - begin + 1, body.join('\r'))
  template[at('%AI5_NumLayers: 1')] = `%AI5_NumLayers: ${layers.length}`
  template[at('%AI5_OpenViewLayers: 7')] = `%AI5_OpenViewLayers: ${view}`
  if (gradients.length) {
    template.splice(at('%%EndSetup'), 0, '%AI5_Begin_NonPrinting', 'Np', `${gradients.length} Bn`,
      gradients.join('\r'), '%AI5_End_NonPrinting--')
  }
  if (texts.length) {
    const bounds = { left: 0, top: 0, right: board.width, bottom: -board.height }
    template.splice(at('%%EndComments'), 0, ...[...new Set(texts.map(t=>t.font))].map(name=>`%%DocumentFonts: ${name}`))
    template.splice(at('%%EndSetup'), 0, textSection(texts, bounds))
  }
  const doc = parseAiStream(Buffer.from(template.join('\r'), 'latin1'))
  if (doc.warnings.length) throw new Error(`PGF 解析异常：${doc.warnings.join('，')}`)
  return saveAiFile(doc)
}
