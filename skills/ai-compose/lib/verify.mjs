import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { getValue, readAiBytes, textToArt } from 'ai-file'
import { sha } from './resources.mjs'
import { inspect, textPayload } from './inspect.mjs'
import { pdfBytes } from './pdf.mjs'

function run(command, args, input) {
  const proc = spawnSync(command, args, { input, maxBuffer: 64 << 20, timeout: 30000 })
  if (proc.error) throw proc.error
  if (proc.status !== 0 || proc.stderr.length) throw Error(`${command} ${proc.status} ${proc.stderr.toString().slice(0, 512)}`)
  return proc.stdout
}

function render(file, { width, height }) {
  const w = Math.ceil(width * 2), h = Math.ceil(height * 2)
  const ppm = run('pdftoppm', ['-singlefile', '-r', '144', file])
  const header = Buffer.from(`P6\n${w} ${h}\n255\n`)
  assert.ok(ppm.subarray(0, header.length).equals(header) && ppm.length === header.length + 3*w*h,
    `预览应为 ${w} × ${h} px`)
  return { ppm, pixels: ppm.subarray(header.length), w, h }
}

function rgb(color) {
  return color ? [...Buffer.from(color.slice(1), 'hex')].map(n => n / 255) : null
}

function structure(doc, scene, rows) {
  assert.equal(doc.artboards.length, 1)
  assert.equal(doc.warnings.length, 0, JSON.stringify(doc.warnings).slice(0, 512))
  const art = doc.artboards[0]
  const { name, width, height } = scene.board
  assert.deepEqual([art.name, art.left, art.top, art.right, art.bottom], [name, 0, 0, width, -height])
  const stories = new Set()
  function visit(nodes, actual, parent = null) {
    assert.equal(actual.length, nodes.length, `${parent ?? '画板'} 子对象数量不符`)
    for (const [index, obj] of nodes.entries()) {
      const a = actual[actual.length - index - 1]
      const type = obj.type ?? 'layer'
      const row = { id: obj.id, name: obj.name, parent, index, type, visible: obj.visible, locked: obj.locked, differences: [] }
      rows.push(row)
      function check(field, got, expected, tolerance = 0) {
        const same = (left, right) => Array.isArray(right)
          ? Array.isArray(left) && left.length === right.length && right.every((n, i) => same(left[i], n))
          : typeof right === 'number' ? Number.isFinite(left) && Math.abs(left - right) <= tolerance : left === right
        if (!same(got, expected)) {
          row.differences.push({ field, got, expected })
          throw Error(`${obj.id}.${field} 与清单不符，实际 ${JSON.stringify(got)}，预期 ${JSON.stringify(expected)}`)
        }
      }
      check('type', a.type, type)
      check('id', a.dictionary && getValue(a.dictionary, 'ai-compose:id'), obj.id)
      check('name', type === 'layer' ? a.layerName : a.name, obj.name)
      check('visible', type === 'layer' ? a.visible : !a.hidden, obj.visible)
      check('locked', a.locked, obj.locked)
      if (obj.children) visit(obj.children, a.children, obj.id)
      else if (type === 'path') {
        const closed = obj.commands.at(-1)[0] === 'Z'
        const ops = closed ? obj.commands.slice(0, -1) : obj.commands.slice()
        const [, x, y] = ops[0]
        if (closed && (ops.at(-1).at(-2) !== x || ops.at(-1).at(-1) !== y)) ops.push(['L', x, y])
        check('closed', a.closed, closed)
        check('segments', a.segments.length, ops.length)
        for (const [i, s] of a.segments.entries()) {
          const op = s.kind === 'curve' ? ['C', s.x1, -s.y1, s.x2, -s.y2] : [s.kind === 'move' ? 'M' : 'L']
          check(`segments[${i}]`, [...op, s.x, -s.y], ops[i], .01)
        }
        for (const key of ['fill', 'stroke']) {
          const color = a.style[key]?.color
          check(key, color ? [color.r, color.g, color.b] : null, rgb(key === 'fill' ? obj.fill : obj.stroke?.color), .00001)
        }
        if (obj.stroke) check('stroke.width', a.style.strokeStyle.width, obj.stroke.width, .01)
        Object.assign(row, { closed, segments: ops.length, geometrySha256: sha(JSON.stringify(ops)), fill: obj.fill, stroke: obj.stroke })
      } else {
        const story = doc.text.stories[a.storyIndex]
        assert.ok(story && !stories.has(a.storyIndex), `${obj.id} 缺少独立文字内容`)
        stories.add(a.storyIndex)
        const frame = doc.text.frames[story.frameIds[a.frameIndex]]
        const [line] = story.lines, style = story.chars[0].style
        check('kind', frame.kind, 'point')
        check('text', story.text, obj.text + '\r')
        check('frame', line.frameId, frame.id)
        check('font', style.font?.postScriptName, obj.font)
        check('size', style.size, obj.size, .01)
        check('fill', style.fill?.values, rgb(obj.fill), .00001)
        check('glyphs', line.glyphIds.slice(0, -1), obj.glyphs.map(g => g.id))
        check('positions', line.positions.slice(0, obj.glyphs.length), obj.glyphs.map(g => g.x), .01)
        check('baseline', textToArt(doc.text, frame, line.x, line.y), [obj.x, -obj.y], .01)
        const rad = obj.rotate * Math.PI / 180
        check('rotate', frame.matrix.slice(0, 2), [Math.cos(rad), Math.sin(rad)], .00001)
        Object.assign(row, { text: obj.text, font: obj.font, size: obj.size, fill: obj.fill, baseline: [obj.x, obj.y], rotate: obj.rotate })
      }
    }
  }
  visit(scene.layers, doc.layers)
  assert.equal(doc.text?.stories?.length ?? 0, stories.size)
}

function independent(pgf, scene, reference) {
  const raw = pgf.toString('latin1')
  const states = scene.layers.map(l => (l.visible ? 1 : 0) + (l.locked ? 2 : 6)).join('')
  assert.equal(raw.match(/^%AI5_OpenViewLayers: (\d+)/m)?.[1], states, '视图显隐锁定标记')
  const entries = raw.split(/\r\n?|\n/)
  const lbs = entries.filter(l => l.endsWith(' Lb'))
  assert.equal(lbs.length, scene.layers.length, '图层数')
  for (const [i, l] of scene.layers.entries()) assert.equal(Number(lbs.at(-i-1).split(' ')[0]), +l.visible, `${l.id}.visible`)
  const payload = raw.includes('/AI11TextDocument') ? textPayload(pgf) : null
  let paths = 0, texts = 0
  function count(nodes) {
    for (const o of nodes) {
      if (o.children) count(o.children)
      else if (o.type === 'path') paths++
      else {
        texts++
        const body = Buffer.from('\ufeff' + o.text + '\r', 'utf16le').swap16().toString('latin1').replace(/[\\()]/g, '\\$&')
        assert.ok(payload?.includes(Buffer.from(body, 'latin1')), `${o.id}.text 未在独立解码的 Txt2 中找到`)
      }
    }
  }
  count(scene.layers)
  assert.equal(entries.filter(l => /^[-.\d]+ [-.\d]+ m$/.test(l)).length, paths, '独立路径计数')
  assert.equal(entries.filter(l => l.endsWith(' /StoryIndex ,')).length, texts, '独立文字计数')
  assert.ok(pgf.equals(reference), '私有数据与清单重新生成的原生流不同')
  return { paths, texts, layers: lbs.length, states }
}

export async function verify({ file, dir, scene, font, native, report, preview }) {
  const bytes = readFileSync(file)
  const expected = Buffer.from(readAiBytes(native).container.stream)
  function record(key, fn) {
    const item = report.checks[key]
    try {
      Object.assign(item, fn(), { status: 'passed' })
    } catch (error) {
      // zstd 与 zlib 数据错误也带字符串错误码，仍属于本项检查失败。
      if (error.syscall || error.code === 'ERR_CHILD_PROCESS_STDIO_MAXBUFFER') throw error
      item.status = 'failed'
      item.differences.push(error.message.slice(0, 1024))
    }
  }
  let extracted
  record('privateData', () => {
    extracted = inspect(file)
    assert.ok(extracted.pgf, '缺少 Illustrator 私有数据')
    const { blocks, tag, pgf } = extracted
    return { blocks, compression: tag, pgfSha256: sha(pgf), ...independent(pgf, scene, expected) }
  })
  record('structure', () => {
    if (!extracted?.pgf) throw Error('私有数据缺失或损坏，跳过原生回读')
    const { document, container } = readAiBytes(bytes)
    assert.ok(extracted.pgf.equals(container.stream), '私有流读取结果冲突')
    structure(document, scene, report.objects)
    return { count: report.objects.length, tolerancePt: .01 }
  })
  const ref = join(dir, 'expected.pdf')
  writeFileSync(ref, await pdfBytes(scene, font, null))
  record('pdfRender', () => {
    const { board } = scene
    const page = JSON.parse(run('qpdf', ['--json', '--json-key=pages', '--json-key=qpdf', file]))
    assert.equal(page.pages.length, 1)
    const dict = page.qpdf[1][`obj:${page.pages[0].object}`].value
    const box = [0, 0, board.width, board.height]
    assert.deepEqual(dict['/MediaBox'], box)
    assert.deepEqual(dict['/CropBox'] ?? box, box)
    const { ppm, pixels, w, h } = render(file, board)
    const target = render(ref, board)
    assert.ok(pixels.equals(target.pixels), 'PDF 画面与清单重新绘制结果不一致')
    const text = f => run('pdftotext', ['-enc', 'UTF-8', '-raw', f, '-'])
    assert.ok(text(file).equals(text(ref)), 'PDF 文字层与清单不一致')
    if (preview) writeFileSync(preview, run('pnmtopng', [], ppm))
    return { dpi: 144, pixels: [w,h], pixelSha256: sha(pixels), mediaBox: box }
  })
  const failures = Object.entries(report.checks).filter(([, v]) => v.status === 'failed')
  if (failures.length) throw Error(failures.map(([key,v]) => `${key} ${v.differences.join(' ')}`).join('\n'))
}
