import { emptyStreamText, parseAiStream, saveAiFile } from 'ai-file'
import { textArt, textSection } from './point-text.mjs'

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

function path(out, { id, commands, fill, stroke }) {
  if (fill) out.push('0 O', color(rgb(fill), 'Xa'))
  if (stroke) out.push('0 R', color(rgb(stroke.color), 'XA'), `0 J 0 j ${decimal(stroke.width)} w 10 M []0 d`)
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
  const paint = fill ? (stroke ? 'b' : 'f') : (stroke ? 's' : 'n')
  out.push(closed ? paint : paint.toUpperCase())
}

function children(out, texts, nodes) {
  for (const node of nodes.toReversed()) {
    // 显式复位前一对象的锁定和隐藏状态，保留父组与子对象各自的属性。
    out.push(`${+node.locked} A`, `${+!node.visible} Xw`)
    if (node.type === 'group') {
      out.push('u')
      children(out, texts, node.children)
      out.push('U')
    } else if (node.type === 'path') {
      path(out, node)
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

/** 从已归一化、已排版的单画板场景创建带原生私有块的 .ai 容器。 */
export function nativeBytes({ board, layers }) {
  const body = [], texts = []
  for (const [i, layer] of layers.toReversed().entries()) {
    const visible = +layer.visible
    body.push('%AI5_BeginLayer', `${visible} 1 ${+!layer.locked} 1 0 0 ${visible} ${i} 79 128 255 0 50 0 Lb`,
      `${string(layer.name)} Ln`)
    dictionary(body, layer)
    children(body, texts, layer.children)
    body.push('LB', '%AI5_EndLayer--')
  }

  // 视图头按面板从上往下记录可见、预览、可编辑三位，画稿区则从下往上绘制。
  const view = layers.map(layer => 2 + Number(layer.visible) + (layer.locked ? 0 : 4)).join('')
  const template = emptyStreamText({ artboards: [board] }).split('\r')
  const at = line => {
    const index = template.indexOf(line)
    if (index < 0) throw new Error(`原生空文档缺少 ${line}`)
    return index
  }
  const begin = at('%AI5_BeginLayer'), end = at('%AI5_EndLayer--')
  template.splice(begin, end - begin + 1, body.join('\r'))
  template[at('%AI5_NumLayers: 1')] = `%AI5_NumLayers: ${layers.length}`
  template[at('%AI5_OpenViewLayers: 7')] = `%AI5_OpenViewLayers: ${view}`
  if (texts.length) {
    const bounds = { left: 0, top: 0, right: board.width, bottom: -board.height }
    template.splice(at('%%EndComments'), 0, `%%DocumentFonts: ${texts[0].font}`)
    template.splice(at('%%EndSetup'), 0, textSection(texts, bounds))
  }
  const doc = parseAiStream(Buffer.from(template.join('\r'), 'latin1'))
  if (doc.warnings.length) throw new Error(`PGF 解析异常：${doc.warnings.join('，')}`)
  return saveAiFile(doc)
}
