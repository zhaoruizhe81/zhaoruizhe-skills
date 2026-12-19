// 仅供新启动的隔离实例使用。Qt 自绘按钮缺少 AXTitle，需同时核对窗口、图像和路径。
import AppKit
import Vision

func stop(_ message: String) -> Never {
    FileHandle.standardError.write(Data(message.utf8))
    exit(1)
}
let args = CommandLine.arguments
guard args.count == 5, let pid = Int32(args[1]) else { stop("参数错误") }
let file = args[2], output = args[3]
let name = URL(fileURLWithPath: file).deletingPathExtension().lastPathComponent
let root = AXUIElementCreateApplication(pid)
func attr(_ element: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    AXUIElementCopyAttributeValue(element, key as CFString, &value)
    return value
}
func check() -> AXUIElement {
    guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid,
          let windows = attr(root,"AXWindows") as? [AXUIElement], windows.count == 2,
          let doc = windows.first(where: { (attr($0,"AXDocument") as? String).flatMap { URL(string:$0)?.path } == file }),
          attr(doc,"AXEdited") as? Bool != true,
          let win = windows.first(where: { attr($0,"AXSubrole") as? String == "AXDialog" }),
          let title = attr(win,"AXTitle") as? String, ["发布项目","Publish Project"].contains(title),
          let focus = attr(root,"AXFocusedWindow"), CFEqual(focus,win),
          let real = realpath(output,nil) else { stop("发布焦点或工程已变化") }
    defer { free(real) }
    guard String(cString:real) == output, (try? FileManager.default.contentsOfDirectory(atPath:output).isEmpty) == true else { stop("发布目录已变化") }
    return win
}
func window(_ allowOverlap: Bool = false) -> (Int,CGRect) {
    _ = check()
    var above = [CGRect]()
    for w in CGWindowListCopyWindowInfo(.optionOnScreenOnly,0) as? [[String:Any]] ?? [] {
        guard let bounds = w["kCGWindowBounds"] as? [String:Any], let box = CGRect(dictionaryRepresentation:bounds as CFDictionary) else { continue }
        if w["kCGWindowOwnerPID"] as? Int32 == pid, let id = w["kCGWindowNumber"] as? Int,
           ["发布项目","Publish Project"].contains(w["kCGWindowName"] as? String ?? "") {
            if !allowOverlap && above.contains(where: { $0.intersects(box) }) { stop("发布窗口有遮挡") }
            return (id,box)
        }
        // Dock 的全屏透明捕获层常驻在应用之上，实际 Dock 条和通知仍按遮挡处理。
        if let owner = w["kCGWindowOwnerPID"] as? Int32,
           NSRunningApplication(processIdentifier:owner)?.bundleIdentifier == "com.apple.dock",
           box == CGDisplayBounds(CGMainDisplayID()) { continue }
        if (w["kCGWindowAlpha"] as? Double ?? 1) > 0 { above.append(box) }
    }
    stop("发布窗口不可见")
}
let initial = window(true)
var position = CGPoint(x:120,y:150)
if let value = AXValueCreate(.cgPoint,&position) { AXUIElementSetAttributeValue(check(),"AXPosition" as CFString,value) }
usleep(200000)
let (id,box) = window()
guard id == initial.0 else { stop("窗口已切换") }
func stable() {
    let current = window()
    guard current.0 == id, current.1 == box else { stop("窗口已移动") }
}
struct Label {
    let text:String
    let point:CGPoint
}
func readDialog() throws -> (CGPoint,CGPoint) {
    stable()
    let capture = Process()
    capture.executableURL = URL(fileURLWithPath:"/usr/sbin/screencapture")
    capture.arguments = ["-x","-o","-l\(id)",args[4]]
    try capture.run()
    capture.waitUntilExit()
    guard capture.terminationStatus == 0 else { stop("请检查屏幕录制权限") }
    let request = VNRecognizeTextRequest()
    request.usesLanguageCorrection = false
    request.recognitionLanguages = ["en-US"]
    try VNImageRequestHandler(url:URL(fileURLWithPath:args[4])).perform([request])
    let labels = (request.results ?? []).compactMap { r -> Label? in
        guard let s = r.topCandidates(1).first?.string else {return nil}
        return Label(text:s, point:CGPoint(x:box.minX + r.boundingBox.midX * box.width, y:box.maxY - r.boundingBox.midY * box.height))
    }
    let buttons = labels.filter { $0.text == "Publish Locally" && $0.point.y > box.minY + box.height * 0.8 }
    let project = labels.filter { $0.text == "Publishing \"\(name)\" locally to:" }
    let paths = labels.filter { $0.text.hasPrefix("/private/") || $0.text.hasPrefix("/var/") }
    guard buttons.count == 1, project.count == 1, paths.count == 1, paths[0].point.y > project[0].point.y,
          paths[0].point.y < box.midY, !labels.contains(where: { $0.text.lowercased().contains("cloud") }) else {
        stop("本地按钮、项目名或路径未识别，已保留窗口 \(labels.map{$0.text})")
    }
    return (paths[0].point,buttons[0].point)
}
func click(_ point:CGPoint) {
    stable()
    var hit: AXUIElement?, owner: pid_t = 0
    guard AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(),Float(point.x),Float(point.y),&hit) == .success,
          let element = hit, AXUIElementGetPid(element,&owner) == .success, owner == pid else {stop("落点不在目标进程内")}
    for type in [CGEventType.mouseMoved,.leftMouseDown,.leftMouseUp] {
        if type == .leftMouseDown { stable() }
        CGEvent(mouseEventSource:nil,mouseType:type,mouseCursorPosition:point,mouseButton:.left)?.post(tap:.cghidEventTap)
        usleep(60000)
    }
}
func verifyPath(_ point:CGPoint) -> Bool {
    let pb = NSPasteboard.general
    let initial = pb.changeCount
    var saved = [NSPasteboardItem]()
    var size = 0
    for item in pb.pasteboardItems ?? [] {
        let copy = NSPasteboardItem()
        for type in item.types {
            guard let data = item.data(forType:type), data.count <= 4194304-size, copy.setData(data,forType:type) else { return false }
            size += data.count
        }
        saved.append(copy)
    }
    click(point)
    guard pb.changeCount == initial else { return false }
    for key:UInt16 in [0,8] {
        stable()
        for down in [true,false] {
            let e = CGEvent(keyboardEventSource:nil,virtualKey:key,keyDown:down)
            e?.flags = .maskCommand
            e?.post(tap:.cghidEventTap)
            usleep(70000)
        }
    }
    let changed = pb.changeCount
    guard changed != initial else { stop("路径栏没有复制内容") }
    guard let path = pb.string(forType:.string), path.hasPrefix("/"), pb.changeCount == changed else { return false }
    pb.clearContents()
    guard saved.isEmpty || pb.writeObjects(saved) else { return false }
    guard path == output else { stop("实际目录与预建目录不一致") }
    return true
}
do {
    let (path,button) = try readDialog()
    guard verifyPath(path) else { stop("未能核实完整输出路径") }
    // 取消选区，使第二次识别不受选区高亮影响。
    stable()
    for down in [true,false] { CGEvent(keyboardEventSource:nil,virtualKey:123,keyDown:down)?.post(tap:.cghidEventTap) }
    usleep(100000)
    let (_,confirmed) = try readDialog()
    guard abs(confirmed.x-button.x)<4 && abs(confirmed.y-button.y)<4 else {stop("按钮位置已变化")}
    click(confirmed)
} catch { stop(error.localizedDescription) }
