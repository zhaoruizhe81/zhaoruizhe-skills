import { PNG } from 'pngjs'

const edge = 1920, gap = 32, caption = 28
const paper = Buffer.from([233, 237, 241])
const rule = Buffer.from([165, 176, 187])
const ink = Buffer.from([56, 71, 85])

// Five bits per row, with tabular spacing for 01–32.
const digits = [
  [14, 17, 17, 17, 17, 17, 14], [4, 12, 4, 4, 4, 4, 14],
  [14, 17, 1, 2, 4, 8, 31], [30, 1, 1, 14, 1, 1, 30],
  [2, 6, 10, 18, 31, 2, 2], [31, 16, 16, 30, 1, 1, 30],
  [6, 8, 16, 30, 17, 17, 14], [31, 1, 2, 4, 8, 8, 8],
  [14, 17, 17, 14, 17, 17, 14], [14, 17, 17, 15, 1, 2, 12],
]

function layout(boards) {
  if (!Array.isArray(boards) || !boards.length || boards.length > 32) throw RangeError('联系表需要 1–32 个画板')
  let w = 48, h = 16
  for (const board of boards) {
    const { width, height } = board ?? {}
    if (![width, height].every(n => Number.isFinite(n) && n > 0)) throw RangeError('画板尺寸无效')
    const side = Math.max(width, height)
    w = Math.max(w, Math.round(width / side * 560))
    h = Math.max(h, Math.round(height / side * 560))
  }

  // Balance the sheet shape and empty slots before scaling to the pixel budget.
  let best = Infinity, columns
  for (let c = 1; c <= boards.length; c++) {
    const rows = Math.ceil(boards.length / c)
    const aspect = c * (w + gap) / (rows * (h + caption + gap))
    const cost = Math.abs(Math.log(aspect / 1.3)) + (c * rows - boards.length) / boards.length
    if (cost < best) { best = cost; columns = c }
  }
  const rows = Math.ceil(boards.length / columns)
  const scale = Math.min(1, ((edge - gap) / columns - gap) / w, ((edge - gap) / rows - gap - caption) / h)
  const cellW = Math.max(24, Math.floor(w * scale)), cellH = Math.max(1, Math.floor(h * scale))
  const width = gap + columns * (cellW + gap), height = gap + rows * (cellH + caption + gap)
  return { width, height, columns, cellW, cellH }
}

// Integrate each output pixel over its source rectangle. In units of 1/w and
// 1/h source pixels, the overlap weights are integers summing to sw * sh.
function sample(src, sw, sh, dst, stride, left, top, w, h) {
  const area = sw * sh
  for (let y = 0; y < h; y++) {
    const y0 = y * sh, y1 = y0 + sh
    let out = ((top + y) * stride + left) * 3
    for (let x = 0; x < w; x++) {
      const x0 = x * sw, x1 = x0 + sw
      let r = 0, g = 0, b = 0
      for (let sy = Math.floor(y0 / h); sy * h < y1; sy++) {
        const dy = Math.min(y1, (sy + 1) * h) - Math.max(y0, sy * h)
        for (let sx = Math.floor(x0 / w); sx * w < x1; sx++) {
          const weight = dy * (Math.min(x1, (sx + 1) * w) - Math.max(x0, sx * w))
          const p = (sy * sw + sx) * 3
          r += src[p] * weight
          g += src[p + 1] * weight
          b += src[p + 2] * weight
        }
      }
      dst[out++] = Math.round(r / area)
      dst[out++] = Math.round(g / area)
      dst[out++] = Math.round(b / area)
    }
  }
}

export function overview(boards) {
  const { width, height, columns, cellW, cellH } = layout(boards)
  const seen = new Uint8Array(boards.length)
  const data = Buffer.alloc(width * height * 3, paper)

  function rect(x, y, w, h, color) {
    for (let row = y; row < y + h; row++) {
      const start = (row * width + x) * 3
      data.fill(color, start, start + w * 3)
    }
  }

  function add(index, pixels, sw, sh) {
    if (!Number.isInteger(index) || index < 0 || index >= seen.length) throw RangeError('画板序号越界')
    if (seen[index]) throw Error(`重复画板 ${index + 1}`)
    if (!Buffer.isBuffer(pixels) || !Number.isSafeInteger(sw) || !Number.isSafeInteger(sh) ||
        sw < 1 || sh < 1 || pixels.length !== sw * sh * 3) throw RangeError('RGB 像素与尺寸不符')

    const scale = Math.min(cellW / sw, cellH / sh)
    const w = Math.max(1, Math.round(sw * scale)), h = Math.max(1, Math.round(sh * scale))
    const cx = gap + (index % columns) * (cellW + gap) + cellW / 2
    const rowTop = gap + Math.floor(index / columns) * (cellH + caption + gap)
    const x = Math.floor(cx - w / 2), y = rowTop + Math.floor((cellH - h) / 2)
    rect(x - 1, y - 1, w + 2, h + 2, rule)
    sample(pixels, sw, sh, data, width, x, y, w, h)

    const number = String(index + 1).padStart(2, '0')
    for (let i = 0; i < 2; i++) {
      const digit = digits[number[i]]
      for (let dy = 0; dy < 7; dy++) {
        for (let dx = 0; dx < 5; dx++) {
          if (digit[dy] & (16 >> dx)) rect(Math.floor(cx) - 12 + i * 14 + dx * 2, y + h + 14 + dy * 2, 2, 2, ink)
        }
      }
    }
    seen[index] = 1
  }

  function finish() {
    const missing = seen.indexOf(0)
    if (missing !== -1) throw Error(`缺少画板 ${missing + 1}`)
    return PNG.sync.write({ width, height, data }, { inputColorType: 2, colorType: 2, inputHasAlpha: false })
  }
  return { add, finish }
}
