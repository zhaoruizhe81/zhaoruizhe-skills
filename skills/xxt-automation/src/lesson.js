import { setTimeout as delay } from 'node:timers/promises';
import { detect, frameChanged, readFrames, unstableFrame } from './detection.js';
import { advanceCheckpoint, identifyMedia, mediaItems, nextMedia, samePlayer } from './media.js';

const mediaSelector = 'video,audio:not(#auditionAudio):not(#audio1_html5_white)';

function inspect(selector) {
  if (!globalThis.__xxtVisible) throw new Error('页面文档已切换');
  const titles = new Set([...document.querySelectorAll('.catalog_name')].map(el => el.innerText.trim()));
  const text = (document.body?.innerText || '').split('\n').filter(line => !titles.has(line.trim())).join('\n').trim();
  const path = location.pathname;
  const visible = selector => [...document.querySelectorAll(selector)].some(globalThis.__xxtVisible);
  let manual;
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
  if (exam)
    manual = '请在原网页手动处理考试';
  else if (quiz)
    manual = '请在原网页手动完成测验或作业';
  else if (/\/modules\/insertlink\b/i.test(path)) manual = '请手动打开并处理外链任务';
  const doc = /\/modules\/(pdf|doc|ppt)\b|\.pdf$/i.test(path) || visible('embed[type="application/pdf"],object[type="application/pdf"]');
  const discussion = /\/modules\/(?:insertbbs|discussion)\b/i.test(path);
  const videos = [...document.querySelectorAll(selector)].map((v, index) => {
    const played = v.played;
    const ranges = v.seekable;
    const seekable = Array.from({length:ranges.length},(_,i)=>[ranges.start(i),ranges.end(i)]);
    let position = 0;
    for (let i=0; !v.seeking && i<played.length; i++) {
      if (played.start(i) < v.currentTime && played.end(i) >= v.currentTime - 0.05)
        position = Math.min(played.end(i), v.currentTime);
    }
    return {
      source:v.currentSrc, elementId:v.id, frameUrl:location.href, position, seekable, preload:v.preload,
      type: v.localName, kind: v.tagName === 'AUDIO' ? '音频' : '视频',
      duration: Number.isFinite(v.duration) ? v.duration : null,
      playing: !v.paused && !v.ended && v.readyState >= 3,
      index, time: v.currentTime, ended: v.ended, error: v.error?.message, ready: v.readyState > 0,
      hasSource: !!(v.currentSrc || v.getAttribute('src') || v.srcObject || v.querySelector('source[src]')),
    };
  });
  const loading = !videos.length && (/\/modules\/(video|audio)\b/i.test(path) || /加载中|正在加载/.test(text));
  return { manual, exam, quiz, doc, discussion, videos, loading, empty: !text, endedId:globalThis.__xxtPlayback?.endedId };
}

function retry(message) {
  return Object.assign(new Error(message), { retryable: true });
}

async function readFrame(frame) {
  const signal=await detect(frame);
  if (!signal || signal.code) return signal;
  return { frame, ...await frame.evaluate(inspect,mediaSelector) };
}

function verificationRequired(states) {
  if (states.some(s=>s.code==='MANUAL')) return true;
  if (states.some(s=>s.code==='AUTH')) throw Object.assign(new Error('登录已失效，请重新登录'),{code:'AUTH'});
  return false;
}

function playersIn(states, checkpoints) {
  return identifyMedia(states.flatMap(s => s.videos.map(v => ({ ...v, frame:s.frame }))), checkpoints);
}

export async function inspectMedia(page) {
  const states = await readFrames(page,readFrame);
  if (verificationRequired(states)) throw Object.assign(new Error('请手动完成验证'),{code:'MANUAL'});
  return mediaItems(playersIn(states));
}

function startMedia({index, selector, source, elementId, type, mediaId, duration, resumeAt}) {
  const video = document.querySelectorAll(selector)[index];
  if (!video || video.ended || video.currentSrc !== source || video.id !== elementId || video.localName!==type) return false;
  // 有些播放器在 ended 回调里立即换源，下一次轮询已看不到上一段的 ended 状态。
  const playback=globalThis.__xxtPlayback={};
  if (mediaId && duration) video.addEventListener('ended',event=>{
    if (!event.isTrusted || !video.ended || video.currentSrc!==source || video.duration!==duration || video.seeking) return;
    const played=video.played;
    if (played.length && played.end(played.length-1)>=duration-0.05) playback.endedId=mediaId;
  },{capture:true,once:true});
  const initialTime = video.currentTime;
  let seek = 'not-attempted';
  video.playbackRate = 1;
  if (resumeAt > 0 && resumeAt < duration && duration === video.duration &&
      video.paused && !video.seeking && video.currentTime === 0 && !video.played.length) {
    const ranges = video.seekable;
    seek = 'outside-range';
    for (let i=0; i<ranges.length; i++) {
      if (ranges.start(i) <= resumeAt && resumeAt < ranges.end(i)) {
        try { video.currentTime = resumeAt; seek = 'attempted'; } catch { seek = 'rejected'; }
        break;
      }
    }
  }
  if (video.paused) video.play().catch(() => {});
  return { initialTime, seek };
}

export async function study(page, { signal, stallMs = 30000, report = () => {}, progress = () => {},
  checkpoints = [], checkpoint = () => {}, onResume = () => {}, onStart = () => {}, onMedia = () => {} } = {}) {
  let active, missingSince, lastTime, lastProgress = Date.now();
  let inventory = '[]';
  let documentRetries = 0;
  let playbackAttempted = false;
  const skipped = new Set();
  try {
    for (;;) {
      const states = await readFrames(page,readFrame,signal);
      if (verificationRequired(states)) {
        progress('verification',null);
        return {manual:'请在原网页完成验证码或安全验证',verification:true,reason:'verification'};
      }
      const prompt = states.find(s => s.exam);
      if (prompt) {
        progress('unknown', null);
        return { manual: prompt.manual, verification:false, reason:'exam' };
      }

      const videos = playersIn(states, checkpoints);
      let current=videos.find(v=>samePlayer(v,active));
      if (!current && active?.mediaId && states.some(s=>s.frame===active.frame && s.endedId===active.mediaId))
        current={...active,ended:true,playing:false,position:active.duration};
      // 切页或重建 iframe 会暂时暴露另一组播放器。先等原片段回来，再更新清单。
      if (active?.observed && !active.finished && !current) {
        missingSince ??= Date.now();
        progress(active.type, null);
        if (Date.now()-missingSince >= Math.min(3000,stallMs))
          throw retry(`${active.kind}未播完时播放器消失或被替换，未确认章节完成`);
        await delay(120,undefined,{signal});
        continue;
      }
      missingSince = undefined;
      if (current && !active.endRecorded) {
        const v=current;
        if (v.ended) active.finished = true;
        if (v.position > 0) active.observed = true;
        if (v.mediaId && v.duration && v.position > 0) {
          const point=advanceCheckpoint(active,v);
          if (active.resumeAt && (v.playing || point?.ended) && !active.checked) {
            active.checked = true;
            const fallback = v.position < active.resumeAt;
            const reason = active.seek === 'attempted' ? (fallback?'reset':'applied') : active.seek;
            onResume({state:fallback?'fallback':'resumed',target:active.resumeAt,observed:v.position,reason});
            if (fallback) {
              const why = {'outside-range':'断点不在可定位范围内',rejected:'播放器拒绝定位',reset:'定位后未保留位置','not-attempted':'未尝试定位'};
              report(`${why[reason]}，目标 ${active.resumeAt.toFixed(2)} 秒，按页面位置 ${v.position.toFixed(2)} 秒继续播放`);
            }
          }
          if (point) {
            active.endRecorded=point.ended;
            active.point=point;
            checkpoint(point);
            signal?.throwIfAborted();
          }
        }
      }
      const signature = JSON.stringify(videos.map(v => [v.type, v.mediaId, v.duration]));
      if (signature !== inventory) {
        inventory = signature;
        await onMedia(mediaItems(videos));
        signal?.throwIfAborted();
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
          currentTime:next.time, duration:next.duration, playing:next.playing, seekable:next.seekable,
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
          playbackAttempted = true;
          const started = await next.frame.evaluate(startMedia, {index:next.index, selector:mediaSelector,
            source:next.source, elementId:next.elementId, type:next.type, mediaId:next.mediaId, duration:next.duration, resumeAt:target});
          if (!started) {
            if (Date.now() - lastProgress >= stallMs) throw retry(`${next.kind}加载超时`);
            await delay(150, undefined, {signal});
            continue;
          }
          onStart();
          active = {...next,observed:next.ready && !!next.source,seek:started.seek};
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
          if (active.checked && active.seek==='attempted' && next.time < active.resumeAt) {
            active.seek='reset';
            onResume({state:'fallback',target:active.resumeAt,observed:next.time,reason:'reset'});
          }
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
          return manual.quiz ? {quiz:true,manual:manual.manual,reason:'quiz'} : {manual:manual.manual,verification:false,reason:'external'};
        }
        const doc = states.find(s => s.doc);
        if (doc) {
          progress('document', null);
          if (doc.frame !== page.mainFrame()) {
            let element;
            try { element = await doc.frame.frameElement(); }
            catch (error) {
              if (!frameChanged(error)) throw error;
              if (++documentRetries>2) throw unstableFrame(error);
              await delay(60*documentRetries,undefined,{signal});
              continue;
            }
            try { await element.evaluate(el => el.scrollIntoView({ block: 'center' })); }
            finally { await element.dispose(); }
          }
          return { manual: '请在原网页阅读文档并使用翻页导航',reason:'document' };
        }
        if (states.some(s=>s.discussion)) {
          progress('discussion', null);
          return {manual:'请在原网页查看讨论任务',reason:'discussion'};
        }
        if (videos.length) {
          progress(videos.at(-1).type, null);
          return {};
        }
        if (!active && Date.now() - lastProgress >= Math.min(stallMs, 2000) && states.some(s => !s.empty)) {
          progress('unknown', null);
          return { manual: '未知任务类型，请在原网页手动处理',reason:'unknown' };
        }
      }
      if (!next && Date.now() - lastProgress >= stallMs) throw retry('课程内容加载超时');
      await delay(Math.min(500, Math.max(10, stallMs / 4)), undefined, { signal });
    }
  } finally {
    if (playbackAttempted || signal?.aborted) {
      await Promise.allSettled(page.frames().map(frame => frame.evaluate(selector => {
        for (const v of document.querySelectorAll(selector)) if (!v.paused) v.pause();
      }, mediaSelector)));
    }
    signal?.throwIfAborted();
  }
}
