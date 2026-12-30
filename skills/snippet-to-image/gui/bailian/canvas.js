"use strict";

(() => {
  function card(stage, node, outgoing, active, bare, {el, icon, settings}) {
    const box = el(stage, active ? 'node selected' : 'node');
    box.dataset.id = node.id;
    box.dataset.status = node.status;
    const head = el(box, 'node-head');
    icon(head,node.type,'type'); el(head,'text',node.title);
    if (node.status) icon(head,node.status,`state ${node.status}`);
    else if (!['start','end'].includes(node.type)) icon(head,'play');
    icon(head,'more');
    const split = ['intent','condition'].includes(node.type) && node.outputs.length === outgoing.length;
    for (const [key, label] of [['inputs','输入'],['outputs','输出']]) {
      if (!node[key].length || (key === 'outputs' && split)) continue;
      const line = el(box, 'params');
      el(line, 'key',label);
      const values = el(line, 'values');
      for (const value of node[key]) el(values, 'text param',value);
    }
    if (node.detail) el(box, 'text detail',node.detail);
    if (bare) settings(box,node);
    else {
      const model = Object.entries(node.config || {}).find(([k]) => /^(?:模型(?:配置|名称)?|model)$/i.test(k));
      if (model && model[1] && model[1] !== node.detail) {
        const row = el(box,'model');
        icon(row,'llm'); el(row,'text',model[1]);
      }
    }
    // Keep each edge caption inside its source, so even multi-line labels have a dedicated port.
    if (split || outgoing.some(edge => edge.label)) {
      outgoing.forEach((edge,i) => {
        const row = el(box, 'branch');
        if (split && node.outputs[i] !== edge.label) el(row,'text',node.outputs[i]);
        if (edge.label || !split) el(row,'text',edge.label || edge.b.node.title);
        edge.row = row;
      });
    }
    return box;
  }

  function arrange(groups, vertical, w, gap, margin) {
    let width = 0, height = 0;
    for (const group of groups) {
      // In portrait mode large fan-outs use a single stack, with ports on the sides.
      const stack = vertical && group.length > 2;
      const across = vertical && !stack;
      const spacing = vertical ? 36 : Math.max(40, Math.min(100, (480-group.reduce((sum,n) => sum+n.h,0))/Math.max(1,group.length-1)));
      const span = across ? group.length * (w + spacing) - spacing : w;
      const h = across ? Math.max(...group.map(n => n.h)) : group.reduce((sum,n) => sum+n.h+spacing, -spacing);
      const pitch = Math.min(10,54/group.length);
      let offset = 0;
      group.forEach((n,index) => {
        n.stack = stack;
        n.left = 20 + pitch*index;
        n.right = 20 + pitch*(group.length-index-1);
        n.x = vertical ? (w-span)/2 + (across ? index*(w+spacing) : 0) : width;
        n.y = (vertical ? height : -h/2) + (across ? (h-n.h)/2 : offset);
        offset += n.h+spacing;
        n.top = height;
        n.bottom = height+h;
      });
      width = vertical ? Math.max(width, span + (stack ? 2*group[0].right : 0)) : width+w+gap;
      height = vertical ? height+h+gap : Math.max(height,h);
    }
    if (vertical) height -= gap;
    else width -= gap;
    for (const group of groups) for (const item of group) {
      if (vertical) item.x += (width-w)/2 + margin;
      else item.y += height/2 + margin;
      item.box.style.left = `${item.x}px`;
      item.box.style.top = `${item.y}px`;
    }
    return vertical ? [width+margin, height] : [width, height+margin];
  }

  function connect(lines, edge, vertical, w, margin, svg) {
    const {a,b,row,lane} = edge;
    const side = !vertical || a.stack;
    const x = a.x + (side ? w : row ? w*(a.out.indexOf(edge)+1)/(a.out.length+1) : w/2);
    const y = a.y + (!side ? a.h : row ? row.offsetTop + row.offsetHeight/2 + 1 : a.h/2);
    const u = b.x + (vertical && !b.stack ? w/2 : 0);
    const v = b.y + (vertical && !b.stack ? 0 : b.h/2);
    let path;
    if (!vertical) {
      const mid = (x+u)/2;
      path = lane ? `M${x} ${y}h20V${margin-lane}H${u-20}V${v}H${u}` :
        `M${x} ${y}C${mid} ${y} ${mid} ${v} ${u} ${v}`;
    } else {
      const startX = a.stack ? x+a.right : x, startY = a.stack ? a.bottom+16 : y;
      const endX = b.stack ? u-b.left : u, endY = b.stack ? b.top-16 : v;
      const mid = (startY+endY)/2;
      path = `M${x} ${y}`;
      if (a.stack) path += `H${startX}V${startY}`;
      path += lane ? `V${startY+16}H${margin-lane}V${endY-16}H${endX}V${endY}` :
        `C${startX} ${mid} ${endX} ${mid} ${endX} ${endY}`;
      if (b.stack) path += `V${v}H${u}`;
    }
    const state = a.status === 'success' ? b.status : '';
    const group = svg(lines,'g',{class:state});
    svg(group,'path',{d:path});
    svg(group,'path',{d:vertical && !b.stack ? `M${u-5} ${v-13}l5 5 5-5` : `M${u-13} ${v-5}l5 5-5 5`});
    svg(group,'circle',{cx:x,cy:y,r:3.8});
    svg(group,'circle',{cx:u,cy:v,r:3.8});
  }

  window.bailianCanvas = (canvas, c, selected, helpers) => {
    const {el, svg} = helpers;
    const available = canvas.clientWidth - 44;
    const fit = el(canvas,'fit');
    const stage = el(fit,'stage');
    const items = new Map(), groups = [];
    for (const node of c.nodes) {
      const item = {node, status:node.status, out:[]};
      items.set(node.id,item);
      (groups[node.column] ||= []).push(item);
    }
    let detour = 0;
    const edges = c.edges.map(([from,to,label]) => {
      const a = items.get(from), b = items.get(to);
      const lane = b.node.column > a.node.column+1 ? detour += 15 : 0;
      const edge = {a,b,label,lane};
      a.out.push(edge);
      return edge;
    });
    const margin = detour ? detour+14 : 0;
    const vertical = available < 570 || available < groups.length*165-36;
    const gap = vertical ? 76 : Math.max(62,Math.min(155,Math.floor(available/groups.length*.26)));
    const w = vertical ? (groups.some(g => g.length === 2) ? 230 : 300) :
      Math.max(202,Math.min(300,Math.floor((available+gap)/groups.length)-gap));
    stage.style.setProperty('--node-width',`${w}px`);
    for (const item of items.values()) {
      item.box = card(stage,item.node,item.out,item.node.id === selected,c.frame === 'none',helpers);
    }
    for (const item of items.values()) item.h = item.box.offsetHeight;
    const [width,height] = arrange(groups,vertical,w,gap,margin);
    const lines = svg(stage,'svg',{class:'lines',width,height});
    for (const edge of edges) connect(lines,edge,vertical,w,margin,svg);
    const zoom = Math.min(1,available/width);
    stage.style.transform = `scale(${zoom})`;
    fit.style.width = `${width*zoom}px`;
    fit.style.height = `${height*zoom}px`;
    return zoom;
  };
})();
