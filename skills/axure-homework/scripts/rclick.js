ObjC.import('CoreGraphics');
function run(argv) {
  var x = parseInt(argv[0]), y = parseInt(argv[1]);
  var down = $.CGEventCreateMouseEvent(null, $.kCGEventRightMouseDown, {x:x, y:y}, $.kCGMouseButtonRight);
  var up = $.CGEventCreateMouseEvent(null, $.kCGEventRightMouseUp, {x:x, y:y}, $.kCGMouseButtonRight);
  $.CGEventPost($.kCGHIDEventTap, down);
  $.CGEventPost($.kCGHIDEventTap, up);
}
