import { setTimeout as delay } from 'node:timers/promises';
import { createHash } from 'node:crypto';

const mediaSelector = 'video,audio:not(#auditionAudio):not(#audio1_html5_white)';

function inspect(selector) {
  const titles = new Set([...document.querySelectorAll('.catalog_name')].map(el => el.innerText.trim()));
  const text = (document.body?.innerText || '').split('\n').filter(line => !titles.has(line.trim())).join('\n').trim();
  const path = location.pathname;
  const visible = selector => [...document.querySelectorAll(selector)].some(el => el.checkVisibility());
  const auth = /^passport\d*\.chaoxing\.com$/.test(location.hostname) || /\/login(?:[./]|$)/i.test(path) ||
    /重新登录|扫码登录|请先登录|登录(?:已)?(?:失效|过期|超时)|未登录/.test(text) || visible('input[type=password]');
  let manual;
  const verification = /验证码|人机验证|安全验证|滑块验证|滑动验证|拖动滑块|人脸识别|人脸验证|请完成验证/.test(text) ||
      /captcha/i.test(path) || visible('#captcha,.captcha,.geetest_panel,input[name*=captcha i]');
  const quiz = /\/modules\/(work|quiz|exam)\b/i.test(path) || /章节测验|随堂测验|提交作业|^(测验|作业|考试)$/.test(text);
  if (verification)
    manual = '请在原网页完成验证码或安全验证';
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
      kind: v.tagName === 'AUDIO' ? '音频' : '视频',
      duration: Number.isFinite(v.duration) ? v.duration : null,
      playing: !v.paused && !v.ended && v.readyState >= 3,
      index, time: v.currentTime, ended: v.ended, error: v.error?.message, ready: v.readyState > 0,
      hasSource: !!(v.currentSrc || v.getAttribute('src') || v.srcObject || v.querySelector('source[src]')),
    };
  });
  const loading = !videos.length && (/\/modules\/(video|audio)\b/i.test(path) || /加载中|正在加载/.test(text));
  return { auth, manual, verification, quiz, doc, discussion, videos, loading, empty: !text };
}

function retry(message) {
  return Object.assign(new Error(message), { retryable: true });
}

async function readFrame(frame) {
  try {
    return { frame, ...await frame.evaluate(inspect, mediaSelector) };
  } catch (error) {
    if (!frame.isDetached() && !/Execution context was destroyed/.test(error.message)) throw error;
    return { videos: [], loading: true, empty: true };
  }
}

function startMedia({index, selector, source, elementId, duration, resumeAt}) {
  const video = document.querySelectorAll(selector)[index];
  if (!video || video.ended || video.currentSrc !== source || video.id !== elementId) return false;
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
  return true;
}

export async function study(page, { signal, stallMs = 30000, report = () => {}, progress = () => {},
  checkpoints = [], checkpoint = () => {}, onResume = () => {} } = {}) {
  let active, lastTime, lastProgress = Date.now();
  const finished = new Set();
  const skipped = new Set();
  try {
    for (;;) {
      signal?.throwIfAborted();
      const states = await Promise.all(page.frames().map(readFrame));
      signal?.throwIfAborted();
      if (states.some(s => s.auth)) throw Object.assign(new Error('登录已失效，请重新登录'), { code: 'AUTH' });
      const prompt = states.find(s => s.verification) || states.find(s => s.manual);
      if (prompt) {
        progress(prompt.verification ? 'verification' : prompt.quiz ? 'quiz' : 'unknown', null);
        return { manual: prompt.manual, verification: prompt.verification };
      }

      const videos = states.flatMap(s => s.videos.map(v => ({ ...v, frame: s.frame })));
      for (const v of videos) {
        v.type = v.kind === '音频' ? 'audio' : 'video';
        if (v.source) v.mediaId = createHash('sha256').update(JSON.stringify([
          v.type, v.frameUrl, v.elementId, v.index, v.source,
        ])).digest('hex');
      }
      for (const v of videos) {
        // 相同地址且无法区分的重复 iframe 不使用本地断点。
        if (!v.mediaId || !v.duration || videos.some(other => other !== v && other.mediaId === v.mediaId)) continue;
        v.point = checkpoints.find(p => p.mediaId === v.mediaId && p.type === v.type && p.duration === v.duration);
        if (v.frame === active?.frame && v.mediaId === active.mediaId && v.position > 0 && !finished.has(v.mediaId)) {
          if (active.resumeAt && v.playing && !active.checked) {
            active.checked = true;
            const fallback = v.position < active.resumeAt;
            onResume({state:fallback?'fallback':'resumed',target:active.resumeAt,observed:v.position});
            if (fallback) report(`播放器未保留断点 ${active.resumeAt.toFixed(2)} 秒，按页面位置继续播放`);
          }
          const ended = v.ended && v.position >= v.duration - 0.05;
          if (ended) finished.add(v.mediaId);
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
        if (videos.some(v => v.point && !v.point.ended && !v.ended)) {
          for (const v of videos) if (v.point?.ended && !v.time && !v.playing) skipped.add(v.mediaId);
        }
      }
      const next = videos.find(v => !v.ended && !(skipped.has(v.mediaId) && v.point?.ended && !v.time && !v.playing));
      if (next) {
        progress(next.kind === '音频' ? 'audio' : 'video', {
          currentTime:next.time, duration:next.duration, playing:next.playing,
        });
        // 播放器先插入空媒体元素，再异步设置地址。
        if (!next.hasSource || (next.error && /Empty src attribute/i.test(next.error))) {
          if (Date.now() - lastProgress >= stallMs) throw retry(`${next.kind}加载超时`);
          await delay(150, undefined, { signal });
          continue;
        }
        if (next.error) throw retry(`${next.kind}加载失败：${next.error}`);
        if (active?.frame !== next.frame || active.index !== next.index || active.mediaId !== next.mediaId) {
          if (checkpoints.length && (!next.ready || (next.point?.ended && !active &&
              checkpoints.some(p => !p.ended) && videos.some(v => !v.ready) && Date.now()-lastProgress < stallMs/2))) {
            if (Date.now() - lastProgress >= stallMs) throw retry(`${next.kind}加载超时`);
            await delay(150, undefined, { signal });
            continue;
          }
          const started = await next.frame.evaluate(startMedia, {index:next.index, selector:mediaSelector,
            source:next.source, elementId:next.elementId, duration:next.duration, resumeAt:next.point?.currentTime});
          if (!started) {
            if (Date.now() - lastProgress >= stallMs) throw retry(`${next.kind}加载超时`);
            await delay(150, undefined, {signal});
            continue;
          }
          active = next;
          if (!next.time && !next.playing && next.point && !next.point.ended) active.resumeAt = next.point.currentTime;
          lastTime = next.time;
          lastProgress = Date.now();
          signal?.throwIfAborted();
          report(`播放${next.kind} ${videos.indexOf(next) + 1}/${videos.length}`);
        } else if (next.time > lastTime) {
          lastTime = next.time;
          lastProgress = Date.now();
        } else if (Date.now() - lastProgress >= stallMs) {
          throw retry(next.kind + (next.ready ? '播放卡顿' : '加载超时'));
        }
      } else if (!states.some(s => s.loading)) {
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
          progress(videos.at(-1).kind === '音频' ? 'audio' : 'video', null);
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
