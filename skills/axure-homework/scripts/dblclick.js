#!/usr/bin/env osascript -l JavaScript
// 真·双击：CGEvent clickState=2。用法: osascript -l JavaScript dblclick.js x y
// 适用场景：System Events 单击点不动 Qt/Electron 应用界面（如 Axure RP 11 的页面列表、
// macOS 崩溃恢复对话框）时，用 HID 级鼠标事件；注意双击标题栏会触发窗口缩放。
ObjC.import('CoreGraphics');
function run(argv) {
  const x = parseFloat(argv[0]), y = parseFloat(argv[1]);
  const pt = { x: x, y: y };
  const mk = (type, state) => {
    const e = $.CGEventCreateMouseEvent($(), type, pt, $.kCGMouseButtonLeft);
    $.CGEventSetIntegerValueField(e, $.kCGMouseEventClickState, state);
    return e;
  };
  const down1 = mk($.kCGEventLeftMouseDown, 1), up1 = mk($.kCGEventLeftMouseUp, 1);
  const down2 = mk($.kCGEventLeftMouseDown, 2), up2 = mk($.kCGEventLeftMouseUp, 2);
  $.CGEventPost($.kCGHIDEventTap, down1); $.CGEventPost($.kCGHIDEventTap, up1);
  const t0 = Date.now(); while (Date.now() - t0 < 60) {}
  $.CGEventPost($.kCGHIDEventTap, down2); $.CGEventPost($.kCGHIDEventTap, up2);
  return 'posted dbl ' + x + ',' + y;
}
