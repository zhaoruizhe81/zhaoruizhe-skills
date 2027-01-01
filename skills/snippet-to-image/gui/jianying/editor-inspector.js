"use strict";

const JianyingInspector = (() => {
  const {add, icon, region, timecode} = Jianying;

  function tabs(panel, main, sub) {
    for (const [name, items] of [['jy-mode', main], ['jy-submode', sub]]) {
      if (!items) continue;
      const row = add(panel, `jy-row ${name}`);
      for (const label of items.split(' ')) add(row, '', label);
    }
  }

  function group(panel, title) {
    const block = add(panel, 'jy-group');
    const head = add(block, 'jy-row jy-group-heading');
    icon(head, 'down', 12);
    add(head, 'jy-heading', title);
    icon(head, 'reset', 16);
    icon(head, 'key', 16);
    return block;
  }

  function property(block, label, key = true) {
    const row = add(block, 'jy-row jy-property');
    add(row, 'jy-property-name', label);
    const value = add(row, 'jy-row jy-property-value');
    if (key) icon(row, 'diamond', 14);
    return value;
  }

  function field(row, value, unit = '') {
    const box = add(row, 'jy-row jy-field');
    add(box, 'jy-ellipsis', value);
    if (unit) add(box, 'jy-unit', unit);
    add(box, 'jy-spinner');
  }

  function menu(block, name, value) {
    const box = add(property(block, name, false), 'jy-row jy-field');
    add(box, 'jy-ellipsis', value);
    icon(box, 'down', 13);
  }

  function range(block, name, value, max = 100, unit = '%') {
    const row = property(block, name);
    const slider = add(row, 'jy-range');
    slider.style.setProperty('--position', `${100 * Math.min(1, value / max)}%`);
    field(row, value, unit);
  }

  function check(parent, label, enabled) {
    const row = add(parent, 'jy-row jy-option');
    const box = add(row, enabled ? 'jy-box enabled' : 'jy-box');
    if (enabled) icon(box, 'check', 12);
    add(row, '', label);
  }

  function video(panel, clip, still) {
    tabs(panel, still ? '画面 动画 调节' : '画面 音频 变速 动画 调节', '基础 抠像 蒙版 美颜美体');
    const transform = group(panel, '位置大小');
    range(transform, '缩放', clip.scale, 500);
    check(transform, '等比缩放', true);
    const axes = property(transform, '位置');
    for (const axis of ['X', 'Y']) {
      add(axes, 'jy-axis', axis);
      field(axes, 0);
    }
    const rotation = property(transform, '旋转');
    icon(rotation, 'rotate', 17);
    field(rotation, '0.00', '°');
    const align = property(transform, '对齐', false);
    align.classList.add('jy-align');
    for (const mode of ['left', 'center', 'right', 'left', 'center', 'right']) icon(align, mode, 16);
    const blend = group(panel, '混合');
    menu(blend, '模式', '正常');
    range(blend, '不透明度', clip.opacity);
    if (!still) check(group(panel, '防抖'), '视频防抖', false);
  }

  function text(panel, clip) {
    tabs(panel, '文本 动画 跟踪 朗读', '基础 气泡 花字');
    const edit = add(panel, 'jy-group jy-edit');
    check(edit, '应用到全部字幕', true);
    add(edit, 'jy-text-input', clip.text || clip.name);
    menu(edit, '字体', '系统默认');
    range(edit, '字号', 8, 40, '');
    const style = property(edit, '样式', false);
    for (const key of ['B', 'I', 'U']) add(style, 'jy-style', key);
    add(style, 'jy-divider');
    for (const key of ['left', 'center', 'right']) icon(style, key, 16);
    add(property(edit, '颜色', false), 'jy-swatch');
    range(edit, '不透明度', clip.opacity);
    group(panel, '预设样式').classList.add('jy-extra');
  }

  function audio(panel, clip) {
    tabs(panel, '基础 变声 变速');
    const volume = group(panel, '音量');
    range(volume, '音量', clip.volume, 200);
    range(volume, '淡入时长', 0, 10, 's');
    range(volume, '淡出时长', 0, 10, 's');
    for (const label of ['响度统一', '人声美化', '降噪', '声道设置']) check(add(panel, 'jy-group'), label, false);
  }

  function details(panel, c) {
    tabs(panel, '草稿参数');
    const block = add(panel, 'jy-group');
    for (const [label, value] of [['名称', c.project], ['比例', c.ratio], ['帧率', `${c.fps} fps`],
      ['时长', timecode(c.duration, c.fps)], ['色彩空间', 'SDR - Rec.709']]) {
      add(property(block, label, false), 'jy-ellipsis', value);
    }
    add(panel, 'jy-button jy-modify', '修改');
  }

  return (root, c, kind, clip) => {
    const panel = region(root, 'inspector', 'jy-pane');
    if (kind === 'video') video(panel, clip, c.sources.get(clip.media)?.kind === 'image');
    else if (kind === 'audio') audio(panel, clip);
    else if (kind === 'text') text(panel, clip);
    else if (kind === 'effect') {
      tabs(panel, '特效');
      const effect = group(panel, '画面特效');
      add(property(effect, '名称', false), 'jy-ellipsis', clip.name);
      range(effect, '不透明度', clip.opacity);
    } else details(panel, c);
  };
})();
