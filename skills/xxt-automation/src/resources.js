import {setTimeout as delay} from 'node:timers/promises';
import {inspect,listCourses} from './catalog.js';
import {identity,session,withPage} from './browser.js';
import {key,select} from './runner.js';
import {workspace} from './workspace.js';
import {clean} from './store.js';
import {downloadCourseFile} from './materials.js';

function fail(text,code='STRUCTURE') { throw Object.assign(new Error(text),{code}); }
const trusted=frame=>/^https:\/\/(?:[\w-]+\.)*chaoxing\.com\//i.test(frame.url());
const rows='tr,li,[role=row],[data-fileid],[data-file-id],[data-folder-id],.file-item,.fileItem,.file_item,.fileRow,.data_list,.resource-item,.dataList_item,.dataListItem';
const names='[data-filename],[filename],.fileName,.filename,.file_name,.file-name,.dataName,.fileTitle,.file-title,.resource-name,.name';
const nextPage='a[rel=next],.layui-laypage-next,.page-next,[title="下一页"],a:text-is("下一页"),button:text-is("下一页")';

// Read only the displayed name and size. Signed URLs and internal resource tokens stay in the page.
async function entries(frame) {
  return frame.locator(rows).evaluateAll((nodes,{names,rows})=>{
    const visible=globalThis.__xxtVisible;
    const files=[];
    const text=el=>(el.dataset.filename || el.getAttribute('filename') || el.title || el.innerText || '').trim();
    for (const [position,row] of nodes.entries()) {
      if (!visible(row) || row.closest('nav,thead,[role=navigation],.chapter_item,.questionLi')) continue;
      if (files.some(f=>nodes[f.position].contains(row))) continue;
      // A wrapper can itself match the site's list class while containing several file rows.
      if (row.querySelectorAll(rows).length>1 && !row.matches('li,tr,[role=row]')) continue;
      const folder=row.matches('[data-folder-id],[data-type="folder"],.folder') || !!row.querySelector('.folder,.icon-folder,.icon_folder,[title="文件夹"],[class*="folderIcon"]');
      const list=[...row.querySelectorAll(`${names},[title],a,td,span,p`)].filter(visible);
      const target=list.find(el=>el.matches(names) && text(el)) ?? list.find(el=>/\.[a-z\d]{1,10}$/i.test(text(el))) ??
        (folder && list.find(el=>el.matches('a,td,span,p') && text(el)));
      const name=(row.dataset.filename || row.getAttribute('filename') || (target && text(target)))?.trim();
      if (!name || /[\r\n]|https?:\/\/|[?&](?:enc|token|sign)=/i.test(name)) continue;
      const download=!!row.querySelector('[download],.download,[title="下载"],[aria-label="下载"],[onclick*="download" i]') || /下载/.test(row.textContent);
      if (!folder && !download && !/\.[a-z\d]{1,10}$/i.test(name)) continue;
      files.push({position,name,kind:folder?'folder':'file',downloadable:!folder&&download,
        size:row.innerText.match(/\b\d+(?:\.\d+)?\s*(?:[KMGT]i?)?B\b/i)?.[0]??null});
    }
    return {files,empty:/暂无(?:课程)?(?:资料|文件)|文件夹为空|还没有资料/.test(document.body?.innerText)};
  },{names,rows});
}

async function openResources(page,course) {
  await page.goto(course.url,{waitUntil:'domcontentloaded'});
  const end=Date.now()+12000;
  do {
    for (const {frame} of await inspect(page)) {
      if (!trusted(frame)) continue;
      const nav=frame.locator('.nav_content,[role=tab]').filter({hasText:/^\s*资料\s*$/,visible:true});
      const tab=await nav.count()?nav:frame.getByText('资料',{exact:true}).filter({visible:true});
      if (await tab.count()!==1) continue;
      let popup;
      const opened=p=>{popup=p;};
      page.on('popup',opened);
      try {
        await tab.click({timeout:5000});
        await delay(350);
        return popup??page;
      } finally {page.off('popup',opened);}
    }
    await delay(200);
  } while(Date.now()<end);
  fail('未找到唯一的课程「资料」入口');
}

async function listing(page,previous) {
  const end=Date.now()+15000;
  let last,since;
  do {
    const matches=[];
    for (const {frame} of await inspect(page)) {
      if (!trusted(frame)) continue;
      const data=await entries(frame);
      if (data.files.length || data.empty) matches.push({frame,...data});
    }
    if (matches.length===1) {
      const current=matches[0];
      const signature=JSON.stringify(current.files);
      if (signature!==last) {last=signature; since=Date.now();}
      if (signature!==previous && Date.now()-since>=500) return {...current,signature};
    } else last=undefined;
    await delay(150);
  } while(Date.now()<end);
  fail('课程资料列表未稳定或页面未切换，请核对目录和权限');
}

async function next(list) {
  const button=list.frame.locator(nextPage).filter({visible:true}).first();
  if (!await button.count() || await button.evaluate(el=>!!el.closest('[disabled],[aria-disabled=true],.disabled,.layui-disabled'))) return false;
  await button.click({timeout:5000});
  return true;
}

async function locate(page,first,name,kind) {
  const files=[],seen=new Set();
  let list=first;
  for (;;) {
    if (seen.has(list.signature) || seen.size>=100) fail('课程资料分页重复或超出范围');
    seen.add(list.signature);
    for (const file of list.files) files.push({...file,page:seen.size});
    if (!await next(list)) break;
    list=await listing(page,list.signature);
  }
  if (!name) return files.map(({position,...file})=>file);
  const matches=files.filter(f=>f.kind===kind && f.name===name);
  if (matches.length!==1) fail(`当前目录精确匹配到 ${matches.length} 项，请核对文件名和文件夹`,'ARGS');
  const item=matches[0];
  return {item,list:item.page===seen.size?list:null};
}

async function access(page,course,folders,download,dir,checkOwner) {
  let target=await openResources(page,course);
  let list=await listing(target);
  const trail=[];
  async function openFolder(item) {
    const row=list.frame.locator(rows).nth(item.position);
    const exact=row.getByText(item.name,{exact:true}).filter({visible:true});
    const label=await exact.count()?exact:row.getByTitle(item.name,{exact:true}).filter({visible:true});
    if (await label.count()!==1) fail('资料文件夹入口不明确');
    await label.click({timeout:5000});
    list=await listing(target,list.signature);
  }
  async function goTo(item) {
    for (let i=1;i<item.page;i++) {
      if (!await next(list)) fail('资料分页已变化');
      list=await listing(target,list.signature);
    }
    if (!list.files.some(f=>f.name===item.name && f.position===item.position && f.kind===item.kind)) fail('资料列表已变化，请重新列出');
  }
  for (const folder of [...folders,download]) {
    const last=trail.length===folders.length;
    const result=await locate(target,list,folder,last?'file':'folder');
    if (!folder) return {files:result};
    const {item}=result;
    if (!result.list) {
      target=await openResources(page,course);
      list=await listing(target);
      for (const parent of trail) {await goTo(parent); await openFolder(parent);}
      await goTo(item);
    } else list=result.list;
    if (!last) {await openFolder(item); trail.push(item); continue;}
    const row=list.frame.locator(rows).nth(item.position);
    await row.hover({timeout:5000});
    const buttons=row.locator('[download],.download,[title="下载"],[aria-label="下载"],[onclick*="download" i]')
      .or(row.getByText(/^(?:点击)?下载(?:文件|资料)?$/)).filter({visible:true});
    await buttons.first().waitFor({state:'visible',timeout:1500}).catch(()=>{});
    const position=await buttons.evaluateAll(nodes=>{
      const controls=nodes.filter(el=>globalThis.__xxtVisible(el) && !nodes.some(other=>other!==el && el.contains(other)));
      if (controls.length!==1 || controls[0].closest('form button:not([type=button]),input[type=submit],[disabled],[aria-disabled=true],.disabled')) return -1;
      return nodes.indexOf(controls[0]);
    });
    if (position<0)
      fail('该资料没有可用的原生下载按钮');
    const button=buttons.nth(position);
    await inspect(target);
    await checkOwner();
    const current=await entries(list.frame);
    if (JSON.stringify(current.files)!==list.signature) fail('下载前资料列表已变化');
    return {file:await downloadCourseFile(target,button,dir,item.name,checkOwner)};
  }
}

export async function resources(db,input,{folder,download}) {
  const folders=folder===undefined?[]:folder.split('/');
  if (folders.some(s=>!s.trim() || /^\.{1,2}$/.test(s)) || download!==undefined && (!download.trim() || /[\\/]/.test(download)))
    fail('请使用 --folder 指定文件夹，--download 仅传完整文件名','ARGS');
  return db.exclusive(()=>withPage(db,new AbortController().signal,async page=>{
    const owner=session(db).account;
    const checkOwner=async()=>{if (identity(await page.context().storageState())!==owner) fail('账号变更','AUTH');};
    const rows=await listCourses(page);
    const chosen=/^\d+:\d+$/.test(input)?rows.filter(c=>key(c)===input):select(rows,input);
    if (chosen.length!==1) fail('请指定一门课程','ARGS');
    const c=chosen[0],course={id:key(c),index:rows.indexOf(c)+1,name:clean(c.name)};
    await checkOwner();
    const dir=download?workspace(db,owner,course,undefined,true).home:undefined;
    const result=await access(page,c,folders,download,dir,checkOwner);
    return {course,folder:folder??'',...result};
  }));
}
