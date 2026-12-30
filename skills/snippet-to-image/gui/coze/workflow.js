"use strict";

// Static low-code canvas. Layout follows measured node sizes, including wrapped fields.
(() => {
  const glyphs = {
    start: ['#5963ff', 'M9 5l10 7-10 7z'], end: ['#5963ff', 'M6 6h12v12H6z'],
    llm: ['#15151c', 'M4 16V8l8-5 8 5v8l-8 5zM4 8l8 5 8-5M12 13v8'],
    code: ['#00b5b6', 'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16'],
    plugin: ['#bc5af8', 'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10'],
    condition: ['#00afb1','M5 5v14m5 0V5h10m-10 7h8'],
    intent: ['#00afb1','M9 19h6m-6 3h6M9 16C-6 0 30 0 15 16M12 1v3M2 5l2 2m18-2-2 2'],
    knowledge: ['#4084ed','M5 5q0-2 2-2h12v17H7q-4 0-2-4zM6 16h13M9 8h6'],
    loop: ['#00afb1','M4 11a8 8 0 0 1 15-3l-5 0m6 5a8 8 0 0 1-15 3h5'],
    workflow: ['#61bf58','M3 10h5v5H3zm13-7h5v5h-5zm0 13h5v5h-5zM8 12h4V6h4m-4 6v6h4'],
    merge: ['#00afb1','M4 4h4l5 8-5 8H4m9-8h8m-4-4 4 4-4 4'],
    output: ['#5963ff','M3 12h14m-5-5 5 5-5 5M20 5v14'],
    input: ['#5963ff','M4 5v14m3-7h14m-5-5 5 5-5 5'],
    sql: ['#ff8413','M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0']
  };
  const tools = {
    back:'M15 5l-7 7 7 7', more:'M4 12h.4m7.4 0h.4m7.4 0h.4', play:'M7 5l11 7-11 7z',
    edit:'M14 5H5v14h14v-9M11 13L21 3m-5 0h5v5', add:'M12 5v14M5 12h14',
    time:'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l4 2', close:'M5 5l14 14M5 19L19 5',
    group:'M3 20v-1q0-5 6-5t6 5v1zM6 8a3 3 0 1 1 6 0 3 3 0 1 1-6 0M15 6q6 2 1 6m1 3q4 0 4 5h-3',
    map:'M3 3h13v13H3zM8 8h13v13H8z', grid:'M4 4h6v6H4zm10 0h6v6h-6zM4 14h6v6H4zm10 0h6v6h-6z',
    fit:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6', down:'M6 9l6 6 6-6',
    wrench:'M14 4a5 5 0 0 0-6 6l-5 6q-2 4 3 4l6-6a5 5 0 0 0 7-6l-4 3-4-4z',
    chat:'M4 4h16v13h-7l-5 4v-4H4zM8 9h8m-8 4h5'
  };
  function el(parent, cls, text) {
    const child = document.createElement('div');
    child.className = 'wf-' + cls;
    if (text !== undefined) child.textContent = text;
    parent.append(child);
    return child;
  }
  function svg(parent, tag, attributes) {
    const child = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attributes)) child.setAttribute(key, value);
    parent.append(child);
    return child;
  }
  function icon(parent, name) {
    const shape = glyphs[name];
    const box = svg(parent, 'svg', {viewBox:'0 0 24 24', width:18, height:18, fill:'none',
      stroke:'currentColor', 'stroke-width':name === 'more' ? 3 : 1.85,
      'stroke-linecap':'round', 'stroke-linejoin':'round'});
    if (shape) {
      box.classList.add('wf-icon');
      box.style.background = shape[0];
    }
    svg(box, 'path', {d:shape ? shape[1] : tools[name],
      fill:['play','start','end','workflow'].includes(name) ? 'currentColor' : 'none'});
  }
  function bar(root, c) {
    const header = el(root,'header');
    icon(header,'back'); icon(header,'workflow');
    const label = el(header,'label');
    el(label,'name',c.title);
    if (c.subtitle) el(label,'note',c.subtitle);
    icon(header,'edit');
    const right = el(header,'right');
    for (const key of ['map','time','group']) icon(right,key);
    el(right,'publish','发布');
  }
  function toolbar(root, ratio) {
    const row = el(root,'tools');
    icon(row,'fit'); el(row,'zoom',`${Math.round(100*ratio)}%`); icon(row,'down');
    icon(row,'chat'); icon(row,'grid');
    const add = el(row,'add'); icon(add,'add'); add.append('添加节点');
    icon(row,'wrench');
    const run = el(row,'run'); icon(run,'play'); run.append('试运行');
  }
  function panel(parent, trial) {
    const box = el(parent,'trial');
    const head = el(box,'trial-title','试运行');
    el(head,'log','查看日志'); icon(head,'close');
    el(box,'section','试运行输入');
    for (const [key, value] of Object.entries(trial.inputs)) {
      const label = el(box,'param',key); el(label,'pill','String');
      el(box,'value',value || '请输入'+key);
    }
    if (trial.output || trial.error) {
      el(box,'section',trial.error ? '错误信息' : '试运行输出');
      el(box,trial.error ? 'error' : 'value',trial.output || trial.error);
    }
    const footer = el(box,'footer');
    const run = el(footer,'run'); icon(run,'play'); run.append('试运行');
  }
  function card(parent, node) {
    const box = el(parent,'node');
    box.dataset.id = node.id;
    box.dataset.status = node.status;
    box.style.setProperty('--tint',glyphs[node.type][0]+'0d');
    const head = el(box,'node-title');
    icon(head,node.type); el(head,'text',node.title);
    if (node.status) el(head,'status',{success:'✓', error:'!', running:'⋯'}[node.status]);
    else if (!['start','end'].includes(node.type)) icon(head,'play');
    icon(head,'more');
    for (const [key, name] of [['inputs','输入'],['outputs','输出']]) {
      if (!node[key].length) continue;
      const line = el(box,'fields'); el(line,'key',name);
      const list = el(line,'list');
      for (const field of node[key]) el(list,'pill',field);
    }
    if (node.detail) el(box,'detail',node.detail);
    return box;
  }
  function layout(stage, c, available) {
    const groups = [], items = new Map();
    const vertical = available < 650;
    const gap = 82, w = 260;
    for (const node of c.nodes) {
      const box = card(stage,node);
      if (c.selected === node.id) box.classList.add('wf-selected');
      const item = {box, column:node.column, h:box.offsetHeight};
      items.set(node.id,item);
      (groups[node.column] ||= []).push(item);
    }
    const heights = groups.map(group => vertical ? Math.max(...group.map(n=>n.h)) :
      group.reduce((total,n) => total + n.h + 40,-40));
    const width = vertical ? Math.max(...groups.map(g=>g.length)) * (w+34)-34 : groups.length*(w+gap)-gap;
    const height = vertical ? heights.reduce((total,h)=>total+h+gap,-gap) : Math.max(...heights);
    let top = 0;
    groups.forEach((group, i) => {
      let y = (height-heights[i])/2;
      group.forEach((n,j) => {
        n.x = vertical ? (width-w)/2 + (j-(group.length-1)/2)*(w+34) : i*(w+gap);
        n.y = vertical ? top+(heights[i]-n.h)/2 : y;
        n.box.style.left = n.x+'px'; n.box.style.top = n.y+'px';
        y += n.h + 40;
      });
      top += heights[i] + gap;
    });
    const paths = svg(stage,'svg',{class:'wf-links',width,height});
    let detour = 0;
    for (const [from,to,label] of c.edges) {
      const a = items.get(from), b = items.get(to);
      const x = a.x+(vertical?w/2:w), y = a.y+(vertical?a.h:a.h/2);
      const u = b.x+(vertical?w/2:0), v = b.y+(vertical?0:b.h/2);
      let mx = (x+u)/2, my=(y+v)/2;
      let d = vertical ? `M${x} ${y}C${x} ${my},${u} ${my},${u} ${v}` :
                         `M${x} ${y}C${mx} ${y},${mx} ${v},${u} ${v}`;
      // Skipping a column routes above the other cards (left in portrait).
      if (b.column > a.column + 1) {
        detour += 32;
        if (vertical) {
          mx = -detour;
          d=`M${x} ${y}v24H${mx}V${v-24}H${u}V${v}`;
        } else {
          my = -detour;
          d=`M${x} ${y}h24V${my}H${u-24}V${v}`;
        }
      }
      svg(paths,'path',{d,fill:'none','stroke-linejoin':'round'});
      if (label) {
        const tag = el(stage,'edge-label',label);
        tag.style.left=mx+'px'; tag.style.top=my+'px';
      }
      for (const [cx,cy] of [[x,y],[u,v]]) svg(paths,'circle',{cx,cy,r:4});
      svg(paths,'path',{d:vertical?`M${u-4} ${v-13}l4 5 4-5`:`M${u-13} ${v-4}l5 4-5 4`,fill:'none'});
    }
    if (detour) stage.style[vertical?'left':'top']=detour+'px';
    return [width+(vertical?detour:0),height+(vertical?0:detour)];
  }
  window.renderWorkflow = async (root,c) => {
    const shell = el(root,'shell');
    if (c.frame === 'workspace') bar(shell,c);
    const body = el(shell,'body'), canvas = el(body,'canvas');
    const fit = el(canvas,'fit'), stage = el(fit,'stage');
    stage.style.fontSize = c.fontSize+'px';
    stage.style.lineHeight = Math.ceil(c.fontSize*1.55+c.lineGap)+'px';
    if (c.trial && c.frame !== 'none') panel(body,c.trial);
    await document.fonts.ready;
    const available = canvas.clientWidth;
    const [width,height] = layout(stage,c,available);
    const ratio = Math.min(1.08,(available-48)/width);
    stage.style.transform=`scale(${ratio})`;
    fit.style.width=width*ratio+'px'; fit.style.height=height*ratio+'px';
    if (c.frame !== 'none') toolbar(canvas,ratio);
    else canvas.classList.add('wf-bare');
  };
})();
