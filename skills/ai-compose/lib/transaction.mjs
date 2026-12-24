import { createHash } from 'node:crypto'
import { readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { extname, resolve } from 'node:path'
import { acquire, digest, recoverPublication } from './publish.mjs'

function pathsFor(path) {
  const file = resolve(path)
  if (extname(file).toLowerCase() !== '.ai') throw Error('需要 .ai 文件路径')
  const stem = file.slice(0, -3), preview = stem + '.preview.png'
  const report = stem + '.report.json', receipt = stem + '.verify.json'
  const overview=stem+'.overview.png'
  return { file, preview, overview, report, receipt, lock: stem + '.aiq-lock',
    legacy: { targets: [receipt,file,preview,report], remove:0 },
    compose: { targets: [receipt, file, preview, overview, report], remove: 0, optional:3 },
    verify: { targets: [receipt] } }
}

function requireMatch(value, message) {
  if (!value) throw Object.assign(Error(message), { code: 'AIQ_MISMATCH' })
}

function checkReport(report, paths, build) {
  const ai = report?.artifacts?.ai
  requireMatch(report?.command === (build ? 'compose' : 'verify') && typeof report.runId === 'string' && report.runId &&
    (report.status === 'local-passed' || (!build && report.status === 'review')), '报告命令、批次或状态无效')
  requireMatch(ai?.path === paths.file && ai.sha256 && ai.sha256 === report.input?.aiSha256, '报告与 AI 文件不符')
  if (build) requireMatch(report.artifacts.preview?.path === paths.preview && report.artifacts.preview.sha256, '生成报告与预览路径不符')
  if(build && report.artifacts.overview) requireMatch(report.artifacts.overview.path===paths.overview && report.artifacts.overview.sha256 &&
    report.artifacts.overview.sha256===report.checks?.pdfRender?.overviewSha256,'生成报告与总览不符')
}

function readReport(path, hash) {
  const data = readFileSync(path)
  requireMatch(createHash('sha256').update(data).digest('hex') === hash, `报告已改变 ${path}`)
  try { return JSON.parse(data) } catch { requireMatch(false, `报告 JSON 损坏 ${path}`) }
}

// 只从同名文件读取证据。报告记录的路径仅用于比较，绝不据此打开其他文件。
function generation(paths, verify) {
  const reportHash = digest(paths.report), previewHash = digest(paths.preview)
  if (reportHash === null && previewHash === null) return { status: 'unlinked', runId: null }
  requireMatch(reportHash && previewHash, '生成报告或预览缺失，请核对同名产物')
  const build = readReport(paths.report, reportHash)
  checkReport(build, paths, true)
  requireMatch(build.runId !== verify.runId, '生成与复查批次重复')
  requireMatch(build.input.sha256 === verify.input.sha256, '清单摘要与生成报告不符')
  requireMatch(build.input.aiSha256 === verify.input.aiSha256, 'AI 摘要与生成报告不符')
  requireMatch(build.artifacts.preview.sha256 === previewHash, '预览摘要与生成报告不符')
  const overview=build.artifacts.overview
  if(verify.boards?.length>1 || overview)requireMatch(overview && overview.sha256===digest(paths.overview) &&
    overview.sha256===verify.checks.pdfRender.overviewSha256,'总览缺失或与本轮复查不符')
  return { status: 'linked', runId: build.runId, report: { path: paths.report, sha256: reportHash },
    preview: { path: paths.preview, sha256: previewHash }, ...(overview?{overview}:{}) }
}

export function begin({ file, manifest, build }) {
  const paths = pathsFor(file)
  const layout = build ? paths.compose : paths.verify
  const tx = acquire(paths.lock, layout.targets)
  const sidecar = build ? paths.receipt : paths.report
  let originalReport, originalOverview
  try {
    originalReport = digest(sidecar)
    if(build) originalOverview=digest(paths.overview)
  } catch (e) { tx.close(); throw e }
  return {
    commit(entries, report) {
      checkReport(report, paths, build)
      const changes = build ? [[null, paths.receipt], ...entries] : entries
      if(build && !report.artifacts.overview)changes.splice(3,0,[null,paths.overview])
      if(build && originalOverview!==null){
        const hash=digest(paths.report)
        const previous=hash && readReport(paths.report,hash)
        requireMatch(previous?.command==='compose' && previous.artifacts?.overview?.path===paths.overview &&
          previous.artifacts.overview.sha256===originalOverview,'同名总览不属于上次生成结果，请先核对文件')
      }
      if (changes.length !== layout.targets.length || changes.some((e, i) => e[1] !== layout.targets[i])) {
        throw Error('发布文件与事务目标不一致')
      }
      if (build && originalReport !== null) {
        // 同名普通 JSON 可能是用户的清单，不能仅凭扩展名删除。
        const old = readReport(paths.receipt, originalReport)
        requireMatch(old?.command === 'verify' && old.runId && old.artifacts?.ai?.sha256, `同名文件不是复查报告 ${paths.receipt}`)
      } else if (!build) {
        report.generation = generation(paths, report)
        requireMatch((report.generation.report?.sha256 ?? null) === originalReport, '复查期间生成报告已改变')
      }
      const receipt = entries.at(-1)[0]
      const text = JSON.stringify(report, null, 2) + '\n'
      writeFileSync(receipt, text)
      // 生成在切换前检查暂存文件，落报告前改查正式文件。复查始终核对磁盘原件。
      tx.commit(changes, published => {
        requireMatch(digest(realpathSync(manifest)) === report.input.sha256, '发布期间清单已改变')
        const staged = build && !published
        requireMatch(digest(staged ? entries[0][0] : paths.file) === report.input.aiSha256, '发布期间 AI 文件已改变')
        if (build) {
          if (staged) requireMatch(digest(paths.receipt) === originalReport, '旧复查报告已改变')
          requireMatch(digest(staged ? entries[1][0] : paths.preview) === report.artifacts.preview.sha256, '发布期间预览已改变')
          if(staged) requireMatch(digest(paths.overview)===originalOverview,'发布期间原总览已改变')
          if(!staged || report.artifacts.overview)requireMatch(digest(staged?changes[3][0]:paths.overview)===(report.artifacts.overview?.sha256??null),'发布期间总览已改变')
        } else {
          if(report.generation.overview)requireMatch(digest(paths.overview)===report.generation.overview.sha256,'复查期间总览已改变')
          requireMatch(digest(paths.report) === originalReport && digest(paths.preview) === (report.generation.preview?.sha256 ?? null),
            '发布期间生成报告或预览已改变')
        }
        if (!published) requireMatch(readFileSync(receipt, 'utf8') === text, '暂存报告已改变')
      })
    },
    close: tx.close,
  }
}

export function recover(file) {
  const paths = pathsFor(file)
  const status = recoverPublication(paths.lock, [paths.compose, paths.verify, paths.legacy], layout => {
    const build = layout !== paths.verify
    const report = JSON.parse(readFileSync(build ? paths.report : paths.receipt))
    checkReport(report, paths, build)
    requireMatch(digest(paths.file) === report.input.aiSha256, '恢复时 AI 文件摘要不符')
    if(layout===paths.compose)requireMatch(digest(paths.overview)===(report.artifacts.overview?.sha256??null),'恢复时总览摘要不符')
    if (build) requireMatch(digest(paths.preview) === report.artifacts.preview.sha256, '恢复时预览摘要不符')
    else requireMatch(JSON.stringify(generation(paths, report)) === JSON.stringify(report.generation), '恢复时生成批次不符')
  })
  return { status, file: paths.file }
}
