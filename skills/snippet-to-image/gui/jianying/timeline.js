"use strict";

const JianyingTimeline = (() => {
  const {add, icon, region, timecode} = Jianying;
  const kinds = {text: 'text', audio: 'audio', video: 'media', effect: 'effects'};

  function tools(panel) {
    const bar = region(panel, 'toolbar', 'jy-row');
    const left = add(bar, 'jy-row jy-edit-tools');
    const pointer = add(left, 'jy-row jy-active');
    icon(pointer, 'pointer', 19);
    icon(pointer, 'down', 11);
    for (const key of '| undo redoArrow | split trim trim trash | reverse mirror rotate crop | marker'.split(' ')) {
      if (key === '|') add(left, 'jy-divider');
      else icon(left, key, 18);
    }
    const right = add(bar, 'jy-row jy-track-tools');
    icon(right, 'mic', 18);
    add(right, 'jy-divider');
    for (const key of ['magnet', 'snap', 'link', 'fit']) icon(right, key, 18);
    const zoom = add(right, 'jy-row jy-track-zoom');
    icon(zoom, 'minusCircle', 17);
    add(zoom, 'jy-zoom-slider');
    icon(zoom, 'plusCircle', 17);
  }

  function ruler(parent, seconds, width, position) {
    const row = region(parent, 'ruler', 'jy-row');
    const label = add(row, 'jy-row jy-track-title');
    icon(label, 'layers');
    add(label, '', '轨道');
    const ticks = add(row, 'jy-track-rail');
    const intervals = [.1, .2, .5, 1, 2, 3, 5, 10, 15, 20, 30, 60, 120, 180, 300, 600, 900, 1800, 3600, 7200, 10800];
    const step = intervals.find(value => value * width / seconds >= 71) || 14400;
    const parts = step * width / seconds > 105 ? 10 : 5;
    const count = Math.floor(seconds * parts / step + 1e-6);
    for (let i = 0; i <= count; i++) {
      const second = step * i / parts;
      const tick = add(ticks, i % parts ? 'jy-tick' : 'jy-tick major');
      tick.style.left = `${100 * second / seconds}%`;
      if (i % parts === 0) {
        const label = timecode(second, 10).slice(seconds >= 3600 ? 0 : 3, -3);
        const stamp = add(tick, '', step < 1 ? `${label}.${Math.round(second * 10) % 10}` : label);
        const distance = (position - second) * width / seconds;
        if (i && Math.abs(distance) < 24) {
          const room = width - second * width / seconds;
          stamp.style.transform = distance < 0 && room > 24 ? 'translateX(8px)' : 'translateX(calc(-100% - 8px))';
        }
      }
    }
  }

  // Audio samples are never loaded. The same clip always gets the same silhouette.
  function waveform(parent, clip, width) {
    const {svg} = SnippetUI;
    const bars = Math.max(1, Math.ceil(width / 1.5));
    const wave = svg(parent, 'svg', {class: 'jy-wave', viewBox: `0 0 ${bars} 30`, preserveAspectRatio: 'none'});
    let seed = 1;
    for (const ch of String(clip.id)) seed = (Math.imul(seed, 31) + ch.charCodeAt(0)) >>> 0;
    const volume = Math.min(1.3, (clip.volume ?? 100) / 100);
    let line = '';
    for (let i = 0; i < bars; i++) {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      const envelope = .64 + .2 * Math.sin(i / 24) + .13 * Math.sin(i / 7) + .1 * Math.cos(i / 4);
      const amplitude = Math.min(14, Math.round(volume * (4 + 11 * seed / 4294967296) * envelope));
      line += `M${i} ${15 - amplitude}v${amplitude * 2}`;
    }
    svg(wave, 'path', {d: line, stroke: 'currentColor', 'stroke-width': .82});
  }

  function clipNode(rail, c, track, clip, width, seconds) {
    const item = add(rail, 'jy-clip');
    item.style.left = `${100 * clip.start / seconds}%`;
    item.style.width = `${100 * clip.duration / seconds}%`;
    if (clip.id === c.selected) item.classList.add('selected-clip');
    const source = c.sources.get(clip.media);
    const label = add(item, 'jy-row jy-clip-label');
    const kind = track.kind;
    icon(label, source?.kind === 'image' ? 'image' : kinds[kind], 13);
    add(label, 'jy-ellipsis', clip.text || clip.name || source?.name);
    const pixels = width * clip.duration / seconds;
    if (kind === 'video') {
      const image = clip.image || source?.image;
      const strip = add(item, 'jy-filmstrip');
      if (image) {
        const picture = Studio.picture(image);
        for (let i = 0; i < Math.ceil(pixels / 68); i++) strip.append(i ? picture.cloneNode() : picture);
      } else icon(strip, 'media', 24);
      if (source?.kind !== 'image') waveform(item, clip, pixels);
    } else if (kind === 'audio') waveform(item, clip, pixels);
  }

  function trackNode(parent, c, track, width, seconds) {
    const row = add(parent, `jy-track jy-track-${track.kind}`);
    if (track.muted) row.classList.add('muted');
    if (track.locked) row.classList.add('locked');
    const title = add(row, 'jy-track-title jy-row');
    icon(title, kinds[track.kind]);
    add(title, 'jy-ellipsis', track.name);
    icon(title, track.locked ? 'lock' : 'unlock', 15);
    if (track.kind !== 'audio') icon(title, 'eye');
    if (track.kind === 'video' || track.kind === 'audio') icon(title, track.muted ? 'mute' : 'sound', 15);
    const rail = add(row, 'jy-track-rail');
    for (const clip of track.clips) clipNode(rail, c, track, clip, width, seconds);
  }

  return (root, c) => {
    const timeline = region(root, 'timeline', 'jy-pane');
    if (c.frame !== 'none') tools(timeline);
    const body = add(timeline, 'jy-timeline-body');
    // Ruler, clips and cursor share the rail's exact origin and pixel scale.
    const overlay = add(body, 'jy-track-rail jy-cursor-layer');
    const width = overlay.clientWidth;
    const seconds = c.duration || 30;
    const cursor = add(overlay, 'jy-playhead');
    cursor.style.left = `${100 * c.position / seconds}%`;
    ruler(body, seconds, width, c.position);
    const tracks = region(body, 'tracks');
    const content = add(tracks, 'jy-track-rows');
    for (const track of c.tracks) trackNode(content, c, track, width, seconds);
    if (!c.tracks.length) {
      const hint = add(content, 'jy-row jy-drop');
      icon(hint, 'media', 20);
      add(hint, '', '拖拽素材到这里开始创作');
    }
    const selected = tracks.querySelector('.selected-clip');
    if (selected) tracks.scrollTop = selected.closest('.jy-track').offsetTop - (tracks.clientHeight - selected.clientHeight) / 2;
    add(timeline, 'jy-track-scroll');
  };
})();
