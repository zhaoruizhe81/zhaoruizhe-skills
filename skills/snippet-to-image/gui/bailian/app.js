"use strict";

(() => {
  const shapes = {
    start: 'M12 3v9m-5-7a9 9 0 1 0 10 0', end: 'M5 21V4m0 1c5-5 9 4 15-1v11c-6 5-10-4-15 1',
    llm: 'M7 10V8a5 5 0 1 1 10 0v2a5 5 0 1 1-5 8 5 5 0 1 1-5-8Zm0 0 3 5m7-5-3 5m-5-6h6',
    multimodal: 'M9 3H5v4m10-4h4v4M5 17v4h4m6 0h4v-4M12 7q0 4 4 5-4 1-4 5-1-4-4-5 3-1 4-5Z',
    knowledge: 'M5 19V5q0-2 2-2h12v18H7q-4-1 0-4h12M10 3v9l2-2 2 2V3',
    api: 'M9 14 15 8m-5 1 4-5a4.3 4.3 0 0 1 6 6l-4 4m-2 1-4 5a4.3 4.3 0 0 1-6-6l4-4',
    mcp: 'M11 2h7l-5 8h6L8 22l2-9H5Z', sql: 'm2 9 10-6 10 6-10 6Zm1 4 9 6 9-6M3 17l9 5 9-5',
    plugin: 'M4 4h6a3 3 0 1 0 5 0h5v6a3 3 0 1 1 0 5v5H4v-5a3 3 0 1 0 0-5Z',
    workflow: 'M3 4h18v6H3zM3 14h7v6H3zm11 0h7v6h-7z', agent: 'M3 8h18v12H3zM12 4v4m-1-4h2M8 13v2m8-2v2',
    output: 'M14 5H3v14h11M9 12h13m-5-5 5 5-5 5', input: 'M10 5h11v14H10M2 12h13m-5-5 5 5-5 5',
    document: 'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4', code: 'M4 3h11l5 5v13H4ZM9 10l-2 3 2 3m6-6 2 3-2 3m-2-7-2 8',
    condition: 'M3 6h2c6 0 7 12 13 12h3m-4-4 4 4-4 4M3 18h2c6 0 7-12 13-12h3m-4-4 4 4-4 4',
    intent: 'M9 17c0-3-4-4-4-8a7 7 0 0 1 14 0c0 4-4 5-4 8ZM10 21h4m-2-4v-6L9 8m3 3 3-3',
    loop: 'M4 10a8 8 0 0 1 15-2l-4 1m4-1 1-4M20 14a8 8 0 0 1-15 2l4-1m-4 1-1 4',
    batch: 'm3 9 9-5 9 5-9 5Zm0 4 9 5 9-5M3 17l9 5 9-5', merge: 'M8 3Q4 3 5 9l-3 3 3 3q-1 6 3 6m8-18q4 0 3 6l3 3-3 3q1 6-3 6M10 10l4 4m0-4-4 4',
    assign: 'M20 11V4H4v16h7M8 8h5m-5 4h3m4 8-3 1 1-3 7-7 2 2Z', parameter: 'M4 5h9M4 11h6m-6 6h6m6-12h4v12h-4m-2-6h6m-4-3-3 3 3 3',
    back: 'M20 12H4m7-7-7 7 7 7', down: 'm6 9 6 6 6-6', up: 'm6 15 6-6 6 6',
    side: 'M3 4h18v16H3ZM10 4v16m7-11-3 3 3 3', search: 'M17 10A7 7 0 1 1 3 10a7 7 0 0 1 14 0Zm-2 5 6 6',
    settings: 'M9 3h6l1 2 3 1 3 5-2 2v3l-4 4h-2l-2 2-3-2H6l-3-5v-2l-1-3 3-5h2ZM16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
    chart: 'M3 3v17h18M6 16l5-6 4 3 6-8', save: 'M3 3h14l4 4v14H3ZM8 3v6h8V3M7 21v-7h10v7',
    checkList: 'M11 19H4V4h15v8M8 9h7m-7 4h4m1 4 3 3 6-7', variables: 'M8 3H4v18h4M16 3h4v18h-4M9 9l6 6m-6 0 6-6',
    play: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM10 8l6 4-6 4Z', more: 'M5 12h.1m7 0h.1m7 0h.1',
    minus: 'M17 10A7 7 0 1 1 3 10a7 7 0 0 1 14 0Zm-2 5 6 6M7 10h6', plus: 'M17 10A7 7 0 1 1 3 10a7 7 0 0 1 14 0Zm-2 5 6 6M7 10h6m-3-3v6',
    map: 'M2 5h20v14H2Zm12 8h5v3h-5Z', fit: 'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6M7 7h10v10H7Z',
    add: 'M6 12h12M12 6v12', grid: 'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z',
    mouse: 'M5 10a7 7 0 0 1 14 0v4a7 7 0 0 1-14 0zm7-4v4', keyboard: 'M2 5h20v14H2zM6 9h1m4 0h1m4 0h1M6 12h1m4 0h1m4 0h1M8 16h8',
    undo: 'M8 4 3 9l5 5M3 9h12a5 5 0 0 1 0 10H5', redo: 'M16 4l5 5-5 5m5-5H9a5 5 0 0 0 0 10h10',
    close: 'M6 6l12 12M6 18 18 6', tune: 'M5 3v18m7-18v18m7-18v18M3 9h4m3 7h4m3-9h4',
    clean: 'M9 9V5a3 3 0 0 1 6 0v4m-9 0h12l2 12H4Zm-1 5h14', copy: 'M8 7h12v14H8ZM4 17V3h12',
    expand: 'M14 4h6v6m0-6-7 7m-3 9H4v-6m0 6 7-7', target: 'M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0ZM12 2v4m0 12v4M2 12h4m12 0h4',
    clip: 'M20 11 11 20A6 6 0 0 1 3 12l9-9a4 4 0 0 1 6 6l-9 9a2 2 0 0 1-3-3l8-8', send: 'M12 20V4m-7 7 7-7 7 7',
    success: 'm5 12 5 5 9-10', error: 'M12 5v9m0 4v.5', running: 'M12 4v8l5 3', info: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 11v6m0-11v.5'
  };
  const library = [
    ['基础', '#8086ff', {llm:'大模型', multimodal:'多模态生成', knowledge:'知识库'}],
    ['工具', '#60b6f7', {api:'API', mcp:'MCP', sql:'数据连接器', plugin:'插件', workflow:'应用组件', output:'流程输出'}],
    ['逻辑', '#f08b3a', {code:'脚本', condition:'条件判断', intent:'意图分类', loop:'循环', batch:'批处理'}],
    ['变量', '#ea88b5', {merge:'变量处理', assign:'变量赋值', parameter:'参数提取'}]
  ];
  const colors = {document:'#60b6f7', agent:'#60b6f7'};
  for (const [,color,entries] of library) for (const key of Object.keys(entries)) colors[key] = color;

  function el(parent, cls, text) {
    const item = document.createElement('div');
    item.className = cls;
    if (text !== undefined) item.textContent = text;
    parent.append(item);
    return item;
  }
  function svg(parent, tag, attrs) {
    const item = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key,value] of Object.entries(attrs)) item.setAttribute(key, value);
    parent.append(item);
    return item;
  }
  function icon(parent, key, cls = '') {
    const item = svg(parent, 'svg', {viewBox:'0 0 24 24', class:`icon ${cls}`});
    svg(item, 'path', {d:shapes[key], 'stroke-width':key === 'more' ? 2.9 : 1.65});
    if (cls === 'type') item.style.background = colors[key] || '#8086ff';
    return item;
  }
  function header(root, c) {
    const bar = el(root, 'header');
    icon(bar, 'back', 'btn');
    const title = el(bar, 'title');
    el(title, 'name', c.title);
    if (c.subtitle) el(title, 'subtitle', c.subtitle);
    const tabs = el(bar, 'tabs');
    el(tabs, 'active', '画布配置'); el(tabs, '', '发布渠道');
    const menu = el(bar, 'menu');
    for (const key of ['output','variables','settings']) icon(menu, key, 'btn optional');
    const observe = el(menu, 'btn optional');
    icon(observe,'chart'); el(observe,'','观测');
    el(menu, 'btn', '测试'); icon(menu, 'checkList', 'btn optional');
    el(menu, 'divider optional'); icon(menu, 'save', 'btn optional');
    el(menu, 'btn version', '版本管理'); el(menu, 'btn publish', '发布');
  }
  function sidebar(body) {
    const side = el(body, 'sidebar');
    icon(el(side, 'side-head', '节点管理'), 'side');
    const tabs = el(side, 'side-tabs');
    el(tabs, 'current', '节点库'); el(tabs,'','当前');
    const find = el(side, 'search');
    icon(find, 'search'); el(find, '', '搜索节点名称');
    for (const [name,,entries] of library) {
      const group = el(side,'group');
      el(group,'category',name);
      for (const [key,label] of Object.entries(entries)) {
        const row = el(group, 'entry');
        icon(row,key,'type'); el(row,'',label);
      }
    }
  }
  function toolbar(canvas, zoom) {
    const tools = el(canvas, 'tools');
    const scale = el(tools, 'cluster');
    icon(scale,'map'); el(scale,'divider'); icon(scale,'minus');
    el(scale,'',`${Math.round(zoom * 100)}%`); icon(scale,'plus'); el(scale,'divider'); icon(scale,'fit');
    const actions = el(tools,'cluster');
    icon(actions,'add','add'); icon(actions,'grid'); el(actions,'divider');
    icon(actions,'mouse'); icon(actions,'down'); el(actions,'divider'); icon(actions,'keyboard');
    const history = el(tools, 'cluster history');
    icon(history,'undo'); icon(history,'redo');
  }
  function testPanel(body, c) {
    const {inputs, output, error} = c.trial;
    const panel = el(body, 'panel trial');
    const head = el(panel, 'panel-head', '测试');
    el(head,'mode','文本对话'); icon(head,'down'); icon(head,'close','push');
    const tools = el(panel, 'trial-tools');
    for (const key of ['settings','tune','clean']) icon(tools,key);
    const entries = Object.entries(inputs);
    if (entries.length) {
      const message = el(panel,'bubble');
      for (const [k,v] of entries) {
        const implicit = entries.length === 1 && /^(?:sys\/)?(?:query|input|问题)$/i.test(k);
        el(message, 'text', implicit && v ? v : `${k}：${v}`);
      }
    }
    const trace = c.nodes.filter(n => n.status).sort((a,b) => a.column - b.column);
    const state = error ? 'error' : output ? 'success' : trace.some(n => n.status === 'error') ? 'error' :
      trace.some(n => n.status === 'running') ? 'running' : '';
    if (state || trace.length) {
      const result = el(panel, 'result');
      if (state) icon(result, state, `state ${state}`);
      el(result, '', {success:'执行成功', error:'执行失败', running:'执行中'}[state] || '执行过程');
      icon(result, 'up');
      const list = el(panel, 'trace');
      for (const n of trace) {
        const step = el(list,'step');
        icon(step,n.type,'type'); el(step,'text',n.title); icon(step,'down'); icon(step,'target','push');
        const status = el(step,'badge '+n.status);
        icon(status,n.status,'state');
        el(status,'',{success:'成功',error:'失败',running:'执行中'}[n.status]);
      }
    }
    if (output || error) {
      const final = el(panel, 'final');
      const row = el(final,'final-head',error ? '错误信息' : '工作流最终输出：结束节点');
      icon(row,'up'); el(row,'push',error ? 'Text' : 'Markdown');
      icon(row,'down'); el(row,'divider'); icon(row,'copy'); icon(row,'expand');
      el(final, error ? 'text failure' : 'text', error || output);
      const foot = el(panel,'response-tools');
      icon(foot,'map'); icon(foot,'loop');
    }
    const composer = el(panel, 'composer');
    icon(composer, 'clip'); icon(composer,'send','push');
    el(panel,'notice','内容由 AI 生成，仅供参考');
  }
  function settings(parent, node) {
    for (const [key, value] of Object.entries(node.config || {})) {
      const section = el(parent, 'setting');
      icon(el(section, 'setting-head',key),'info');
      const limit = /^(温度系数|温度|temperature)$/i.test(key) ? 2 :
        /^(最长回复长度|最长回复字数|max_tokens)$/i.test(key) ? 8000 : 0;
      if (limit && /^\d+(\.\d+)?$/.test(value) && Number(value) <= limit) {
        const row = el(section,'slider');
        const track = el(row,'track');
        el(track,'progress').style.width = `${Number(value)/limit*100}%`;
        el(row,'field',value);
        continue;
      }
      const prompt = /提示词|prompt/i.test(key);
      const field = el(section, prompt ? 'field prompt' : 'field');
      el(field,'text',value);
      if (/^(?:模型(?:配置|名称)?|model|输出格式)$/i.test(key)) icon(field,'down','push');
      if (prompt) el(field,'count',`${[...value].length} 字符`);
    }
  }
  function variables(panel, label, values) {
    if (!values.length) return;
    const group = el(panel, 'setting');
    icon(el(group,'setting-head',label),'info');
    for (const value of values) {
      const field = el(group, 'field');
      icon(field,'target'); el(field,'text',value); icon(field,'down','push');
    }
  }
  function configPanel(body, node) {
    const panel = el(body, 'panel config');
    const head = el(panel, 'panel-head');
    icon(head,node.type,'type'); el(head,'text',node.title);
    icon(head,'play','push'); icon(head,'more'); icon(head,'close');
    variables(panel,'输入',node.inputs);
    settings(panel,node);
    variables(panel,'输出',node.outputs);
  }
  window.renderBailian = async config => {
    const c = {frame:'workspace', width:1440, ...config};
    const root = document.getElementById('workspace');
    root.replaceChildren();
    root.dataset.frame = c.frame;
    root.style.width = `${Math.max(480, c.width)}px`;
    root.style.setProperty('--size', `${c.fontSize ?? 15}px`);
    root.style.setProperty('--gap', `${c.lineGap ?? 0}px`);
    root.style.fontFamily = await window.sessionFont(c.font, '"Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif', 'Bailian');
    if (c.frame === 'workspace') header(root,c);
    const body = el(root, 'body');
    if (c.frame === 'workspace') sidebar(body);
    const canvas = el(body, 'canvas');
    const configured = c.nodes.find(n => (!c.selected || n.id === c.selected) && Object.keys(n.config || {}).length);
    if (c.frame !== 'none') {
      if (c.trial) testPanel(body,c);
      else if (configured) configPanel(body,configured);
    }
    await document.fonts.ready;
    const zoom = window.bailianCanvas(canvas, c, c.selected || configured?.id, {el, svg, icon, settings});
    if (c.frame !== 'none') toolbar(canvas, zoom);
    return [];
  };
})();
