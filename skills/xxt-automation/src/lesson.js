import { setTimeout as delay } from 'node:timers/promises';
import { detect } from './detection.js';
import { identifyMedia, mediaItems, nextMedia, samePlayer } from './media.js';

const mediaSelector = 'video,audio:not(#auditionAudio):not(#audio1_html5_white)';

function inspect({selector,code}) {
  const titles = new Set([...document.querySelectorAll('.catalog_name')].map(el => el.innerText.trim()));
  const text = (document.body?.innerText || '').split('\n').filter(line => !titles.has(line.trim())).join('\n').trim();
  const path = location.pathname;
  const visible = selector => [...document.querySelectorAll(selector)].some(globalThis.__xxtVisible);
  const auth = code==='AUTH';
  let manual;
  const verification = code==='MANUAL';
  // 学习页的侧栏包含整门课的测验标题，不能据此推断当前章节。
  const headings = [...document.querySelectorAll('p,h1,h2,h3,h4')].filter(el=>globalThis.__xxtVisible(el) &&
    !el.closest('nav,aside,.catalog_name,.catalog,.catalog_list')).map(el=>el.innerText.trim());
  const questions = visible('.TiMu,.questionLi');
  const exam = /\/(?:exam(?:\b|_|online|test|paper|work|answer)|testpaper)/i.test(path) || [text, document.title, ...headings].some(s=>
    /^(?:期末|期中|在线|课程|正在)?考试$|考试时间|正在考试/.test(s)) ||
    (questions && /^(?:期末|期中|在线|课程)?考试$/m.test(text));
  const quiz = !exam && (/\/modules\/(work|quiz)\b|\/work\/doHomeWorkNew\b/i.test(path) ||
    questions || /^(章节测验|随堂测验|提交作业|测验|作业)$/.test(text) ||
    headings.some(s=>/^(章节测验|随堂测验|提交作业)$/.test(s)));
  if (verification)
    manual = '请在原网页完成验证码或安全验证';
  else if (exam)
    manual = '请在原网页手动处理考试';
  else if (quiz)
    manual = '请在原网页手动完成测验或作业';
  else if (/\/modules\/insertlink\b/i.test(path)) manual = '请手动打开并处理外链任务';
  const doc = /\/modules\/(pdf|doc|ppt)\b|\.pdf$/i.test(path) || visible('embed[type="application/pdf"],object[type="application/pdf"]');
  const discussion = /\/modules\/insertbbs\b/i.test(path);
  const videos = [...document.querySelectorAll(selector)].map((v, index) => {
    const played = v.played;
    let position = 0;
    for (let i=0; !v.seeking && i<played.length; i++) {
      if (played.start(i) < v.currentTime && played.end(i) >= v.currentTime - 0.05)
        position = Math.min(played.end(i), v.currentTime);
    }
    return {
      source:v.currentSrc, elementId:v.id, frameUrl:location.href, position, preload:v.preload,
      type: v.localName, kind: v.tagName === 'AUDIO' ? '音频' : '视频',
      duration: Number.isFinite(v.duration) ? v.duration : null,
      playing: !v.paused && !v.ended && v.readyState >= 3,
      index, time: v.currentTime, ended: v.ended, error: v.error?.message, ready: v.readyState > 0,
      hasSource: !!(v.currentSrc || v.getAttribute('src') || v.srcObject || v.querySelector('source[src]')),
    };
  });
  const loading = !videos.length && (/\/modules\/(video|audio)\b/i.test(path) || /加载中|正在加载/.test(text));
  return { auth, manual, verification, exam, quiz, doc, discussion, videos, loading, empty: !text };
}

function retry(message) {
  return Object.assign(new Error(message), { retryable: true });
}

async function readFrame(frame) {
  try {
    const signal=await detect(frame);
    if (!signal) return {videos:[],empty:true};
    return { frame, ...await frame.evaluate(inspect, {selector:mediaSelector,code:signal.code}) };
  } catch (error) {
    if (!frame.isDetached() && !/Execution context was destroyed/.test(error.message)) throw error;
    return { videos: [], loading: true, empty: true };
  }
}

function playersIn(states, checkpoints) {
  return identifyMedia(states.flatMap(s => s.videos.map(v => ({ ...v, frame:s.frame }))), checkpoints);
}

export async function inspectMedia(page) {
  const states = await Promise.all(page.frames().map(readFrame));
  return mediaItems(playersIn(states));
}

function startMedia({index, selector, source, elementId, duration, resumeAt}) {
  const video = document.querySelectorAll(selector)[index];
  if (!video || video.ended || video.currentSrc !== source || video.id !== elementId) return false;
  const initialTime = video.currentTime;
  video.playbackRate = 1;
  if (resumeAt > 0 && resumeAt < duration && duration === video.duration &&
      video.paused && !video.seeking && video.currentTime === 0 && !video.played.length) {
    const ranges = video.seekable;
    for (let i=0; i<ranges.length; i++) {
      if (ranges.start(i) <= resumeAt && resumeAt < ranges.end(i)) {
        try { video.currentTime = resumeAt; } catch { /* 播放器禁止定位时正常播放 */ }
        break;
      }
    }
  }
  if (video.paused) video.play().catch(() => {});
  return { initialTime };
}

export async function study(page, { signal, stallMs = 30000, report = () => {}, progress = () => {},
  checkpoints = [], checkpoint = () => {}, onResume = () => {}, onMedia = () => {} } = {}) {
  let active, lastTime, lastProgress = Date.now();
  let inventory = '[]';
  const skipped = new Set();
  try {
    for (;;) {
      signal?.throwIfAborted();
      const states = await Promise.all(page.frames().map(readFrame));
      signal?.throwIfAborted();
      if (!states.some(s=>s.verification) && states.some(s => s.auth)) throw Object.assign(new Error('登录已失效，请重新登录'), { code: 'AUTH' });
      const prompt = states.find(s => s.verification) || states.find(s => s.exam);
      if (prompt) {
        progress(prompt.verification ? 'verification' : 'unknown', null);
        return { manual: prompt.manual, verification: prompt.verification };
      }

      const videos = playersIn(states, checkpoints);
      const signature = JSON.stringify(videos.map(v => [v.type, v.mediaId, v.duration]));
      if (signature !== inventory) {
        inventory = signature;
        await onMedia(mediaItems(videos));
        signal?.throwIfAborted();
      }
      for (const v of videos) {
        if (!v.mediaId || !v.duration || !samePlayer(v, active)) continue;
        if (v.position > 0 && !active.finished) {
          const ended = v.ended && v.position >= v.duration - 0.05;
          if (active.resumeAt && (v.playing || ended) && !active.checked) {
            active.checked = true;
            const fallback = v.position < active.resumeAt;
            onResume({state:fallback?'fallback':'resumed',target:active.resumeAt,observed:v.position});
            if (fallback) report(`播放器未保留断点 ${active.resumeAt.toFixed(2)} 秒，按页面位置 ${v.position.toFixed(2)} 秒继续播放`);
          }
          if (ended) active.finished = true;
          if (ended || (v.playing && v.position < v.duration)) checkpoint({type:v.type, mediaId:v.mediaId,
            duration:v.duration, currentTime:ended ? v.duration : v.position, ended});
        }
      }
      if (checkpoints.length) {
        for (const v of videos.filter(v => v.hasSource && !v.ready && v.preload === 'none')) {
          await v.frame.evaluate(({selector,index})=>{
            const media = document.querySelectorAll(selector)[index];
            if (media && !media.readyState && media.preload === 'none') media.preload = 'metadata';
          },{selector:mediaSelector,index:v.index});
        }
        if (!active && videos.some(v => v.hasSource && !v.ready && !v.error) && Date.now()-lastProgress < stallMs/2) {
          await delay(150, undefined, { signal });
          continue;
        }
      }
      const next = nextMedia(videos, active, skipped);
      if (next) {
        progress(next.type, {
          currentTime:next.time, duration:next.duration, playing:next.playing,
        });
        // 播放器先插入空媒体元素，再异步设置地址。
        if (!next.hasSource || (next.error && /Empty src attribute/i.test(next.error))) {
          if (Date.now() - lastProgress >= stallMs) throw retry(`${next.kind}加载超时`);
          await delay(150, undefined, { signal });
          continue;
        }
        if (next.error) throw retry(`${next.kind}加载失败：${next.error}`);
        if (!samePlayer(next, active)) {
          if (checkpoints.length && !next.ready) {
            if (Date.now() - lastProgress >= stallMs) throw retry(`${next.kind}加载超时`);
            await delay(150, undefined, { signal });
            continue;
          }
          const target = next.point?.ended ? undefined : next.point?.currentTime;
          const started = await next.frame.evaluate(startMedia, {index:next.index, selector:mediaSelector,
            source:next.source, elementId:next.elementId, duration:next.duration, resumeAt:target});
          if (!started) {
            if (Date.now() - lastProgress >= stallMs) throw retry(`${next.kind}加载超时`);
            await delay(150, undefined, {signal});
            continue;
          }
          active = next;
          if (!started.initialTime && !next.playing) active.resumeAt = target;
          lastTime = started.initialTime;
          lastProgress = Date.now();
          signal?.throwIfAborted();
          report(`播放${next.kind} ${videos.indexOf(next) + 1}/${videos.length}`);
          if (started.initialTime > 0) {
            const relation = started.initialTime < target ? '低于' : started.initialTime > target ? '高于' : '等于';
            const comparison = target ? `，${relation}本地断点 ${target.toFixed(2)} 秒` : '';
            report(`沿用平台位置 ${started.initialTime.toFixed(2)} 秒${comparison}`);
          }
        } else if (next.time > lastTime) {
          lastTime = next.time;
          lastProgress = Date.now();
        } else if (next.time < lastTime) {
          report(`播放器从 ${lastTime.toFixed(2)} 秒回退至 ${next.time.toFixed(2)} 秒，按页面位置继续播放`);
          lastTime = next.time;
        } else if (Date.now() - lastProgress >= stallMs) {
          throw retry(next.kind + (next.ready ? '播放卡顿' : '加载超时'));
        }
      } else if (!states.some(s => s.loading)) {
        const manual = states.find(s => s.quiz) || states.find(s => s.manual);
        if (manual) {
          if (!videos.length && Date.now()-lastProgress < Math.min(1200,stallMs/2)) {
            await delay(120,undefined,{signal});
            continue;
          }
          progress(manual.quiz ? 'quiz' : 'unknown', null);
          return manual.quiz ? {quiz:true,manual:manual.manual} : {manual:manual.manual,verification:false};
        }
        const doc = states.find(s => s.doc);
        if (doc) {
          progress('document', null);
          if (doc.frame !== page.mainFrame()) {
            const element = await doc.frame.frameElement();
            try { await element.evaluate(el => el.scrollIntoView({ block: 'center' })); }
            finally { await element.dispose(); }
          }
          return { manual: '请在原网页阅读文档并使用翻页导航' };
        }
        if (states.some(s=>s.discussion)) {
          progress('discussion', null);
          return {manual:'请在原网页查看讨论任务'};
        }
        if (videos.length) {
          progress(videos.at(-1).type, null);
          return {};
        }
        if (!active && Date.now() - lastProgress >= Math.min(stallMs, 2000) && states.some(s => !s.empty)) {
          progress('unknown', null);
          return { manual: '未知任务类型，请在原网页手动处理' };
        }
      }
      if (!next && Date.now() - lastProgress >= stallMs) throw retry('课程内容加载超时');
      await delay(Math.min(500, Math.max(10, stallMs / 4)), undefined, { signal });
    }
  } finally {
    if (active || signal?.aborted) {
      await Promise.allSettled(page.frames().map(frame => frame.evaluate(selector => {
        for (const v of document.querySelectorAll(selector)) if (!v.paused) v.pause();
      }, mediaSelector)));
    }
    signal?.throwIfAborted();
  }
}
