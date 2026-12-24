import test from 'node:test'
import assert from 'node:assert/strict'
import { deflateSync, zstdCompressSync } from 'node:zlib'
import { unpack, paths, textPayload } from '../lib/inspect.mjs'

test('跨块拼接后再解压，支持拆开的标记、Zstandard、deflate 和明文', () => {
  const pgf = Buffer.from('%!PS-Adobe-3.0\r%%EOF\r')
  for (const [tag, encode] of [['%AI24_ZStandard_Data', zstdCompressSync], ['%AI12_CompressedData', deflateSync]]) {
    const bytes = Buffer.concat([Buffer.from(tag), encode(pgf)])
    assert.deepEqual(unpack(Array.from(bytes, x => Buffer.from([x]))), { tag, pgf })
    assert.throws(() => unpack([bytes.subarray(0, -3)]))
  }
  assert.deepEqual(unpack([pgf]), { tag: 'plain', pgf })
  assert.throws(() => unpack([Buffer.from('unknown')]), /未知私有块/)
})

test('ASCII85 处理零块、尾组和续行，拒绝非法数字与截断', () => {
  const read = body => textPayload(Buffer.from(`/AI11TextDocument :\r/ASCII85Decode ,\r%${body}~>`))
  assert.deepEqual(read('z87cU\r% RDZ'), Buffer.concat([Buffer.alloc(4), Buffer.from('Hello')]))
  for (const bad of ['!', '!z', 'v!', 'uuuuu']) assert.throws(() => read(bad))
  assert.throws(() => textPayload(Buffer.from('no text')), /缺少/)
})

test('独立检查分组、中文层名、曲线手柄，拒绝未闭合分组和残缺路径', () => {
  const prefix = '0 1 1 1 0 0 0 Lb\r(\\345\\233\\276) Ln\ru\r0 1 1 0 1 0 0 Xa\r'
  const read = body => paths(Buffer.from(prefix + body))
  const path = '1 2 m\r3 4 L\r5 6 7 8 9 10 c\rf\r'
  assert.deepEqual(read(path + 'U'), [{ name: '图', visible: false, paths: [{ depth: 1,
    color: [1, 0, 0], anchors: [[1, 2], [3, 4], [9, 10]], curves: [[5, 6, 7, 8]] }] }])
  for (const bad of [path, '1 2 m\rU', '1 2 m\r3 4 c\rf\rU', '1 2 m\r2 3 m\rf\rU']) assert.throws(() => read(bad))
})
