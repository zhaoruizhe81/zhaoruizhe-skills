import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { readAiBytes } from 'ai-file'
import { inspect, textPayload } from '../lib/inspect.mjs'
import { sha } from '../lib/resources.mjs'

const project = resolve(import.meta.dirname, '..')
const fixtures = JSON.parse(readFileSync(join(project, 'test/fixtures/illustrator.json'), 'utf8'))
const round = n => +n.toFixed(5)

function storyInfo(text, object, index) {
  assert.equal(object.storyIndex, index, '文字对象与故事顺序不符')
  const story = text.stories[index]
  assert.equal(story.frameIds.length, 1)
  const frame = text.frames[story.frameIds[object.frameIndex]]
  assert.equal(frame.kind, 'point')
  assert.deepEqual(frame.matrix.slice(0, 4), [1, 0, 0, 1])
  assert.equal(story.lines.length, 1)
  const [{ frameId, glyphIds, positions }] = story.lines
  assert.equal(frameId, frame.id)
  assert.equal(story.text.at(-1), '\r')
  assert.equal(glyphIds.length, story.text.length)
  assert.equal(positions.length, story.text.length + 1)
  assert.ok(glyphIds.every(id => id > 0) && positions.every(Number.isFinite))
  const space = glyphIds.at(-1)
  for (let i = 0; i < story.text.length; i++) if (story.text[i] === ' ') assert.equal(glyphIds[i], space)
  const { font, size } = story.chars[0].style
  return { text: story.text.slice(0, -1), font: font.postScriptName, size, anchor: frame.anchor,
    offset: frame.matrix.slice(4), space, advance: round(positions.at(-1) - positions.at(-2)) }
}

function nativeInfo(bytes, { pgf, blocks, tag }) {
  if (!pgf) {
    assert.equal(blocks, 0)
    return null
  }
  const { document: doc, container } = readAiBytes(bytes)
  assert.ok(pgf.equals(container.stream), 'qpdf 与 ai-file 读出的 PGF 不一致')
  assert.equal(tag, '%AI24_ZStandard_Data')
  assert.equal(container.privateInfo.numBlocks, blocks)
  assert.equal(container.privateInfo.roundtripVersion, 24)
  assert.deepEqual(doc.warnings, [])
  const boards = doc.artboards.map(b => [b.name, ...[b.left, b.top, b.right, b.bottom].map(round)])
  const objects = {}, hiddenPaths = [], stories = []
  function visit(o) {
    objects[o.type] = (objects[o.type] ?? 0) + 1
    switch (o.type) {
      case 'layer': return [o.layerName, o.visible, o.children.map(visit)]
      case 'group': return { group: o.children.map(visit) }
      case 'path': {
        if (o.hidden) hiddenPaths.push(o.name)
        const s = o.segments
        return { path: [s.length, s.filter(p => p.kind === 'curve').length, o.closed, round(s[0].x), round(s[0].y)] }
      }
      case 'text': {
        const index = stories.length
        stories.push(storyInfo(doc.text, o, index))
        return { text: index }
      }
      default: throw Error(`意外对象 ${o.type}`)
    }
  }
  const layers = doc.layers.map(visit)
  assert.equal(doc.text?.stories.length ?? 0, stories.length)
  assert.equal(doc.text?.frames.length ?? 0, stories.length)
  const view = pgf.toString('latin1').match(/^%AI5_OpenViewLayers: (\d+)/m)?.[1]
  return { pgfSha256: sha(pgf), blocks, creatorVersion: container.privateInfo.creatorVersion, boards,
    view, layers, objects, hiddenPaths, txt2Bytes: doc.text ? textPayload(pgf).length : 0, stories }
}

function observe(file, bytes) {
  const data = inspect(file)
  const options = { encoding: 'utf8', timeout: 30000 }
  const creator = execFileSync('pdfinfo', [file], options).match(/^Creator:\s+(.+)$/m)?.[1] ?? null
  const text = execFileSync('pdftotext', ['-raw', file, '-'], options)
  const placeholder = /saved without PDF Content/.test(text)
  const pdf = { creator, pages: data.pages, mediaBox: data.mediaBox,
    contentSha256: sha(Buffer.from(data.contents, 'latin1')), placeholder,
    text: placeholder ? null : text.replace(/\s/g, '') }
  return { pdf, native: nativeInfo(bytes, data) }
}

export function checkSample(root, sample, optional = false) {
  const file = join(root, sample.file)
  const row = { id: sample.id, file: sample.file, expectedSha256: sample.sha256 }
  try {
    const stat = statSync(file, { throwIfNoEntry: false })
    if (!stat) return { ...row, status: optional ? 'skipped' : 'failed', reason: '缺少样本' }
    assert.ok(stat.isFile() && stat.size <= 32 << 20, '需要 32 MiB 以内的普通文件')
    const bytes = readFileSync(file)
    row.sha256 = sha(bytes)
    assert.equal(row.sha256, sample.sha256, '文件 SHA-256 不符，未解析')
    row.actual = observe(file, bytes)
    assert.deepEqual(row.actual, sample.expected)
    return { ...row, status: 'passed' }
  } catch (error) {
    return { ...row, status: 'failed', reason: error.message.replaceAll(file, sample.file).slice(0, 1600) }
  }
}

function run(args) {
  let root, webRoot
  while (args.length) {
    const arg = args.shift()
    if (arg === '--root' && !root && args[0] && !args[0].startsWith('-')) root = args.shift()
    else if (arg === '--web-root' && !webRoot && args[0] && !args[0].startsWith('-')) webRoot = args.shift()
    else if (!arg.startsWith('-') && !root) root = arg
    else throw Error('用法 node scripts/compat.mjs [--root DIR] [--web-root DIR]')
  }
  const base = resolve(root ?? join(project, 'out'))
  const references = existsSync(join(base, 'references')) ? join(base, 'references') : base
  const history = webRoot ? resolve(webRoot) : base
  const adobe = fixtures.adobe.map(s => checkSample(references, s))
  const web = fixtures.web.map(s => checkSample(history, s, !webRoot))
  const rows = [...adobe, ...web]
  const failed = rows.filter(r => r.status === 'failed').length
  const skipped = rows.filter(r => r.status === 'skipped').length
  // 历史观察绑定固定输入，即使该文件在本机缺失，也不改变观察记录。
  const observations = [...fixtures.adobe, ...fixtures.web].map(({ id, sha256, web }) => ({ id, sha256, ...web }))
  return { status: failed ? 'failed' : 'local-passed', offline: {
    passed: rows.length - failed - skipped, failed, skipped, adobe, web },
    history: { ...fixtures.history, observations } }
}

if (process.argv[1] && resolve(process.argv[1]) === import.meta.filename) {
  try {
    const report = run(process.argv.slice(2))
    process.stdout.write(JSON.stringify(report, null, 2) + '\n')
    if (report.offline.failed) process.exitCode = 1
  } catch (error) {
    process.stderr.write(error.message + '\n')
    process.exitCode = 2
  }
}
