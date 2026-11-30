---
name: local-service-to-mcp
description: 把本机已经在跑的服务（Docker 容器、本地 HTTP API、常驻 CLI）封装成标准 MCP server 并接入 opencode / Claude Code / ZCode。当用户说“把这个服务封装成 MCP”“给我 opencode 配个 MCP”“本地有个容器能提供 X，接进来”“MCP 连上了但调用超时/不生效”，或需要一个零依赖、不装 SDK 的 MCP server 时使用。含通用 stdio 模板、生效配置路径探测、三层验证与踩坑表。
---

# local-service-to-mcp

把一个已存在的本地服务变成 MCP 工具。核心判断：**重活服务已经干完了，你只写翻译层**。爬虫、解析、反爬、限速、重试都归服务，你负责三件事——调它的 HTTP 接口、把结果裁成 LLM 能读的文本、让客户端连上。

## 何时用

- 本机有跑着的服务（`docker ps` 里那个、`brew services` 里那个、某个 `:8080`）
- 想让它变成 agent 可调用的工具
- 现成 MCP 连不上、每次调用 5 秒被掐、改完配置没反应

## 四步

### 1. 发现，不要新建

```bash
docker ps --format '{{.Names}}\t{{.Image}}\t{{.Ports}}'
lsof -nP -iTCP -sTCP:LISTEN | grep -v 127.0.0.1.53
```

找到目标后先读它的**配置与挂载**（`docker inspect <name> --format '{{json .Mounts}}'`），很多“服务不好用”其实是配置错，改二十行配置胜过重写服务。改配置前 `cp settings.yml settings.yml.bak`，改完 `docker restart <name>`，验证走 `/config` 之类的自省端点。

### 2. 摸清 API 边界

只关心三个问题，不要读服务内部实现：

- 有 JSON 端点吗？`curl -s 'http://127.0.0.1:PORT/api?q=test&format=json' | head -c 500`
- 有自省端点吗？`/config`、`/health`、`/status`、`/openapi.json`、`/.well-known/`。有 OpenAPI spec 就直接按 spec 生成 tools，省掉所有猜字段的时间。
- 返回结构稳定吗？跑两次同请求对比，注意集合型字段可能是 `[[k,v],...]` 二维数组而不是 object。

### 3. 写零依赖 server

用 `scripts/mcp_stdio_template.py` 作底，改 `BACKEND` 和 `HANDLERS` 两处。不要装 `mcp` SDK：它会拖进 fastapi / pydantic / anyio 一整条链，还要跟 Python 版本打架；而 MCP 只有 `initialize` / `tools/list` / `tools/call` 三个方法，手写 JSON-RPC 2.0 over stdio 约 120 行，启动 100ms。

三条铁律：

- **stdout 只能是 JSON 帧**，所有日志走 stderr。多打一行 print 就会让客户端解析失败。
- **stdin 必须 `readline()` 逐行读**，不能用 `read()` 全量缓冲，否则客户端等你回包、你等 EOF，死锁。
- **没有 `id` 的消息是 notification**，不回包。

工具设计上固定三个就够：主查询（带 limit / 分页 / 过滤参数）、自省（列能力，兼健康检查）、原文获取（摘要不够时取全文，截断到固定字符数）。错误文本必须可操作：连接失败时回“`docker ps --filter name=<svc>` 看容器是否在跑”，而不是抛原始 traceback。

### 4. 接入客户端（最容易踩坑的一步）

**先确认哪份配置生效**，别信约定俗成：

```bash
echo "XDG_CONFIG_HOME=$XDG_CONFIG_HOME"
# 有值 → $XDG_CONFIG_HOME/opencode/opencode.jsonc
# 无值 → ~/.config/opencode/opencode.jsonc
opencode mcp list   # 唯一的真相来源
```

opencode v2 的结构是 `mcp.servers.<name>`，顶层 `mcp.<name>` 已 deprecated；`servers` 下条目用 `disabled`（不是 `enabled`），`timeout` 是对象：

```json
"myservice": {
  "type": "local",
  "command": ["/abs/path/python3", "/abs/path/server.py"],
  "environment": { "SERVICE_URL": "http://127.0.0.1:8080" },
  "timeout": { "startup": 15000, "catalog": 10000, "execution": 90000 }
}
```

`command` 第一项写**绝对路径**（MCP 进程的 PATH 常与 shell 不同，`python3` 可能解析不到）。`timeout.execution` 默认只有 5000ms，凡是一次调用要聚合多个上游的服务，必须调大，否则永远在客户端侧被掐断。改完 `opencode mcp list`，看到 `✓` 才算接上。

## 三层验证

```bash
# 第一层：协议层，不需要客户端
bash scripts/smoke_test.sh /abs/path/python3 /abs/path/server.py

# 第二层：客户端是否连上
opencode mcp list

# 第三层：端到端，真的调一次
#   tools.<name>.web_search({query: "test", limit: 3})
```

跳过第一层会很难受：连不上时你分不清是协议写错还是配置没生效。

## 踩坑表

| 症状 | 原因 |
|---|---|
| 改完配置 `mcp list` 没变化 | 改的不是生效文件，先 echo `XDG_CONFIG_HOME` |
| 调用必在 5 秒左右失败 | `timeout.execution` 没改，默认 5000ms |
| 启动瞬间连接断 | stdout 混入日志 / traceback / 调试输出 |
| 挂住不动 | stdin 用了 `read()` 全量读；或 tool 里没设超时 |
| `command not found` | 用了裸 `python3`，改绝对路径 |
| 解析响应报错 | 把 `[[k,v]]` 当 `{k:v}` 用，先 `print(type(x))` 确认 |
| 工具描述被客户端裁掉 | 单个 tool 的 inputSchema 过大，把长说明移到主 description |

## 不要做

不要为一个服务新起一个 HTTP 框架（写 FastAPI 再套 MCP，多一层故障点）。不要把服务的全部配置项都暴露成 tool 参数（LLM 选不动的参数等于噪声）。不要在没有验证的情况下声称接通——`mcp list` 的 `✓` 和一次真实调用，二者缺一都不能算完成。
