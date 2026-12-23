import { setTimeout as delay } from 'node:timers/promises';
import { detect, frameChanged, readFrames, unstableFrame } from './detection.js';
import { advanceCheckpoint, identifyMedia, mediaItems, nextMedia, samePlayer } from './media.js';
import { mediaPoint } from './chapter-content.js';
import { audioExcluded, inspectPoints, mediaSelector, taskPoints } from './points.js';

const quizModule = frame => /\/modules\/(work|quiz|homework)\b|\/work\/doHomeWorkNew\b/i.test(URL.parse(frame.url())?.pathname);

function inspect({selector,audioExcluded,quizModule}) {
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
  const quiz = !exam && (quizModule ||
    questions || /^(章节测验|随堂测验|提交作业|测验|作业)$/.test(text) ||
    headings.some(s=>/^(章节测验|随堂测验|提交作业)$/.test(s)));
  if (exam)
    manual = '请在原网页手动处理考试';
  else if (quiz)
    manual = '请在原网页手动完成测验或作业';
  else if (/\/modules\/insertlink\b/i.test(path)) manual = '请手动打开并处理外链任务';
  const doc = /\/modules\/(pdf|doc|ppt)\b|\.pdf$/i.test(path) || visible('embed[type="application/pdf"],object[type="application/pdf"]');
  const discussion = /\/modules\/(?:insertbbs|discussion)\b/i.test(path);
  const media = [...document.querySelectorAll(selector)];
  const videos = media.map((v, index) => {
    if (v.localName==='audio' && (quizModule || exam || v.closest(audioExcluded))) return null;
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
  }).filter(Boolean);
  const loading = !media.length && (/\/modules\/(video|audio)\b/i.test(path) || /加载中|正在加载/.test(text));
  return { manual, exam, quiz, doc, discussion, videos, loading, empty: !text, endedId:globalThis.__xxtPlayback?.endedId };
}

function retry(message) {
  return Object.assign(new Error(message), { retryable: true });
}

async function readFrame(frame) {
  const signal=await detect(frame);
  if (!signal || signal.code) return signal;
  const state=await frame.evaluate(inspect,{selector:mediaSelector,audioExcluded,quizModule:quizModule(frame)});
  // 题干可能嵌入独立的跨域音频播放器，子文档看不到题目容器。
  if (state.videos.some(v=>v.type==='audio')) {
    for (let child=frame; child.parentFrame(); child=child.parentFrame()) {
      const host=await child.frameElement();
      try {
        if (quizModule(child.parentFrame()) || await host.evaluate((el,selector)=>!!el.closest(selector),audioExcluded)) {
          state.videos=state.videos.filter(v=>v.type!=='audio');
          break;
        }
      } finally { await host.dispose(); }
    }
  }
  return { frame, ...state };
}

function verificationRequired(states) {
  if (states.some(s=>s.code==='MANUAL')) return true;
  if (states.some(s=>s.code==='AUTH')) throw Object.assign(new Error('登录已失效，请重新登录'),{code:'AUTH'});
  return false;
}

function playersIn(states, checkpoints) {
  return identifyMedia(states.flatMap(s => s.videos.map(v => ({ ...v, frame:s.frame, quiz:s.quiz }))), checkpoints);
}

function bindPlayers(players,points) {
  const bound=[];
  for (const v of players) {
    const task=mediaPoint(points,v);
    if (task?.resource || !task && points.length) continue;
    if (v.type==='audio' && v.quiz && !task?.assigned) continue;
    bound.push({...v,task});
  }
  // 父文档的播放器先于子框架被采集，按任务的 DOM 顺序还原，组内保留原序。
  if (points.length>1) bound.sort((a,b)=>points.indexOf(a.task)-points.indexOf(b.task));
  return bound;
}

function inventoryOf(players) {
  return mediaItems(players).map((m,i)=>players[i].task?{...m,point:players[i].task}:m);
}

export async function inspectMedia(page,points) {
  const states = await readFrames(page,readFrame);
  if (verificationRequired(states)) throw Object.assign(new Error('请手动完成验证'),{code:'MANUAL'});
  if (!points?.length) points=await inspectPoints(page);
  return inventoryOf(bindPlayers(playersIn(states),points));
}

function startMedia({index, selector, audioExcluded, source, elementId, type, mediaId, duration, resumeAt}) {
  const video = document.querySelectorAll(selector)[index];
  if (!video || video.ended || video.currentSrc !== source || video.id !== elementId || video.localName!==type) return false;
  if (type==='audio' && video.closest(audioExcluded)) return false;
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

export async function study(page, { signal, stallMs = 30000, report = () => {}, progress = () => {},points=[],readAll=false,
  repair=false, repairPointIds, singleMedia,
  checkpoints = [], checkpoint = () => {}, onResume = () => {}, onStart = () => {}, onMedia = () => {} } = {}) {
  let active, missingSince, lastTime, lastProgress = Date.now();
  let waitUntil, refreshStatus=false, pointSignature;
  let inventory = '[]';
  let documentRetries = 0;
  let playbackAttempted = false;
  const skipped = new Set();
  const targets=repair && repairPointIds!==undefined ? new Set(repairPointIds) : null;
  try {
    for (;;) {
      if (singleMedia) await singleMedia.check();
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
      const switching=!!current?.ended && !active.finished;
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
      const signature = JSON.stringify(videos.map(v => [v.type, v.mediaId, v.duration, v.index, v.quiz]));
      if (singleMedia && active?.finished) return {ended:true};
      const refresh=signature !== inventory || switching && points.length || refreshStatus || (singleMedia && !active);
      if (refresh && (points.length || videos.length)) points=await inspectPoints(page,signal);
      const players=bindPlayers(videos,points);
      if (refresh) {
        refreshStatus=false;
        const items=inventoryOf(players);
        const bindings=JSON.stringify(items.map(m=>[m.point?.id,m.point?.done,m.point?.evidence]));
        if (signature!==inventory || bindings!==pointSignature) await onMedia(items,taskPoints(points));
        inventory=signature;
        pointSignature=bindings;
        signal?.throwIfAborted();
      }
      // 同一听力任务可以有多段。每次重建清单都按片段匹配，结束后不切到邻片。
      let selected;
      if (singleMedia) {
        const {type,mediaId,pointId,duration}=singleMedia;
        const matches=players.filter(v=>v.type===type && mediaId && v.mediaId===mediaId &&
          (v.task?.id??null)===(pointId??null) && (!duration || !v.ready || v.duration===duration));
        if (matches.length!==1) return {reason:'media_changed'};
        [selected]=matches;
        if (selected.task?.done===true) return {confirmed:true};
        if (selected.ended) return {ended:true};
      }
      const unresolved=[];
      const eligible=players.filter(v=>{
        if (selected && v!==selected) return false;
        const p=v.task;
        if (repair) return p?.assigned===true && p.type===v.type && !p.resource && p.done===false && p.evidence!=='conflict' &&
          !v.point?.ended && (!targets || targets.has(p.id));
        if (samePlayer(v,active)) return true;
        if (!p) return true;
        if (p.done===true) return false;
        if (p.evidence==='conflict') { unresolved.push(p); return false; }
        // 同一听力任务的未完成标记指向整组，不能据此否定某一段的自然结束记录。
        if (p.done===false && v.point?.ended && !(v.type==='audio' && players.some(other=>other!==v && other.task===p))) v.point=undefined;
        if (p.done===false || points.length===1 && videos.length===1) return true;
        if (!v.ended) unresolved.push(p);
        return false;
      });
      if (repair && !eligible.some(v=>!v.ended)) return {};
      // 任务卡数据可能晚于播放器插入，媒体地址和时长在这期间不会变化。
      if (unresolved.length && !eligible.some(v=>!v.ended)) {
        waitUntil??=Date.now()+Math.min(3000,stallMs/2);
        if (Date.now()<waitUntil) {
          refreshStatus=true;
          await delay(Math.min(300,waitUntil-Date.now()),undefined,{signal});
          continue;
        }
      } else waitUntil=undefined;
      if (checkpoints.length || singleMedia?.duration) {
        for (const v of eligible.filter(v => v.hasSource && !v.ready && v.preload === 'none')) {
          await v.frame.evaluate(({selector,index})=>{
            const media = document.querySelectorAll(selector)[index];
            if (media && !media.readyState && media.preload === 'none') media.preload = 'metadata';
          },{selector:mediaSelector,index:v.index});
        }
        if (!active && eligible.some(v => v.hasSource && !v.ready && !v.error) && Date.now()-lastProgress < stallMs/2) {
          await delay(150, undefined, { signal });
          continue;
        }
      }
      const next = nextMedia(eligible, active, skipped);
      if (singleMedia && !next) return {reason:'media_state_unknown'};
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
          if ((checkpoints.length || singleMedia?.duration) && !next.ready) {
            if (Date.now() - lastProgress >= stallMs) throw retry(`${next.kind}加载超时`);
            await delay(150, undefined, { signal });
            continue;
          }
          const target = next.point?.ended ? undefined : next.point?.currentTime;
          if (singleMedia) await singleMedia.check();
          signal?.throwIfAborted();
          playbackAttempted = true;
          const started = await next.frame.evaluate(startMedia, {index:next.index, selector:mediaSelector, audioExcluded,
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
          report(`播放${next.kind} ${players.indexOf(next) + 1}/${players.length}`);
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
      } else if (!states.some(s => s.loading && !points.resourceFrames?.has(s.frame) && !points.some(p=>(p.resource || p.done===true) && p.frames.includes(s.frame)))) {
        if (unresolved.length) report(`${unresolved.length} 个播放器没有独立完成标记，保留待核对`);
        const pending=(s,type)=>{
          const matches=points.filter(p=>p.frames.includes(s.frame) && type.includes(p.type));
          return !matches.length || matches.some(p=>!p.resource && p.done!==true);
        };
        const manual = states.find(s => s.quiz && pending(s,['quiz'])) || states.find(s => !s.quiz && s.manual && pending(s,['external']));
        if (manual) {
          if (!videos.length && Date.now()-lastProgress < Math.min(1200,stallMs/2)) {
            await delay(120,undefined,{signal});
            continue;
          }
          progress(manual.quiz ? 'quiz' : 'unknown', null);
          return manual.quiz ? {quiz:true,manual:manual.manual,reason:'quiz'} : {manual:manual.manual,verification:false,reason:'external'};
        }
        const doc = states.find(s => s.doc && !points.resourceFrames?.has(s.frame) && pending(s,['ppt','pdf']));
        if (doc && !readAll) {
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
        if (states.some(s=>s.discussion && pending(s,['discussion']))) {
          progress('discussion', null);
          return {manual:'请在原网页查看讨论任务',reason:'discussion'};
        }
        if (videos.length) {
          progress(videos.at(-1).type, null);
          return unresolved.length?{reason:'media_state_unknown'}:{};
        }
        if (readAll || points.length && points.every(p=>p.resource || p.done===true)) return {};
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
