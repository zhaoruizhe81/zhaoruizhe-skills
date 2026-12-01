# 改造已有 pbix：powerbi-modeling-mcp 活模型路线

> 适用场景：对方给你一个 `.pbix`，要求「在这个基础上加几张表、写几个度量值、改改 DAX」，最后还要交回一个能打开的 `.pbix`。

## 为什么不能直接改文件

`.pbix` 里的 `DataModel` 是 xVelocity 压缩的 Analysis Services 备份流，不是文本，也不是普通的 zip 内文件。

- Tabular Editor 官方文档：*You cannot use Tabular Editor to directly load a .pbix file.*
- `pbi-tools` 的 extract 模型部分依赖 Desktop 的未公开 API，且仅 Windows 可用；`compile` 输出的是 PBT（Report+Model），**PBIX 仅支持 report-only**。
- 结论：**pbix 要当运行中的数据库改，不能当文件改。**

正确链路：

```
Power BI Desktop 打开 pbix（模型加载进本地 AS 实例）
        ↓
powerbi-modeling-mcp 连上 localhost:<端口>
        ↓
改内存模型（建表、建度量值、改 DAX）
        ↓
Desktop 保存（Ctrl+S）→ 写回磁盘
```

## 一、环境准备

### 1. 安装（Windows 侧）

```powershell
npm i -g @microsoft/powerbi-modeling-mcp
```

这一个包会连带装上三个微软官方工具：

| 命令 | 包 | 作用 |
|---|---|---|
| `powerbi-modeling-mcp` | `@microsoft/powerbi-modeling-mcp` | 改模型（21 个工具组） |
| `powerbi-desktop` | `@microsoft/powerbi-desktop-bridge-cli` | `status` / `open` / `reload` / `screenshot` |
| `powerbi-report-author` | `@microsoft/powerbi-report-authoring-cli` | `validate` / `catalog` / `formatting` / `preview-*` |

要求：Node ≥ 18、Power BI Desktop ≥ 2.1xx、Windows（官方不支持 macOS 本地实例）。

### 2. MCP 只支持 stdio，要用 HTTP 就桥一层

`powerbi-modeling-mcp` 本身只讲 stdio。跨机调用（Mac 写脚本 → Windows 跑 Desktop）需要 supergateway 把它转成 Streamable HTTP。

```bat
@echo off
cd /d D:\pbi
npx -y supergateway --stdio "powerbi-modeling-mcp --start --accepteula" ^
  --outputTransport streamableHttp --stateful --port 8931 --logLevel info > D:\pbi\gw.log 2>&1
```

**`--stateful` 是必须的。** 不加的话每个 HTTP 请求都会新建一个独立 MCP 会话，`Connect` 成功的下一个请求就报 `Connection not found`。

`--accepteula` 与 EULA 同意也可以用环境变量 `PBI_MODELING_MCP_ACCEPT_EULA=true`。

放行端口：

```powershell
New-NetFirewallRule -DisplayName 'PowerBI MCP 8931' -Direction Inbound -LocalPort 8931 -Protocol TCP -Action Allow
```

服务起来后日志应有：

```
Running stateful server
Session timeout: 1800000ms
Listening on port 8931
StreamableHttp endpoint: http://localhost:8931/mcp
```

### 3. 冒烟测试

```bash
curl -s -X POST http://<windows-ip>:8931/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"smoke","version":"1.0"}}}'
```

返回里有 `serverInfo.name = powerbi-authoring-local` 就通了。

## 二、自写 HTTP 客户端

opencode 自带的 MCP 客户端在 gateway 重启后会卡在 `No valid session ID provided`，且无法自愈。
**更可靠的做法是在 `execute` 里用 `fetch` 直接调**，自己管 session id。

```js
const url = "http://192.168.1.142:8931/mcp";
const H = { "Content-Type": "application/json", "Accept": "application/json, text/event-stream" };
let SID = null;

function extract(t) {
  // SSE 响应：逐行取 data: 载荷
  const parts = [];
  for (const line of t.split("\n")) if (line.startsWith("data: ")) parts.push(line.slice(6));
  const s = parts.join("\n");
  try {
    const j = JSON.parse(s);
    const c = j.result?.content?.[0];
    if (!c) return JSON.stringify(j).slice(0, 900);
    if (c.type === "resource") return c.resource.text;   // ← DAX 查询结果是 resource 类型
    return c.text ?? JSON.stringify(c).slice(0, 900);
  } catch (e) { return s.slice(0, 900); }
}

async function call(name, args) {
  const h = { ...H }; if (SID) h["mcp-session-id"] = SID;
  const r = await fetch(url, {
    method: "POST", headers: h,
    body: JSON.stringify({ jsonrpc: "2.0", id: 9, method: "tools/call",
                           params: { name, arguments: args } })
  });
  if (!SID) SID = r.headers.get("mcp-session-id");
  return extract(await r.text());
}

async function init() {
  const r = await fetch(url, { method: "POST", headers: H,
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize",
      params: { protocolVersion: "2024-11-05", capabilities: {},
                clientInfo: { name: "lcs", version: "1.0" } } }) });
  SID = r.headers.get("mcp-session-id");
  await r.text();
  await fetch(url, { method: "POST", headers: { ...H, "mcp-session-id": SID },
    body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) });
}
```

**每次 execute 都要重新 `init()` + `Connect()`**，变量不跨调用保留。

## 三、找到端口并连接

Desktop 打开 pbix 后，模型跑在一个 `msmdsrv.exe` 实例上，端口随机。

```powershell
$c = Get-CimInstance Win32_Process -Filter "Name='msmdsrv.exe'"
Get-NetTCPConnection -State Listen | Where-Object { $_.OwningProcess -in $c.ProcessId }
```

**不要依赖 `msmdsrv.port.txt`**——模型没加载完时这个文件根本不存在。

连上：

```js
await call("connection_operations", {
  request: { operation: "Connect", dataSource: "localhost:57008" }
});
// 返回成功后可用的连接名固定为：PBIDesktop--57008
```

`ListLocalInstances` 有已知 bug（微软 issue #143）会间歇性返回 0，别用它判断成败。

## 四、建模操作

### 建表（度量值专用占位表）

普通 `Create {name}` 会报 `One of DaxExpression, MExpression...must be provided`；
只给 `mExpression` 又报 `Columns are required`。可用写法：

```js
await call("table_operations", { request: { operation: "Create",
  connectionName: "PBIDesktop--57008",
  definitions: [{
    name: "企业投资价值与风险评估度量值",
    mExpression: 'let Source = #table({"占位"}, {{" "}}) in Source',
    columns: [{ name: "占位", dataType: "String" }]
  }]
}});
```

返回空 content 且 `isError:false` 即成功。

### 建度量值

```js
await call("measure_operations", { request: { operation: "Create",
  connectionName: "PBIDesktop--57008",
  definitions: [
    { tableName: "度量值表", name: "有息负债",
      expression: "[长期借款]+[短期借款]", formatString: "0.00" }
  ]
}});
```

**分批建。** 每个 tools/call 可能十几到几十秒，一次塞 20 个会超时。**每次 3–7 个比较稳。**

### 列出现有度量值（NBSP 解析的前置步骤）

```js
const r = await call("measure_operations", { request: { operation: "List",
  connectionName: "PBIDesktop--57008" } });
const j = JSON.parse(r);
const pool = [];
for (const t of j.data) for (const m of t.measures) pool.push({ tbl: t.tableName, name: m.name });
```

## 五、NBSP 陷阱（最容易卡死的地方）

中文模型的度量值名里，空格可能是**不间断空格 U+00A0**，不是普通空格 `U+0020`。
肉眼完全看不出差别，手写 `[03 00 现金流量小计]` 会报「找不到该度量值」，而真实名字是 `03\u00A000\u00A0现金流量小计`。

**解法：写一个 resolve 函数，正则抽取引用名 → 归一化 → 回池子查真名 → 替换。**

```js
const norm = s => s.replace(/\u00A0/g, " ").trim();

function resolve(dax) {
  return dax.replace(/\[([^\]]+)\]/g, (m, inner) => {
    // 跳过列引用（带表名限定的交给 DAX 引擎自己解析）
    const hit = pool.find(p => norm(p.name) === norm(inner));
    return hit ? `[${hit.name}]` : m;
  });
}
```

用法：

```js
const expr = resolve(`CALCULATE([03 00 现金流量小计],'现金流量-辅助表'[项目名称]="分配股利")`);
```

找不到就原样保留——列引用（`[项目名称]`）本来就不在度量值池里，保留是对的。

## 六、验证

```js
const q = `EVALUATE ROW("营收",[年报营业总收入],"净利",[年报净利润])`;
const out = await call("dax_query_operations", {
  request: { operation: "Execute", connectionName: "PBIDesktop--57008", query: q }
});
```

跨维度查询：

```dax
EVALUATE CALCULATETABLE(
  ADDCOLUMNS(CROSSJOIN(VALUES('时间表'[年]), VALUES('公司简表'[公司名称])),
             "营收",[营业总收入],"净利",[净利润]),
  '时间表'[年] IN {2022,2023,2024},
  '公司简表'[公司名称] IN {"目标公司","对标公司"})
```

注意：

- 不支持 `CONTAINSROW`，用 `列 IN {"a","b"}`。
- 过滤空值用 `ISNUMBER([金额])` 比 `[金额]<>BLANK()` 稳。
- DAX 结果以 `content[0].type === "resource"` 返回，读 `resource.text`。

## 七、保存到磁盘

**模型改动只在内存里，不保存就白做。**

### 关键约束：Session 0 看不到窗口

SSH 登录的会话是 Session 0，GUI 程序的窗口在 Session 1。
表现：`Get-Process PBIDesktop` 的 `MainWindowHandle = 0`、`MainWindowTitle = ""`，`EnumWindows` 枚举不到任何窗口——但窗口其实好端端开着。

**必须用计划任务把脚本投到 Session 1：**

```powershell
schtasks /create /tn pbisave /tr "powershell -ExecutionPolicy Bypass -WindowStyle Hidden -File D:\pbi\save.ps1" /sc once /st 23:59 /ru <user> /it /f
schtasks /run /tn pbisave
```

### 保存脚本

```powershell
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class W {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern int GetWindowThreadProcessId(IntPtr h, out int pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  public static IntPtr FindMain(int target) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h,l) => { int pid; GetWindowThreadProcessId(h, out pid);
      if (pid == target && IsWindowVisible(h)) { found = h; return false; } return true; }, IntPtr.Zero);
    return found;
  }
}
"@

$target = 23284                       # 硬编码 PID 最稳
$h = [W]::FindMain($target)
[W]::ShowWindow($h, 9) | Out-Null     # SW_RESTORE
Start-Sleep -Milliseconds 600
[W]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 900

$f = "D:\pbi\report.pbix"
"BEFORE=" + (Get-Item $f).LastWriteTime.ToString('o') + " SIZE=" + (Get-Item $f).Length

(New-Object -ComObject WScript.Shell).SendKeys("^s")
Start-Sleep -Seconds 22

"AFTER=" + (Get-Item $f).LastWriteTime.ToString('o') + " SIZE=" + (Get-Item $f).Length
```

**判断成功的唯一标准是文件 `LastWriteTime` 变了。** 不要靠 SendKeys 的返回值。

### 传脚本到 Windows（避开引号和中文地狱）

```bash
B64=$(base64 -i /tmp/save.ps1 | tr -d '\n')
ssh user@host "powershell -NoProfile -Command \"[IO.File]::WriteAllBytes('D:\\pbi\\save.ps1',[Convert]::FromBase64String('$B64')); 'OK'\""
```

执行时也可以用 `-EncodedCommand`（UTF-16LE base64）：

```bash
B64=$(iconv -f UTF-8 -t UTF-16LE /tmp/run.ps1 | base64 | tr -d '\n')
ssh user@host "powershell -NoProfile -EncodedCommand $B64"
```

## 八、取回并校验

```bash
scp user@host:D:/pbi/report.pbix ./report_done.pbix
```

```python
import pbixray
p = pbixray.PBIXRay("report_done.pbix")
print("表数", len(p.tables), "度量值", len(p.dax_measures))
print(p.dax_measures[p.dax_measures.TableName == "新建的度量值表"])
```

期望：度量值总数 = 原数量 + 新建数量；新表逐条在列，DAX 无乱码。

## 九、故障速查

| 现象 | 原因 | 处理 |
|---|---|---|
| `Connection not found` | gateway 没加 `--stateful` | 改 bat 重启 |
| `No valid session ID provided` | 客户端复用了失效 session | 重新 init |
| `ListLocalInstances` 返回 0 | 已知 bug #143 | 直接读端口后 Connect |
| `Table already exists` | 上次超时其实成功了 | 先 List 再决定 |
| DAX 报「找不到该度量值」 | NBSP | 用 resolve 替换真名 |
| `MainWindowHandle = 0` | SSH 在 Session 0 | 用 `schtasks /it` |
| 保存后大小没变 | 焦点没拿到 | 检查 `SetForegroundWindow` 返回值，加长等待 |
| 加载 80MB pbix 卡十几分钟 | 数据量大 + 内存紧 | 正常，等；查 `msmdsrv` 内存是否在涨 |

## 十、工具组速查

`powerbi-modeling-mcp` 提供 21 组：

```
database / table / column / measure / relationship / partition / hierarchy
calculation_group / perspective / culture / function / query_group
security_role / calendar / named_expression / object_translation
trace / dax_query / connection / model / transaction
```

常用 operation：

- `connection_operations`: `Connect` / `ConnectFolder` / `Disconnect` / `ListLocalInstances`
- `database_operations`: `ExportToTmdlFolder` / `ExportTMSL` / `ImportFromTmdlFolder`
- `table_operations`: `Create` / `Update` / `Delete` / `List`
- `measure_operations`: `Create` / `Update` / `Delete` / `List`
- `dax_query_operations`: `Execute`

`ExportToTmdlFolder` 可以在不保存 pbix 的情况下先把模型定义导出成文本，作为兜底备份——**改模型前建议先导一份**。
