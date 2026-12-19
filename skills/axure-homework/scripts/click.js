#!/usr/bin/env osascript -l JavaScript
// HID 级单击：CGEvent 鼠标左键。用法: osascript -l JavaScript click.js x y
ObjC.import('CoreGraphics');
function run(argv) {
  const x = parseFloat(argv[0]), y = parseFloat(argv[1]);
  const pt = { x: x, y: y };
  const mk = (type) => $.CGEventCreateMouseEvent($(), type, pt, $.kCGMouseButtonLeft);
  $.CGEventPost($.kCGHIDEventTap, mk($.kCGEventMouseMoved));
  const t0 = Date.now(); while (Date.now() - t0 < 40) {}
  $.CGEventPost($.kCGHIDEventTap, mk($.kCGEventLeftMouseDown));
  const t1 = Date.now(); while (Date.now() - t1 < 60) {}
  $.CGEventPost($.kCGHIDEventTap, mk($.kCGEventLeftMouseUp));
  return 'clicked ' + x + ',' + y;
}
