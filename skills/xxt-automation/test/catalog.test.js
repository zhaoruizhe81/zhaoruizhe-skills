import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { chapters, listCourses, openChapter } from '../src/catalog.js'
import { unstableFrame } from '../src/detection.js'

let browser
before(async () => { browser = await chromium.launch({ channel: 'chromium', headless: true }) })
after(async () => browser?.close())

const space = 'https://i.mooc.chaoxing.com/space/index'
const course = { cid: '01', clz: '02', name: '示例', url: 'https://fixture.chaoxing.com/course?courseId=01&clazzId=02&cpi=abc' }

async function fixture(t, routes) {
  const context = await browser.newContext({ serviceWorkers: 'block' })
  t.after(() => context.close())
  await context.route('**/*', route => {
    const body = routes[route.request().url()]
    return body == null ? route.abort() : route.fulfill({ contentType: 'text/html; charset=utf-8', body })
  })
  return context.newPage()
}

test('个人空间动态加载跨域课程，翻页保留不同班级并去重', async t => {
  const card = `<a href="${course.url}">示例</a>`
  const page = await fixture(t, {
    [space]: `<button onclick="this.outerHTML='<iframe src=https://fixture.chaoxing.com/list></iframe>'">我的课程</button>`,
    'https://fixture.chaoxing.com/list': `<main></main><script>
      setTimeout(() => document.querySelector('main').innerHTML = '${card}<button onclick="more(this)">下一页</button>', 120)
      function more(button) {
        button.disabled = true
        setTimeout(() => button.insertAdjacentHTML('beforebegin', '${card}<a href="/course?courseid=01&clazzid=03">示例二班</a>'), 650)
      }
    </script>`
  })
  assert.deepEqual(await listCourses(page), [course, {
    cid: '01', clz: '03', name: '示例二班', url: 'https://fixture.chaoxing.com/course?courseid=01&clazzid=03'
  }])
})

test('课表中已有课程链接，迟到的新列表仍取代课表，点击无反应不能通过复核', async t => {
  const page=await fixture(t,{
    [space]:`<nav><button>课表</button><button onclick="openList()">课程</button>消息</nav>
      <main><h2>课表</h2><a href="/course?courseid=9&clazzid=9">课表链接</a></main>
      <script>function openList(){if(!sessionStorage.block) setTimeout(()=>document.querySelector('main').innerHTML='<a href="${course.url}">示例</a>',1200)}</script>`
  })
  assert.deepEqual(await listCourses(page,{verify:true}),[course])
  await page.evaluate(()=>sessionStorage.block='1')
  await assert.rejects(listCourses(page,{verify:true,timeoutMs:1600}),{code:'STRUCTURE'})
})

test('滚动追加课程卡片，显式空目录返回空数组', async t => {
  const page = await fixture(t, {
    [space]: `<main style="height:2000px"><a href="${course.url}">示例</a></main>
      <script>window.onscroll = () => {
        window.onscroll = null
        document.body.insertAdjacentHTML('beforeend', '<div data-courseid="04" data-clazzid="05" data-cpi="demo"><h3>示例卡片</h3></div>')
      }</script>`,
    [course.url]: '暂无章节'
  })
  const rows = await listCourses(page)
  assert.equal(rows.length, 2)
  assert.equal(rows[1].name, '示例卡片')
  assert.equal(new URL(rows[1].url).searchParams.get('cpi'), 'demo')
  assert.deepEqual(await chapters(page, rows[0]), [])
})

test('人脸识别课程标题不触发验证，实际验证仍暂停', async t => {
  const item = '<div class="chapter_item" id="cur11"><span class="catalog_name">9.3 人脸识别原理</span></div>'
  const page = await fixture(t, { [course.url]: item, [course.url + '&verify=1']: item + '<div>请完成人脸识别</div>' })
  assert.equal((await chapters(page, course))[0].name, '9.3 人脸识别原理')
  await assert.rejects(chapters(page, { ...course, url: course.url + '&verify=1' }), {code:'MANUAL'})
})

test('读取嵌套目录叶节点，按 id 打开新窗口和当前窗口', async t => {
  const page = await fixture(t, {
    [course.url]: `<span class="nav_content" onclick="this.outerHTML='<iframe src=/studentcourse></iframe>'">章节</span>`,
    'https://fixture.chaoxing.com/studentcourse': `<section class="chapter_item" id="cur1">
      <div class="chapter_item" id="cur11" onclick="top.location='/same'"><span class="catalog_name">甲</span><i class="catalog_state icon_yiwanc"></i></div>
      <div class="chapter_item" id="cur12" onclick="window.open('/popup')"><span class="catalog_name">乙</span><span class="catalog_points_yi">2</span></div>
    </section>`,
    'https://fixture.chaoxing.com/popup': '新窗口',
    'https://fixture.chaoxing.com/same': '当前窗口'
  })
  const rows = await chapters(page, course)
  assert.deepEqual(rows, [{ id: '11', name: '甲', done: true }, { id: '12', name: '乙', done: false, points: 2 }])
  const popup = await openChapter(page, course, rows[1])
  assert.notEqual(popup, page)
  assert.equal(popup.url(), 'https://fixture.chaoxing.com/popup')
  await popup.close()
  assert.equal(await openChapter(page, course, rows[0]), page)
  assert.equal(page.url(), 'https://fixture.chaoxing.com/same')
})

test('预扫描遇到连续三次框架更换时只重读目录，保留登录和验证错误',async t=>{
  const item='<div class="chapter_item" id="cur8">阅读</div>'
  const page=await fixture(t,{[course.url]:item})
  let attempts=0,navigations=0
  page.on('framenavigated',()=>navigations++)
  const frame=page.mainFrame()
  const evaluate=frame.evaluate.bind(frame)
  frame.evaluate=async(...args)=>{
    if (attempts++<3) throw new Error('Execution context was destroyed')
    return evaluate(...args)
  }
  assert.equal((await chapters(page,course))[0].id,'8')
  assert.equal(navigations,1)
  frame.evaluate=async()=>{throw Object.assign(new Error('验证'),{code:'MANUAL'})}
  await assert.rejects(chapters(page,course),{code:'MANUAL'})
})

test('课件初次加载时重读不稳定的框架，章节只打开一次', async t => {
  const page=await fixture(t,{
    [course.url]: `<div class="chapter_item" id="cur8" onclick="window.open('/reader')">阅读</div>`,
    'https://fixture.chaoxing.com/reader': '课件'
  })
  const [row]=await chapters(page,course)
  let attempts=0
  const lesson=await openChapter(page,course,row,async p=>{
    if (p!==page && ++attempts<3) throw unstableFrame()
    return []
  })
  assert.equal(attempts,3)
  assert.equal(page.context().pages().length,2)
  await lesson.close()
})

test('登录过期和弹窗手动验证分别终止', async t => {
  const verify='https://fixture.chaoxing.com/antispiderShowVerify.ac';
  const page = await fixture(t, {
    [verify]: '访问异常，验证码',
    [space]: '<iframe src="https://fixture.chaoxing.com/login"></iframe>',
    'https://fixture.chaoxing.com/login': '<input type="password">',
    [course.url]: `<div class="chapter_item" id="cur7" onclick="window.open('/challenge')">丙</div>`,
    'https://fixture.chaoxing.com/challenge': '请完成人脸验证'
  })
  await assert.rejects(listCourses(page), { code: 'AUTH' })
  await assert.rejects(chapters(page,{...course,url:verify}),{code:'MANUAL'})
  const [row] = await chapters(page, course)
  await assert.rejects(openChapter(page, course, row), { code: 'MANUAL' })
})
