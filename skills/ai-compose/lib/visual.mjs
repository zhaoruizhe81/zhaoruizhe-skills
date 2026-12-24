import { spawnSync } from 'node:child_process'
import { linkSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { dirname, extname, join, resolve } from 'node:path'
import { normalize } from './manifest.mjs'
import { FONT, readFontFace, sha } from './resources.mjs'
import { previewSize } from './pages.mjs'

function run(command, args, input) {
  const p = spawnSync(command, args, { input, timeout: 30000, maxBuffer: 96 << 20 })
  if (p.error) throw p.error
  if (p.status !== 0) throw Error(`${command} ${p.signal || p.status} ${p.stderr.toString().slice(0, 512)}`)
  return p.stdout
}

function budget(width, height) {
  if (!(width > 0 && height > 0 && width * height <= 16_000_000)) {
    throw RangeError(`画面尺寸 ${width} × ${height} px 无效或超过 1600 万像素`)
  }
}

function ppm(data) {
  const header = /^P6\s+(\d+)\s+(\d+)\s+255\s/.exec(data.toString('ascii', 0, 64))
  if (!header) throw Error('需要 8 位 RGB PPM')
  const width = +header[1], height = +header[2], rgb = data.subarray(header[0].length)
  budget(width, height)
  if (rgb.length !== width * height * 3) throw Error('PPM 像素数不符')
  return { width, height, rgb }
}

function png(bytes) {
  if (bytes.length < 33 || bytes.toString('hex', 0, 8) !== '89504e470d0a1a0a' ||
      bytes.toString('ascii', 12, 16) !== 'IHDR') throw Error('PNG 文件头无效')
  budget(bytes.readUInt32BE(16), bytes.readUInt32BE(20))
  let data = run('pngtopam', ['-mix', '-background', '#ffffff'], bytes)
  if (data.toString('ascii', 0, 2) !== 'P6') data = run('ppmtoppm', [], data)
  if (!/^P6\s+\d+\s+\d+\s+255\s/.test(data.toString('ascii', 0, 64))) data = run('pamdepth', ['255'], data)
  return ppm(data)
}

function pdf(bytes) {
  const info = run('pdfinfo', ['-'], bytes).toString()
  if (!/^Pages:\s+1\s*$/m.test(info)) throw Error('画面对照仅支持单页 PDF 或 AI')
  const size = /^Page size:\s+([\d.e+-]+) x ([\d.e+-]+) pts/m.exec(info)
  if (!size) throw Error('未读到 PDF 页面尺寸')
  const {dpi}=previewSize(+size[1],+size[2])
  return ppm(run('pdftoppm', ['-singlefile', '-cropbox', '-r', String(dpi), '-'], bytes))
}

function transform({ x = 0, y = 0, scale = 1, rotate = 0, origin: [ox, oy] = [0, 0] }) {
  return `translate(${x + ox} ${y + oy}) rotate(${rotate % 360}) scale(${scale}) translate(${-ox} ${-oy})`
}

// 扩展版校验器也接受部分 version:1 新字段，隐藏节点同样须检查。
const v1 = {
  layer: ['children'], group: ['children'], text: ['text', 'x', 'y', 'size', 'font', 'fill'],
  rect: ['x', 'y', 'width', 'height', 'radius', 'fill', 'stroke'],
  ellipse: ['cx', 'cy', 'rx', 'ry', 'fill', 'stroke'],
  line: ['x1', 'y1', 'x2', 'y2', 'fill', 'stroke'], path: ['commands', 'fill', 'stroke'],
}

function checkVersion(input) {
  if (input?.version !== 1) throw TypeError('独立 SVG 对照仅支持 v1 清单，暂不支持 v2 插件特性')
  for (const key of Object.keys(input)) {
    if (!['version', 'layers', 'board'].includes(key)) throw TypeError(`独立 SVG 对照不支持 $.${key}`)
  }
  const queue = Array.isArray(input.layers) ? input.layers.slice() : []
  while (queue.length) {
    const n = queue.pop()
    if (!n || typeof n !== 'object') continue
    const reject = key => { throw TypeError(`${n.id}：独立 SVG 对照不支持 ${key}，仅支持原始 v1`) }
    const type = n.type ?? 'layer'
    if (!Object.hasOwn(v1, type)) reject(type)
    for (const key of Object.keys(n)) {
      if (!['id', 'name', 'type', 'locked', 'visible', 'transform'].includes(key) && !v1[type].includes(key)) reject(key)
    }
    if (n.font !== undefined && n.font !== FONT) reject(`font ${n.font}`)
    if (Array.isArray(n.radius)) reject('radius 数组')
    if (n.fill != null && typeof n.fill !== 'string') reject('fill 渐变')
    for (const key of Object.keys(n.stroke ?? {})) if (!['color', 'width'].includes(key)) reject(`stroke.${key}`)
    if (Array.isArray(n.children)) for (const child of n.children) queue.push(child)
  }
}

function svg(input) {
  checkVersion(input)
  normalize(input) // 只做 v1 字段及预算校验。几何、变换和顺序均从原始清单读取。
  const {w:width,h:height,dpi}=previewSize(input.board.width,input.board.height)
  budget(width, height)
  let font, size = 0
  const defs = new Map()
  function text(n) {
    font ??= readFontFace()
    const { face } = font, scale = n.size / face.unitsPerEm
    const { glyphs, positions } = face.layout(n.text, { kern: false, liga: false, clig: false })
    if (glyphs.length !== n.text.length) throw Error(`${n.id}.text 仅支持 BMP 一字一形`)
    let x = 0
    const line = glyphs.map((g, i) => {
      const pos = positions[i]
      if (!g.id || g.codePoints.length !== 1 || g.codePoints[0] !== n.text.charCodeAt(i) ||
          pos.xOffset || pos.yOffset || pos.yAdvance || pos.xAdvance !== g.advanceWidth) {
        throw Error(`${n.id}.text[${i}] 缺字或不支持该字形定位`)
      }
      if (!defs.has(g.id)) {
        const path = g.path.toSVG()
        size += path.length
        if (size > 32 << 20) throw RangeError('SVG 字形轮廓超过 32 MiB')
        defs.set(g.id, `<path id="g${g.id}" d="${path}"/>`)
      }
      const start = x
      x += g.advanceWidth
      return `<use xlink:href="#g${g.id}" x="${start}"/>`
    })
    return `<g fill="${n.fill ?? '#000000'}" transform="translate(${n.x} ${n.y}) scale(${scale} ${-scale})">${line.join('')}</g>`
  }
  function draw(n) {
    if (n.visible === false) return ''
    let body
    if (n.children) body = n.children.toReversed().map(draw).join('')
    else if (n.type === 'text') body = text(n)
    else {
      let shape
      switch (n.type) {
        case 'rect': shape = `rect x="${n.x}" y="${n.y}" width="${n.width}" height="${n.height}" rx="${n.radius ?? 0}"`; break
        case 'ellipse': shape = `ellipse cx="${n.cx}" cy="${n.cy}" rx="${n.rx}" ry="${n.ry}"`; break
        case 'line': shape = `line x1="${n.x1}" y1="${n.y1}" x2="${n.x2}" y2="${n.y2}"`; break
        case 'path': shape = `path d="${n.commands.map(c => c.join(' ')).join(' ')}"`; break
        default: throw Error(`${n.id}：SVG 对照不支持 ${n.type}`)
      }
      const stroke = n.stroke ? ` stroke="${n.stroke.color}" stroke-width="${n.stroke.width}"` : ''
      body = `<${shape} fill="${n.fill ?? 'none'}"${stroke}/>`
    }
    return n.transform ? `<g transform="${transform(n.transform)}">${body}</g>` : body
  }
  const body = input.layers.toReversed().map(draw).join('')
  const source = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${width}" height="${height}"><defs>${[...defs.values()].join('')}</defs><g transform="scale(${dpi/72})" stroke-miterlimit="10">${body}</g></svg>`
  const image = png(run('rsvg-convert', ['--background-color=white'], source))
  if (image.width !== width || image.height !== height) throw Error('SVG 栅格尺寸不符')
  return { ...image, fontSha256: font?.info.sha256 }
}

function load(file, allowManifest) {
  const ext = extname(file).toLowerCase(), stat = statSync(file)
  if (!stat.isFile()) throw Error(`输入须为普通文件 ${file}`)
  const limit = ext === '.json' ? 8 : ext === '.png' ? 128 : 32
  if (stat.size > limit << 20) throw RangeError(`输入超过 ${limit} MiB ${file}`)
  const data = readFileSync(file)
  let image, renderer
  if (ext === '.json' && allowManifest) {
    image = svg(JSON.parse(new TextDecoder('utf8', { fatal: true }).decode(data)))
    renderer = 'rsvg-convert'
  } else if (ext === '.png') {
    image = png(data)
    renderer = 'pngtopam'
  } else if (ext === '.pdf' || ext === '.ai') {
    image = pdf(data)
    renderer = 'pdftoppm'
  } else throw TypeError(`输入须为 AI、PDF 或 PNG，右侧还可用 v1 JSON：${file}`)
  const { rgb, ...details } = image
  return { ...image, details: { file, renderer, ...details, sha256: sha(data), pixelSha256: sha(rgb) } }
}

// 只有双方都在边缘、对方颜色落在本地色域内且至少一侧有过渡色，才算疑似抗锯齿。
function edge(image, x, y, target, offset) {
  const { width, height, rgb } = image
  let contrast = 0, mixed = false
  for (let c = 0; c < 3; c++) {
    const center = rgb[(y * width + x) * 3 + c]
    let lo = center, hi = center
    for (let j = Math.max(y - 1, 0); j <= Math.min(y + 1, height - 1); j++) {
      for (let i = Math.max(x - 1, 0); i <= Math.min(x + 1, width - 1); i++) {
        const v = rgb[(j * width + i) * 3 + c]
        lo = Math.min(lo, v)
        hi = Math.max(hi, v)
      }
    }
    if (target[offset + c] < lo - 2 || target[offset + c] > hi + 2) return 0
    if (lo < center && center < hi) mixed = true
    contrast = Math.max(contrast, hi - lo)
  }
  return contrast < 8 ? 0 : mixed ? 2 : 1
}

function region() {
  let minX = Infinity, minY = Infinity, maxX = -1, maxY = -1
  return {
    pixels: 0,
    add(x, y) {
      this.pixels++
      minX = Math.min(minX, x)
      minY = Math.min(minY, y)
      maxX = Math.max(maxX, x)
      maxY = Math.max(maxY, y)
    },
    box() {
      return this.pixels ? { x: minX, y: minY, width: maxX - minX + 1, height: maxY - minY + 1 } : null
    },
  }
}

function compare(a, b) {
  const width = Math.max(a.width, b.width), height = Math.max(a.height, b.height)
  budget(width, height)
  const header = `P6\n${width} ${height}\n255\n`
  const heat = Buffer.alloc(header.length + width * height * 3)
  heat.write(header)
  const aa = region(), significant = region()
  let sizeMismatchPixels = 0
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    const inA = x < a.width && y < a.height, inB = x < b.width && y < b.height
    const k = header.length + (y * width + x) * 3
    if (!inA && !inB) continue
    if (!inA || !inB) {
      sizeMismatchPixels++
      significant.add(x, y)
      heat[k] = heat[k + 2] = 255
      continue
    }
    const i = (y * a.width + x) * 3, j = (y * b.width + x) * 3
    const delta = Math.max(Math.abs(a.rgb[i] - b.rgb[j]), Math.abs(a.rgb[i+1] - b.rgb[j+1]), Math.abs(a.rgb[i+2] - b.rgb[j+2]))
    if (!delta) continue
    const antialias = edge(a, x, y, b.rgb, j) + edge(b, x, y, a.rgb, i) >= 3
    if (antialias) aa.add(x, y)
    else significant.add(x, y)
    heat[k + (antialias ? 2 : 0)] = 96 + Math.round(159 * delta / 255)
  }
  const report = { width, height, changedPixels: aa.pixels + significant.pixels, significantPixels: significant.pixels,
    bbox: significant.box(), antialiasPixels: aa.pixels, antialiasBbox: aa.box(), sizeMismatchPixels }
  return { report, heatmap: run('pnmtopng', [], heat) }
}

/** 同步生成热图。显著差异和疑似抗锯齿分别统计，不代替人工验收。 */
export function diff(left, right, output) {
  if (extname(output).toLowerCase() !== '.png') throw TypeError('差异热图输出须为 .png')
  const target = resolve(output), folder = dirname(target)
  if (lstatSync(target, { throwIfNoEntry: false })) throw Error('热图须用新文件，禁止覆盖输入或已有文件')
  const a = load(resolve(left), false), b = load(resolve(right), true)
  const { report, heatmap } = compare(a, b)
  mkdirSync(folder, { recursive: true })
  const dir = mkdtempSync(join(folder, '.aiq-diff-'))
  try {
    const draft = join(dir, 'heat.png')
    writeFileSync(draft, heatmap)
    linkSync(draft, target) // 若另一个进程抢先创建目标，保留对方文件。
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
  return { left: a.details, right: b.details, ...report, output: target, sha256: sha(heatmap) }
}
