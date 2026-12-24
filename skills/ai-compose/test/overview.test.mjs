import test from 'node:test'
import assert from 'node:assert/strict'
import { PNG } from 'pngjs'
import { overview } from '../lib/overview.mjs'

const rgb = ({ width, data }, x, y) => data.readUIntBE((y * width + x) * 4, 3)

test('白色画板四边有独立描边，RGB 输入可在 add 后立即复用', () => {
  const sheet = overview([{ width: 2, height: 1 }])
  const pixels = Buffer.alloc(24, 255)
  sheet.add(0, pixels, 4, 2)
  pixels.fill(0)
  const png = sheet.finish()
  assert.ok(Buffer.isBuffer(png))
  assert.deepEqual(sheet.finish(), png)
  const image = PNG.sync.read(png)
  const background = rgb(image, 0, 0)
  assert.notEqual(background, 0xffffff)
  const border = rgb(image, 31, 32)
  assert.notEqual(border, background)
  assert.notEqual(border, 0xffffff)
  for (const [x, y, dx, dy] of [[32, 32, -1, 0], [32, 32, 0, -1], [591, 311, 1, 0], [591, 311, 0, 1]]) {
    assert.equal(rgb(image, x, y), 0xffffff)
    assert.equal(rgb(image, x + dx, y + dy), border)
    assert.equal(rgb(image, x + 2 * dx, y + 2 * dy), background)
  }
})

test('细纹按覆盖面积缩小，非整数比例保留通道和边缘', () => {
  const sheet = overview([{ width: 420, height: 1 }])
  const pixels = Buffer.alloc(840 * 2 * 3, Buffer.from([255, 0, 0, 0, 0, 255, 0, 255, 0]))
  sheet.add(0, pixels, 840, 2)
  const image = PNG.sync.read(sheet.finish())
  const y = 32 + Math.floor((16 - 1) / 2)
  assert.equal(rgb(image, 32, y), 0xaa0055)
  assert.equal(rgb(image, 33, y), 0x00aa55)
  assert.equal(rgb(image, 591, y), 0x00aa55)
})

test('32 板逆序添加后按序号排版，异尺寸保持比例，页码从 01 连续到 32', () => {
  const boards = Array.from({ length: 32 }, (_, i) => ({ width: 50 + i, height: [100, 32, 50][i % 3] }))
  const sheet = overview(boards)
  for (let i = boards.length - 1; i >= 0; i--) {
    const { width, height } = boards[i]
    sheet.add(i, Buffer.alloc(width * height * 3, Buffer.from([253, i, 97])), width, height)
  }
  const image = PNG.sync.read(sheet.finish())
  assert.ok(image.width <= 1920 && image.height <= 1920)
  const boxes = new Map()
  for (let y = 0; y < image.height; y++) {
    for (let x = 0; x < image.width; x++) {
      const p = (y * image.width + x) * 4
      if (image.data[p] !== 253) continue
      const i = image.data[p + 1]
      if (!boxes.has(i)) boxes.set(i, { x, y })
      const box = boxes.get(i)
      box.w = x - box.x + 1
      box.h = y - box.y + 1
    }
  }
  assert.equal(boxes.size, 32)
  const glyphs = new Map()
  let previous
  for (const [i, { width, height }] of boards.entries()) {
    const { x, y, w, h } = boxes.get(i)
    assert.ok(Math.abs(w * height - h * width) <= Math.max(width, height) / 2)
    const cx = x + Math.floor(w / 2), cy = y + Math.floor(h / 2)
    if (previous) assert.ok(cy > previous.cy + 1 || (Math.abs(cy - previous.cy) <= 1 && cx > previous.cx))
    previous = { cx, cy }

    // Sample the right pixel of each 2×2 block to allow a half-pixel center offset.
    const number = String(i + 1).padStart(2, '0')
    for (let d = 0; d < 2; d++) {
      let mask = ''
      for (let row = 0; row < 14; row += 2) {
        for (let col = 1; col < 10; col += 2) {
          mask += rgb(image, cx - 12 + d * 14 + col, y + h + 14 + row) === rgb(image, 0, 0) ? '.' : '#'
        }
      }
      assert.ok(mask.includes('#'))
      if (glyphs.has(number[d])) assert.equal(mask, glyphs.get(number[d]))
      glyphs.set(number[d], mask)
    }
  }
  assert.equal(new Set(glyphs.values()).size, 10)
})

test('拒绝无效画板、错长 RGB、越界、缺页和重复页', () => {
  const board = { width: 1, height: 1 }
  for (const bad of [[], Array(33).fill(board), [{ width: Infinity, height: 4 }], [{ width: 1, height: 0 }]]) {
    assert.throws(() => overview(bad), RangeError)
  }
  const sheet = overview([board, board]), pixel = Buffer.alloc(3)
  for (const i of [-1, 0.5, 2]) assert.throws(() => sheet.add(i, pixel, 1, 1), /越界/)
  assert.throws(() => sheet.add(0, pixel, 1, 2), /RGB/)
  assert.throws(() => sheet.add(0, pixel, 2, 0.5), /RGB/)
  sheet.add(0, pixel, 1, 1)
  assert.throws(() => sheet.add(0, pixel, 1, 1), /重复画板 1/)
  assert.throws(() => sheet.finish(), /缺少画板 2/)
})
