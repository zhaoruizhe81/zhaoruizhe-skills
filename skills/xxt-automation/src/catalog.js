import { detect, readFrames } from './detection.js'
const space = 'https://i.mooc.chaoxing.com/space/index'
const pause = () => new Promise(resolve => setTimeout(resolve, 100))
const snapshots = new WeakMap()
export const courseSnapshot = page => snapshots.get(page)

export async function inspect(page, read = () => null) {
  const frames = await readFrames(page, async frame => {
    const signal = await detect(frame)
    if (!signal) return
    const { code } = signal
    const data = code ? null : await frame.evaluate(read)
    return { frame, code, data }
  })
  for (const code of ['MANUAL', 'AUTH']) {
    if (frames.some(f => f.code === code)) {
      throw Object.assign(new Error(code === 'AUTH' ? '请重新登录学习通' : '请手动完成验证'), { code })
    }
  }
  return frames
}

function courseRows() {
  const rows = []
  const visible = globalThis.__xxtVisible
  if (!/(^|\.)chaoxing\.com$/i.test(location.hostname)) return { rows, empty:false }
  for (const el of document.querySelectorAll('a[href],[data-url],[data-courseid],[courseid]')) {
    if (el.closest('[data-timetable],.timetable,.course-schedule,.courseTable,.classTable')) continue
    const raw = el.dataset.url || el.getAttribute('href')
    let url = URL.parse(raw || '', document.baseURI)
    if (!url) continue
    const params = Object.fromEntries([...url.searchParams].map(([k, v]) => [k.toLowerCase(), v]))
    const cid = params.courseid || el.dataset.courseid || el.getAttribute('courseid')
    const clz = params.clazzid || params.classid || el.dataset.clazzid || el.getAttribute('clazzid')
    if (!/^\d+$/.test(cid) || !/^\d+$/.test(clz)) continue
    if (!params.courseid) {
      url = new URL('https://mooc1.chaoxing.com/mooc-ans/visit/stucoursemiddle')
      url.search = new URLSearchParams({ courseid: cid, clazzid: clz, ismooc2: '1', v: '2' })
      const cpi = el.dataset.cpi || el.getAttribute('cpi')
      if (cpi) url.searchParams.set('cpi', cpi)
    }
    if (!/^https?:$/.test(url.protocol) || !/(^|\.)chaoxing\.com$/i.test(url.hostname)) continue
    const card = el.closest('.course,.courseItem,.course-item,.course-list-item,li') || el
    if (!visible(el) && !visible(card)) continue
    const label = card.querySelector('.course-name,.courseName,.course-cover + h3,h3')
    const name = (label?.title || label?.textContent || el.title || el.textContent).trim()
    if (name) rows.push({ cid, clz, name, url: url.href })
  }
  const walker = document.createTreeWalker(document.body ?? document,NodeFilter.SHOW_TEXT)
  let empty=false, timetable=false
  for (let node; (node=walker.nextNode());) {
    const text=node.data.trim()
    if (!/课程|课表/.test(text) || !visible(node.parentElement)) continue
    if (/^(?:暂无(?:已加入的?|加入的?|在学的?)?课程|还没有(?:加入)?课程|您还没有加入任何课程)[。！!~～]?$/.test(text)) empty=true
    if (/^(?:我的)?课表$/.test(text) && !node.parentElement.closest('nav,[role=navigation],[role=tab],.menu,.nav,button,a')) timetable=true
  }
  return {rows,empty,timetable}
}

// Prefer the actual navigation entry over a timetable link or a course named “课程”.
async function courseEntry(frames) {
  for (const text of ['课程','我的课程']) {
    for (const {frame} of frames) {
      if (!/^https:\/\/(?:[\w-]+\.)*chaoxing\.com\//i.test(frame.url())) continue
      const entries=frame.getByText(text,{exact:true}).filter({visible:true})
      const i=await entries.evaluateAll(nodes=>{
        const candidates=nodes.filter(el=>globalThis.__xxtVisible(el) &&
          !el.closest('[data-courseid],[courseid],a[href*="courseid=" i],.course-item,.courseItem,.course-name,.courseName'))
        const nav=candidates.find(el=>el.closest('nav,[role=navigation],[role=tab],.nav,.menu,[class*=sidebar i]'))
        return nodes.indexOf(nav ?? candidates.find(el=>el.closest('button,a,[onclick],li,[role=button]')) ?? candidates[0])
      })
      if (i>=0) return entries.nth(i)
    }
  }
}

function chapterRows() {
  const rows = []
  for (const item of document.querySelectorAll('.chapter_item[id]')) {
    const id = item.id.replace(/^cur/, '')
    if (!id || item.querySelector('.chapter_item')) continue
    const name = (item.querySelector('.catalog_name') || item).textContent.trim()
    const done = !!item.querySelector('.catalog_state[class*="icon_yiwanc"]')
    const count = item.querySelector('.catalog_points_yi')?.textContent.trim()
    rows.push({ id, name, done, ...(/^\d+$/.test(count) ? {points:Number(count)} : {}) })
  }
  return { rows, empty: /暂无章节|暂无目录/.test(document.body?.innerText) }
}

// 等待 iframe 中的数据稳定，翻页时排除仍未替换的上一页。
async function collect(page, read, tab, previous = '', {timeoutMs=20000,verify=false}={}) {
  let clicked = !!previous, last, since, unstable = 0, menuChecked=false
  const timetableFrames=new Map()
  const start=Date.now(), end = start + timeoutMs
  while (Date.now() < end) {
    let frames
    try { frames = await inspect(page, read) }
    catch (e) {
      // A course can swap several frames during initialisation. Retry only the read within this navigation.
      if (!e.unstableFrame || ++unstable > 3 || page.isClosed()) throw e
      last = undefined
      await new Promise(resolve => setTimeout(resolve, 250 * unstable))
      continue
    }
    if (read===courseRows && !clicked && !menuChecked) {
      const entry=await courseEntry(frames)
      if (entry) {
        for (const {frame,data} of frames) {
          if (data.timetable) timetableFrames.set(frame, JSON.stringify(data.rows))
        }
        await entry.click({timeout:5000})
        clicked=true
        last=undefined
        await pause()
        continue
      }
      // A timetable may already contain links with valid course IDs.
      if (frames.some(f=>f.data.timetable)) { await pause(); continue }
      menuChecked=frames.some(f=>f.data.rows.length) && Date.now()-start>=500
    }
    // The previous timetable can remain visible while the course iframe is being replaced.
    if (timetableFrames.size) frames=frames.filter(({frame,data})=>
      !data.timetable || timetableFrames.get(frame)!==JSON.stringify(data.rows))
    const rows = frames.flatMap(f => f.data.rows)
    const signature = JSON.stringify(rows)
    const empty=frames.some(f=>f.data.empty)
    const observation=rows.length?signature:empty?'empty':'loading'
    if (observation !== last) {
      last = observation
      since = Date.now()
    }
    const settled=()=>Date.now()-since>=500 && (!verify || Date.now()-start>=1000)
    if (rows.length && signature !== previous) {
      for (const { frame, data } of frames) {
        if (read === courseRows && data.rows.length) {
          const moved = await frame.evaluate(() => {
            const before = window.scrollY
            window.scrollTo({top:document.body.scrollHeight,behavior:'instant'})
            return window.scrollY !== before
          })
          // 滚动事件可能在下一帧才追加课程，滚动前的快照不能作为稳定结果。
          if (moved) since = Date.now()
        }
      }
      if (settled()) return { rows, signature, frames:frames.filter(f=>f.data.rows.length) }
    } else if (!clicked && read!==courseRows) {
      for (const { frame } of frames) {
        const link = frame.getByText(tab).filter({visible:true}).first()
        if (await link.isVisible().catch(e=>{if (!frame.isDetached()) throw e; return false})) {
          await link.click({ timeout: 5000 })
          clicked = true
          break
        }
      }
    }
    if (!rows.length && empty && !previous && settled()) return { rows, frames: [] }
    await pause()
  }
  throw Object.assign(new Error(previous ? '课程翻页后内容未更新' : `等待${read === courseRows ? '课程' : '章节'}列表超时`), {code:'STRUCTURE'})
}

export async function listCourses(page,{verify=false,firstOnly=false,timeoutMs=20000}={}) {
  snapshots.delete(page)
  const response=await page.goto(space,{waitUntil:'load',timeout:timeoutMs})
  if (!response?.ok()) {
    await inspect(page)
    throw Object.assign(new Error('个人空间加载失败'),{code:'STRUCTURE'})
  }
  const courses = new Map(), seen = new Set()
  let previous
  while (true) {
    const { rows, frames, signature } = await collect(page,courseRows,null,previous,{verify:verify&&!previous,timeoutMs})
    if (verify && !/^https:\/\/i\.mooc\.chaoxing\.com\/space\//.test(page.url()))
      throw Object.assign(new Error('未能确认个人空间'),{code:'STRUCTURE'})
    if (firstOnly) return rows
    if (seen.has(signature)) throw Object.assign(new Error('课程分页重复'), {code:'STRUCTURE'})
    seen.add(signature)
    for (const row of rows) courses.set(`${row.cid}:${row.clz}`, row)
    let next
    for (const { frame } of frames) {
      const button = frame.locator('a[rel=next],.next,.layui-laypage-next,[title="下一页"],a:text-is("下一页"),button:text-is("下一页"),:text-is("加载更多")')
        .filter({ visible: true }).first()
      if (await button.count() && !await button.evaluate(el => !!el.closest('[disabled],[aria-disabled=true],.disabled,.layui-disabled'))) {
        next = button
        break
      }
    }
    if (!next) {
      const result=[...courses.values()]
      snapshots.set(page,result)
      return result
    }
    previous = signature
    await next.click({ timeout: 5000 })
  }
}

export async function chapters(page, course) {
  await page.goto(course.url, { waitUntil: 'domcontentloaded' })
  return (await collect(page, chapterRows, /^章节$/)).rows
}

export async function chapterEntry(page, course, chapter) {
  const frames = await inspect(page, chapterRows)
  const match = frames.find(f => f.data.rows.some(row => row.id === chapter.id))
  if (!match) throw Object.assign(new Error(`${course.name} 未找到章节 ${chapter.id}`), {code:'STRUCTURE'})
  const { frame } = match
  const ids = [chapter.id, `cur${chapter.id}`].map(id => `[id=${JSON.stringify(id)}]`)
  const item = frame.locator(`.chapter_item:is(${ids.join(',')}):not(:has(.chapter_item))`)
  return {frame,item}
}

export async function openChapter(page, course, chapter, inspectTarget=inspect) {
  const {frame,item} = await chapterEntry(page,course,chapter)
  const before = frame.url(), top = page.url()
  const existing = new Set(page.frames())
  let popup
  const opened = p => { popup = p }
  page.on('popup', opened)
  try {
    await item.click({ timeout: 5000 })
    const end = Date.now() + 15000
    let retries = 0
    while (Date.now() < end) {
      const target = popup || page
      if (target.url() !== 'about:blank') {
        await target.waitForLoadState('domcontentloaded')
        let visible
        try { visible = await inspectTarget(target) }
        catch (error) {
          // 多层课件在首次打开时会连续替换 iframe，只重读已打开的页面。
          if (!error.unstableFrame || ++retries > 3) throw error
          await pause()
          continue
        }
        if (popup && popup !== target) continue
        if (popup || page.url() !== top || frame.url() !== before ||
            visible.some(({frame:f}) => !existing.has(f) && /study|knowledge|studentstudy/i.test(f.url()))) return target
      }
      await pause()
    }
    throw Object.assign(new Error(`章节 ${chapter.id} 未打开学习页`), {code:'STRUCTURE'})
  } finally {
    page.off('popup', opened)
  }
}
