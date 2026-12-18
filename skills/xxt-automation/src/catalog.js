const space = 'https://i.mooc.chaoxing.com/space/index'
const pause = () => new Promise(resolve => setTimeout(resolve, 100))

export async function inspect(page, read = () => null) {
  const frames = []
  for (const frame of page.frames()) {
    try {
      const code = await frame.evaluate(() => {
        if (/\/antispiderShowVerify\.ac$/i.test(location.pathname)) return 'MANUAL'
        const titles = new Set([...document.querySelectorAll('.catalog_name')].map(el => el.innerText.trim()))
        const text = (document.body?.innerText || '').split('\n').filter(line => !titles.has(line.trim())).join('\n')
        if (/人脸识别|人脸验证|安全验证|滑动验证|拖动滑块|请输入验证码|请完成验证|人工验证|手动验证/.test(text) ||
            [...document.querySelectorAll('#captcha,.captcha,.geetest_panel')].some(el=>{
              const rect=el.getBoundingClientRect()
              return rect.width>0 && rect.height>0 && getComputedStyle(el).visibility==='visible'
            })) return 'MANUAL'
        if (/^passport\d*\.chaoxing\.com$/.test(location.hostname) || /\/login(?:[./?]|$)/i.test(location.pathname) ||
            /请先登录|登录已失效|重新登录|扫码登录/.test(text) || document.querySelector('input[type=password]')?.getClientRects().length) return 'AUTH'
      })
      const data = code ? null : await frame.evaluate(read)
      frames.push({ frame, code, data })
    } catch (error) {
      if (!frame.isDetached() && !/Execution context was destroyed/.test(error.message)) throw error
    }
  }
  for (const code of ['MANUAL', 'AUTH']) {
    if (frames.some(f => f.code === code)) {
      throw Object.assign(new Error(code === 'AUTH' ? '请重新登录学习通' : '请手动完成验证'), { code })
    }
  }
  return frames
}

function courseRows() {
  const rows = []
  for (const el of document.querySelectorAll('a[href],[data-url],[data-courseid],[courseid]')) {
    const raw = el.dataset.url || el.getAttribute('href')
    let url = URL.parse(raw || '', document.baseURI)
    if (!url) continue
    const params = Object.fromEntries([...url.searchParams].map(([k, v]) => [k.toLowerCase(), v]))
    const cid = params.courseid || el.dataset.courseid || el.getAttribute('courseid')
    const clz = params.clazzid || params.classid || el.dataset.clazzid || el.getAttribute('clazzid')
    if (!cid || !clz) continue
    if (!params.courseid) {
      url = new URL('https://mooc1.chaoxing.com/mooc-ans/visit/stucoursemiddle')
      url.search = new URLSearchParams({ courseid: cid, clazzid: clz, ismooc2: '1', v: '2' })
      const cpi = el.dataset.cpi || el.getAttribute('cpi')
      if (cpi) url.searchParams.set('cpi', cpi)
    }
    if (!/^https?:$/.test(url.protocol) || !/(^|\.)chaoxing\.com$/i.test(url.hostname)) continue
    const card = el.closest('.course,.courseItem,.course-item,.course-list-item,li') || el
    const label = card.querySelector('.course-name,.courseName,.course-cover + h3,h3')
    const name = (label?.title || label?.textContent || el.title || el.textContent).trim()
    if (name) rows.push({ cid, clz, name, url: url.href })
  }
  return { rows, empty: /暂无课程|暂无加入的课程|还没有课程/.test(document.body?.innerText) }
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
async function collect(page, read, tab, previous = '', opened=false) {
  let clicked = opened || !!previous, last, since
  const end = Date.now() + 20000
  while (Date.now() < end) {
    const frames = await inspect(page, read)
    const rows = frames.flatMap(f => f.data.rows)
    const signature = JSON.stringify(rows)
    if (signature !== last) {
      last = signature
      since = Date.now()
    }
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
      if (Date.now() - since >= 500) return { rows, signature, frames }
    } else if (!clicked) {
      for (const { frame } of frames) {
        const link = frame.getByText(tab).filter({visible:true}).first()
        if (await link.isVisible().catch(e=>{if (!frame.isDetached()) throw e; return false})) {
          await link.click({ timeout: 5000 })
          clicked = true
          break
        }
      }
    }
    if (!rows.length && frames.some(f => f.data.empty) && Date.now() - since >= 500) return { rows, frames: [] }
    await pause()
  }
  throw Object.assign(new Error(previous ? '课程翻页后内容未更新' : `等待${read === courseRows ? '课程' : '章节'}列表超时`), {code:'STRUCTURE'})
}

export async function listCourses(page) {
  await page.goto(space, { waitUntil: 'domcontentloaded' })
  // 部分学校默认加载收件箱，等首页初始化后再切换，避免默认导航覆盖点击。
  let opened=false
  if (await page.getByText('收件箱',{exact:true}).count()) {
    await page.waitForLoadState('load')
    const tab = page.getByText('课程',{exact:true}).filter({visible:true}).first()
    if (await tab.isVisible()) { await tab.click(); opened=true }
  }
  const courses = new Map(), seen = new Set()
  let previous
  while (true) {
    const { rows, frames, signature } = await collect(page, courseRows, /^(我的)?课程$/, previous, opened)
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
    if (!next) return [...courses.values()]
    previous = signature
    await next.click({ timeout: 5000 })
  }
}

export async function chapters(page, course) {
  await page.goto(course.url, { waitUntil: 'domcontentloaded' })
  return (await collect(page, chapterRows, /^章节$/)).rows
}

export async function openChapter(page, course, chapter) {
  const frames = await inspect(page, chapterRows)
  const match = frames.find(f => f.data.rows.some(row => row.id === chapter.id))
  if (!match) throw Object.assign(new Error(`${course.name} 未找到章节 ${chapter.id}`), {code:'STRUCTURE'})
  const { frame } = match
  const ids = [chapter.id, `cur${chapter.id}`].map(id => `[id=${JSON.stringify(id)}]`)
  const item = frame.locator(`.chapter_item:is(${ids.join(',')}):not(:has(.chapter_item))`)
  const before = frame.url(), top = page.url()
  const existing = new Set(page.frames())
  let popup
  const opened = p => { popup = p }
  page.on('popup', opened)
  try {
    await item.click({ timeout: 5000 })
    const end = Date.now() + 15000
    while (Date.now() < end) {
      const target = popup || page
      if (target.url() !== 'about:blank') {
        await target.waitForLoadState('domcontentloaded')
        await inspect(target)
        if (popup && popup !== target) continue
        if (popup || page.url() !== top || frame.url() !== before ||
            page.frames().some(f => !existing.has(f) && /study|knowledge|studentstudy/i.test(f.url()))) return target
      }
      await pause()
    }
    throw Object.assign(new Error(`章节 ${chapter.id} 未打开学习页`), {code:'STRUCTURE'})
  } finally {
    page.off('popup', opened)
  }
}
