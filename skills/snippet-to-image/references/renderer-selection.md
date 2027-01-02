# 混合输入

| 输入 | 参数 | 结果 |
| --- | --- | --- |
| `.txt` 中的 Python 源码 | `--lexer python` | 按 Python 着色，保留字符串里的 `\n` |
| 带命令和输出的普通日志 | `--plain-text --theme dark` | 保留原文与相对缩进 |
| `\033[32mC:\new\test.txt\033[0m` | `--ansi` | 绿色路径，保持一行 |
| `姓名\t分数\n张三\t100` | `--plain-text --decode-escapes --tab-size 8` | 两行，分数从下一制表位开始 |

`--ansi` 接受真实 ESC 和字面 `\033[`、`\x1b[`、`\u001b[`、`\e[` 开头的样式与清行序列。支持前景色、背景色、反显、粗体、斜体、下划线、删除线，以及单行回车覆盖、退格与 CSI K 清行。显式解码时用 `\\` 表示一个反斜杠。普通文本渲染只处理单行编辑。需要重放多行光标移动时用 Xshell。

## 软件和视图

V9.8.4 用 `snip render` 出图。`snip list` 列出可用软件与别名，`snip info vscode` 查看软件信息，`snip views vscode` 查看视图和外框。按视图查参数和区域可用 `snip options vscode --view editor`、`snip regions vscode --view editor --frame workspace`。软件缺失时查看[故障诊断与恢复](plugins.md#故障诊断与恢复)。旧命令替换表见 [V8 迁移](cli.md#v8-迁移)。

| `--app` | 可显式选择的 `--view` | 如何选择 |
| --- | --- | --- |
| 不指定 | `editor`、`terminal` | 高亮源文件或显示日志。终端视图跳过文件名语言推断。 |
| `jianying`、`jy` | `editor`、`home`、`captions`、`timeline`、`export` | [剪映专业版](#剪映专业版)默认显示剪辑工作区。用 `--playhead` 指定秒数，`--node` 选中片段。 |
| `vscode`、`vscode-light`、`vscode-dark` | `editor`、`terminal`、`debug`、`problems` | VS Code 默认深色，带活动栏、资源管理器、文件标签和状态栏。 |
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
| `pycharm` | `editor`、`terminal`、`run`、`debug`、`interpreter` | 项目树、运行工具栏、调试变量和解释器配置。Run 识别回溯和退出码。 |
| `devcpp` | `editor`、`run`、`build` | C/C++ 项目管理器、运行窗口、编译信息和错误定位。 |
| `keil` | `editor`、`build`、`debug`、`registers`、`watch`、`memory` | µVision 工程树、编译工具栏、调试窗口和独立数据窗格。 |
| `python-idle` | `editor`、`terminal`、`shell`、`run` | 独立编辑器、交互式 Shell、运行和重启记录。 |
| `cmd`、`powershell` | `terminal`、`console`、`windows-terminal`，PowerShell 另有 `ise` | 传统控制台、Windows Terminal 标签和分屏，ISE 可同时显示脚本和输出。 |
| `ubuntu` | `terminal`、`desktop`、`files`、`settings` | Ubuntu 22.04 桌面、GNOME Terminal、文件管理器和设置。 |
| `mysql` | `terminal`、`connection`、`client` | 命令行会话、连接配置或 MySQL Workbench 查询工作区。 |
| `navicat`、`navicat-dark` | `editor`、`result`、`structure`、`messages`、`query`、`terminal` | `query` 画查询界面，`terminal` 画命令列。结果、表结构和消息也能单独出图。 |
| `xshell` | `terminal` | Windows 会话区，支持 xterm.js 光标重放。 |
| `vmware`、`vm` | `console`、`summary`、`settings` | VMware Workstation 默认显示客户机控制台，也可单独显示虚拟机摘要或硬件设置。 |
| `access`、`msaccess` | `explorer`、`datasheet`、`designer`、`relationships`、`query`、`form`、`report` | [Microsoft Access 2019](#microsoft-access-2019)，默认中文数据表。 |
| `ssms`、`sqlserver`、`ssms18`、`ssms19` | `connect`、`explorer`、`database`、`designer`、`query`、`result`、`messages`、`data`、`diagram`、`plan`、`security`、`backup`、`restore` | [SQL Server Management Studio](#sql-server-management-studio)，默认中文 19 查询窗口。 |
| `windows-client`、`windows`、`win10`、`win11` | `desktop`、`login`、`domain`、`explorer`、`ipv4`、`sharing`、`terminal`、`browser`、`control`、`settings`、`devices`、`disks`、`services`、`registry`、`events`、`policy`、`tasks` | [Windows 10 和 11](#windows-10-和-11) 客户端。默认中文 Windows 11 桌面。 |
| `windows-server`、`server`、`winserver` | `dashboard`、`roles`、`dns`、`dhcp`、`iis`、`ad`、`gpo`、`ipv4`、`sharing` | Windows Server 2019 管理工具。配置快照用 JSON，事件列表可直接读 CSV 或 TSV。 |
| `packet-tracer`、`pt`、`cisco` | `topology`、`desktop`、`config`、`terminal`、`console`、`browser`、`setup` | 从规划 JSON 或 `.pkt` 绘制逻辑拓扑、IP 配置和 WRT300N 设置。也可显示 PC 桌面、命令提示符、网页和 IOS CLI。 |
| `ensp` | `topology`、`config`、`terminal`、`console`、`client` | 从华为 eNSP 工程或规划绘制拓扑和终端配置。另可显示 PC 命令行、设备 VRP 日志和 HTTP 客户端。 |
| `wireshark` | `packets`、`list`、`details`、`bytes` | 默认显示三窗格，也可以单独渲染数据包列表、协议树或字节区。 |
| `hadoop` | `namenode`、`datanodes`、`datanode`、`yarn` | 默认 NameNode 概览。节点列表含用量直方图，单节点显示块池和磁盘卷，YARN 显示集群资源及应用。 |
| `spark` | `jobs`、`job`、`stages`、`stage`、`executors`、`sql` | 默认 Jobs。按 ID 选择作业、阶段或 SQL 查询，复用同一份应用快照。 |

文档和窗口共用视图名时，`--app` 优先显示 `workspace`。例如 Navicat 和 IDEA 的 `--view editor` 默认带工作区，`--frame session` 精简外围控件，`--frame none` 只显示 SQL 或源码。各软件共用的视图见[选图表](cli.md#选择窗口内容和输出)。要从 Navicat 编辑区切到命令列，指定 `--view terminal`。

`--grid`、`--structure`、`--layout`、`--messages` 和 `--sql-file` 沿用原规则。普通 `--layout query-result` 中的 `--view` 选择下半区，可用 `result`、`messages`、`structure`。用 `--app navicat --grid` 可直接生成结果表格。

窗口由离线 Chromium 排版。`--width` 上限 8192 CSS 像素。字号 6–96，额外行距 0–96。缩放后单边最多 16384 像素，整图最多 6400 万像素。支持 `--font` 指定本机字体、`--tab-size`、`--scale` 和 `--dpi`。窗口自行换行，省略 `--max-columns` 和 `--split-lines`。SSMS 查询、IDLE 编辑器及带源码的 IDLE 运行窗口可用 `--line-numbers`。`--lexer` 只指定源码语言。

最小宽度按窗口区分。剪映为 960。SSMS 的 `explorer` 为 300，`connect` 为 400，其余视图为 640。Access 和 Navicat 查询为 640，Packet Tracer、eNSP、Hadoop、Spark、VMware、Wireshark、IDEA 和 Eclipse 编辑与运行窗口及中文创作界面为 480，Jupyter 为 360。Windows 客户端和 Server 的 `ipv4`、`sharing` 以及客户端的 `domain` 为 400，客户端 `desktop`、`login` 为 640，其余系统管理视图为 480。开发工具和终端见下节，其余窗口为 240。

### 开发工具与终端窗口

对同名的 `editor`、`terminal`、`run` 和 `build` 视图，纯内容图显式用 `--frame none`。例如 `snip render run.log --app pycharm --view run --frame none -o run.png` 只画运行日志。`problems`、`interpreter`、`ise` 和 `connection` 等独立视图可直接指定。项目路径、解释器、连接地址和调试值只作展示。

**源码、日志和调试**

```sh
snip render --app vscode-light --view problems --tabs src/main.py,tests/main.py \
  --editor-text 'print(total)' --text 'src/main.py:1:7: error: 未定义 total' --output problems.png
snip render --app pycharm --view interpreter --project Lab \
  --interpreter 'Python 3.12 (Lab)' --text 'pytest 8.3.2 8.3.3' --output packages.png
snip render --app keil --view memory --text '0x20000000: 41 42 00 FF' --output memory.png
```

- VS Code、PyCharm、Dev-C++ 和 Keil 的 `--tabs` 接受逗号分隔的项目相对路径。`--active-tab` 从 1 开始。用可重复的 `--project-tree` 补充其他文件和目录。`--input` 或 `--text` 给编辑器提供源码。要同屏展示输出，将源码移到 `--editor-input` 或 `--editor-text`，主输入放日志。
- VS Code `problems`、Dev-C++ 和 Keil `build` 可识别 `main.c:8:3: error: ...` 和 `main.c(8,3): warning: ...`。只自动定位到当前文件的有效行。同名文件建议在标签和日志中写出项目相对路径。显式 `--current-line` 优先。
- `debug` 可直接用源码，配合 `--breakpoints 6,8` 和可重复的 `--variable count=4`。PyCharm 的 `--interpreter` 显示解释器名称或路径。`interpreter` 每行填一个包名，可附已装版本和最新版本，用空白分隔。
- Keil 调试可重复传入 `--register R0=42` 和 `--memory '20000000: 41 42 00'`。地址按 32 位十六进制解析，每行最多显示 16 字节。独立的 `registers`、`watch`、`memory` 可直接在主输入中逐行填写寄存器、变量或内存。
- Python IDLE 的 `shell` 保留交互提示符。`run` 用 `--run-name main.py` 补充重启记录，已有 `RESTART:` 时保留原文。给 `--editor-input` 可在运行记录上方显示源码。

**系统终端和桌面**

```sh
snip render --app cmd --view windows-terminal --tabs 'CMD,Build' \
  --text 'C:\Lab> dir' --right-text 'Build succeeded' --split 60 --focus right --output panes.png
snip render --app ubuntu --view files --panel list \
  --text '{"files":["main.py","report.csv"]}' --node main.py --output files.png
```

CMD 和 PowerShell 用 `console` 显示传统控制台，用 `windows-terminal` 显示标签窗口。`terminal` 默认选择 `workspace` 标签窗口，`--frame session` 选择传统控制台，`--frame none` 只保留日志。分屏时 `--right-input` 提供第二份日志，`--split` 指定左侧宽度占比，范围 20–80。PowerShell `ise` 用 `--editor-input` 指定 `.ps1`，主输入提供控制台输出。

Ubuntu `terminal` 的 `session` 保留标签，`workspace` 包含 GNOME 桌面。`files` 的 `--panel` 可选 `icons` 或 `list`，`settings` 可选 `about` 或 `network`。这两个窗口默认单独显示，加 `--frame workspace` 可置于桌面上。省略输入时使用示例配置，硬件和网络字段来自场景数据。

**MySQL 客户端**

```sh
snip render --app mysql --view connection --connection Local \
  --text '{"host":"127.0.0.1","port":3306,"user":"reader"}' --output connection.png
snip render --app mysql --view terminal --frame workspace \
  --panel continuation --text 'mysql> SELECT id, name' --output continuation.png
```

`connection` 可选 `--panel parameters|ssl|advanced|error`。`client` 展示 Workbench，主输入可用 SQL 原文，另传一份 `--result` 导出表，`--select-cell 2,3` 标出单元格。也可用 JSON 提供 `sql`、`message`、`time`、`duration`。命令行 `terminal` 接受会话原文、含 `transcript` 和 `state` 的 JSON 或 `--mysql-table` 导出表。可用 `--panel` 指定 `ready`、`continuation`、`error`、`disconnected` 或 `password`。只传入已脱敏数据，渲染器不会连接数据库。

最小宽度为 PyCharm 和 Keil 560、VS Code 540、Dev-C++ 520、Ubuntu 480、PowerShell ISE 400、MySQL `client` 640、`connection` 540、`terminal` 320，IDLE 和其他系统终端 240。

### 局部截图和标注

普通文档与软件窗口都能按区域裁切和标注。文档中的 `workspace` 表示整页，`text` 是正文，`grid` 是表格，`messages` 是执行消息。SQL 组合图用 `query` 选择上半区，按下半区内容选择 `grid` 或 `messages`。`line-N` 以折行后的当前页为准，从 1 开始，组合图中指上方查询。若按页输出，指定的行须在每一页上可见。

```sh
snip render --input run.log --annotations '[{"target":"line-2","label":"耗时"}]' --output log.png
snip render --input query.sql --layout query-result --result result.csv --region grid --output grid.png
```

先用 `snip regions vm` 查看可用名称。`--view` 选择构图，`--frame` 选择要显示的外围控件，`--region` 从排版完成的图里截取一个可见区域。区域名与标注目标都按软件登记。下例保留摘要，箭头指向启动按钮，红框圈出设备列表。

```sh
snip render --app vm --view summary --vm-name Linux \
  --ui-version 17 --locale zh-CN --ui-scale 1.25 --region summary \
  --annotations '[{"target":"start-button","type":"arrow","label":"启动虚拟机"},{"target":"devices"}]' \
  --output summary.png
```

- `--region` 省略时保留整个工作区。`--annotations` 接收最多 64 项的 JSON 数组。每项必填 `target`，可选 `type` 为 `box`（默认）或 `arrow`，`color` 为 `#RRGGBB`（默认 `#e60012`），`label` 最多 80 个可打印字符。标签用于短说明，密集标注可能重叠。
- 只接受预设的名称。控件被隐藏、控件在截取范围以外、标签放不下都会报错。双屏 Xshell 可用 `--region right` 和目标 `right-terminal`。选中日志文字仍用 `--box` 或 `--right-box`。Wireshark 可用 `--region details` 和目标 `selected-field`。
- `--ui-scale` 范围为 0.5 到 3。按 `round(width / ui_scale)` 排版，结果要达到该模板最小宽度。整窗导出宽度仍由 `--width` 和 `--scale` 决定，局部截图按实际区域缩小。`--dpi` 仅写入 PNG 元数据。
- `--ui-version` 用于核对模板外观。Access 和 Windows Server 接受 `2019`，SSMS 接受 `18` 和 `19`，Windows 客户端接受 `10` 和 `11`。Packet Tracer、eNSP、Hadoop、Spark、VMware、Xshell、Jupyter 分别接受 `8.2.0`、`1.3.00.200T`、`3.4.2`、`3.5.7`、`17`、`5`、`7`。Dev-C++ 和 Keil 接受 `5`，Ubuntu 为 `22.04`，MySQL 为 `8.0`。可用 `snip info mysql` 查询各模板支持的版本和语言。CMD、PowerShell、Ubuntu、MySQL、Access、SSMS、Windows 客户端、Windows Server、Packet Tracer、eNSP 和 Wireshark 可切换 `zh-CN` 和 `en-US`。语言选项仅作用于界面控件。
- 批量清单仍写 `"version": 2`。单项里用 `"ui_version": "17"`、`"ui_scale": 1.25`、`"region": "summary"` 等，`annotations` 直接传数组。切换软件会清除继承的版本、语言、区域和标注。普通文档省略 `ui_version`、`ui_scale` 和 `locale`。

### Microsoft Access 2019

只有一张表时，用 `--app access --input 学生.csv` 直接画数据表。支持带表头的 CSV、TSV、JSON 对象数组或含 `columns`、`rows` 的 JSON。`--node 学生` 命名表，`--select-cell 2,3` 选中第 2 条记录的第 3 列。`--region grid` 只截可见列、记录和总计，排除新建行和空白网格。长表按选中单元格调整可见范围。表格最多 255 列、2000 行、50000 个数据单元格。

有原生数据库时，用 `--input 教学管理.accdb` 或 `--input 教学管理.mdb`。需在 PATH 中安装 MDB Tools 的 `mdb-schema`、`mdb-export` 和 `mdb-queries`，macOS 可用 `brew install mdbtools`。限本地、未加密、64 MiB 以内且工具可读的库。先用 `--view explorer` 看对象名，再用 `--node` 指定表或保存的查询。可读本地表、字段类型、主键、关系和工具能导出的查询文本。二进制内容省略。原生库的窗体与报表按所选表重绘，不提取原有控件位置或 VBA。需要指定控件、分组和子窗体时使用 JSON。

多张图可用 `--catalog-file` 共用一份 JSON 或原生库，另用 `--text` 传本次显示选项。原生库只需在 `--input` 和 `--catalog-file` 中指定一次。下面的 `school.json` 可独立试用，无需安装 MDB Tools。

```json
{
  "database": "教学管理.accdb",
  "tables": [
    {"name":"学生", "fields":[{"name":"学号","type":"AutoNumber","key":true},"姓名","班级"],
     "rows":[[1001,"林知远","一班"],[1002,"张一帆","二班"]]},
    {"name":"成绩", "fields":[{"name":"学生编号","type":"Number"},"课程",{"name":"分数","type":"Number"}],
     "rows":[[1001,"数据库",92.5],[1002,"数据库",88]]}
  ],
  "relations": [{"from":"学生","field":"学号","to":"成绩","foreign":"学生编号","integrity":true}],
  "queries": [{"name":"高分", "tables":["成绩"],
    "columns":[{"table":"成绩","field":"学生编号"},{"table":"成绩","field":"分数","criteria":">=90"}],
    "sql":"SELECT 学生编号, 分数 FROM 成绩 WHERE 分数 >= 90;",
    "result":{"columns":["学生编号","分数"],"rows":[[1001,92.5]]}}],
  "forms": [{"name":"学生档案","source":"学生","control":"姓名",
    "subform":{"title":"成绩","master":"学号","child":"学生编号",
      "columns":["学生编号","课程","分数"],"rows":[[1001,"数据库",92.5],[1002,"数据库",88]]}}],
  "reports": [{"name":"学生名册","source":"学生","group":"班级"}]
}
```

```sh
snip render --app access --catalog-file school.json --node 学生 --select-cell 2,2 --output students.png
snip render --app access --catalog-file school.json --view designer --node 成绩 --text '{"field":"分数"}' --output design.png
snip render --app access --catalog-file school.json --view relationships --panel edit --region relation --output link.png
snip render --app access --catalog-file school.json --view query --node 高分 --region qbe --output query.png
snip render --app access --catalog-file school.json --view query --node 高分 --panel result --output result.png
snip render --app access --catalog-file school.json --view form --node 学生档案 --record 2 --output form.png
snip render --app access --catalog-file school.json --view report --node 学生名册 --region page --output page.png
```

| `--view` | `--panel` 与输入要点 |
|---|---|
| `explorer` | 按表、查询、窗体、报表列出对象。`--region navigation` 截导航窗格。 |
| `datasheet` | 默认视图。`sort`、`descending` 和 `filtered` 标记已排序或筛选的状态，保留输入行序。`totals` 给每列一段文字。 |
| `designer` | `general` 和 `lookup` 显示字段常规或查阅属性。`fields` 可写名称或对象。用 `key` 标明各主键列，`size`、`validationRule`、`validationText`、`displayControl`、`lookupType`、`lookupSource` 均为字符串。 |
| `relationships` | `diagram` 画关系图。可给表指定 `x`、`y`。`edit` 通过 `{"relation":2}` 选第二条关系。`integrity`、`cascadeUpdate`、`cascadeDelete`、`oneToOne` 为布尔值。 |
| `query` | `design` 从 `tables` 和 `columns` 绘制设计网格。列可写 `total`、`sort`、`criteria`、`or` 和布尔值 `show`。`parameter` 展示 `parameter.prompt` 和 `parameter.value`。`sql` 接收 `sql` 或 `.sql` 文件，可用 `--highlight-lines 2-4`。`result` 展示保存的 `result` 或单个 `--result` 文件。 |
| `form` | `view`、`design`、`layout` 分别为窗体、设计、布局视图。`source` 指表或已有结果的查询。`control` 选中字段。`--record` 从 1 开始，子窗体按 `master` 和 `child` 的相同值联动。 |
| `report` | `preview`、`design`、`layout` 分别为打印预览、设计、布局视图。`group` 按字段分组，`footer` 和 `date` 指定页脚和日期。多页时按页给出记录，`page` 和 `pages` 仅显示页码和总页数。 |

查询设计条件、SQL 文本和结果分别取自输入。渲染器不运行 SQL、宏或外部连接。`--tabs 学生,成绩` 指定文档顺序，`--active-tab` 从 1 开始，并须与 `--node` 指向同一文档。`--frame session` 精简外围控件，`--frame none` 仅留主体。用 `snip regions access` 查看所有可裁切和可标注区域。

### SQL Server Management Studio

`--app ssms` 和 `sqlserver` 默认显示 SSMS 19 中文查询窗口。`ssms18`、`ssms19` 固定界面版本，`--locale en-US` 切换英文标签。`serverVersion` 是对象树里显示的数据库引擎版本。窗口离线排版，连接名、数据库文件和备份路径都只作文字显示。密码框留空。报告中的执行结果、耗时、错误和计划请用实际导出数据。

#### 一份目录供多张图使用

下面的 `gradebook.json` 含两张表和一个外键。`relations` 从引用列指向被引用列。`--catalog-file` 读这个目录，`--input` 或 `--text` 中的 JSON 可替换同名顶层字段。`--connection` 和 `--database` 可再覆盖连接与库名。批量清单 V2 中字段写成 `catalog_file`，路径相对清单。SQL、结果、消息、耗时和计划放在当前项的输入中。

```json
{
  "connection": "LAB-DB01\\SQLEXPRESS", "login": "SCHOOL\\zhou", "database": "GradeBook",
  "tables": [
    {"name":"dbo.Student", "columns":[
      {"name":"StudentID", "type":"int", "primary":true, "identity":true, "seed":1001},
      {"name":"StudentName", "type":"nvarchar(20)"}
    ]},
    {"name":"dbo.Grade", "columns":[
      {"name":"StudentID", "type":"int"},
      {"name":"Score", "type":"decimal(5, 2)", "nullable":true, "description":"百分制成绩"}
    ]}
  ],
  "relations":[{"from":"dbo.Grade", "column":"StudentID", "to":"dbo.Student", "reference":"StudentID"}]
}
```

在技能目录可用以下命令生成对象树、标识列、关系图、查询结果、消息和执行计划。后三条使用内联演示数据。

```sh
snip render --app ssms --catalog-file gradebook.json --view explorer --node dbo.Grade.StudentID --output tree.png
snip render --app ssms --catalog-file gradebook.json --view designer --node dbo.Student --region properties --output identity.png
snip render --app ssms --catalog-file gradebook.json --view diagram --node dbo.Grade --output diagram.png
snip render --app ssms --catalog-file gradebook.json --text '{"sql":"SELECT StudentID, Score\nFROM dbo.Grade", "results":[{"columns":["StudentID","Score"],"rows":[[1001,92.00],[1002,null]]}]}' --line-numbers --highlight-lines 1-2 --select-cell 1,2 --output query.png
snip render --app ssms --view messages --text '(2 行受影响)' --frame none --output messages.png
snip render --app ssms18 --locale en-US --view plan --text '{"sql":"SELECT * FROM dbo.Student", "root":{"id":0,"operator":"Clustered Index Scan","object":"[Student].[PK_Student]","cost":100}}' --node 0 --output plan.png
```

#### 查询、数据与消息

- `query` 默认按 T-SQL 高亮。`--input query.sql` 保留全文，`--sql-file query.sql` 按独占行 `GO` 分图，`GO 3` 只出一张。分号、字符串、方括号标识符和注释内的 `GO` 不拆分批次。分批时每个批次至多配一份结果，给出结果时数量必须与批次数一致。
- 在 SSMS 的 `query` 视图中，`--sql-file` 可配合 `--plain-text` 或 `--decode-escapes`。V2 清单使用同名下划线字段。单独绘制 `result` 和 `data` 时，`.csv` 与 `.tsv` 按文件格式读取，首列表头为 `[学号]` 也会保留方括号。
- `--tabs create.sql,query.sql --active-tab 2` 指定标签。`--current-line 5` 定位当前行，`--highlight-lines 2-6` 或 `--highlight-lines 5` 显示选区。只有 `--view query` 接受这些行号参数。
- 查询下方可重复传 `--result grades.csv --result summary.tsv` 纵向排列多个结果。`--active-result 2 --select-cell 1,3` 选第二个结果集第一行第三列。标签、行、列、结果集均从 1 起算。`--view result --input grades.csv` 单独显示表格。CSV 和 TSV 的 `NULL`、`\N` 为空值，JSON 用 `null` 表示空值，用 `"NULL"` 保留文字。每张图最多 32 个结果集，每个结果集最多 512 列、5000 行、10 万个单元格。
- `--panel messages --result messages.txt` 把已保存的消息放在查询下方。`--view messages --input messages.txt` 单独显示消息。内联场景用 `sql`、`results`、`messages`、`elapsed`，指定 `--panel editor` 可只保留编辑区。导出结果文件与内联 `results` 二选一。
- `data` 接受一份表格。`--panel edit` 模拟“编辑前 200 行”，`--panel select` 模拟“选择前 1000 行”。后者按表名与导出列名排出 `SELECT TOP (1000)`，可用 JSON 的 `sql` 覆盖。两种界面都只展示给定的记录。

#### 库表、图形和管理窗口

| 视图 | 目录字段与选择方法 |
| --- | --- |
| `connect` | `auth` 选 `windows` 或 `sql`，可设 `login`、`encrypt` 和 `trust`。 |
| `explorer` | `databases`、`views`、`procedures`、`functions`、`users`、`logins` 为名称数组。每张表可带 `triggers`。用 `--node` 选择对象或完整列名，`expanded` 为展开项。 |
| `database` | `--panel general` 读取 `owner` 和 `files`，每项含 `name`、`kind`（`data` 或 `log`）、`filegroup`、`size`（MB）、`growth`、`path`、`filename`。`options` 读取 `collation` 和 `recovery`（`full`、`simple`、`bulk`）。 |
| `designer` | `--node dbo.Student` 选择表，`column` 选择列。`primary`、`nullable`、`identity` 为布尔值，`seed` 和 `increment` 默认 1。`default` 和 `description` 为文字。 |
| `diagram` | 读取 1 至 40 张带列的表和 `relations`。可在各表中同时给出 `x`、`y`，省略时自动排版。`--node` 选择表。 |
| `plan` | `--input lookup.sqlplan --query-id 1 --node 0` 读取本地 ShowPlan XML。语句从 1 起算，算子按原 ID 选择，允许 0。JSON 的 `root` 包含 `operator` 和可选的 `id`、`logical`、`object`、`cost`（百分比）、`rows`、`details`、`children`。最多 256 个节点、32 层。 |
| `security` | `--panel login`、`user`、`roles`、`membership`、`permissions` 切换页面。`security` 中的 `roles` 为服务器角色，`membership` 为数据库角色。`object` 指定对象，`permissions` 每项用 `name`、`grant`、`withGrant`、`deny`。 |
| `backup`、`restore` | 共用 `backup` 对象。`kind` 选 `full`、`differential` 或 `log`，还可设 `name`、`path`、`copyOnly`、`source`、`destination`。`sets` 每项可设 `name`、`kind`、`server`、`database`、`size`、`start`、`finish` 和 `selected`。 |

工作区用 `--frame workspace`，减去外围控件用 `session`，只看主体用 `none`。`--region results` 截整个结果区，`grid` 只截活动表格，`cell` 截选中单元格。其他常用区域有 `selection`、`object`、`properties`、`error`、`operator`、`permissions`、`sets`。用 `snip regions ssms` 查全表。区域须在当前页面可见。

### Windows 10 和 11

`--app win10` 和 `--app win11` 固定系统外观。`windows` 和 `windows-client` 默认选 11，也可加 `--ui-version 10`。`--locale en-US` 切换控件文字。桌面和登录页可以省略输入。其他视图读取本地 JSON、导出的事件或终端日志。页面中的文件名、域名、路径、命令和 URL 只作显示。登录框留空，无需提供密码。

下面几张图可共用一份 `client.json`。例如，先用 `domain` 显示计算机加入的域，再用 `ipv4` 核对地址，用 `explorer` 展示映射盘。

```json
{
  "computer": "PC-101", "member": true, "domain": "school.example", "user": "周老师",
  "adapters": [{"name": "以太网", "automatic": true, "dnsAuto": true,
    "ip": "10.20.30.100", "mask": "255.255.255.0", "gateway": "10.20.30.1",
    "dns": "10.20.30.10", "dhcp": "10.20.30.10", "mac": "02-00-00-30-10-01"}],
  "mapping": {"letter": "Z:", "path": "\\\\LAB-DC01\\课程资料", "reconnect": true},
  "browser": {"url": "https://www.school.example/", "title": "校园信息门户",
    "heading": "301 机房开放安排", "body": "周一至周五 08:00 至 21:00 开放。"}
}
```

```sh
snip render --app win11 --view domain --panel join --input client.json --output join.png
snip render --app win11 --view ipv4 --input client.json --node 以太网 --region details --output details.png
snip render --app win10 --view explorer --panel map --input client.json --output map.png
snip render --app win11 --view browser --input client.json --output portal.png
snip render --app windows --ui-version 10 --view terminal --command hostname --text PC-101 --output host.png
snip render --app win11 --view tasks --panel performance --region cpu --text '{"stats":{"history":[4,7,32,15,9,6,8,12]}}' --output cpu.png
```

`--view` 选工具，`--panel` 选子页，每行首项为默认页。`--node` 按原文精确选中一条记录，同名多条时先在输入中筛选。要看全部可截取的区域，用 `snip regions win11`。常用区域包括 `start`、`files`、`selected`、`ip`、`permissions`、`service`、`message`、`cpu` 和 `page`。

| 视图 | 子页 | 输入内容与选择方法 |
|---|---|---|
| `desktop` | `desktop`、`start` | `shortcuts` 和 `pinned` 各为一组 `{name, kind}`，图标如 `pc`、`bin`、`edge`、`folder`、`network`。`time` 和 `date` 按原文显示。 |
| `login` | 登录屏幕 | `user` 显示账户，`domain` 显示登录域。桌面和登录屏幕按第一块网卡名区分有线和 Wi-Fi。 |
| `domain` | `name`、`join`、`welcome` | `computer`、`description`、`workgroup`、`domain`、`member`。已加域或显示欢迎消息时需给出域名。 |
| `explorer` | `files`、`pc`、`map` | `path` 和 `files` 列出名称、类型、大小与修改时间，按 `name` 选择。`drives` 使用 `name`、`letter`、`size`、`free` 和可选网络 `path`，按 `Z:` 等盘符选择。映射框用 `mapping`。 |
| `ipv4` | `details`、`connections`、`status`、`properties` | `adapters` 按 `name` 选择。详情可加 `suffix`、`obtained`、`expires`、`ipv6`、`ipv6Gateway`。状态页可加 `speed`、`duration`、`sent`、`received`。自动获取时属性页禁用地址框，租约地址在详情页显示。 |
| `sharing` | `sharing`、`security` | `folder` 沿用下节服务器示例的共享名、路径和权限。安全页按 `principals` 中的 `name` 选账户，`unc` 可直接指定共享路径。 |
| `terminal` | `cmd`、`powershell` | 输入原始会话文本，`--rows` 保留末屏 1–512 行，`--box` 标注。只有缺少命令行时才加 `--command`。若同时使用 `--shell`，须与子页匹配。 |
| `browser` | Edge | `browser` 可写 `url`、`title`、`brand`、`links`（文字数组）、`heading`、`body`。也可保留 `url`、`title`，用顶层 `screen` 嵌入本地 PNG/JPEG，图片路径相对 `.json` 输入文件。网页内容按纯文字处理。 |
| `control` | `category`、`icons` | 控制面板不需要快照，按中英文项目名选中。 |
| `settings` | `about`、`network` | 关于页用 `system` 中的 `processor`、`ram`、`architecture`、`edition`、`release`、`build`、`installed`、`deviceId`、`productId`。网络页按网卡名选择。 |
| `devices` | `tree`、`properties` | `devices` 中每项含 `category`、`name`，可给 `manufacturer`、`location`、`description` 和 `status`（`ok`、`warning`、`disabled`）。按设备名选择。 |
| `disks` | 磁盘管理 | `disks` 每项含 `number`、`size`、`style`（`GPT` 或 `MBR`）、`online`、`partitions`。分区使用 `letter`、`name`、`fs`、`status`、`size`、`free` 和 `kind`（`primary`、`efi`、`recovery`、`unallocated`）。按盘符联动列表和分区图。容量均用 GB 数值。 |
| `services` | `extended`、`standard` | `services` 按 `name` 选择，支持 `description`、`account`、`state`（`running`、`stopped`、`paused`）和 `startup`（`auto`、`manual`、`disabled`、`delayed`）。 |
| `registry` | 注册表编辑器 | `key` 为完整路径，`values` 为 `{name, type, data}` 数组。数值的十六进制和十进制表示均写在 `data` 字符串里，按值名选择。 |
| `events` | 事件查看器 | 直接读取导出的 CSV、TSV、JSON 数组，必需 `TimeCreated`、`Id`、`ProviderName` 或对应中文列。也可在快照中写 `events`，每项为字符串字段 `time`、`id`、`source`、`log`、`level`、`machine`、`message`、`category`。默认显示首条详情，也可按唯一事件 ID 选择。 |
| `policy` | 本地组策略编辑器 | `policyPath` 为树路径，`policies` 按 `name` 选择，`state` 可为 `enabled`、`disabled` 或 `unset`，可附 `description` 和 `comment`。 |
| `tasks` | `processes`、`performance`、`startup` | `processes` 按名称选择，含 `kind`（`app`、`background`、`system`）、`cpu`（%）、`memory`（MB）、`disk`（MB/s）和 `network`（Mbps）。`stats` 接收整机百分比和最多 60 个按时间排列的 CPU 每秒采样 `history`。`startup` 每项含 `name`、`publisher`、`enabled`、`impact`。 |

每组列表最多 500 项。CPU 历史从左向右按时间显示，最新值靠右。缺少的读数留空。切换外观不会更改快照里的系统版本、文件或账户。制作实测记录时请使用同一台机器的实际配置和导出结果。

### Windows Server 2019

`--app server` 默认显示中文服务器管理器。用 `--view` 选管理工具，`--panel` 选子页，`--node` 按原文精确选中一项。英文界面加 `--locale en-US`。这些命令只读取本地文件，生成静态示意图。服务器名称、路径和域名只用于显示。

```sh
snip render --app server --view roles --text '{"server":"LAB-DC01","roles":["file"],"install":["ad","dns"]}' --node dns --output roles.png
snip render --app server --view dns --input school.json --node www --region result --output zone.png
snip render --app server --view dhcp --input school.json --panel options --node 006 --output dns-option.png
snip render --app server --view iis --input school.json --panel bindings --node 'School Portal' --region bindings --output ports.png
snip render --app server --panel events --input events.csv --output events.png
```

| `--view` | 子页（第一项为默认） | 输入字段和选中方式 |
|---|---|---|
| `dashboard` | `overview`、`events` | 仪表板读 `roles` 和 `cards`。事件页单独读日志列表，显示首条消息。 |
| `roles` | 添加角色和功能向导 | `roles` 是已安装项，`install` 是本次勾选项，二者不可重复。用 `--node dns` 聚焦 DNS 的说明。 |
| `dns` | `forward`、`reverse` | 分别读 `dns`、`reverse` 的 `zone` 和 `records`。按记录 `name` 选中。正向区域名默认取 `domain`，反向区域名需明确给出。 |
| `dhcp` | `leases`、`pool`、`options` | `dhcp.scope` 定义作用域。按 `leases[].ip`、地址池或排除范围 `exclusions` 的 `start`、`options[].code` 选中。选项码用字符串保留前导零。 |
| `ad` | Active Directory 用户和计算机 | `directory.ou` 是当前组织单位，`ous` 为树上显示的名称。按 `objects[].name` 选中用户、组、计算机或组织单位。 |
| `gpo` | 组策略管理 | 按 `directory.policies[].name` 选中链接。`order` 是从 1 开始的唯一顺序，`enabled` 和 `enforced` 分别表示已启用和强制。 |
| `iis` | `sites`、`home`、`bindings`、`documents` | 按 `sites[].name` 选择站点。详情页默认取第一站点，分别显示功能视图、绑定、默认文档。 |
| `ipv4` | `properties`、`connections` | 按 `adapters[].name` 选网卡。`automatic` 和 `dnsAuto` 分别控制 IP、DNS 是否自动获取。自动获取时对应输入框留空并禁用。 |
| `sharing` | `sharing`、`security` | `folder` 提供路径和共享名。安全页按 `principals[].name` 选择账户，显示 `allow`、`deny` 和 `inherited`。 |

同一份 JSON 可以供多张图使用，只需填写用到的部分。下面的 `school.json` 可用于上面的 DNS、DHCP 和 IIS 命令。

```json
{
  "server": "LAB-DC01", "domain": "school.example", "ip": "10.20.30.10",
  "roles": ["ad", "dns", "dhcp", "iis", "file", "gpmc"],
  "cards": [{"key": "local", "count": 1, "services": 2}],
  "dns": {"records": [{"name": "www", "type": "A", "data": "10.20.30.10"}]},
  "dhcp": {
    "scope": {"name": "Lab-301", "start": "10.20.30.100", "end": "10.20.30.199", "mask": "255.255.255.0"},
    "options": [{"code": "006", "name": "DNS 服务器", "value": "10.20.30.10"}]
  },
  "directory": {"ou": "计算机教室", "objects": [{"name": "实验课学生", "kind": "group"}],
                "policies": [{"name": "映射课程资料盘", "order": 1}]},
  "sites": [{"name": "School Portal", "id": 2, "state": "started", "path": "D:\\Sites\\Portal",
             "bindings": [{"protocol": "https", "ip": "*", "port": 443, "host": "www.school.example"}],
             "documents": [{"name": "index.html", "inherited": false}]}],
  "adapters": [{"name": "以太网", "ip": "10.20.30.10", "mask": "255.255.255.0", "gateway": "10.20.30.1", "dns": "10.20.30.10"}],
  "folder": {"path": "D:\\课程资料", "share": "课程资料", "shared": true,
             "principals": [{"name": "实验课学生", "kind": "group", "allow": ["readExecute", "list", "read"]}]}
}
```

仪表板卡片 `key` 可用 `local`、`all` 或已安装的 `ad`、`dns`、`dhcp`、`iis`、`file`。`gpmc` 属于功能，没有独立卡片。`events`、`services`、`performance` 和 `bpa` 是告警计数。文件夹权限可填 `full`、`modify`、`readExecute`、`list`、`read`、`write`、`special`，按输入逐项打勾，不推算有效权限。

`--panel events` 接受 1 至 500 条 CSV、TSV 记录或 JSON 对象数组。必需列为 `TimeCreated`、`Id`、`ProviderName`，也识别事件查看器的“日期和时间”“事件 ID”“来源”。可附 `LogName`、`LevelDisplayName`、`MachineName`、`Message`。保留导出顺序、消息换行和字面值 `NULL`、`\N`。需要展示某条详情时将该条放到首行。缺少消息时仅显示列表。

用 `snip regions server` 查询可截取的区域。例如 `--region selected` 单独截取 MMC 选中行，`--region permissions` 只保留权限表。批量使用版本 2，切换视图时会清除继承的 `panel` 和 `node`，切换子页或替换输入时会清除继承的 `node`。

### Cisco Packet Tracer

`--app pt`、`--app packet-tracer` 和 `--app cisco` 指向同一个 Windows 模板。默认英文，中文用 `--locale zh-CN`。模板按 8.2.0 外观绘制，输入文件的版本不会切换外观。渲染器只生成 PNG，不启动 PT、运行命令、打开网址或执行连通性测试。

```sh
snip render --app pt --input lab.pkt --show-ports --output logical.png
snip render --app pt --input plan.json --frame none --node SW0 --output canvas.png
snip render --app pt --view desktop --output desktop.png
snip render --app pt --view config --input lab.pkt --node PC0 --region ipv4 --output ipv4.png
snip render --app pt --view terminal --input pc.txt --rows 20 --box 'Ping statistics..loss' --output pc.png
snip render --app pt --view console --input ios.txt --output cli.png
snip render --app pt --view browser --input page.json --output web.png
snip render --app pt --view setup --input plan.json --node WRT0 --output router.png
```

`topology`、`config` 和 `setup` 共用工程数据。带坐标的 JSON 只需 GUI 依赖。读取本地 `.pkt`（最多 64 MiB）、展开 `design` 或为 `schema: 1` 规划补坐标时，当前 Python 需能导入 `pkt_compose` 及其依赖。也可在 `~/.config/opencode/skills/packet-compose/scripts` 安装配套技能并为当前 Python 安装它的依赖。可先用 `pkt-compose import` 导出 JSON。活动文件 `.pka` 请先在配套工具中确认作答网络，再提供相应的工程或显示数据。

下面的 JSON 可直接绘制拓扑，也可用 `--view config --node PC0` 查看同一台 PC 的地址。

```json
{
  "devices": [
    {"id": "SW0", "model": "2960-24TT", "x": 120, "y": 80},
    {"id": "PC0", "model": "PC-PT", "x": 410, "y": 160, "ip": "192.168.10.10/24", "gateway": "192.168.10.1"}
  ],
  "links": [{"a": "SW0:FastEthernet0/1", "b": "PC0:FastEthernet0", "type": "straight", "a_status": "pending", "b_status": "up"}],
  "notes": [{"x": 270, "y": 30, "text": "VLAN 10"}]
}
```

- `topology` 默认保留菜单、工具栏、设备栏和 PDU 列表。`--frame session` 留下逻辑工作区及模式栏，`--frame none` 只留画布。`--node` 按唯一 ID 或显示名选中设备，`--show-ports` 打开端口名。可截取 `canvas`、`selected-device`、`port`、`palette`、`pdus` 等可见区域。
- `devices` 最多 256 台。`id` 唯一且不含冒号，`name` 可省略，`x` 和 `y` 为图标中心。无法识别型号时用 `kind` 指定 `router`、`switch`、`multilayer`、`hub`、`wrt`、`ap`、`pc`、`laptop`、`server`、`phone`、`firewall` 或 `cloud`。`notes` 最多 256 条。
- `links` 最多 512 条，端点格式为 `ID:接口名`。`type` 支持 `straight`、`cross`、`serial`、`fiber`、`console`、`wireless`。省略时按端口和设备类型推断串口、直通或交叉线。串口固定画红折线。两端三角默认取 `status`，可用 `a_status`、`b_status` 单独指定。`up` 为绿、`pending` 为橙、`down` 为红、`unknown` 为灰。缺少状态时仅在 `down` 为真时标红，其余保留灰色。
- `pdus` 最多 128 条，可传 `source`、`destination`、`type`、`status`、`time`、`color`（`#RRGGBB`）和 `periodic`（布尔值）。列表只重绘给定记录。顶层 `time` 和 `elapsed` 控制工作区时钟和运行时长。
- `desktop` 无需输入。`config` 用 `--node` 选择 PC、笔记本或服务器。也可直接传 `{"ip":"192.168.10.10/24","ipv6":"2001:db8:10::10/64","gateway":"192.168.10.1"}`。支持 `interface`、`mask`、`dns`、`prefix`、`linkLocal`、`gateway6`、`dns6` 等字符串和 `dhcp`、`automatic` 两个开关。`ip` 为 `dhcp` 且没有租约记录时留空。可截取 `ipv4` 或 `ipv6`。
- `terminal` 重放 PC Command Prompt 黑底日志，`console` 重放白底 IOS CLI。提供原始文本，`--rows 1` 到 `--rows 512` 选择末屏行数，`--box` 框选可见行。`browser` 接受 `{"url":"http://lab.example/","title":"Lab","text":"Welcome"}`，正文按纯文本显示。
- `setup` 用 `--node` 选 WRT300N，读取设备的 `wireless`，也可直接传 `{"lan":"192.168.30.1/24","wan":"dhcp","dhcp":{"enabled":true,"start":"192.168.30.100","end":"192.168.30.149"}}`。静态 WAN 使用带前缀的地址，可补 `gateway` 和 `dns`。地址池需在同一 LAN 内，用户数包含首尾地址。可截取 `wan`、`lan` 或 `dhcp`。

### 华为 eNSP

用 `--app ensp` 选择 Windows 版 eNSP 1.3.00.200T。默认中文，`--locale en-US` 切换界面文字。只需本地文件和 GUI 渲染依赖。设备、命令行和 HTTP 页均为静态模拟，渲染时不会启动 eNSP、下发命令或访问 URL。

```sh
snip render --app ensp --input Lab.topo --show-ports --output lab.png
snip render --app ensp --input plan.json --frame none --icon-color orange --output map.png
snip render --app ensp --view config --input Lab.topo --node PC1 --output config.png
snip render --app ensp --view terminal --input PC1.txt --rows 25 --box 'packet loss' --output pc.png
snip render --app ensp --view console --input AR1.log --output ar.png
snip render --app ensp --view client --input http.json --locale en-US --output http.png
```

**拓扑**。默认 `topology` 宽 1230。`workspace` 包含工具栏、左侧设备栏和状态栏，`session` 保留画布、滚动条及状态栏，`none` 只留白底拓扑。`--node AR1` 选中指定设备。需要局部图可用 `--region canvas`、`--region selected-device` 或 `--region palette`。

直接传 `.topo` 可读取保存的设备名、型号、坐标、接口组、链路和终端地址。接口按设备内的扁平索引还原，缺少板卡信息的端点省略端口名。工程中的自绘图形、背景、手动拖动的标签位置和外部设备启动文件不参与渲染。`.topo` 未记录实时通断，端点显示灰色。需要标明实际通断时可用 JSON 的 `status` 指定 `up`（绿）、`down`（红）或 `unknown`（灰，默认）。

也可直接读取 `ensp-compose` 的 `plan.json`，或写精简场景。下面的文件可同时用于 `topology` 和 `config`。

```json
{
  "devices": [
    {"name":"LSW1", "model":"S5700", "pos":[80,90]},
    {"name":"PC1", "model":"PC", "pos":[400,90],
     "terminal":{"dhcp":false, "ip":"192.0.2.10/24", "gateway":"192.0.2.1", "dns":"192.0.2.53"}}
  ],
  "links": [{"a":"LSW1", "a_port":"GigabitEthernet0/0/1", "b":"PC1", "b_port":"Ethernet0/0/1"}],
  "labels": [{"pos":[210,40], "text":"VLAN 10"}],
  "show_ports": true, "palette": "blue"
}
```

- `devices` 最多 256 台，设备名唯一。`pos` 是图标左上角的 `[x,y]`，省略时按网格排列。可用 `kind` 指定图标，取值为 `router`、`switch`、`pc`、`client`、`server`、`cloud`、`sta`、`ap`、`ac`、`firewall` 或 `hub`。图标默认蓝色，橙色用 `--icon-color orange`。V2 批量项中对应 `icon_color`。
- `links` 最多 512 条，`a`、`b` 指向设备名。`--show-ports` 显示两端给出的接口名。`labels` 最多 256 个，坐标与设备共用。场景过宽时会等比缩小，可增大 `--width` 并配合 `--scale 2` 导出清晰插图。

**终端配置**。`config` 宽 755。工程只有一台终端时可省略 `--node`。从规划读取 `terminal.ip` 和 `terminal.ipv6` 时会拆出掩码或前缀，IPv6 网关用 `ipv6_gateway`。要单独构图也可提供 `{"device":"PC1","network":{"ip":"192.0.2.10","mask":"255.255.255.0","dhcp":false}}`。`network` 中 `dhcp`、`dhcpv6`、`dns_auto` 用布尔值，`mac`、`ip`、`mask`、`gateway`、`dns1`、`dns2`、`ipv6`、`prefix`、`gatewayv6` 用字符串。局部图可选择 `ipv4`、`ipv6`、`dns`。DHCP 页面展示保存的配置，实际租约请使用 PC 的 `ipconfig` 记录。

**命令行**。`terminal` 为带标签的 PC 黑底白字命令行，宽 755。`console` 为路由器或交换机黑底黄字 VRP 控制台，宽 658。将提示符、命令和回显一起传入，使用 `--rows 1` 至 `--rows 512` 保留末屏，可重复用 `--box` 框选可见行或文本。`--frame none` 隐藏外围边框与标签。日志结尾的换行会让光标移到下一行。

**HTTP 客户端**。`client` 宽 708。`http.json` 可写成 `{"url":"http://192.0.2.80/","response":"HTTP/1.1 200 OK\r\nContent-Type: text/html"}`。加 `"download":true` 并提供 `filename`、`type`、`from` 字符串，可显示文件下载提示框。只截取响应或弹窗用 `--region response` 或 `--region download`。

### Hadoop 和 Spark

这两款英文 Web UI 使用本地 JSON 快照。将实际数据按下面的字段整理成 UTF-8 文件，或用 `--text` 传入整个 JSON 对象。出图不连接集群，不读取原始事件日志。默认 `workspace` 显示导航和内容，`session` 隐藏导航，`none` 仅保留主体。HDFS 默认宽 1280，YARN 和 Spark 默认宽 1440。表格较宽时可用 `--width 1560`。

```sh
snip render --app hadoop --input hadoop.json --output overview.png
snip render --app hadoop --input hadoop.json --view datanodes --output nodes.png
snip render --app hadoop --input hadoop.json --view datanode --node worker02 --region volumes --output disks.png
snip render --app hadoop --input hadoop.json --view yarn --output resources.png
```

最小的 HDFS 和 YARN 联合示例包含一台节点和一个应用。

```json
{
  "cluster": {"host": "master", "port": 8020, "blocks": 350},
  "nodes": [{"host": "worker02", "ip": "192.0.2.12", "volumes": [
    {"path": "/data/hdfs/dn", "capacity": 10737418240, "used": 4294967296, "non_dfs": 1073741824, "blocks": 350}
  ]}],
  "yarn": {"active_nodes": 1, "apps": [{"id": "application_1761005590000_0003", "name": "DailySales", "type": "SPARK", "progress": 75}]}
}
```

- `cluster.port` 为 NameNode RPC 端口，默认 8020。NameNode 页面通常经 9870 打开。`datanodes` 列表展示每个节点的 `http_port`（默认 9864），`datanode` 标题使用 `transfer_port`（默认 9866）。`--node` 精确匹配主机名或 IP，省略时选首个节点。
- 容量以字节填写。每个卷的剩余量为 `capacity - used - non_dfs`。`reserved` 和 `reserved_replicas` 分列显示，不重复扣减。给出 `volumes` 后自动汇总节点，显式合计必须相符。集群容量汇总 `In service` 节点，用量直方图统计在线节点的 DFS 占比，每 5% 一档。
- `cluster.blocks` 是文件系统逻辑块数，节点和卷的 `blocks` 统计本地副本。省略逻辑块数时不拿副本总数代替。`cluster.block_pool_used`、`cluster.revision` 和 `cluster.compiled` 可省略。节点的 `last_heartbeat`、`heartbeat_response` 以秒为单位，`report_size`、`max_report_size` 以字节为单位。`last_block_report` 接收显示文本。
- `yarn.apps` 按应用 `state` 汇总，`progress` 是 0 到 100 的整数。`memory_used`、`memory_total` 用字节，`vcores_used`、`vcores_total` 用核数。YARN 的计算节点数 `active_nodes` 与 HDFS 节点分别提供。

Spark 的 `jobs` 与 `stages` 分别展示全部作业和阶段，单数 `job` 和 `stage` 显示详情。`executors` 展示执行器资源。`sql` 在查询列表下显示所选查询的执行计划。

```sh
snip render --app spark --input spark.json --view job --job-id 0 --output job.png
snip render --app spark --input spark.json --view stage --stage-id 2 --region tasks --output tasks.png
snip render --app spark --input spark.json --view sql --query-id 0 --output plan.png
```

```json
{
  "app": {"name": "DailySales", "user": "student"}, "dag": true,
  "jobs": [{"id": 0, "name": "collect", "stage_ids": [2]}],
  "stages": [{"id": 2, "name": "collect", "task_rows": [
    {"id": 12, "executor": "1", "duration": 4762, "gc_time": 54, "input": 8388608}
  ]}],
  "executors": [{"id": "1", "host": "worker01:39427", "cores": 4}],
  "queries": [{"id": 0, "description": "collect", "job_ids": [0], "plan": [
    {"id": 1, "name": "Scan parquet"}, {"id": 2, "name": "HashAggregate", "parents": [1]}
  ]}]
}
```

- `--job-id`、`--stage-id` 和 `--query-id` 取快照中的数字 ID，支持 0。省略时按输入顺序选首项。执行器 `id` 和任务引用 `executor` 是字符串，可用 `"driver"`。任务耗时 `duration`、`gc_time` 以毫秒填写，`input`、`output`、`shuffle_read`、`shuffle_write` 以字节填写。
- `stage_ids` 关联作业与阶段，`job_ids` 关联查询与作业。`parents` 表示阶段或算子的前置依赖。输入会检查引用、环路和重复 ID。给出 `task_rows` 时从任务汇总阶段进度及指标，同一任务重试需明确 `index` 和 `attempt`。只提供阶段合计时不补造明细。
- `"dag": true` 展开依赖图，`"timeline": true` 展开时间线。时间用 `YYYY-MM-DD HH:mm:ss`，应用、执行器、作业或阶段、任务分别用 `started`、`added`、`submitted`、`launch_time`。时间线按提供的起点和耗时绘制。SQL 的 `plan` 直接列出算子和连接关系，不执行 SQL。
- V2 批量清单用 `node`、`job_id`、`stage_id`、`query_id`。换输入会清除继承的选择器。可用 `--region histogram`、`--region block-pools`、`--region dag`、`--region metrics` 或 `--region plan` 单独出图，目标需在当前页展开且可见。

### VMware Workstation

`--app vm` 是 `--app vmware` 的简写。模拟 Windows 中文版 Workstation Pro 17。控制台与摘要默认宽 1280，`workspace` 显示菜单、工具栏、虚拟机库、标签和状态栏，`session` 只保留标签与状态栏，`none` 只留客户机画面或摘要。硬件设置默认宽 880，`session` 与 `workspace` 显示完整设置面板，`none` 只显示右侧设备选项。

```sh
snip render --app vm --view summary --input lab.json --output summary.png
snip render --app vm --view settings --vm-device network --input lab.json --output network.png
snip render --app vm --vm-name 'Ubuntu Server' --input run.log --rows 24 --box 'Average' --output console.png
snip render --app vmware --vm-name 'Windows 11' --input desktop.png --output guest.png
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

`--app wireshark` 默认用 `packets` 视图和 `workspace` 外框显示菜单、工具栏、过滤栏、三窗格和状态栏。`--frame session` 保留过滤栏和状态栏，`--frame none` 只保留内容。独立窗格默认 `none`。默认宽 1280，独立字节区宽 760，字号 14。

```sh
snip render --app wireshark --input packets.json --output all.png
snip render --app wireshark --view list --input summary.csv --packet-number 18 --output list.png
snip render --app wireshark --view details --input packets.json --packet-field dns.id --output tree.png
snip render --app wireshark --view bytes --text '4a 72 01 00 00 01' --output hex.png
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

### 剪映专业版

`--app jianying` 和 `--app jy` 都绘制 Windows 中文桌面版。默认宽 1440。省略输入时展示内置的《沿着海岸线》示例，传 `--text '{}'` 显示空工程。输出为静态 PNG，不启动剪映，不改变草稿，不读取音视频流。示例风景为本地生成的静帧，波形为示意。

| `--view` | 显示内容 | 可用的局部截图示例 |
| --- | --- | --- |
| `editor` | 素材、播放器、属性栏、时间线 | `topbar`、`library`、`player`、`preview`、`inspector` |
| `home` | 开始创作和本地草稿 | `home`、`create`、`drafts` |
| `captions` | 字幕列表、当前字幕和时间码 | `captions`、`preview`、`inspector` |
| `timeline` | 按时间排列的视频、音频、文本和特效轨 | `timeline`、`toolbar`、`tracks`、`ruler`、`clip` |
| `export` | 封面、名称、导出路径、画面及音频设置 | `export`、`cover`、`export-settings` |

`--region` 只能选取当前画面上可见的区域。编辑器和字幕工作区也可截时间线。`--frame session` 隐藏工作区顶栏，`--frame none` 在 `editor` 下只显示预览，在 `captions` 下只显示字幕列表，在 `timeline` 下隐藏工具条。`export` 用 `session` 或 `none` 单独截取弹窗。首页需要单独截草稿列表时用 `--region drafts`。

```sh
snip render --app jy --view home --region drafts -o drafts.png
snip render --app jy --panel audio --node audio1 --playhead 1.5 -o audio.png
snip render --app jy --view timeline --node clip3 --annotations '[{"target":"clip","label":"公路镜头"}]' -o selected.png
snip render --app jy --view export --playhead 23 --region cover -o cover.png
snip render --app jy --view captions --text '海风吹过\n渔船归港' --decode-escapes --playhead 3 -o captions.png
```

`--panel` 仅用于 `editor`，可选 `media`、`audio`、`text`、`stickers`、`effects`、`transitions`、`filters`、`adjust`。在线素材页只绘制本地界面。`--project` 指定项目名。除首页外，`--node` 选中片段 ID 并把播放头移到片段开始处。另给 `--playhead` 时，以该秒数决定预览和字幕，片段仍保持选中。时间范围从 0 到项目总时长，切点采用下一段，末尾不显示上一段字幕。

**选择输入**

- PNG、JPEG 单图按显示方向和原图比例放入一条 5 秒的图片轨道。
- SRT 支持逗号或小数点分隔的毫秒、序号和多行字幕。普通文本每个非空行显示 3 秒。
- 明文 `draft_content.json` 按 `target_timerange` 将微秒转换成秒，从 `materials` 和 `tracks` 还原名称、字幕、片段位置和部分属性。路径只取文件名，缺少画面的预览区留黑。加密草稿需另用明文场景或 SRT。
- 本地场景 JSON 使用秒为单位，可提供预览图、素材缩略图、草稿卡片和导出设置。图片路径相对于 JSON 所在目录，只读本地 PNG/JPEG。`--text` 传入的 JSON 不能包含图片路径。

下面的 `scene.json` 配合同目录的 `shore.jpg` 使用。执行 `snip render scene.json --app jy --node shot --playhead 1 -o shore.png` 后，预览区会显示海岸图和字幕。

```json
{
  "project": "清晨的港口", "ratio": "16:9", "fps": 25,
  "media": [{"id":"shore", "name":"海边.jpg", "kind":"image", "image":"shore.jpg"}],
  "tracks": [{"name":"主轨道", "kind":"video", "clips":[
    {"id":"shot", "media":"shore", "start":0, "duration":6}
  ]}],
  "captions": [{"id":"title", "start":0.5, "duration":3, "text":"潮水刚退"}],
  "drafts": [{"name":"清晨的港口", "image":"shore.jpg", "duration":6, "updated":"今天 09:30"}],
  "export": {"resolution":"1080P", "codec":"H.264", "format":"mp4", "audio":false}
}
```

`media.kind` 可用 `video`、`image`、`audio`，`tracks.kind` 可用 `video`、`audio`、`text`、`effect`。顶层 `preview` 优先于片段的 `image` 和素材的 `image`。`duration` 缺省时取最后一个片段的结束时间。`captions` 会单独生成字幕轨。顶层 `selected`、`position`、`panel` 用于设置初始选中项、播放位置和面板。项目最多 24 小时、128 条轨道、合计 4096 个片段，首页最多 256 个草稿。

### 中文创作界面

```sh
snip render --app qwen --input brief.json --output qwen.png
snip render --app yuanbao --input research.json --output yuanbao.png
snip render --app wenxin --view agent --input copywriter.json --output writer.png
snip render --app xinghuo --view knowledge --input library.json --output library.png
snip render --app bailian --input config.json --output flow.png
snip render --app wanxiang --input posters.json --output posters.png
snip render --app kling --input motion.json --output motion.png
snip render --app deepseek --frame session --output home.png
snip render --app kimi --input chat.json --output kimi.png
snip render --app coze --input chat.json --output coze.png
snip render --app doubao --input chat.json --output chat.png
snip render --app jimeng --view image --text '雨后的街角，木刻版画' --output image.png
snip render --app jimeng --view video --input film.json --output film.png
snip render --app haimian --input music.json --output music.png
snip render --app haimian --view agent --text '一段安静的木吉他' --output agent.png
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
snip render --app coze --view agent --input guide.json --output agent.png
snip render --app coze --view workflow --input route.json --output route.png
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

`--app bailian` 默认 `workflow`，沿用上面的 `nodes`、`edges`、`selected` 和 `trial`。节点另支持 `api`、`mcp`、`parameter`、`assign`、`document`、`batch`、`multimodal`、`agent`。在选中节点放 `config` 对象，键与值均写成字符串。展示试运行时传入 `trial`，用 `--frame none` 可单独取画布。这里不连接云端或执行节点。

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
snip render --input analysis.ipynb --active-cell 2 --output all.png
snip render --app jupyter --input analysis.ipynb --cells 1,3-5 --frame none --split-cells 2 --output page.png
snip render --app jupyter --text 'print(42)' --execution-count 7 --cell-output '42' --frame session --output snippet.png
```

直接输入 `.ipynb`（nbformat 4）会套用 Notebook 7 的浅色界面。`workspace` 包含笔记本名、菜单和工具栏，`session` 保留工具栏，`none` 只留单元格及输出。默认宽 1120、字号 14。可用 `--notebook-name` 改显示名称。要显示 JSON 原文用 `--plain-text`。单独指定词法分析器也会走普通代码路径，覆盖笔记本内的代码语言时同时指定 `--app jupyter --lexer python`。

- `--cells` 按文件位置从 1 开始，Markdown 和原始文本单元也计入，去重后按文档顺序显示。`--active-cell` 指定其中一个原始位置，默认选中首个。方括号里的执行编号独立取自已保存的 `execution_count`。
- `--split-cells N` 每 N 个选中单元格生成一张 `page-001.png`、`page-002.png`，输出紧跟代码，不拆单个单元格。超长单元格需要降低缩放或缩短内容。
- 输出支持纯文本、ANSI、异常回溯、Markdown、pandas HTML 表格及内嵌 PNG、JPEG。只读保存的结果，不启动内核，不加载网页或外部图片。交互控件、任意 HTML、SVG 和公式不做动态渲染，有 `text/plain` 时回退到文本。某个输出没有支持的静态表示时会报告原始单元格编号，可用 `--cells` 选取其他部分。
- 单段代码可通过 `--text` 或普通源文件传入，默认 Python。可用 `--execution-count` 填已知编号和 `--cell-output` 填标准输出，多行字面转义用 `--decode-escapes`。这三项不覆盖 `.ipynb` 的记录。
- 批量用版本 2，`cells` 可用 `"2,4-6"` 或 `[2,4,5,6]`。替换源码后不继承先前的 `execution_count` 和 `cell_output`。切换所选范围后重新指定 `active_cell`。

### Navicat 查询

```sh
snip render --app navicat --view query --input queries.sql \
  --connection 'MySQL 8.0' --database school --tables classes,scores,students \
  --tabs 学生信息,课程成绩 --active-tab 2 --result scores.csv --result averages.csv \
  --active-result 2 --select-cell 1,3 --output summary.png
snip render --app navicat-dark --view query --frame session \
  --sql-file queries.sql --result scores.csv --result averages.csv --output-dir out
```

默认宽 1160、字号 14。`workspace` 显示中文菜单、主工具栏、左侧树、查询标签和工具栏。`session` 隐藏主菜单、主工具栏和树。`none` 仅保留编辑区和已有结果区域。未指定连接和库名时显示 `localhost`、`demo`，实际截图应传入对应名称。`--tabs` 是用于展示的名称列表，`--active-tab` 选择显示当前 SQL 的标签，默认第一个。

`--input` 或 `--text` 把整段 SQL 放在同一个编辑区。每份 `--result` 对应一个结果标签，顺序从 1 开始，默认展示第一份。可以用 `--active-result` 切换，`--select-cell` 仅作用于展示中的表。没有结果文件就不画结果区域。超宽表格按列分组，分组后仍使用原表坐标。`--sql-file` 则按语句独立出图，如带结果需每条语句配一份文件。支持 CSV、TSV、JSON，保留小数精度和空值。执行消息、表结构或长表分页用下方的普通数据库插图模式。

### Eclipse Java 工作区

```sh
snip render --app eclipse --input Main.java --project Demo --output editor.png
snip render --app eclipse --view run --input run.txt --run-name Main --width 910 --output console.png
snip render --app eclipse --view run --editor-input Main.java --input run.txt --output run.png
snip render --app eclipse --view debug --editor-input Main.java --input paused.txt \
  --current-line 18 --breakpoints 18 --variable 'scores=double[4]' --variable sum=357.0 --output debug.png
snip render --app eclipse --view project --project Demo \
  --project-tree src/demo/grades/Main.java --project-tree src/demo/io/Reader.java --output packages.png
```

参照 Windows 版 Eclipse IDE for Java Developers 2026-03 的英文浅色界面。编辑和运行窗口默认宽 1920、字号 16。`workspace` 保留菜单、工具栏、两侧面板与状态栏，`session` 保留编辑器或控制台的标签，`none` 只留内容。宽度小于 1120 时普通工作区收起 Outline，调试视图把 Variables 放到左栏下方。

- `editor` 用 `--input` 或 `--text` 读取源码，默认带工作区。Java 高亮、包名、类、字段、方法和折叠标记由源码推导。大纲按词法分析近似生成，复杂的嵌套类型可能不完整。只要带标签的编辑器时加 `--frame session`。
- `run`、`debug` 用 `--input` 或 `--text` 读取控制台日志，用 `--editor-input` 或 `--editor-text` 读取源码。只有日志时默认单独显示控制台，有源码时默认显示工作区。源码可单独给，控制台留空。`--lexer` 选择源码语言，`--ansi`、`--plain-text`、`--decode-escapes` 只处理日志。首行形如 `<terminated> Main [Java Application]` 时用作控制台标题，其余行原样展示。没有该行时按 `--run-name` 或活动文件名生成标题。
- `debug` 的 `--current-line` 和 `--breakpoints` 使用源码原始行号。传入源码并使用 `workspace` 时可多次给 `--variable 名称=值`，值里允许逗号和等号。变量值、暂停位置和控制台内容都应来自已有记录。左侧主线程和方法位置根据源码与行号排版。切换源码、项目、标签或当前行时，V2 清单请重新指定 `variable`，例如 `"variable": ["i=4", "sum=357.0"]`。
- `project` 默认宽 480，`session` 显示 Package Explorer 标签，`none` 只保留树。可传多条 `--project-tree`、路径列表或嵌套 JSON。`src` 下按 Java 包名平铺，支持 `(default package)`、`src/main/java` 和 `src/test/java`。JRE 默认显示 `JavaSE-21`，需要其他版本时显式传入 `--project-tree 'JRE System Library [JavaSE-17]'`。`--project` 默认 `demo`。树只展示提供的路径，无需真实工程目录。

### IDEA 运行和调试

```sh
snip render --app idea --view run --input run.log --run-name Main --output run.png
snip render --app idea --view debug --frame workspace --project GradeBook \
  --editor-input Main.java --input debug.log --tabs Score.java,Main.java --active-tab 2 \
  --breakpoints 4,8 --current-line 8 --output paused.png
snip render --app idea --view editor --frame session --input Main.java --output source.png
```

默认使用深色新界面，宽 1080、字号 14。`run` 和 `debug` 的 `--input` 或 `--text` 只读日志。可选 `--editor-input` 或 `--editor-text` 提供上方源码。程序暂停在首次输出前时可只传源码，控制台留空。`--lexer` 指定源码语言，`--ansi`、`--plain-text` 和 `--decode-escapes` 用于日志。只画编辑器时改用 `--view editor`，此时 `--input` 或 `--text` 直接提供源码。

`session` 为 Run 和 Debug 默认外框，显示配置标签和工具栏。`workspace` 增加工具窗口边栏，有源码时显示项目树。`none` 隐藏工具栏。`--run-name` 控制配置名，默认取活动文件名的主干。`--tabs`、`--active-tab`、`--project`、`--breakpoints` 和 `--current-line` 需要源码。断点和当前行按源文件逻辑行编号，自动折行不改变位置。调试工具栏显示继续、暂停、单步操作和 Console 标签。图中的按钮仅展示外观。

### IDEA 项目树

**单独截取。** `--view project` 只保留项目根和可见节点，默认选中根节点。宽 472、字号 13、高度随可见行数变化。`--scale 2` 得到 944 像素宽的图片。`--project` 可传项目名、Windows 路径或原样显示的 `~/...` 路径。使用 `~` 时给参数加单引号，避免 Shell 展开本机家目录。

```sh
snip render --app idea --view project --project Demo \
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
snip render --app idea --view editor --frame workspace \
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
snip render --app navicat --view terminal --frame none --input session.txt --width 600 --output console.png
snip render --app navicat-dark --view terminal --frame session --text 'mysql> SELECT 1;' --scale 2 --output dark.png
```

使用真实换行和制表符。保留会话原文和中间空行，忽略文件末尾的一个换行，按显示列自动折行。默认宽 600、字号 13。`none` 保留右侧滚动条，`session` 增加 58 像素的中文菜单和工具栏。白底参考经典 Windows 界面，深色为配色适配。输入文件或用 `--text` 传入会话，不补提示符或查询结果。带 ANSI 的会话用 `--app mysql --view terminal --frame none --ansi`。要画系统提示符，选 Xshell 或普通系统终端。

## 终端环境

`--ui-os` 指客户端，`--os` 指命令运行的系统。Ubuntu 窗口的客户端为 `linux`，其余窗口为 `windows`，均可省略 `--ui-os`。Xshell 和 VMware 文本控制台可显示 Linux、macOS 或 Windows 的提示符。Navicat、IDEA 和 Eclipse 的 GUI 省略 `--os`。普通文字图支持三个客户端值，仅影响字体和默认配色。下表适用于省略 `--ui-os`、`--theme` 和 `--app` 的普通输出。

| `--os` | 默认外观 | 首选系统字体 | 默认命令行示例 |
| --- | --- | --- | --- |
| `windows` | PowerShell 蓝底，选 `--shell cmd` 时为黑底 | Consolas | `PS C:\Users\admin> java Main` |
| `linux` | Ubuntu 紫底 | Ubuntu Mono | `admin@ubuntu:~$ java Main` |
| `macos` | 浅色 | Menlo | `admin@Mac ~ % java Main` |

`--app` 或 `--theme` 覆盖系统配色。`--font` 优先级最高。IDEA 和 PyCharm 优先用 JetBrains Mono。Dev-C++ 的 Windows 控制台依次尝试 Consolas、Lucida Console、Sarasa Mono SC、Courier New。未指定系统也未模拟命令时沿用预设。不同机器安装的字体会影响字形和宽度。

`--command` 可单独成图，也可在 `--input` 或 `--text` 的输出前插入一行。配套参数有 `--shell cmd|powershell|bash|zsh`、`--username`、`--hostname` 和 `--cwd`。目录只用于显示，无需在本机存在。命令按字面显示，`--decode-escapes` 只处理输出。多条命令请直接传完整会话文本。

生成提示符时依次按 `--os`、`--cwd`（盘符或 UNC、`/home`、`/Users`）、Shell、预设判断系统。`cmd` 和 `powershell` 默认 Windows，`ubuntu`、`xshell`、`vmware` 和 `vm` 默认 Linux。判断不出时需指定 `--os`。Windows 使用 CMD 或 PowerShell，目录统一用反斜杠，主机名不显示。Linux 和 macOS 可选 Bash 或 Zsh，家目录缩写为 `~`，root 使用 `#`。路径或 Shell 与目标系统明显冲突时会报错。

```sh
snip render --os windows --app vscode --view terminal --frame none --shell powershell --cwd 'D:\JavaProject\demo' --command 'java Main' --text 'OK' --output win.png
snip render --os linux --app ubuntu --view terminal --frame none --username dev --hostname lab --command 'mysql -u dev -p' --text 'Enter password:' --output db.png
snip render --os macos --app idea --view terminal --frame none --shell zsh --command './gradlew test' --text 'BUILD SUCCESSFUL' --output mac.png
```

## Xshell 会话

`--app xshell` 使用本地 HTML、CSS 和 xterm.js，由 Playwright 启动无头 Chromium 截取整个会话区。日志直接传给终端，保留 ANSI 颜色、光标移动和末尾换行。末行是提示符时，若希望光标停在提示符后，末尾不要再加换行。`--command` 默认使用 Linux 提示符，主机名取当前标签，可用 `--hostname` 覆盖。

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

用 `snip batch manifest.json` 批量出图时，每项独立渲染，共用一个浏览器进程。标签和红框可以写成数组。

```json
{
  "version": 2,
  "defaults": {"app": "xshell", "tabs": ["master", "slave1", "slave2"]},
  "items": [
    {"input": "hive.log", "right_input": "date.log", "box": ["hive> load..Time taken:", "select count"], "right_box": "# date..星期", "output": "load.png"},
    {"input": "slave.log", "active_tab": 2, "output": "node.png"}
  ]
}
```

## 结果网格

```sh
snip render --grid --input result.tsv --app navicat-dark --select-cell 2,3 --output result.png
snip render --grid --text '[{"姓名":"李明","成绩":87.00,"备注":null}]' --output row.png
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
snip render --layout query-result --messages --text 'UPDATE scores SET grade=90 WHERE id=1;' --result update.json --app navicat-dark --output update.png
snip render --sql-file two.sql --layout query-result --result first.csv --result second.json --output-dir out
```

`--sql-file` 忽略空语句、纯注释和引号内的分号，支持 MySQL `DELIMITER` 指令及常见 PostgreSQL 美元引用。它按文本分隔语句，不校验 SQL 语法。组合时结果文件数量必须与语句数相同，按出现顺序配对。不同语句要分别显示表格和执行消息时，在批量清单中分项设置。

## 批量

用 `snip batch manifest.json` 读取清单，通用参数放入 `defaults`。新建清单用 `"version": 2`，用 `app` 选软件。同名视图默认显示工作区，纯内容图加 `"frame": "none"`。已有清单仍保留原来的选图方式。无版本清单沿用原有合并规则，使用 `app`、`view`、`ui_os` 或非 Xshell 的 `frame` 时请用版本 2。

```json
{
  "version": 2,
  "defaults": {"scale": 2, "line_gap": 3},
  "items": [
    {"input": "main.py", "app": "vscode", "frame": "none", "line_numbers": true, "output": "out/code.png"},
    {"input": "run.log", "app": "cmd", "frame": "none", "split_lines": 40, "output": "out/run.png"},
    {"input": "session.txt", "app": "navicat", "view": "terminal", "frame": "session", "output": "out/db.png"},
    {"input": "run.log", "app": "xshell", "ui_os": "windows", "output": "out/session.png"},
    {"input": "result.csv", "view": "result", "app": "navicat", "output": "out/grid.png"},
    {"app": "navicat", "view": "query", "input": "two.sql", "result": ["first.csv", "second.json"], "active_result": 2, "tables": ["students", "scores"], "output": "out/query.png"},
    {"app": "idea", "view": "debug", "editor_input": "Main.java", "input": "debug.log", "breakpoints": [3], "current_line": 3, "output": "out/debug.png"},
    {"sql_file": "two.sql", "layout": "query-result", "result": ["first.csv", "second.json"], "output_dir": "out"},
    {"text": "实验结束", "mode": "plain", "output": "out/note.png"}
  ]
}
```

路径相对清单目录。选项名用下划线，开关用布尔值。每项覆盖 `defaults`，用 `lexer` 指定代码语言。默认自动识别文本模式，表格和消息可用 `mode` 指定 `grid`、`messages`、`structure`、`mysql_table`，也可直接用对应布尔开关。批次按顺序执行，出错停止，已生成的文件保留。同一批次重复输出路径报错。

版本 2 对数字和布尔值检查类型。列表整体替换，`false` 关闭开关，`null` 清除继承字段。切换软件时保留适用的通用设置，清除专属参数。比如 `defaults` 里 IDEA 的 `project` 不会覆盖剪映场景中的工程名。若要沿用名称，请在该项显式填写。插件专属参数可用完整 ID 限定，例如 `"jianying.playhead": 3.2`。

终端的显示行数不会继承为网格的记录数。显式冲突会报错。用 `command: null` 取消默认命令和关联的提示符设置，`clock: false` 关闭模拟时间。切换软件时如另有右侧真实日志，要显式清除 `right_input` 或 `right_text`。更改组合图的 SQL 输入时重新指定 `result`，或用 `layout: null` 取消组合。

`editor_input` 也相对清单目录。替换源码时请重新标注断点和当前行，切走 IDE 时用 `editor_input: null` 或 `editor_text: null` 清除继承的源码。切换结果标签会清除继承的旧单元格选区，替换结果文件也会重置活动结果。`tables` 和 `tabs` 可以写名称数组，`breakpoints` 可以写正整数数组。

SSMS 查询的 `result` 在结果页指向表格，在消息页指向日志。切换这两种用途时，在当前项重新指定 `result`，或用 `"result": null` 清除默认文件。省略 `panel` 且给出结果文件时，按结果页处理。

```json
{
  "version": 2,
  "defaults": {"app": "ssms", "input": "query.sql", "result": "grades.csv"},
  "items": [
    {"output": "grades.png"},
    {"panel": "messages", "result": "query.log", "output": "messages.png"}
  ]
}
```

## 输出和恢复

- 目标必须是 `.png`。渲染前会保留清单、各项合并后使用的输入文件和对应视图引用的图片。剪映会保留 `preview`、`media.image`、`tracks.clips.image`、`captions.image` 和 `drafts.image`。每项都已替换的默认输入、普通 JSON 文本里的 `cover` 字段不会占用图片路径。
- 直接传入图片时，`snip render ' ref.png' --app jy --region preview -o preview.png` 读取文件名以空格开头的图片。场景 JSON 中的相对路径以场景文件所在目录为基准。VMware 的 `"screen": " ref.png"` 保留前导空格，剪映的 `"preview": " ref.png"` 则读取 `ref.png`。两个文件互相独立时，批量预检只保留该字段实际引用的文件。
- 禁用或隔离插件后，预检仍会利用可读的插件声明保护输入。软件名称未知或 `app` 与 `preset` 互相冲突时，预检按所有已知的素材字段保守检查。`input` 误写成列表时，列表中每个有效文件名都参与保护，执行时仍须将其改成单个文件名。
- 后项参数有误时仍会预检可识别的输入。例如默认使用 CMD，后项切到剪映并引用 `still.png`，即使后项的 `rows` 越界，前项写 `still.png` 时也会先提示文件冲突。换一个输出名，修正后项参数，再运行清单。
- 若后项的模式与默认视图冲突，预检仍会检查原视图引用的图片。例如默认使用 `win11` 的 `browser` 视图，后项误填 `"ansi": true`，场景里的 `screen` 仍受保护。显式清空或替换的默认输入不再占用原路径。
- 输出按实际路径和文件身份查重。在忽略大小写的文件系统中，同批的 `Notes.png` 与 `notes.png` 会在第二次写入前报错，第一张保留。指向本批已写文件的硬链接也会报错。输出路径本身不得为符号链接。更新普通文件时，先在同目录写完新图，再替换原文件。
- 单页独立保存。中途出错会停止，已保存的页仍可用。修正后重跑相同命令即可。不要同时让两个任务写向同一组输出名。
- 以同一路径前缀重跑时，整批成功后将已核实的多余编号页移到 `.snippet-to-image-archive/pages-*/`。如果 `Notes.png` 和 `notes.PNG` 在输出目录中指向同一文件，两种写法共用分页记录。目录区分大小写时，两组输出各自归档。
- 归档目录暂时不可写或个别页移动失败时，已生成的图片仍可用。恢复权限后重跑同一输出，工具会重新核对并归档未移动的旧页。交付时以本次 `Rendered` 输出为准。需要恢复时从归档目录取回对应页，先保留新生成的同名文件。
- 工具通过 `${XDG_CACHE_HOME:-~/.cache}/snippet-to-image/pages-v1` 记录页名、文件属性和内容指纹。缓存缺失、文件被改动、用作本批输入或来源存疑时，旧页留在原处。
- 单个输入文件上限 64 MiB，单张画布上限 6400 万像素，GUI 缩放后单边上限 16384 像素。遇到尺寸错误，优先减小 `--scale`，长日志和表格用 `--split-lines`，Notebook 用 `--split-cells`。分页仍要读取原文，过大的源文件需先分段。
