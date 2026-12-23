import { createHash } from 'node:crypto';
import { scopedKey } from './card-context.js';

// 只去掉临时鉴权字段。保留来源、片段、未知参数和重复参数的顺序与编码。
const temporary = /^(?:token|access_token|sign|sig|signature|expires?|auth_key|wstime|wssecret|x-amz-(?:signature|date|expires|security-token)|x-oss-(?:signature|date|expires|security-token))$/i;

function stableUrl(value) {
  if (!/^https?:\/\//i.test(value)) return value;
  const [base, query, fragment = ''] = value.match(/^([^?#]*)\?([^#]*)(#.*)?$/s)?.slice(1) ?? [];
  if (!query) return value;
  const kept = query.split('&').filter(pair => !temporary.test(pair.split('=', 1)[0]));
  return base + (kept.length ? '?' + kept.join('&') : '') + fragment;
}

function hash({ type, elementId, index }, frameUrl, source) {
  return scopedKey(createHash('sha256').update(JSON.stringify([type, frameUrl, elementId, index, source])).digest('hex'));
}

function match(v, checkpoints) {
  if (!v.mediaId || !(v.duration > 0)) return;
  const find = id => checkpoints.find(p => p.mediaId === id && p.type === v.type && p.duration === v.duration &&
    Number.isFinite(p.currentTime) && p.currentTime > 0 && (p.ended ? p.currentTime === v.duration : p.currentTime < v.duration));
  return find(v.mediaId) ?? (v.legacyId && find(v.legacyId));
}

export function identifyMedia(videos, checkpoints = []) {
  const counts = new Map();
  const players = videos.map(v => {
    const { source, frameUrl } = v;
    if (!source || source.startsWith('blob:')) return { ...v, mediaId:null };
    const frame = stableUrl(frameUrl), url = stableUrl(source);
    const mediaId = hash(v, frame, url);
    counts.set(mediaId, (counts.get(mediaId) ?? 0) + 1);
    const legacyId = frame === frameUrl && url === source ? undefined : hash(v, frameUrl, source);
    return { ...v, mediaId, legacyId };
  });
  for (const v of players) {
    // 两个 iframe 可能仅签名不同，旧哈希也不能用于消除这种歧义。
    if (counts.get(v.mediaId) > 1) {
      v.mediaId = null;
      v.legacyId = undefined;
    }
    v.point = match(v, checkpoints);
  }
  return players;
}

export function mediaItems(players) {
  return players.map(({ type, mediaId, duration, legacyId }, i) => ({
    type, mediaId, duration, index:i + 1, ...(legacyId && { legacyId }),
  }));
}

export function samePlayer(v, active) {
  return !!active && v.frame === active.frame && v.index === active.index && v.elementId === active.elementId &&
    v.type === active.type && (v.mediaId ? v.mediaId === active.mediaId : v.source === active.source);
}

// 平台可能拒绝续播或调回开头。未追上本片段的有效断点前，只更新界面上的实播位置。
export function advanceCheckpoint(active, sample) {
  const {type,mediaId,duration,position,playing}=sample;
  if (!mediaId || !duration || !(position>0)) return;
  const ended=sample.ended && position>=duration-0.05;
  if (!ended && (!playing || position>=duration)) return;
  const previous=active.point;
  if (previous && !previous.ended && previous.duration===duration && position<previous.currentTime && !ended) return;
  return {type,mediaId,duration,currentTime:ended?duration:position,ended};
}

export function nextMedia(players, active, skipped) {
  const pending = players.filter(v => !v.ended);
  const current = pending.find(v => samePlayer(v, active));
  if (current) return current;
  const locallyEnded = v => v.point?.ended && !v.time && !v.playing;
  // 只有存在其它未完成项时才跳过旧的结束记录。全已结束仍需重播并由目录回查。
  if (pending.some(v => !locallyEnded(v))) {
    for (const v of pending) if (locallyEnded(v)) skipped.add(v.mediaId);
  }
  return pending.find(v => v.playing) ?? pending.find(v => v.point && !v.point.ended) ??
    pending.find(v => !(locallyEnded(v) && skipped.has(v.mediaId)));
}
