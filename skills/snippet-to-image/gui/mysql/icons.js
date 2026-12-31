"use strict";

// The small variants share geometry so the schema tree and toolbar use the same pictograms.
window.mysqlIcon = (parent, name, size = 16) => {
  const {svg} = SnippetUI;
  const icon = svg(parent, 'svg', {width:size, height:size, viewBox:'0 0 20 20', 'aria-hidden':'true',
    fill:'none', 'stroke-linejoin':'round', 'stroke-linecap':'round'});
  const blue = '#3489c6', edge = '#4b6479', dark = '#395570';
  const path = (d, stroke = edge, fill = 'none', w = 1.15) => svg(icon, 'path', {d, fill, stroke, 'stroke-width':w});
  const rect = (x,y,width,height,fill,stroke=edge) => svg(icon,'rect',{x,y,width,height,fill,stroke});
  const round = (cx,cy,r,fill,stroke='none') => svg(icon,'circle',{cx,cy,r,fill,stroke});
  const add = name.startsWith('new-');
  const key = name.replace(/^new-/, '');
  switch (key) {
    case 'mysql':
      path('M1 2 Q3 1 8 4 Q13 4 14 11 L19 15 L15 14 L19 18 Q13 17 11 13 L8 11 Q8 15 6 14 L6 9 Q4 8 4 5Z', '#8bd4ff', '#146c99');
      round(5,4.5,.85,'white'); break;
    case 'home':
      path('M1 10L10 2L19 10H16V18H11V12H8V18H4V10Z','none','currentColor'); break;
    case 'close': case 'plus': case 'down':
      path({close:'M4 4L16 16M4 16L16 4',plus:'M3 10H17M10 3V17',down:'M3 7L10 14L17 7'}[key], 'currentColor', 'none', 1.6); break;
    case 'db':
      path('M3 4V16C3 20 17 20 17 16V4Z',edge,'#9cc8e9');
      path('M5 6V16L8 17V7', 'none', '#d9f1fc');
      path('M3 9C3 13 17 13 17 9M3 13C3 17 17 17 17 13',edge);
      svg(icon,'ellipse',{cx:10,cy:4,rx:7,ry:2.7,stroke:edge,fill:'#e5f5fc'}); break;
    case 'table': case 'view': case 'grid':
      if (key === 'view') rect(4,1,15,12,'#a8cbe7');
      rect(1.5,4,15.5,13,'#f7fbfc'); rect(1.5,4,15.5,3,key === 'view' ? '#ebbd62' : '#69b0dd');
      path('M2 10.5H17M2 14H17M6.5 7V17M12 7V17','#8fa6b5', 'none',.9); break;
    case 'function': case 'procedure':
      path('M2 17Q6 18 7 13L9 5Q10 1 14 3M4 8H12',blue,'none',2);
      path('M11 11L16 17M16 11L11 17', key === 'function' ? '#c88b23' : dark, 'none',1.6); break;
    case 'sql': case 'file':
      path('M3 1H12L17 6V19H3Z', edge, '#fff'); path('M12 1V6H17');
      rect(0,8,17,8,'#357ca9','none');
      svg(icon,'text',{x:1,y:14.5,'font-size':7.2,fill:'white','font-family':'Arial','font-weight':'bold'}).textContent = 'SQL'; break;
    case 'open':
      path('M2 16V4H8L10 6H17V16Z','#a47730','#ffe597'); path('M2 16L5 9H19L16 16Z','#a47730','#ffd260'); break;
    case 'save':
      path('M2 2H15L18 5V18H2Z',dark,'#579bc7'); rect(5,2,9,6,'#e1ebef');rect(5,11,10,7,'white');path('M11 3V6M7 13H13M7 15H13'); break;
    case 'bolt': case 'single': case 'plan':
      path('M9 1H16L11 8H16L5 19L8 11H4Z','#b78714','#ffda35');
      if (key==='single') path('M12 10L19 14L16 15L18 19L16 20L14 16L12 18Z','#333','#222');
      if (key==='plan') { round(13,12,3.5,'#b7e1fa',dark); path('M16 15L19 18',dark,'none',2); } break;
    case 'stop': path('M6 2H14L18 6V14L14 18H6L2 14V6Z','#a35443','#e36d55');rect(6,8.5,8,3,'white','none');break;
    case 'check': case 'fail':
      round(10,10,8.5,key === 'fail' ? '#ce3f34' : '#45a741');
      path(key === 'fail' ? 'M6 6L14 14M6 14L14 6' : 'M5 10L9 14L15 6','white','none',2); break;
    case 'refresh': case 'undo':
      path('M3 8A7 7 0 0 1 16 6M17 3V7H13M17 12A7 7 0 0 1 4 14M3 17V13H7',key==='undo'?'#bb5b44':blue,'none',1.8); break;
    case 'search': round(8,8,5.5,'#e7f6ff',edge);path('M12 12L18 18',dark,'none',2.8);break;
    case 'left': case 'bottom': case 'right':
      rect(1.5,2.5,17,15,'white');rect(2,3,16,3,'#a6bbc8');
      if (key==='bottom') rect(2,12,16,5,blue); else rect(key==='left'?2:13,6,5,11,key==='right'?'#c4cfd6':blue);break;
    case 'export': case 'import':
      path('M3 1H11L15 5V18H3Z',edge,'white'); path('M6 6H11M6 9H10M6 12H10','#7898b3');
      path(key==='export'?'M10 13H19M15 9L19 13L15 17':'M19 13H10M14 9L10 13L14 17','#368e41','none',2);break;
    case 'wrap': path('M2 4H18M2 8H14A3 3 0 0 1 14 14H9M12 11L9 14L12 17M2 14H5',blue,'none',1.65);break;
    case 'edit': path('M3 13L14 2L18 6L7 17L2 18Z','#986a19','#ffd865');path('M3 13L7 17M12 4L16 8');break;
    case 'info': round(10,10,8.5,'#3c8bbf');round(10,6,1.2,'white');path('M9 9H10V15M8 15H12','white','none',1.6);break;
    case 'text': path('M2 4H18M2 8H13M2 12H18M2 16H14',edge,'none',1.5);break;
  }
  if (add) { round(15.5,15.5,4.5,'#46a641','white'); path('M13 15.5H18M15.5 13V18','white','none',1.6); }
  return icon;
};
