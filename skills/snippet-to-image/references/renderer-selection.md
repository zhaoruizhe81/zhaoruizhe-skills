# 混合输入

| 输入 | 参数 | 结果 |
| --- | --- | --- |
| `.txt` 中的 Python 源码 | `--lexer python` | 按 Python 着色，保留字符串里的 `\n` |
| 带命令和输出的普通日志 | `--plain-text --theme dark` | 保留原文与相对缩进 |
| `\033[32mC:\new\test.txt\033[0m` | `--ansi` | 绿色路径，保持一行 |
| `姓名\t分数\n张三\t100` | `--plain-text --decode-escapes --tab-size 8` | 两行，分数从下一制表位开始 |

`--ansi` 接受真实 ESC 和字面 `\033[`、`\x1b[`、`\u001b[`、`\e[` 开头的样式与清行序列。支持前景色、背景色、反显、粗体、斜体、下划线、删除线，以及单行回车覆盖、退格与 CSI K 清行。显式解码时用 `\\` 表示一个反斜杠。普通文本渲染只处理单行编辑。需要重放多行光标移动时用 Xshell。

## 软件和视图

| `--preset` | 可显式选择的 `--view` | 如何选择 |
| --- | --- | --- |
| 不指定、`vscode-light`、`vscode-dark` | `editor`、`terminal` | 高亮源文件或显示日志。终端视图跳过文件名语言推断。 |
| `idea` | `editor`、`terminal`、`run`、`debug`、`project` | `project` 只截项目树。终端为普通文字，Run 和 Debug 为 Windows 工具窗口，可带源码。 |
| `eclipse` | `editor`、`run`、`debug`、`project` | Windows 浅色 Java 工作区。默认 `editor`，`project` 单独显示 Package Explorer。 |
| `jupyter` | `notebook` | Notebook 7 浅色工作区、选中单元格及已保存的输出。也可显示一段代码和单独传入的输出。 |
| `doubao` | `chat` | 豆包新对话、图文消息、Markdown 回复和消息操作栏。 |
| `qwen`、`yuanbao` | `chat` | 千问深度思考、文件附件，腾讯元宝联网搜索开关和来源卡片。 |
| `wenxin` | `chat`、`agent`、`image` | 文心一言对话、智能体和图片生成记录。 |
| `xinghuo` | `chat`、`agent`、`knowledge` | 讯飞星火对话、智能体和知识库文件列表。 |
| `bailian` | `workflow` | 阿里云百炼画布、节点配置和试运行记录。 |
| `wanxiang`、`kling` | `image`、`video` | 通义万相默认图片，可灵 AI 默认视频。支持图文提示、创作参数和作品记录。 |
| `deepseek`、`kimi` | `chat` | 深色或浅色首页、历史侧栏、图文问答和 Markdown 表格。 |
| `coze` | `chat`、`agent`、`workflow` | 默认显示扣子对话。另有智能体编排、调试预览、工作流与试运行面板。 |
| `jimeng` | `image`、`video` | 即梦提示词、参数、参考图、图片组和视频封面。默认 `image`。 |
| `haimian` | `custom`、`agent` | 海绵歌词和曲风编辑区、歌曲列表或 Agent 写歌对话。默认 `custom`。 |
| `pycharm` | `editor`、`terminal`、`run` | Run 识别回溯和退出码。只看终端用 `terminal`。 |
| `devcpp`、`keil` | 分别为 `run`、`build` | 运行输出或编译输出。 |
| `cmd`、`powershell`、`ubuntu`、`mysql` | `terminal` | 普通终端文字。`mysql` 显式终端只接收数据库会话或 `--mysql-table`。 |
| `python-idle` | `editor`、`terminal` | Python 源码或已有交互记录。 |
| `navicat`、`navicat-dark` | `editor`、`result`、`structure`、`messages`、`query`、`terminal` | `query` 画查询界面，`terminal` 画命令列。结果、表结构和消息可单独用 Pillow 出图。 |
| `xshell` | `terminal` | Windows 会话区，支持 xterm.js 光标重放。 |
| `vmware`、`vm` | `console`、`summary`、`settings` | VMware Workstation 默认显示客户机控制台，也可单独显示虚拟机摘要或硬件设置。 |
| `wireshark` | `packets`、`list`、`details`、`bytes` | 默认显示三窗格，也可以单独渲染数据包列表、协议树或字节区。 |

`--frame none` 隐藏外围控件。Navicat 和 IDEA 的 `--view editor` 默认用 Pillow 画源码，显式加 `--frame session` 或 `--frame workspace` 可进入带标签的 Windows 编辑器。要从 Navicat 编辑区切到命令列，指定 `--view terminal`。普通 `--layout query-result` 中的 `--view` 选择下半区，可用 `result`、`messages`、`structure`。旧的 `--grid`、`--messages`、`--structure` 继续有效。

Windows 界面由离线 Chromium 排版。宽度用 `--width`，上限 8192 CSS 像素。最小宽度为 Navicat 查询 640、VMware、Wireshark、IDEA 和 Eclipse 编辑与运行窗口及中文创作界面 480、Jupyter 360、独立项目树及其余窗口 240。字号 6–96，额外行距 0–96。缩放后单边最多 16384 像素，整图最多 6400 万像素。支持 `--font` 指定本机字体、`--tab-size`、`--scale` 和 `--dpi`。GUI 自行处理行号与换行，省略 `--line-numbers`、`--max-columns` 和 `--split-lines`。`--lexer` 只指定源码语言。

### 局部截图和标注

先用 `python3 scripts/doctor.py --preset vm` 查看可用名称。`--view` 选择构图，`--frame` 选择要显示的外围控件，`--region` 从排版完成的图里截取一个可见区域。区域名与标注目标都按软件登记。下例保留摘要，箭头指向启动按钮，红框圈出设备列表。

```sh
python3 scripts/render_snippet.py --preset vm --view summary --vm-name Linux \
  --ui-version 17 --locale zh-CN --ui-scale 1.25 --region summary \
  --annotations '[{"target":"start-button","type":"arrow","label":"启动虚拟机"},{"target":"devices"}]' \
  --output summary.png
```

- `--region` 省略时保留整个工作区。`--annotations` 接收最多 64 项的 JSON 数组。每项必填 `target`，可选 `type` 为 `box`（默认）或 `arrow`，`color` 为 `#RRGGBB`（默认 `#e60012`），`label` 最多 80 个可打印字符。标签用于短说明，密集标注可能重叠。
- 只接受预设的名称。控件被隐藏、控件在截取范围以外、标签放不下都会报错。双屏 Xshell 可用 `--region right` 和目标 `right-terminal`。选中日志文字仍用 `--box` 或 `--right-box`。Wireshark 可用 `--region details` 和目标 `selected-field`。
- `--ui-scale` 范围为 0.5 到 3。按 `round(width / ui_scale)` 排版，结果要达到该模板最小宽度。整窗导出宽度仍由 `--width` 和 `--scale` 决定，局部截图按实际区域缩小。`--dpi` 仅写入 PNG 元数据。
- `--ui-version` 用于核对模板外观。VMware、Xshell、Jupyter 分别接受 `17`、`5`、`7`，其他模板为 `default`。Wireshark 可在 `zh-CN` 和 `en-US` 间切换，其他模板仅支持自身登记的语言。不会翻译正文或伪造其他软件版本。
- 批量清单仍写 `"version": 2`。单项里用 `"ui_version": "17"`、`"ui_scale": 1.25`、`"region": "summary"` 等，`annotations` 直接传数组。切换软件会清除继承的版本、语言、区域和标注。普通文字图省略这些字段。

### VMware Workstation

`--preset vm` 是 `--preset vmware` 的简写。模拟 Windows 中文版 Workstation Pro 17。控制台与摘要默认宽 1280，`workspace` 显示菜单、工具栏、虚拟机库、标签和状态栏，`session` 只保留标签与状态栏，`none` 只留客户机画面或摘要。硬件设置默认宽 880，`session` 与 `workspace` 显示完整设置面板，`none` 只显示右侧设备选项。

```sh
python3 scripts/render_snippet.py --preset vm --view summary --input lab.json --output summary.png
python3 scripts/render_snippet.py --preset vm --view settings --vm-device network --input lab.json --output network.png
python3 scripts/render_snippet.py --preset vm --vm-name 'Ubuntu Server' --input run.log --rows 24 --box 'Average' --output console.png
python3 scripts/render_snippet.py --preset vmware --vm-name 'Windows 11' --input desktop.png --output guest.png
```

将以下内容用作 `lab.json`，可以隐藏左侧虚拟机库，并用红箭头指向“开启此虚拟机”。把 `annotate_start` 设为 `false` 就得到无标注的摘要。

```json
{
  "name": "Ubuntu 64 位", "state": "off", "tabs": ["Ubuntu", "Ubuntu 64 位"],
  "show_library": false, "annotate_start": true,
  "memory_mb": 6144, "processors": 1, "cores": 4, "disk_gb": 35,
  "network": "nat", "iso": "autoinst.iso", "iso2": "D:\\ISO\\ubuntu.iso", "floppy": "autoinst.flp"
}
```

- `summary` 默认关机。`state` 支持 `off`、`running`、`suspended`，只有关机摘要可标注开启按钮。`library` 可混用名称字符串和 `{"name":"Debian","state":"suspended"}`。`--tabs` 用逗号分隔，`--active-tab` 从 1 开始。若同时传 `--vm-name`，它须与活动标签名称一致。
- `settings` 的 `--vm-device` 可选 `memory`、`cpu`、`disk`、`cdrom`、`network`，默认内存。硬件默认值为 4096 MB、1 颗处理器、每颗 4 核、60 GB、NAT。内存是 4 MB 的正整数倍。`network` 支持 `nat`、`bridged`、`host-only`、`custom`，自定义网络可填 `vmnet`。`config_path`、`disk_path`、`iso`、`iso2` 和 `floppy` 只显示路径文字。
- `console` 要求运行状态，默认黑底终端。可传原始日志、`--text` 或 JSON 的 `text`。保留 ANSI、末尾换行和光标移动。默认至少 24 行，`--rows 1` 到 `--rows 512` 指定末屏高度，`--box` 沿用 [Xshell 的红框选择规则](#xshell-会话)。JSON 加 `"desktop":"ubuntu"` 显示 Ubuntu 桌面和紫底终端，可填 `time` 和 `terminal_title`。
- 已有客户机截图可直接传 PNG/JPEG 或在 JSON 中写 `"screen":"desktop.png"`，路径相对 JSON。控制台按比例显示图片，摘要将它用作预览。图片控制台不叠加终端文字、提示符或红框。渲染器不启动虚拟机，也不打开虚拟磁盘或安装镜像。

### Wireshark 三窗格

`--preset wireshark` 默认用 `packets` 视图和 `workspace` 外框显示菜单、工具栏、过滤栏、三窗格和状态栏。`--frame session` 保留过滤栏和状态栏，`--frame none` 只保留内容。独立窗格默认 `none`。默认宽 1280，独立字节区宽 760，字号 14。

```sh
python3 scripts/render_snippet.py --preset wireshark --input packets.json --output all.png
python3 scripts/render_snippet.py --preset wireshark --view list --input summary.csv --packet-number 18 --output list.png
python3 scripts/render_snippet.py --preset wireshark --view details --input packets.json --packet-field dns.id --output tree.png
python3 scripts/render_snippet.py --preset wireshark --view bytes --text '4a 72 01 00 00 01' --output hex.png
```

列表接受 Wireshark 导出的 CSV 或 TSV，表头需包含 `No.`、`Time`、`Source`、`Destination`、`Protocol`、`Length`、`Info`，顺序不限。仅有列表时，三窗格下方留空。独立字节区接受十六进制字节对，可用空格、冒号或换行隔开，不带地址栏或 ASCII 栏。

完整三窗格使用以下场景 JSON。`bytes` 可以只提供捕获片段，`length` 可填写原始长度。示例从 DNS 消息起点开始，只列出前六个字节。每行通常排 16 字节，窄图自动减少列数。长列表、协议树和字节区围绕选中项截取可见窗口，过长的单行文字显示省略号。需要查看更多内容时可单独渲染窗格或增大宽度。

```json
{
  "language": "zh", "selected": 8, "filter": "dns", "total": 14, "displayed": 1,
  "packets": [{
    "no": 8, "time": "0.064079", "protocol": "DNS", "length": 87,
    "source": "192.0.2.53", "destination": "192.0.2.14", "info": "Standard query response 0x4a72",
    "bytes": "4a 72 81 80 00 01", "field": "dns.id",
    "details": [{"text": "Domain Name System (response)", "children": [
      {"text": "Transaction ID: 0x4a72", "field": "dns.id", "offset": 0, "length": 2}
    ]}]
  }]
}
```

- `--packet-number` 按原始 `no` 选包，优先于 `selected`，省略两者则选首包。包号为唯一正整数。`time` 用字符串保留精度。`language` 接受 `zh` 或 `en`。`filter` 只显示文字，请提前筛选列表。若只展示部分行，请提供实际总包数 `total` 和过滤后包数 `displayed`，默认分别取最大包号与显示数的较大值、列表行数。
- `details` 中的字符串是普通行，对象用 `children` 表示子树、`expanded: false` 折叠、`link: true` 显示关联文字。`--packet-field` 覆盖当前包的 `field`，按唯一字段名选中并展开父级。`offset` 从所给字节的 0 位置起算，`length` 是字节数。两者一起提供时，十六进制与 ASCII 同步高亮，支持跨行。只给字段名时仅选中详情。
- 批量使用版本 2 的 `packet_number`、`packet_field`。更换输入会清除继承的包号和字段，更换包号会清除继承的字段。仅离线排版，不读取二进制抓包文件，也不自动推导协议字段。

### 中文创作界面

```sh
python3 scripts/render_snippet.py --preset qwen --input brief.json --output qwen.png
python3 scripts/render_snippet.py --preset yuanbao --input research.json --output yuanbao.png
python3 scripts/render_snippet.py --preset wenxin --view agent --input copywriter.json --output writer.png
python3 scripts/render_snippet.py --preset xinghuo --view knowledge --input library.json --output library.png
python3 scripts/render_snippet.py --preset bailian --input config.json --output flow.png
python3 scripts/render_snippet.py --preset wanxiang --input posters.json --output posters.png
python3 scripts/render_snippet.py --preset kling --input motion.json --output motion.png
python3 scripts/render_snippet.py --preset deepseek --frame session --output home.png
python3 scripts/render_snippet.py --preset kimi --input chat.json --output kimi.png
python3 scripts/render_snippet.py --preset coze --input chat.json --output coze.png
python3 scripts/render_snippet.py --preset doubao --input chat.json --output chat.png
python3 scripts/render_snippet.py --preset jimeng --view image --text '雨后的街角，木刻版画' --output image.png
python3 scripts/render_snippet.py --preset jimeng --view video --input film.json --output film.png
python3 scripts/render_snippet.py --preset haimian --input music.json --output music.png
python3 scripts/render_snippet.py --preset haimian --view agent --text '一段安静的木吉他' --output agent.png
```

这 13 款界面都可以省略输入来画初始页面。单条内容用 `--text` 或普通文本文件，复杂内容用 `--input 场景.json`。批量清单使用版本 2，`input` 相对清单目录，场景内的图片相对场景文件目录。图片仅使用本机 PNG 或 JPEG，不读取外链。网页文字、作品、时长与模型名称都是静态展示数据，渲染不依赖账号或联网。

默认 `--frame workspace` 包含侧栏，`session` 隐藏侧栏。默认宽 1440，`chat` 字号 16，其余 14。`none` 在对话页只保留消息，在即梦保留作品记录，在海绵有歌曲时只保留歌曲列表。需要展示底部草稿请用 `session` 或 `workspace`。

#### 对话与附件 · chat

```json
{"title":"展签文案","history":["展签文案"],"messages":[
  {"role":"user","text":"请写一句展签。","images":["coast.jpg"]},
  {"role":"assistant","text":"**夜航**\n\n灯塔把一小束白天留在海面上。"}
]}
```

纯文本显示为一条用户消息。`messages` 按顺序排列，`role` 用 `user` 或 `assistant`。助手 `text` 支持 Markdown 标题、列表、代码和表格。`files` 只列文件名，`images` 列图片路径。`thinking` 可展示已有的公开摘要。顶层 `prompt`、`images` 是输入框草稿，`model` 控制模式文字，`suggestions` 为新对话推荐语数组。

DeepSeek 和 Kimi 可设 `"appearance":"light"` 或默认的 `"dark"`。DeepSeek 用 `deep_think` 和 `search` 两个布尔值控制深度思考、智能搜索按钮，默认分别为 `false` 和 `true`。Kimi 的 `model` 默认选中“快速”，也可写“进阶”。扣子对话可设 `name` 和 `model`，默认显示“扣子”和“Auto”。跨软件复用同一文件时只保留通用字段。

千问默认浅色，元宝默认深色，两者均可用 `appearance` 切换，`deep_think` 控制思考模式。元宝的 `search` 默认开启，只改变按钮外观。助手消息可用 `sources` 添加有标题的引用卡片，网页地址原样排版，不会抓取内容。文件名也只供展示，文档分析结论需填入回复中。

```json
{"search":true,"messages":[
  {"role":"user","files":["展签设计.docx"],"text":"正文对比度要达到多少？"},
  {"role":"assistant","text":"普通正文至少 **4.5:1**。","sources":[
    {"title":"Contrast (Minimum)","site":"W3C","url":"https://www.w3.org/TR/WCAG22/#contrast-minimum","snippet":"WCAG 2.2 第 1.4.3 条"}
  ]}
]}
```

#### 文心与星火的智能体和知识库

文心一言和讯飞星火用 `--view agent` 展示智能体。`--text` 填开场白，JSON 可写 `name`、`description`、`avatar`（本地图片）、`opening`、`knowledge`（知识库名称数组）、`suggestions` 和 `messages`。星火 `--view knowledge` 展示文件管理，`--text` 填库名。`documents` 每项必须给 `name`，省略 `type` 时按扩展名显示。示例不会打开所列文件。

```json
{"title":"展览指南","collections":["展览指南","作品资料"],"documents":[
  {"name":"展厅导览.pdf","size":"2.4 MB","time":"2026-06-18 14:20","status":"已完成"}
]}
```

#### 扣子智能体和工作流

```sh
python3 scripts/render_snippet.py --preset coze --view agent --input guide.json --output agent.png
python3 scripts/render_snippet.py --preset coze --view workflow --input route.json --output route.png
```

`agent` 的 `workspace` 展示人设、编排和预览三栏，`session` 只显示预览与调试，`none` 只保留消息内容。`--text` 填人设。JSON 用 `title`、`persona`、`model`、`avatar`、`opening` 和 `prompt` 设置名称、人设、模型、本地头像、开场白和草稿。`plugins`、`workflows`、`knowledge`、`suggestions` 是字符串数组。`messages` 与对话页格式相同，留空时预览显示开场白。

`workflow` 的 `--text` 填工作流名称。JSON 可给出节点、分支和试运行面板，示例如下。

```json
{"title":"展签检索","selected":"search","nodes":[
  {"id":"start","type":"start","outputs":["input"]},
  {"id":"search","type":"knowledge","title":"查找展签","inputs":["query"],"outputs":["result"],"detail":"作品手册","status":"success"},
  {"id":"end","type":"end","inputs":["result"]}
],"edges":[["start","search"],["search","end","命中"]],
"trial":{"inputs":{"input":"《夜航》在哪？"},"output":"4 号展墙"}}
```

- `id` 为唯一字符串。`type` 可用 `start`、`end`、`llm`、`code`、`plugin`、`condition`、`intent`、`knowledge`、`loop`、`workflow`、`merge`、`output`、`input`、`sql`。`status` 可省略或填 `success`、`running`、`error`。
- 每条边按起点 ID、终点 ID、可选短标签填写。省略 `edges` 按节点顺序串联，空数组表示不连线。按依赖自动分列，窄画布转为纵向。只接受有向无环图，循环体用单个 `loop` 节点表示。分支较多时建议增大 `--width`。
- `subtitle` 是标题下的小字，`selected` 是选中节点 ID。`trial.inputs` 的值为字符串，`trial.output` 与 `trial.error` 二选一。省略 `trial` 隐藏试运行面板。`session` 隐藏顶部栏，`none` 只保留画布。这里使用静态展示数据，不导入扣子工程，也不执行、发布或调用模型。

#### 阿里云百炼

`--preset bailian` 默认 `workflow`，沿用上面的 `nodes`、`edges`、`selected` 和 `trial`。节点另支持 `api`、`mcp`、`parameter`、`assign`、`document`、`batch`、`multimodal`、`agent`。在选中节点放 `config` 对象，键与值均写成字符串。展示试运行时传入 `trial`，用 `--frame none` 可单独取画布。这里不连接云端或执行节点。

```json
{"title":"展签生成","selected":"writer","nodes":[
  {"id":"start","type":"start","outputs":["query"]},
  {"id":"writer","type":"llm","config":{"模型":"通义千问-Max","系统提示词":"用一句话介绍画中的灯塔。","temperature":"0.7"}},
  {"id":"end","type":"end","inputs":["result"]}
]}
```

#### 即梦、文心、万相与可灵 · image / video

```json
{"prompt":"镜头向灯塔推进","images":["coast.jpg"],"records":[
  {"kind":"image","prompt":"海岸组图","images":["day.jpg","night.jpg"]},
  {"kind":"video","prompt":"灯塔亮起","references":["day.jpg"],"images":["night.jpg"],"duration":"5s"}
]}
```

纯文本或顶层 `prompt` 填入编辑框。`records` 按输入顺序显示，`kind` 默认跟随 `--view`。图片记录可放多张图，视频记录只用一张静态封面。顶层或每条记录可写 `model`、`ratio`（如 `16:9`）、`resolution`、`duration`；单条可加 `time` 和 `status`。顶层 `count` 是编辑框显示的正整数数量，`reference` 指视频参考方式。

文心只支持图片记录。万相和可灵可在 `image` 与 `video` 之间切换。顶层 `images` 是编辑框中的参考图，每条历史记录的 `references` 是当次参考图，`images` 才是结果。各自按是否有参考图判断文生或图生，也可分别用 `mode` 覆盖显示名称。视频仅展示封面与参数。

#### 海绵音乐 · custom / agent

```json
{"title":"等一盏灯","lyrics":"[主歌]\n风把白帆吹成一封信","style":"轻民谣，木吉他",
 "active":1,"songs":[{"title":"等一盏灯","duration":"03:26","cover":"night.jpg","liked":true}]}
```

`custom` 的纯文本写入 `lyrics`，可加 `voice` 和风格标签 `tags`。`agent` 的纯文本写入 `prompt`，也可给 `messages` 数组，每项只含 `role` 和 `text`，初始页可给 `suggestions`。两种模式共用 `model`、`instrumental` 布尔开关及 `songs`。每首歌必填 `title`，可单独填写 `model`、时长、封面和点赞状态。`active` 从 1 起，0 表示不选中。

### Jupyter Notebook

```sh
python3 scripts/render_snippet.py --input analysis.ipynb --active-cell 2 --output all.png
python3 scripts/render_snippet.py --preset jupyter --input analysis.ipynb --cells 1,3-5 --frame none --split-cells 2 --output page.png
python3 scripts/render_snippet.py --preset jupyter --text 'print(42)' --execution-count 7 --cell-output '42' --frame session --output snippet.png
```

直接输入 `.ipynb`（nbformat 4）会套用 Notebook 7 的浅色界面。`workspace` 包含笔记本名、菜单和工具栏，`session` 保留工具栏，`none` 只留单元格及输出。默认宽 1120、字号 14。可用 `--notebook-name` 改显示名称。要显示 JSON 原文用 `--plain-text`。单独指定词法分析器也会走普通代码路径，覆盖笔记本内的代码语言时同时指定 `--preset jupyter --lexer python`。

- `--cells` 按文件位置从 1 开始，Markdown 和原始文本单元也计入，去重后按文档顺序显示。`--active-cell` 指定其中一个原始位置，默认选中首个。方括号里的执行编号独立取自已保存的 `execution_count`。
- `--split-cells N` 每 N 个选中单元格生成一张 `page-001.png`、`page-002.png`，输出紧跟代码，不拆单个单元格。超长单元格需要降低缩放或缩短内容。
- 输出支持纯文本、ANSI、异常回溯、Markdown、pandas HTML 表格及内嵌 PNG、JPEG。只读保存的结果，不启动内核，不加载网页或外部图片。交互控件、任意 HTML、SVG 和公式不做动态渲染，有 `text/plain` 时回退到文本。某个输出没有支持的静态表示时会报告原始单元格编号，可用 `--cells` 选取其他部分。
- 单段代码可通过 `--text` 或普通源文件传入，默认 Python。可用 `--execution-count` 填已知编号和 `--cell-output` 填标准输出，多行字面转义用 `--decode-escapes`。这三项不覆盖 `.ipynb` 的记录。
- 批量用版本 2，`cells` 可用 `"2,4-6"` 或 `[2,4,5,6]`。替换源码后不继承先前的 `execution_count` 和 `cell_output`。切换所选范围后重新指定 `active_cell`。

### Navicat 查询

```sh
python3 scripts/render_snippet.py --preset navicat --view query --input queries.sql \
  --connection 'MySQL 8.0' --database school --tables classes,scores,students \
  --tabs 学生信息,课程成绩 --active-tab 2 --result scores.csv --result averages.csv \
  --active-result 2 --select-cell 1,3 --output summary.png
python3 scripts/render_snippet.py --preset navicat-dark --view query --frame session \
  --sql-file queries.sql --result scores.csv --result averages.csv --output-dir out
```

默认宽 1160、字号 14。`workspace` 显示中文菜单、主工具栏、左侧树、查询标签和工具栏。`session` 隐藏主菜单、主工具栏和树。`none` 仅保留编辑区和已有结果区域。未指定连接和库名时显示 `localhost`、`demo`，实际截图应传入对应名称。`--tabs` 是用于展示的名称列表，`--active-tab` 选择显示当前 SQL 的标签，默认第一个。

`--input` 或 `--text` 把整段 SQL 放在同一个编辑区。每份 `--result` 对应一个结果标签，顺序从 1 开始，默认展示第一份。可以用 `--active-result` 切换，`--select-cell` 仅作用于展示中的表。没有结果文件就不画结果区域。超宽表格按列分组，分组后仍使用原表坐标。`--sql-file` 则按语句独立出图，如带结果需每条语句配一份文件。支持 CSV、TSV、JSON，保留小数精度和空值。执行消息、表结构或长表分页用下方的普通数据库插图模式。

### Eclipse Java 工作区

```sh
python3 scripts/render_snippet.py --preset eclipse --input Main.java --project Demo --output editor.png
python3 scripts/render_snippet.py --preset eclipse --view run --input run.txt --run-name Main --width 910 --output console.png
python3 scripts/render_snippet.py --preset eclipse --view run --editor-input Main.java --input run.txt --output run.png
python3 scripts/render_snippet.py --preset eclipse --view debug --editor-input Main.java --input paused.txt \
  --current-line 18 --breakpoints 18 --variable 'scores=double[4]' --variable sum=357.0 --output debug.png
python3 scripts/render_snippet.py --preset eclipse --view project --project Demo \
  --project-tree src/demo/grades/Main.java --project-tree src/demo/io/Reader.java --output packages.png
```

参照 Windows 版 Eclipse IDE for Java Developers 2026-03 的英文浅色界面。编辑和运行窗口默认宽 1920、字号 16。`workspace` 保留菜单、工具栏、两侧面板与状态栏，`session` 保留编辑器或控制台的标签，`none` 只留内容。宽度小于 1120 时普通工作区收起 Outline，调试视图把 Variables 放到左栏下方。

- `editor` 用 `--input` 或 `--text` 读取源码，默认带工作区。Java 高亮、包名、类、字段、方法和折叠标记由源码推导。大纲按词法分析近似生成，复杂的嵌套类型可能不完整。只要带标签的编辑器时加 `--frame session`。
- `run`、`debug` 用 `--input` 或 `--text` 读取控制台日志，用 `--editor-input` 或 `--editor-text` 读取源码。只有日志时默认单独显示控制台，有源码时默认显示工作区。源码可单独给，控制台留空。`--lexer` 选择源码语言，`--ansi`、`--plain-text`、`--decode-escapes` 只处理日志。首行形如 `<terminated> Main [Java Application]` 时用作控制台标题，其余行原样展示。没有该行时按 `--run-name` 或活动文件名生成标题。
- `debug` 的 `--current-line` 和 `--breakpoints` 使用源码原始行号。传入源码并使用 `workspace` 时可多次给 `--variable 名称=值`，值里允许逗号和等号。变量值、暂停位置和控制台内容都应来自已有记录。左侧主线程和方法位置根据源码与行号排版。切换源码、项目、标签或当前行时，V2 清单请重新指定 `variable`，例如 `"variable": ["i=4", "sum=357.0"]`。
- `project` 默认宽 480，`session` 显示 Package Explorer 标签，`none` 只保留树。可传多条 `--project-tree`、路径列表或嵌套 JSON。`src` 下按 Java 包名平铺，支持 `(default package)`、`src/main/java` 和 `src/test/java`。JRE 默认显示 `JavaSE-21`，需要其他版本时显式传入 `--project-tree 'JRE System Library [JavaSE-17]'`。`--project` 默认 `demo`。树只展示提供的路径，无需真实工程目录。

### IDEA 运行和调试

```sh
python3 scripts/render_snippet.py --preset idea --view run --input run.log --run-name Main --output run.png
python3 scripts/render_snippet.py --preset idea --view debug --frame workspace --project GradeBook \
  --editor-input Main.java --input debug.log --tabs Score.java,Main.java --active-tab 2 \
  --breakpoints 4,8 --current-line 8 --output paused.png
python3 scripts/render_snippet.py --preset idea --view editor --frame session --input Main.java --output source.png
```

默认使用深色新界面，宽 1080、字号 14。`run` 和 `debug` 的 `--input` 或 `--text` 只读日志。可选 `--editor-input` 或 `--editor-text` 提供上方源码。程序暂停在首次输出前时可只传源码，控制台留空。`--lexer` 指定源码语言，`--ansi`、`--plain-text` 和 `--decode-escapes` 用于日志。只画编辑器时改用 `--view editor`，此时 `--input` 或 `--text` 直接提供源码。

`session` 为 Run 和 Debug 默认外框，显示配置标签和工具栏。`workspace` 增加工具窗口边栏，有源码时显示项目树。`none` 隐藏工具栏。`--run-name` 控制配置名，默认取活动文件名的主干。`--tabs`、`--active-tab`、`--project`、`--breakpoints` 和 `--current-line` 需要源码。断点和当前行按源文件逻辑行编号，自动折行不改变位置。调试工具栏显示继续、暂停、单步操作和 Console 标签。图中的按钮仅展示外观。

### IDEA 项目树

**单独截取。** `--view project` 只保留项目根和可见节点，默认选中根节点。宽 472、字号 13、高度随可见行数变化。`--scale 2` 得到 944 像素宽的图片。`--project` 可传项目名、Windows 路径或原样显示的 `~/...` 路径。使用 `~` 时给参数加单引号，避免 Shell 展开本机家目录。

```sh
python3 scripts/render_snippet.py --preset idea --view project --project Demo \
  --project-tree src/main/java/com/demo/App.java --project-tree src/test/ \
  --project-tree pom.xml --scale 2 --output project-tree.png
```

较长的树可用 `--input tree.txt` 每行一条路径，或用 `--input tree.json` 读取下面这样的 JSON。`--text` 接受相同的内容。这两种方式与 `--project-tree` 三选一。V2 清单的 `project_tree` 也可直接写这个数组。

```json
[
  {"path": ".idea/", "status": "ignored"},
  {"path": "backend", "module": "personal-finance-system", "children": [
    {"path": "src/main/java/com/graduation/finance", "children": [
      {"path": "controller", "children": [
        {"path": "FinanceBriefController.java", "status": "unversioned"},
        {"path": "FinanceRecordController.java", "status": "modified"}
      ]},
      "service/", "PersonalFinanceSystemApplication.java"
    ]},
    "src/main/resources/", "src/test/", "pom.xml"
  ]}
]
```

- `children` 内的路径相对父节点。`module` 显示方括号里的模块别名。`java`、`kotlin` 下连续且没有分支的中间包会合并为点分包名。类名隐藏 `.java`，真实路径保留扩展名。
- 默认展开含子项的目录。给目录设置 `"expanded": false` 会隐藏其子树。独立图可为一个可见节点设置 `"selected": true`，选中折叠目录内的文件会报错。
- `status` 支持 `ignored`、`unversioned`、`modified`、`added`、`deleted`，依次为橙、红、蓝、绿、灰。颜色来自输入，不读取 Git 状态。

**和源码同屏。**

`--view editor`、`run` 和 `debug` 在 `--frame workspace` 下共用 Project 侧栏。`--tabs` 列出已打开的文件，`--active-tab` 同时选中对应的编辑器标签和树中节点。目录来自路径，编辑器标签保留文件名。同名标签会附上可区分它们的父目录。

```sh
python3 scripts/render_snippet.py --preset idea --view editor --frame workspace \
  --project 'D:\Code\IdeaProjects\HelloWorld' --input HelloWorld.java \
  --tabs src/HelloWorld.java --project-tree .idea/ --project-tree out/ \
  --project-tree src/Main.java --project-tree .gitignore --project-tree HelloWorld.iml \
  --output project.png
```

上例只打开 `HelloWorld.java`。侧栏的 `src` 展开，下面还有 `Main`。`.idea/`、`out/` 只有目录名，显示为收起。只指定项目名时，略去根节点旁的路径。要展示完整路径，给 `--project` 传 Windows 项目根目录。

- 支持 `/` 和 `\`。相同目录自动合并，文件夹排在同层文件前。`--project-tree` 每次传一条路径，末尾的斜杠表示目录。只在树里显示的路径无需在本机存在，也不会被打开。
- 省略 `--tabs` 时，默认使用源码文件名。工作目录或清单目录下的相对源码路径可自动带出层级。给定项目树后，单独的文件名会匹配树里唯一的同名文件。有多个匹配时用完整相对路径指定，例如 `--tabs src/main/Main.java,src/test/Main.java --active-tab 2`。需要明确指向根目录文件时写 `./Main.java`。
- V2 清单可写 `"project_tree": [".idea/", "out/", "src/Main.java", "README.md"]`。设为 `null` 可清除继承的条目。更换 `project`、隐藏侧栏或切换到其他软件时，旧树不会带过去。路径只用于展示，渲染器不会扫描磁盘或读取 IDEA 工程配置。

### Navicat 命令列

```sh
python3 scripts/render_snippet.py --preset navicat --view terminal --input session.txt --width 600 --output console.png
python3 scripts/render_snippet.py --preset navicat-dark --view terminal --frame session --text 'mysql> SELECT 1;' --scale 2 --output dark.png
```

使用真实换行和制表符。保留会话原文和中间空行，忽略文件末尾的一个换行，按显示列自动折行。默认宽 600、字号 13。`none` 保留右侧滚动条，`session` 增加 58 像素的中文菜单和工具栏。白底参考经典 Windows 界面，深色为配色适配。只接收 `--input` 或 `--text`，不补提示符或查询结果。带 ANSI 的会话用 `--preset mysql --ansi`。要画系统提示符，选 Xshell 或普通系统终端。

## 终端环境

`--ui-os` 指客户端，`--os` 指命令运行的系统。GUI 客户端仅支持 `windows`，可在装有 Chromium 的其他系统上渲染。Xshell 和 VMware 文本控制台可显示 Linux、macOS 或 Windows 的提示符。Navicat、IDEA 和 Eclipse 的 GUI 省略 `--os`。普通文字图支持三个客户端值，仅影响字体和默认配色。下表适用于省略 `--ui-os`、`--theme` 和 `--preset` 的普通输出。

| `--os` | 默认外观 | 首选系统字体 | 默认命令行示例 |
| --- | --- | --- | --- |
| `windows` | PowerShell 蓝底，选 `--shell cmd` 时为黑底 | Consolas | `PS C:\Users\admin> java Main` |
| `linux` | Ubuntu 紫底 | Ubuntu Mono | `admin@ubuntu:~$ java Main` |
| `macos` | 浅色 | Menlo | `admin@Mac ~ % java Main` |

`--preset` 或 `--theme` 覆盖系统配色。`--font` 优先级最高。IDEA 和 PyCharm 优先用 JetBrains Mono。Dev-C++ 的 Windows 控制台依次尝试 Consolas、Lucida Console、Sarasa Mono SC、Courier New。未指定系统也未模拟命令时沿用预设。不同机器安装的字体会影响字形和宽度。

`--command` 可单独成图，也可在 `--input` 或 `--text` 的输出前插入一行。配套参数有 `--shell cmd|powershell|bash|zsh`、`--username`、`--hostname` 和 `--cwd`。目录只用于显示，无需在本机存在。命令按字面显示，`--decode-escapes` 只处理输出。多条命令请直接传完整会话文本。

生成提示符时依次按 `--os`、`--cwd`（盘符或 UNC、`/home`、`/Users`）、Shell、预设判断系统。`cmd` 和 `powershell` 默认 Windows，`ubuntu`、`xshell`、`vmware` 和 `vm` 默认 Linux。判断不出时需指定 `--os`。Windows 使用 CMD 或 PowerShell，目录统一用反斜杠，主机名不显示。Linux 和 macOS 可选 Bash 或 Zsh，家目录缩写为 `~`，root 使用 `#`。路径或 Shell 与目标系统明显冲突时会报错。

```sh
python3 scripts/render_snippet.py --os windows --preset vscode-dark --shell powershell --cwd 'D:\JavaProject\demo' --command 'java Main' --text 'OK' --output win.png
python3 scripts/render_snippet.py --os linux --preset mysql --username dev --hostname lab --command 'mysql -u dev -p' --text 'Enter password:' --output db.png
python3 scripts/render_snippet.py --os macos --preset idea --shell zsh --command './gradlew test' --text 'BUILD SUCCESSFUL' --output mac.png
```

## Xshell 会话

`--preset xshell` 使用本地 HTML、CSS 和 xterm.js，由 Playwright 启动无头 Chromium 截取整个会话区。日志直接传给终端，保留 ANSI 颜色、光标移动和末尾换行。末行是提示符时，若希望光标停在提示符后，末尾不要再加换行。`--command` 默认使用 Linux 提示符，主机名取当前标签，可用 `--hostname` 覆盖。

| 选项 | 效果 |
| --- | --- |
| `--input` 或 `--text` | 默认单屏。添加 `--right-input` 或 `--right-text` 后显示左右两份日志。 |
| `--clock` | 在右侧模拟 `date` 并框住命令和本机出图时间。与右侧日志二选一。需要远端时间时传实际 `date` 输出。 |
| `--tabs master,slave1,slave2 --active-tab 2` | 左侧选中 `slave1`。右侧用 `--right-tabs`、`--right-active-tab`。编号从 1 开始。每侧显示一份日志，其他标签只显示名称。 |
| `--focus left` 或 `--focus right` | 选择蓝色活动标签和绿色光标所在的终端。双屏默认聚焦右侧。`--frame none` 隐藏两侧标签，默认 `session`。 |
| `--width 1440 --split 72` | 总宽为缩放前的 CSS 像素，左侧占 72%，可选 20 到 80。双屏默认宽 1440、字号 20，单屏默认宽 1024、字号 16。 |
| `--box 3-6`、`--right-box '# date..星期'` | 按当前屏幕中从 1 开始的逻辑行、单段文字或起止文字定位。区分大小写，取第一次匹配，可重复传入。折行仍算一条，整个范围都会被框住。目标不在屏内时报错。 |
| `--rows 24` | 两侧均显示末屏 24 个物理行。默认按较长一侧自动定高，最多 512 行。折行取决于字体与窗格宽度。用 `--scale 2` 提高清晰度。 |

用 `--font` 指定 Chromium 可用的本机等宽字体。`--font-size`、`--line-gap`、`--tab-size` 和 `--decode-escapes` 对左右两侧同时生效。Xshell 模式无需指定 `--ansi`，不与代码高亮、数据库模式、行号或分页混用。

批量时每项独立渲染，共用一个浏览器进程。标签和红框可以写成数组。

```json
{
  "defaults": {"preset": "xshell", "tabs": ["master", "slave1", "slave2"]},
  "items": [
    {"input": "hive.log", "right_input": "date.log", "box": ["hive> load..Time taken:", "select count"], "right_box": "# date..星期", "output": "load.png"},
    {"input": "slave.log", "active_tab": 2, "output": "node.png"}
  ]
}
```

## 结果网格

```sh
python3 scripts/render_snippet.py --grid --input result.tsv --preset navicat-dark --select-cell 2,3 --output result.png
python3 scripts/render_snippet.py --grid --text '[{"姓名":"李明","成绩":87.00,"备注":null}]' --output row.png
```

- CSV 和 TSV 的第一行是字段名。值恰为 `NULL` 或 `\N` 时显示灰色 `(NULL)`，空串保留为空白。需显示字面 `NULL` 时使用 JSON 字符串。
- JSON 支持对象数组和 `{"columns":["id","姓名"],"rows":[[1,"张三"]]}`。对象按字段首次出现的顺序排列，缺失字段与 `null` 均为空值。查询无记录时传表头或 `columns` 和空 `rows`。
- 表头与行号固定显示。数值列右对齐，其他列左对齐。`--select-cell 行,列` 从 1 开始，跳过表头和行号栏。`--max-columns` 限制单元格每行的显示列数，`--split-lines` 按记录数分页，每页重复表头，列宽一致，行号连续。
- 只用 `navicat` 或 `navicat-dark`。内联数据用真实换行或 JSON 自身的转义，网格模式不使用 `--decode-escapes`。单页超过 6400 万像素时请分页或降低缩放倍数。

## 数据库插图

| 选项 | 数据来源与显示规则 |
| --- | --- |
| `--layout query-result` | `--text` 或 `--input` 提供 SQL，`--result` 指定已导出的结果文件。上方按 MySQL 高亮，可用 `--lexer` 切换方言。分页时每页重复 SQL，`--line-numbers` 只给 SQL 加行号。 |
| `--messages` | 单独传日志、JSON 对象或对象数组。组合时用 `--result` 提供消息文件。日志保留原文，错误与成功状态按颜色区分。 |
| `--structure` | 读取 CSV、TSV 或 JSON 字段定义，支持 `SHOW FULL COLUMNS` 导出。按字段分页，可和 SQL 组合。 |
| `--mysql-table` | 使用与 `--grid` 一样的导出格式。默认 MySQL 黑底，按中文显示宽度对齐，每页保留边框和表头，末页给出总行数或 `Empty set`。 |
| `--sql-file` | 按语句拆图。`--output-dir out` 生成 `out/原文件名-001.png` 等，`--output query.png` 则以 `query-001.png` 开始。若再分页，文件名追加页码。 |

消息对象可含 `status`（`success` 或 `error`）、`message`、`error`（错误文本）、`affected_rows`（非负整数）、`elapsed`（带单位的文本）或 `elapsed_ms`（毫秒数）。两种耗时只选一种。没有传入的影响行数和时间不会补写。

表结构至少提供 `字段名,类型` 或 `Field,Type`。可选列为 `长度,主键,非空,默认值,注释`，对应 `length,primary_key,not_null,default,comment`。`Key=PRI` 表示主键，`Null=NO` 表示非空。未给非空标志时只勾选主键字段。`varchar(32)` 和 `decimal(5,2)` 会拆出长度和精度，CSV 中含逗号的类型需用双引号包围。

```sh
python3 scripts/render_snippet.py --layout query-result --messages --text 'UPDATE scores SET grade=90 WHERE id=1;' --result update.json --preset navicat-dark --output update.png
python3 scripts/render_snippet.py --sql-file two.sql --layout query-result --result first.csv --result second.json --output-dir out
```

`--sql-file` 忽略空语句、纯注释和引号内的分号，支持 MySQL `DELIMITER` 指令及常见 PostgreSQL 美元引用。它按文本分隔语句，不校验 SQL 语法。组合时结果文件数量必须与语句数相同，按出现顺序配对。不同语句要分别显示表格和执行消息时，在批量清单中分项设置。

## 批量

新清单推荐使用版本 2。无版本清单沿用原有合并方式，新增的 `view`、`ui_os` 和非 Xshell 的 `frame` 需使用版本 2。`--batch` 单独运行，通用参数放入 `defaults`。

```json
{
  "version": 2,
  "defaults": {"scale": 2, "line_gap": 3},
  "items": [
    {"input": "main.py", "preset": "vscode-dark", "line_numbers": true, "output": "out/code.png"},
    {"input": "run.log", "preset": "cmd", "split_lines": 40, "output": "out/run.png"},
    {"input": "session.txt", "preset": "navicat", "view": "terminal", "frame": "session", "output": "out/db.png"},
    {"input": "run.log", "preset": "xshell", "ui_os": "windows", "output": "out/session.png"},
    {"input": "result.csv", "view": "result", "preset": "navicat", "output": "out/grid.png"},
    {"preset": "navicat", "view": "query", "input": "two.sql", "result": ["first.csv", "second.json"], "active_result": 2, "tables": ["students", "scores"], "output": "out/query.png"},
    {"preset": "idea", "view": "debug", "editor_input": "Main.java", "input": "debug.log", "breakpoints": [3], "current_line": 3, "output": "out/debug.png"},
    {"sql_file": "two.sql", "layout": "query-result", "result": ["first.csv", "second.json"], "output_dir": "out"},
    {"text": "实验结束", "mode": "plain", "output": "out/note.png"}
  ]
}
```

路径相对清单目录。选项名用下划线，开关用布尔值。每项覆盖 `defaults`，用 `lexer` 指定代码语言。默认自动识别文本模式，表格和消息可用 `mode` 指定 `grid`、`messages`、`structure`、`mysql_table`，也可直接用对应布尔开关。批次按顺序执行，出错停止，已生成的文件保留。同一批次重复输出路径报错。

版本 2 对数字和布尔值检查类型。列表整体替换，`false` 关闭开关，`null` 清除继承字段。更换软件会清除不适用的默认控件。终端的显示行数不会继承为网格的记录数。显式冲突会报错。用 `command: null` 取消默认命令和关联的提示符设置，`clock: false` 关闭模拟时间。切换软件时如另有右侧真实日志，要显式清除 `right_input` 或 `right_text`。更改组合图的 SQL 输入时重新指定 `result`，或用 `layout: null` 取消组合。

`editor_input` 也相对清单目录。替换源码时请重新标注断点和当前行，切走 IDE 时用 `editor_input: null` 或 `editor_text: null` 清除继承的源码。切换结果标签会清除继承的旧单元格选区，替换结果文件也会重置活动结果。`tables` 和 `tabs` 可以写名称数组，`breakpoints` 可以写正整数数组。

## 输出和恢复

- 目标必须是 `.png`。输出名避开源文件、清单和引用的图片，也要避开批次后续条目会读到的输入。渲染器会检查路径和现存文件身份，并阻止直接写入符号链接。对已存在的普通输出文件，先在同目录写完新图，再替换原文件。
- 单页独立保存。中途出错会停止，已保存的页仍可用。修正后重跑相同命令即可。不要同时让两个任务写向同一组输出名。
- 以同一路径前缀重跑时，整批成功后将已核实的多余编号页移到 `.snippet-to-image-archive/pages-*/`。需要恢复时从该目录取回对应页，先保留新生成的同名文件。工具通过 `${XDG_CACHE_HOME:-~/.cache}/snippet-to-image/pages-v1` 记录页名、文件属性和内容指纹。缓存缺失、文件被改动或来源存疑时，旧页留在原处。交付时以本次 `Rendered` 输出为准。
- 单个输入文件上限 64 MiB，单张画布上限 6400 万像素，GUI 缩放后单边上限 16384 像素。遇到尺寸错误，优先减小 `--scale`，长日志和表格用 `--split-lines`，Notebook 用 `--split-cells`。分页仍要读取原文，过大的源文件需先分段。
