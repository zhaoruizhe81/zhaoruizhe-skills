"use strict";

(() => {
  const {add, icon, region, timecode} = Jianying;
  const panels = {
    media: ['媒体', '本地', '导入', '子草稿', '我的', '素材库', '云空间'],
    audio: ['音频', '音乐素材', '本地音乐', '音效素材', '收藏', '提取音乐', '版权校验'],
    text: ['文本', '新建文本', '默认文本', '花字', '文字模板', '智能字幕', '识别歌词'],
    stickers: ['贴纸', '贴纸素材', '我的收藏', '热门', '表情', '装饰'],
    effects: ['特效', '画面特效', '我的收藏', '人物特效', '智能特效'],
    transitions: ['转场', '转场效果', '我的收藏', '基础', '运镜', '光效'],
    filters: ['滤镜', '滤镜素材', '我的收藏', '人像', '风景', '影视'],
    adjust: ['调节', '自定义调节', '调节预设', '我的预设']
  };

  function topbar(root, c) {
    const bar = region(root, 'topbar', 'jy-row');
    icon(add(bar, 'jy-brand'), 'logo', 23);
    const menu = add(bar, 'jy-button', '菜单');
    icon(menu, 'down', 12);
    const saved = add(bar, 'jy-row jy-saved');
    icon(saved, 'sync', 17);
    add(saved, '', '已自动保存');
    add(bar, 'jy-name jy-ellipsis', c.project);
    const controls = add(bar, 'jy-row jy-top-actions');
    icon(controls, 'layout', 19);
    icon(controls, 'keyboard', 19);
    add(controls, 'jy-divider');
    for (const [name, label] of [['share', '分享'], ['send', '导出']]) {
      const button = add(controls, `jy-button jy-button-${name}`);
      icon(button, name);
      add(button, '', label);
    }
  }

  function libraryBar(parent, label, video) {
    const bar = add(parent, 'jy-row jy-library-bar');
    const button = add(bar, 'jy-button jy-import');
    icon(button, 'plus');
    add(button, '', label);
    if (video) {
      const record = add(bar, 'jy-button jy-record-button');
      icon(record, 'record');
      icon(record, 'down', 11);
    }
    const tools = add(bar, 'jy-row jy-library-tools');
    for (const key of ['search', 'newFolder', 'sort', 'grid']) icon(tools, key);
  }

  function empty(parent, symbol, label, detail = '') {
    const prompt = add(parent, 'jy-empty');
    icon(prompt, symbol, 35);
    add(prompt, '', label);
    if (detail) add(prompt, 'jy-detail', detail);
  }

  function mediaLibrary(parent, c, selected) {
    const audio = c.panel === 'audio';
    const items = audio ? c.media.filter(item => item.kind === 'audio') : c.media;
    libraryBar(parent, '导入', !audio);
    if (!items.length) {
      empty(parent, audio ? 'audio' : 'upload', '点击导入或拖拽素材到此处', audio ? '支持导入音频文件' : '支持视频、音频、图片');
      return;
    }
    const used = new Set(c.tracks.flatMap(track => track.clips.map(clip => clip.media)));
    const grid = add(parent, audio ? 'jy-audios' : 'jy-media-grid');
    for (const item of items) {
      const card = add(grid, 'jy-media-item');
      if (selected?.media === item.id) card.classList.add('current');
      const cover = add(card, 'jy-thumb');
      if (item.image) cover.append(Studio.picture(item.image));
      else if (item.kind === 'audio') {
        cover.classList.add('jy-sound-card');
        icon(cover, 'waveform', 26);
      } else icon(cover, item.kind === 'image' ? 'image' : 'media', 25);
      add(card, 'jy-media-name jy-ellipsis', item.name);
      if (item.duration && item.kind !== 'image') {
        const tc = timecode(item.duration, c.fps).split(':');
        add(audio ? card : cover, 'jy-duration', tc.slice(item.duration < 3600 ? 1 : 0, 3).join(':'));
      }
      if (audio) icon(card, 'plusCircle');
      else if (used.has(item.id)) add(cover, 'jy-used', '已添加');
    }
  }

  function library(root, c, selected) {
    const panel = region(root, 'library', 'jy-pane');
    const tabs = add(panel, 'jy-row jy-library-tabs');
    const key = c.view === 'captions' ? 'text' : c.panel;
    for (const [id, [label]] of Object.entries(panels)) {
      const tab = add(tabs, key === id ? 'current' : '');
      icon(tab, id, 21);
      add(tab, '', label);
    }
    if (c.view === 'captions') return captions(panel, c);
    const main = add(panel, 'jy-library-main');
    const rail = add(main, 'jy-categories');
    const [, group, active, ...sections] = panels[key];
    const heading = add(rail, 'jy-row', group);
    icon(heading, 'down', 12);
    add(rail, 'current', active);
    for (const label of sections) add(rail, '', label);
    const content = add(main, 'jy-library-content');
    if (key === 'media' || key === 'audio') mediaLibrary(content, c, selected);
    else if (key === 'text' || key === 'adjust') {
      const text = key === 'text';
      libraryBar(content, text ? '新建文本' : '新建调节', false);
      const tile = add(content, 'jy-preset', text ? '默认文本' : '自定义调节');
      icon(tile, 'plus', 15);
    } else {
      const find = add(content, 'jy-row jy-find');
      icon(find, 'search');
      add(find, '', `搜索${panels[key][0]}`);
      empty(content, key, '暂无收藏');
    }
  }

  function captions(parent, c) {
    const panel = region(parent, 'captions');
    const bar = add(panel, 'jy-row jy-caption-tools');
    add(bar, 'jy-heading', '字幕列表');
    add(bar, 'jy-count', `共 ${c.captions.length} 条`);
    const tools = add(bar, 'jy-row jy-library-tools');
    icon(tools, 'search');
    icon(tools, 'plus');
    icon(tools, 'trash');
    if (!c.captions.length) return empty(panel, 'captions', '暂无字幕', '请先识别或导入字幕');
    const list = add(panel, 'jy-caption-list');
    const focus = c.captions.find(item => item.id === c.selected) || c.captions.find(item =>
      item.start <= c.position && c.position < Math.round((item.start + item.duration) * 1e6) / 1e6);
    c.captions.forEach((item, i) => {
      const row = add(list, 'jy-caption-row');
      if (item === focus) row.classList.add('current');
      add(row, 'jy-caption-index', i + 1);
      const times = add(row, 'jy-caption-times');
      add(times, '', timecode(item.start, c.fps));
      add(times, '', timecode(item.start + item.duration, c.fps));
      add(row, 'jy-caption-text', item.text);
    });
    const current = list.querySelector('.current');
    if (current) list.scrollTop = current.offsetTop - (list.clientHeight - current.offsetHeight) / 2;
  }

  function player(root, c) {
    const player = region(root, 'player', 'jy-pane');
    const bare = c.frame === 'none';
    if (!bare) {
      const head = add(player, 'jy-row jy-player-head');
      add(head, 'jy-heading', '播放器');
      icon(head, 'safe', 17);
      icon(head, 'popout', 17);
    }
    const stage = add(player, 'jy-stage');
    const preview = region(stage, 'preview');
    const [w, h] = c.ratio.split(':').map(Number);
    const aspect = w / h || 16 / 9;
    preview.style.aspectRatio = String(aspect);
    if (!bare) preview.style.width = `${Math.min(stage.clientWidth, stage.clientHeight * aspect)}px`;
    if (c.preview) preview.append(Studio.picture(c.preview));
    if (c.subtitle) add(preview, 'jy-subtitle', c.subtitle);
    if (bare) return;
    const controls = add(player, 'jy-row jy-controls');
    const tc = add(controls, 'jy-row jy-timecode');
    add(tc, '', timecode(c.position, c.fps));
    add(tc, '', '/');
    add(tc, '', timecode(c.duration, c.fps));
    icon(controls, 'play', 19);
    const tools = add(controls, 'jy-row jy-player-tools');
    icon(tools, 'sound', 17);
    icon(tools, 'zoom', 17);
    add(tools, 'jy-resolution', '适应');
    add(tools, 'jy-ratio', c.ratio);
    icon(tools, 'expand', 18);
  }

  window.renderJianying = async config => {
    const c = {view: 'editor', frame: 'workspace', panel: 'media', width: 1440, ratio: '16:9',
               media: [], captions: [], tracks: [], position: 0, duration: 0, fps: 30, ...config};
    const root = SnippetUI.workspace(c, 'jianying');
    root.style.fontFamily = await sessionFont(c.font, 'var(--ui-font)', 'Jianying');
    c.sources = new Map(c.media.map(item => [item.id, item]));
    if (c.view === 'home') await window.jyHome(root, c);
    else if (c.view === 'timeline') JianyingTimeline(root, c);
    else if (c.frame === 'none' && c.view !== 'export') {
      if (c.view === 'captions') captions(root, c);
      else player(root, c);
    } else {
      const track = c.tracks.find(t => t.clips.some(clip => clip.id === c.selected));
      const selected = track?.clips.find(clip => clip.id === c.selected);
      if (c.frame === 'workspace') topbar(root, c);
      const panels = add(root, 'jy-panels');
      library(panels, c, selected);
      player(panels, c);
      JianyingInspector(panels, c, track?.kind, selected);
      JianyingTimeline(root, c);
      if (c.view === 'export') await window.jyExport(root, c);
    }
    await Promise.all([document.fonts.ready, ...Array.from(root.querySelectorAll('img'), img => img.decode())]);
  };
})();
