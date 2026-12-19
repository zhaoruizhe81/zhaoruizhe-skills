import { spawnSync } from 'node:child_process';
import { decide } from './dialogs.mjs';

// Swift 从 stdin 运行，路径和快照只经 argv 传入。只读调用不启动应用、不请求权限。
// AXPress 绑定遍历时取得的元素，不按坐标点击，不发送 Return，不切换前台。
const bridge = String.raw`
import AppKit
import ApplicationServices
import Darwin

func fail(_ reason: String) -> Never {
    FileHandle.standardError.write(Data(reason.utf8))
    exit(1)
}
func attr(_ e: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    let status = AXUIElementCopyAttributeValue(e, key as CFString, &value)
    if status == .noValue || status == .attributeUnsupported { return nil }
    guard status == .success else { fail("AX read \(key): \(status.rawValue)") }
    return value
}
func text(_ e: AXUIElement, _ key: String) -> String { attr(e, key) as? String ?? "" }
func flag(_ e: AXUIElement, _ key: String) -> Bool { attr(e, key) as? Bool == true }
func children(_ e: AXUIElement) -> [AXUIElement] { attr(e, "AXChildren") as? [AXUIElement] ?? [] }
func output(_ value: [String:Any]) {
    FileHandle.standardOutput.write(try! JSONSerialization.data(withJSONObject: value))
}
let args = CommandLine.arguments
let version = Int(args[1])!
let file = args[2]
let apps = NSRunningApplication.runningApplications(withBundleIdentifier: "com.axure.AxureRP\(version)")
guard AXIsProcessTrusted() else { fail("AXIsProcessTrusted=false") }
func document(_ w: AXUIElement) -> String {
    let doc = text(w,"AXDocument")
    return doc.hasPrefix("file:///") ? URL(string:doc)?.path ?? "" : (doc.hasPrefix("/") ? doc : "")
}
func matches(_ app: NSRunningApplication) -> Bool {
    let root = AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetMessagingTimeout(root, 2)
    guard let windows = attr(root,"AXWindows") as? [AXUIElement] else { fail("AXWindows unavailable") }
    return windows.contains { document($0) == file }
}
let selected = file.isEmpty ? apps : apps.filter(matches)
if !file.isEmpty && selected.count != 1 { fail("AXDocument matches: \(selected.count), expected 1 for \(file)") }
typealias Row = [String:Any]
func inspect(_ app: NSRunningApplication) -> Row {
let root = AXUIElementCreateApplication(app.processIdentifier)
AXUIElementSetMessagingTimeout(root, 2)
guard let windows = attr(root, "AXWindows") as? [AXUIElement] else { fail("AXWindows unavailable") }
let focused = attr(root, "AXFocusedWindow")
var actions: [(String,String,AXUIElement,AXUIElement)] = []
var rows = [Row](), menu = [Row]()
func scan(_ node: AXUIElement, _ window: AXUIElement, _ list: inout [Row], _ depth: Int = 0) {
    if depth > 12 || list.count >= 256 { fail("AX dialog too complex") }
    for c in children(node) {
        let role = text(c,"AXRole"), title = text(c,"AXTitle")
        if role == "AXSheet" || role == "AXWindow" { fail("Nested modal") }
        if ["AXStaticText","AXButton","AXTextField","AXComboBox","AXPopUpButton"].contains(role) {
            let value = text(c,"AXSubrole") == "AXSecureTextField" ? "" : text(c,"AXValue")
            list.append(["role":role,"title":title,"value":value,"enabled":flag(c,"AXEnabled")])
            if role == "AXButton" { actions.append(("local",title,c,window)) }
        } else { scan(c, window, &list, depth + 1) }
    }
}
for w in windows {
    let sub = text(w,"AXSubrole")
    let modal = flag(w,"AXModal") || sub == "AXDialog" || sub == "AXSystemDialog"
    let path = document(w)
    let kind = modal ? "dialog" : (sub == "AXStandardWindow" && !path.isEmpty ? "document" : "unknown")
    var row: Row = ["kind":kind,"path":path,"main":flag(w,"AXMain"),"edited":flag(w,"AXEdited"),
                    "focused":focused.map { CFEqual($0,w) } ?? false]
    if kind != "document" {
        var list = [Row]()
        if modal { scan(w,w,&list) }
        row["controls"] = list
        row["title"] = text(w,"AXTitle")
    } else if children(w).contains(where: { text($0,"AXRole") == "AXSheet" }) {
        row["kind"] = "unknown"
    }
    rows.append(row)
}
if let bar = attr(root,"AXMenuBar") {
    for m in children(bar as! AXUIElement) where ["发布(U)","发布","Publish"].contains(text(m,"AXTitle")) {
        for group in children(m) where text(group,"AXRole") == "AXMenu" {
            for item in children(group) where text(item,"AXRole") == "AXMenuItem" {
                let title = text(item,"AXTitle")
                menu.append(["title":title,"enabled":flag(item,"AXEnabled")])
                if let w = windows.first { actions.append(("menu",title,item,w)) }
            }
        }
    }
}
let state: Row = ["version":version,"pid":app.processIdentifier,"active":app.isActive,"windows":rows,"menu":menu]
if args.count == 3 { return state }
let command = try! JSONSerialization.jsonObject(with:Data(args[3].utf8)) as! Row
guard let expected = command["expected"] as? NSDictionary, expected.isEqual(state) else { fail("AX state changed") }
let hits = actions.filter { $0.0 == command["press"] as? String && $0.1 == command["title"] as? String }
guard hits.count == 1, let (kind,title,target,window) = hits.first else { fail("AX action ambiguous") }
let dir = command["output"] as! String
let fm = FileManager.default
// Foundation 的 URL 会折叠 /private 前缀，按 Node realpathSync.native 的物理路径逐字节比较。
guard let resolved = Darwin.realpath(dir, nil) else { fail("Output changed") }
defer { Darwin.free(resolved) }
guard Darwin.strcmp(resolved, dir) == 0,
      (try? fm.contentsOfDirectory(atPath:dir).isEmpty) == true else { fail("Output changed") }
guard let current = attr(root,"AXFocusedWindow"), CFEqual(current,window),
      text(target,"AXTitle") == title, flag(target,"AXEnabled"),
      text(target,"AXRole") == (kind == "local" ? "AXButton" : "AXMenuItem"),
      app.isActive else { fail("AX focus or control changed") }
let result = AXUIElementPerformAction(target,kAXPressAction as CFString)
guard result == .success else { fail("AXPress status \(result.rawValue), inspect before retry") }
return ["pressed":title]
}
if file.isEmpty { output(["version":version,"processes":selected.map(inspect)]) }
else { output(inspect(selected[0])) }
`;

function run(version, timeoutMs, file, action) {
  if (![9, 11].includes(version) || process.platform !== 'darwin') throw new Error('需要 macOS 与 Axure RP 9 或 11');
  const args = ['-', String(version), file];
  if (action) args.push(JSON.stringify(action));
  const child = spawnSync('/usr/bin/swift', args, { input: bridge, encoding: 'utf8', timeout: timeoutMs, killSignal: 'SIGKILL' });
  if (child.status !== 0) throw child.error ?? new Error(child.stderr.trim() || `Swift ${child.signal ?? child.status}`);
  return JSON.parse(child.stdout);
}

export function inspectAxure(version, timeoutMs = 15000, file = '') {
  return run(version, timeoutMs, file);
}

export function pressAxure(snapshot, action, request, timeoutMs) {
  const verified = decide(snapshot, request);
  if (!verified.press || action.press !== verified.press || action.title !== verified.title) throw new Error('未核实 AX 操作');
  return run(request.version, timeoutMs, request.file, { expected: snapshot, output: request.output, ...verified });
}
