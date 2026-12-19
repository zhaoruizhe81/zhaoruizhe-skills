#!/usr/bin/env osascript -l JavaScript
// 鼠标拖拽: osascript -l JavaScript drag.js x1 y1 x2 y2
ObjC.import('CoreGraphics');
function run(argv) {
  const [x1, y1, x2, y2] = argv.map(Number);
  const pt = (x, y) => ({ x: x, y: y });
  const post = (type, p) => $.CGEventPost($.kCGHIDEventTap, $.CGEventCreateMouseEvent($(), type, p, $.kCGMouseButtonLeft));
  const wait = ms => { const t = Date.now(); while (Date.now() - t < ms) {} };
  post($.kCGEventMouseMoved, pt(x1, y1)); wait(80);
  post($.kCGEventLeftMouseDown, pt(x1, y1)); wait(120);
  for (let i = 1; i <= 12; i++) {
    post($.kCGEventLeftMouseDragged, pt(x1 + (x2 - x1) * i / 12, y1 + (y2 - y1) * i / 12));
    wait(25);
  }
  post($.kCGEventLeftMouseUp, pt(x2, y2));
  return 'dragged';
}
