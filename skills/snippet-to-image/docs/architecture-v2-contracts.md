# 技术附录 · 参数、模块与迁移验收

> 本文记录 V2 的接口约定。当前版本请看 [snip 使用指南与迁移表](../references/cli.md)。

回到[架构与用法](architecture-v2.md)。本文记录 V2 实现、旧命令兼容约定与复验方法。GUI 仅模拟 Windows 外观。Linux 和 macOS 仍可用作会话系统或普通文字的字体风格。

1. [选项归属与兼容](#options)
2. [怎样确定一张图的内容](#resolve)
3. [批量继承与错误处理](#batch)
4. [模块和数据交接](#modules)
5. [渲染与资源约束](#runtime)
6. [分阶段验收与回退](#release)

<a id="options"></a>
## 1. 选项归属与兼容

### 旧入口的 48 个长选项

按 [make_parser](../scripts/cli.py#L11) 及 [Xshell 参数组](../scripts/cli.py#L98) 逐一归属，排除帮助选项。下表只记旧接口的约定。新视图的扩展见下一节。批量使用相应的下划线键名。

| 归属 | 现有选项 | 保持的约定 |
| --- | --- | --- |
| 输入与批次 | `--batch` `--input` `--text` `--sql-file` | 四者互斥。允许只给模拟命令。批量独占整次调用。 |
| 文件输出 | `--output` `--output-dir` | 二选一，目录输出只适用于 SQL 文件。 |
| 文本解读 | `--lexer` `--ansi` `--plain-text` `--decode-escapes` | 显式语言和 ANSI、纯文本互斥。完整转义只处理一次。 |
| 数据库内容 | `--grid` `--structure` `--messages` `--mysql-table` | 这四类与 ANSI、纯文本同属一个互斥组。 |
| 组合与选中 | `--layout` `--result` `--select-cell` | 组合与结果文件成对。单元格按全表数据行列编号，从 1 开始。 |
| 外观 | `--theme` `--preset` `--frame` | 主题与预设二选一。扩大无外框的适用范围，Xshell 原有默认值保留。 |
| 终端环境 | `--os` `--command` `--shell` `--username` `--hostname` `--cwd` | 后四项要求有模拟命令。已有日志不自动补提示符。 |
| 排印 | `--font` `--font-size` `--line-gap` `--tab-size` | 显式字体优先，保留原有的字体候选、字形回退、字号和行距。 |
| 换行与分页 | `--max-columns` `--split-lines` `--line-numbers` | 显示列、显示行、数据记录分别计算。 |
| 图像 | `--scale` `--dpi` | 缩放影响实际像素，DPI 只写元数据。 |
| 右侧来源 | `--right-input` `--right-text` `--clock` | 三者互斥。时间取本机出图时刻。 |
| 标签与焦点 | `--tabs` `--right-tabs` `--active-tab` `--right-active-tab` `--focus` | 每侧显示一份日志，其他标签只显示名称。 |
| 终端尺寸 | `--width` `--rows` `--split` | 宽度用 CSS 像素，高度用终端物理行，比例是左侧百分比。 |
| 终端标注 | `--box` `--right-box` | 可重复，按当前可见的逻辑行、文字或起止文字匹配。 |

### 新接口与软件定义

当前共 72 个公开长选项。原有 48 项加上 `--view`、`--ui-os` 和下列 22 项工作区选项。`--frame` 接受 `none`、`session`、`workspace`，由软件和视图决定可选范围。内部登记了 62 个软件与视图组合，覆盖 25 种视图。IDEA 和 Navicat 的 `editor` 另按外框选择带标签的模板。

| 区域 | 新增选项 | 使用约定 |
| --- | --- | --- |
| Navicat 查询 | `--connection` `--database` `--tables` `--active-result` | 设置连接、库名和表名。整份 SQL 可重复传 `--result`，按传入顺序编号，从 1 开始。 |
| Java 源码与面板 | `--editor-input` `--editor-text` `--run-name` `--project` | IDEA 与 Eclipse 共用。前两项二选一，独立于控制台日志。运行配置名与项目名分别控制工具窗口和项目树。 |
| 目录和未打开文件 | `--project-tree` | 独立的 `project` 或带源码的 `workspace` 可重复提供展示路径。公共目录自动合并，目录名以斜杠结尾。V2 清单也接受含 `children` 的节点对象。 |
| Java 源码位置 | `--breakpoints` `--current-line` | 断点可有多个，当前行最多一个。按从 1 开始的源码行编号，范围越界报错。 |
| Eclipse 调试变量 | `--variable` | 每次传一个 `名称=值`，按第一个等号拆分。只用于有源码的 `debug` 工作区。变量值由调用者提供，不根据代码推算。 |
| Jupyter 选取与分页 | `--cells` `--active-cell` `--split-cells` | 按文件位置从 1 开始，含 Markdown 与原始文本。选中范围按文档顺序去重，活动位置必须在范围内。 |
| Jupyter 标题和单段代码 | `--notebook-name` `--execution-count` `--cell-output` | 后两项仅用于单段代码，提供已知编号和标准输出。读 `.ipynb` 时保留文件里的结果。 |
| Wireshark 选择 | `--packet-number` `--packet-field` | 按原始包号定位记录，按字段标识找到协议树节点。切换数据源不继承选择，切换包号不继承字段。 |
| VMware 目标 | `--vm-name` `--vm-device` | 在摘要或控制台选虚拟机，在设置页选设备。显式指定名称和活动标签时，两者必须指向同一台虚拟机。 |

命令行保留原先无歧义的缩写。`--u`、`--pr`、`--co`、`--v` 仍分别指 `--username`、`--preset`、`--command`、`--view`，`--ac` 至 `--active-` 仍指 `--active-tab`。清单使用完整字段名。Xshell、VMware 摘要和控制台、Navicat 查询、IDEA 和 Eclipse 共用 `--tabs`、`--active-tab`，每张图只展示活动标签的内容。

| 预设或样式入口 | 可选的显式视图 | 对应输入与实现 |
| --- | --- | --- |
| 未指定预设，或通用主题 | `editor`、`terminal` | 代码或日志，Pillow。结构化结果按已有规则推导 Navicat，不能混用通用主题。 |
| `vscode-light`、`vscode-dark` | `editor`、`terminal` | 编辑区高亮或普通终端。只有内容区域。 |
| `idea` | `editor`、`terminal`、`run`、`debug`、`project` | 普通编辑区和终端用 Pillow。带标签的编辑区、Run、Debug 和独立项目树用 Windows 深色模板。 |
| `eclipse` | `editor`、`run`、`debug`、`project` | 始终使用 Windows 浅色模板。默认显示 Java 编辑器，独立 `project` 显示 Package Explorer。 |
| `jupyter` | `notebook` | 无其他格式或风格指定时按 `.ipynb` 后缀识别。显式 `--preset jupyter` 也可展示单段代码。 |
| `wireshark` | `packets`、`list`、`details`、`bytes` | 默认三窗格。场景 JSON 提供字段和字节位置，单独列表可用 CSV/TSV，字节区可用十六进制文本。 |
| `vmware`、`vm` | `console`、`summary`、`settings` | 默认控制台。场景 JSON 描述虚拟机、硬件和画面。控制台也接受原始日志或本地截图。 |
| `doubao` | `chat` | 新对话、单条提问或 JSON 多轮图文消息。 |
| `qwen`、`yuanbao` | `chat` | 明暗主题、思考摘要和文件名，元宝支持 `sources` 引用卡片。 |
| `wenxin` | `chat`、`agent`、`image` | 默认对话，另有智能体和图片记录。 |
| `xinghuo` | `chat`、`agent`、`knowledge` | 默认对话，另有智能体和知识库。 |
| `bailian` | `workflow` | 流程图、节点参数和试运行记录。 |
| `wanxiang`、`kling` | `image`、`video` | 万相默认 `image`，可灵默认 `video`。每条记录单独判断参考图。 |
| `deepseek`、`kimi` | `chat` | 深色或浅色，支持同一份对话与本地附件。 |
| `coze` | `chat`、`agent`、`workflow` | 对话、智能体编排和预览、工作流画布和试运行记录。 |
| `jimeng` | `image`、`video` | 默认 `image`。提示词草稿与作品记录分开，可用静态图片作视频封面。 |
| `haimian` | `custom`、`agent` | 默认 `custom`。歌词编辑、创作对话、歌曲列表，播放控件仅供展示。 |
| `pycharm` | `editor`、`terminal`、`run` | Run 对未格式化日志识别异常和退出状态。显式终端不追加 Run 诊断。 |
| `devcpp`、`keil` | Dev-C++ 为 `run`，Keil 为 `build` | 分别使用现有运行窗口文字和编译诊断。 |
| `cmd`、`powershell`、`ubuntu`、`mysql` | `terminal` | 普通会话文本。`mysql` 可接字符表格格式化结果。 |
| `python-idle` | `editor`、`terminal` | Python 高亮或解释器会话文字。未提供的 `>>>` 不自动编造。 |
| `navicat`、`navicat-dark` | `editor`、`result`、`structure`、`messages`、`terminal`、`query` | 前四种默认用 Pillow。带标签的编辑区和 `query` 使用查询模板，SQL 默认 MySQL。`terminal` 使用纯文本命令列模板。 |
| `xshell` | `terminal` | 浏览器重放，一或两侧，`session` 或 `none`。客户端暂限 Windows 外观。 |

这张表只约束**明确指定视图**的请求。旧预设既能表示软件风格，也能充当普通文本配色。旧的 `--preset cmd --lexer python`、`--preset navicat --ansi`、`--mysql-table --preset cmd` 和 `--mysql-table --theme dark` 继续按原方式出图。内部给这类请求绑定通用内容和原样式，别从“能套配色”推断“已经实现软件界面”。保留 `light`、`dark`、`ubuntu`、`bw`、`navy`、`paper`、`graphite` 七种通用主题。`--theme ubuntu` 和 `--preset ubuntu` 仍有各自的字号、行距、调色板和字体规则。

同一套绘制能力可以对应多个选项。`result` 和 `structure` 分别解析导出数据，交给同一个网格绘制器。`terminal` 在 IDEA 中对应普通日志，在 Xshell 中对应完整终端流。IDEA 与 Navicat 的 `editor` 默认及 `none` 保持普通文字图，`session` 和 `workspace` 使用各软件的浏览器模板。

<a id="resolve"></a>
## 2. 怎样确定一张图的内容

### 选择顺序

1. 先记录显式选项。输入、输出、互斥、类型、数值边界和显然不成立的组合先校验。缺少结果文件、冲突的右侧来源、非法外框等错误无需启动浏览器。
2. 区分资料来源和展示方式。`--sql-file` 表示按语句展开，`--input query.sql` 仍为一个文件。语句拆分与结果数量核对完毕后，按顺序逐条读取对应的结果。不同语句要搭配不同种类的结果时沿用分项清单。
3. 识别视图和布局。`--view result`、`structure`、`messages` 分别对应旧 `--grid`、`--structure`、`--messages`。普通 `query-result` 上方固定为 SQL，下方默认 `result`。`--view query` 使用浏览器，`--result` 可独立传入，配合 `--layout query-result` 时至少需要一份结果。未指定预设时 `query` 默认选用 Navicat 浅色。
4. 省略视图时 Xshell 默认 `terminal`，VMware 默认 `console`，Eclipse 默认 `editor`，其余按各自的视图定义选择。`terminal`、`run`、`debug`、`build` 的主输入按日志读取。IDEA 和 Eclipse 的 `run` 和 `debug` 可另传源文件或源码，此时 `--lexer` 只指定源码语言，`--ansi`、`--plain-text`、`--decode-escapes` 只处理日志。只给源码时保留空控制台。独立 `editor` 的主输入就是源码，关闭自动 ANSI 识别。`project` 接受 `--project-tree`、`--input`、`--text` 三种来源中的一种，后两者可用每行一条路径的文本或嵌套 JSON。
5. 确定系统、字体和配色。校验外框、可选项、布局与资源预算，再生成只读计划。模板缺失、平台未实现或依赖缺失时说明具体组合与可用选项。保留原因和来源供测试及诊断，正常成功输出不增加调试信息。

**显式视图的输入约束。** `editor` 不接 `--ansi`。只有系统终端可用 `--command`。`result`、`structure`、`messages` 只接各自的结构化数据或消息日志。组合时 `--lexer` 仅作用于上方 SQL。`--mysql-table` 只配普通文字终端。`--sql-file` 可逐句生成 SQL 编辑区、普通组合图或 Navicat 查询工作区，带结果时需逐句配对。省略 `--view` 沿用旧限制。

### 旧推断必须保留的细节

- 文件读取按 UTF-16 BOM、UTF-8 BOM 兼容解码、本机首选编码、GB18030、UTF-16 的现有顺序处理。保留源文件名、后缀和裸回车。`--decode-escapes` 一次展开，默认只转换识别出的字面 ANSI 样式或清行前缀。模拟命令和路径始终按字面显示。
- 旧自动模式按显式语言、预设默认语言、文件名寻找词法分析器。没有显式语言、纯文本或 ANSI 时，真实 SGR、清行、退格或裸回车可覆盖推断的语言。字面 `\033[` 等前缀只在无分析器或纯文本分析器时触发。纯文本及普通代码去掉一次结尾换行。Xshell 保留结尾换行和多行光标移动。
- `--command` 可单独出图。`--shell`、`--username`、`--hostname`、`--cwd` 仍要求有命令。格式化数据、SQL 文件及组合图不接受命令和完整转义。普通 SQL 高亮保留原先的通用文本行为。
- 显式字体优先。没有预设和系统覆盖时继续用 `light`、字号 18、额外行距 4。Tab 默认 4 列，缩放 1，DPI 300。Pillow 字号按缩放取整，行距可为零。最大显示列至少 2，分页数为正整数，缩放为有限正数。各引擎独有的限制留在对应视图中。

### 系统、客户端与字体的决策表

| 情况 | 提示符与配色 | 字体与界面 |
| --- | --- | --- |
| 旧命令，无 `--ui-os` | 有命令时沿用 `--os` → 目录 → Shell → 预设。无命令时只取显式系统。 | Pillow 沿用该系统的字体候选，含从命令推导的系统。Xshell 保持原有浏览器字体栈。 |
| 明确 `--ui-os` | `--os` 和原线索决定提示符。通用终端缺少指定配色时，按客户端选 Windows PowerShell、Linux Ubuntu 或 macOS 浅色。明确编辑区默认浅色。仅指定客户端不推断远端系统。 | 客户端选择字体和控件。IDEA、PyCharm 仍优先 JetBrains Mono。网格按平台优先 Segoe UI、Helvetica Neue 或 Noto Sans。 |
| 客户端和终端不同 | Windows 上的 Xshell 可以模拟 Linux Bash，macOS 上的 IDEA 也能显示 Windows PowerShell。 | 固定客户端，切换远端不得改变客户端标签、字体和尺寸策略。已有日志原文保持不变。 |
| 客户端未实现或信息冲突 | `--os linux --shell cmd` 与 Windows 路径配 Linux 等冲突报错。无法判断模拟提示符时提示补 `--os`。 | `--preset xshell --ui-os macos` 明确说明仅有 Windows 风格。需要显示远端 macOS 时使用 `--os macos`。 |

Pillow 的 `--ui-os` 与 `--os` 都接受 `windows`、`linux`、`macos`，三种客户端只提供字体和默认配色差异。21 套 GUI 的客户端外观固定为 Windows，Xshell 和 VMware 文本控制台支持 `--os`。Navicat 命令列直接展示文本，不接受 `--command` 或 ANSI。显式预设或主题优先于系统默认配色。仅指定客户端时，已识别的代码和纯文字使用普通浅色，`--command`、ANSI 或明确的普通终端使用上表终端配色。数据库视图沿用现有默认软件。

盘符和 UNC 识别为 Windows，`/home`、`/Users` 按目录边界识别，避免误判 `/homework`。Windows 用 CMD 或 PowerShell，Linux 与 macOS 均支持 Bash、Zsh。保留 root 的家目录、`#`、`~` 和 Xshell 活动标签主机名。未写 `--ui-os` 时，Windows 默认 PowerShell，显式 CMD 时使用 CMD 配色。Linux 默认 Ubuntu，macOS 默认浅色。保留 [Dev-C++ 的 Windows 字体回退](../scripts/presets.py#L126)。

Xshell 当前 `--command`、`--os` 和 `--cwd` 只描述左侧。右侧 `--right-input` 或 `--right-text` 原样展示，`--clock` 固定模拟 Linux 的 `date`，时间取渲染机本地时区。即使左侧是 Windows 也不改变右侧的格式。内部把现有左右参数转成一到两个窗格。每个窗格持有日志、环境、活动标签和红框，工作区持有分屏比例、焦点和共同高度。`frame=none` 只隐藏标签，活动名称仍参与提示符生成。将来若两边都要独立生成命令行，可扩展清单中的窗格配置，当前不新增一整套 `--right-os` 等参数。

<a id="batch"></a>
## 3. 批量继承与错误处理

**不写版本的旧清单按旧规则执行**，保留原有成功结果、失败顺序和已知继承限制。按视图继承、`view`、`ui_os` 和非 Xshell 的 `frame` 使用顶层 `"version": 2`。不自动改写用户文件。未知版本直接报错。两种清单只在输入合并处有差异，后续计划和渲染完全相同。命令行单图可直接使用新选项。

### 新版清单示例

```json
{
  "version": 2,
  "defaults": {"preset": "cmd", "split_lines": 35, "scale": 2},
  "items": [
    {"text": "OK", "output": "out/cmd.png"},
    {"preset": "xshell", "ui_os": "windows", "os": "linux", "input": "hive.txt", "right_text": "[root@master ~]# date", "output": "out/session.png"},
    {"preset": "navicat-dark", "view": "result", "input": "result.csv", "output": "out/table.png"}
  ]
}
```

上例按清单与 `examples/hive.txt`、`examples/result.csv` 同目录设计。预期输出为 `cmd-001.png`、`session.png`、`table.png`。缩放三项共享。默认分页属于普通文本的显示行，Xshell 按末屏显示，表格按数据记录分页，均不继承该 35 行。要按 35 条记录分页，在表格项上显式写 `split_lines`。

### 怎样合并

1. 入口保留每个字段的值与来源，包括未填写、默认值和本项显式值。命令行使用缺省哨兵或 `argparse.SUPPRESS`，以免解析器默认值盖过软件默认值。JSON 直接转换到同一种类型，不再回拼命令行。
2. 先处理来源、输出、样式、解析模式和右侧来源的同组替换。列表整体替换，不拼接。`false` 可关闭继承的开关。V2 可用 `null` 清除一项继承值。`command:null` 同时清除提示符附属默认项，`layout:null` 明确撤销组合及其继承的结果文件。显式值之间的矛盾始终报错。
3. 再确定目标软件和视图。切换到另一软件时，移除原软件专属的默认视图与控件。切换同一软件的明暗样式保留兼容视图。显式视图优先于继承的模式。若显式视图要求特定软件而继承的预设不兼容，要求本项同时选对预设，避免猜测。
4. 判断选项是否可以继承。缩放和 DPI 跨软件共享。排版只继承目标支持且单位相同的值。分页区分显示行和记录，折行区分整行和单元格。命令只在可模拟命令的内容中共享。右侧标签、比例、右侧焦点和右侧红框依赖第二个窗格。仅移除失效的继承值，显式不适用的同名参数报错。
5. 输入、SQL 文件、结果文件和输出目标有数据含义。禁止因切换引擎悄悄丢掉仍有效的数据来源。失去对应语句或布局的结果文件要求显式替换或清除。最后校验输入完整性、类型、范围及每个依赖，报错指明第几项、字段来源和建议改法。

V2 需要区分**软件附属设置**和**用户给的内容**。切走 Xshell 可移除继承的模拟时钟，若继承的是右侧实际文件或文字，则要求显式替换或设为 `null`。切换主输入不自动套用旧的结果文件。显式改写 SQL 来源后，组合图需再次指定对应的 `result`，即便文件名相同也要确认配对。未知键、拼错的字段、非法枚举和不合类型的值始终报错，不能利用“未继承”吞掉输入错误。

切换软件时清除原软件的标签及活动编号。更换结果文件列表时重置继承的活动结果和选区，仅切换结果编号时重置旧选区。替换 Java 源码时清除继承的当前行、断点和变量，单项重新指定的标记保留。切换项目、标签列表、活动标签或当前行时，Eclipse 清除继承的 `variable`。切换项目或关闭工作区侧栏时清除继承的 `project_tree`。切入或退出 `project` 时清除原视图的主输入，避免把树的 JSON 当成源码或日志。批量可用数组给 `tabs`、`tables`、`project_tree`、`breakpoints`、`variable`、`result` 传多个值。真实文件路径相对清单目录，侧栏里的路径相对展示的项目根目录。

| 旧清单或单项示例 | 无版本清单 | V2 清单 |
| --- | --- | --- |
| 默认 `cmd + split_lines`，单项切 Xshell | 继承分页后报错 | 丢弃继承的分页，显式要求分页仍报错。 |
| 默认 `xshell + rows`，单项切 CMD | 清除 `rows` | 保持。显式 `rows` 仍报错。 |
| 默认 `navicat + mode:grid + select_cell`，单项切 CMD | 继承网格后报错 | 清除网格和选中坐标，按该项内容渲染。 |
| 默认 `xshell + clock + right_tabs`，单项 `clock:false` | 遗留右侧标签后报错 | 无其他右侧数据时回到单屏，清除依赖右侧的默认项。 |
| 默认 `clock:true`，单项给 `right_input` | 右侧使用实际文件 | 不追加模拟日期或默认日期红框。 |
| 默认 `xshell + right_input`，单项切 CMD | 自动清除右侧来源 | 提示显式指定 `right_input:null`，防止遗漏一份日志。 |
| 默认 SQL 及其 `result`，单项替换 SQL | 沿用旧结果 | 提示重配 `result`，或用 `layout:null` 回到独立 SQL。 |
| 默认 `navicat-dark`，单项 `theme:light` | 清除预设 | 保留同组替换。两者显式同传报错。 |
| 默认有 `command`、`username`、`text`，单项只覆盖 `text` | 继承命令和用户名 | 保留。单项 `command:null` 可取消模拟命令和附属默认项。 |

旧模式键保留 `auto`、`code`、`plain`、`plain_text`、`ansi`、`grid`、`structure`、`messages`、`mysql_table`。旧 `auto` 和 `code` 都不强制语言。显式模式、布尔开关或 `lexer` 覆盖同组旧默认项。清单接受 UTF-8 BOM，`items` 是非空对象数组。路径相对清单目录，绝对路径和 `~` 仍有效。`result` 可按顺序传路径数组，标签和标注可传非空字符串数组。`cwd` 为目标系统的显示字符串，永远不对它做本机路径解析。

<a id="modules"></a>
## 4. 模块和数据交接

### 实际目录与职责

稳定的绘制模块保留原路径。新模块负责输入合并、计划、软件适配、引擎调度和输出。

```text
scripts/
  render_snippet.py          直接执行入口、请求迭代、错误与退出码
  cli.py                     参数声明和帮助
  batch.py                   清单解码、版本兼容、来源和相对路径
  core/
    request.py               请求、来源、字段分组及基础类型
    plan.py                  决定内容、视图、环境、布局和输出规则
    session.py               调度引擎、关闭生成器、补充报错位置
    output.py                命名、查重、PNG 与 DPI、成功提示
  content/
    source.py                编码、单次转义和语言识别
    project.py               路径列表、嵌套节点、模块、折叠和文件状态校验
    notebook.py              nbformat 4、单元格筛选、合并输出流
    notebook_rich.py         Markdown、表格节点、PNG 和 JPEG 图片校验
    scene.py                 场景字段类型和字符串数组校验
    display.py               字形簇、显示列、Tab、单元格折行
    messages.py              状态与原文，颜色由视图决定
    scene.py                 场景对象与字符串数组校验
  apps/
    catalog.py               软件、别名、支持的视图与适配函数
    editor.py                共享标签校验、字体设置、源码样式片段
    navicat.py               查询工作区、数据库视图、上下组合、命令列配置
    java_workspace.py        源码与日志分离、运行配置、断点和当前行
    idea.py                  IDEA 深色配色、运行图标和编辑器配置
    idea_project.py          展示路径、项目树层级、同名文件区分和标签定位
    eclipse.py               Java 高亮、大纲、当前方法、控制台标题与调试变量
    eclipse_project.py       源目录、默认包和按包名平铺的包浏览器
    jupyter.py               笔记本、代码片段、静态结果和按单元格分页
    creative.py              中文创作场景、字段校验和本地图片加载
    workflow.py              扣子和百炼共用，校验节点、连线、试运行字段，按依赖关系分列
    xshell.py                会话与窗格配置，标签和标注校验
    vmware.py                虚拟机库、活动标签、硬件选项、终端和本地屏幕图
    wireshark.py             标准导出列、原始包号、协议树与字节范围校验
  engines/
    pillow.py                复用 fonts、parsers、terminal、pages、renderer、grid、sql_output
    browser.py               Playwright 生命周期、离线页面和截图
  prompts.py                 系统、路径和模拟命令
  presets.py                 普通预设及字体候选
  console_styles.py          运行和编译诊断上色
  grid_data.py               保留文本精度的记录模型
  sql_split.py               SQL 语句拆分
  sql_tables.py              表结构归一、MySQL 文字表格
gui/
  xshell/                    会话标签、分屏、聚焦状态
  vmware/                    Windows 工作台、虚拟机摘要、客户机画面、硬件设置
  wireshark/                 数据包列表、协议详情、十六进制和 ASCII 同步高亮
  navicat/                   Windows 命令列、菜单和工具栏
  navicat/query/             主工具栏、数据库树、查询编辑器和结果标签
  idea/                      项目树、文件标签、Run 和 Debug 面板
  eclipse/                   浅色工作区、包浏览器、大纲、控制台和断点调试面板
  jupyter/                   Notebook 7 工作区、单元格、表格、图表和回溯
  doubao/                    图文消息、新对话和侧栏
  jimeng/                    图片与视频记录、创作编辑框
  haimian/                   自定义与 Agent 写歌、歌曲列表
  deepseek/、kimi/           首页、历史侧栏、图文对话和输入区
  coze/                      对话、智能体编排与预览、工作流画布及试运行面板
  qwen/、yuanbao/            千问与元宝，附件、思考摘要及元宝引用来源
  wenxin/、xinghuo/          文心和星火对话、智能体，文心图片与星火知识库
  bailian/                   百炼工作流画布、配置和试运行
  wanxiang/、kling/          图片和视频创作面板与作品记录
  components/dialogue.js     千问、元宝、文心和星火共用的消息与附件卡片
  components/rich.js         对话界面和 Jupyter 共用的白名单富文本节点
  vendor/xterm/              固定版本、校验信息及许可证
  components/font.js         共享本机字体加载
  components/terminal.js     xterm.js 重放、字符格测量、末屏定位和红框标注
  components/editor.js       共享高亮片段到文本节点的转换
```

简单配色作为一条数据记录。只有依赖窗口结构的软件才有 `gui/<软件>/`。模板路径和调用函数来自[本地定义表](../scripts/apps/catalog.py#L59)，不接受清单指定的任意路径或脚本。

### 依赖方向与接口

| 交接对象 | 最少需要的内容 | 避免的依赖 |
| --- | --- | --- |
| `Request` | 项号、基础目录、规范化字段、各字段来源 | 不包含 `argparse.Namespace`、浏览器或字体实例。 |
| `ViewSpec` | 软件、视图、客户端能力、可用外框、专用参数和模拟提示符支持。可选的 `Template` 描述模板、尺寸默认值和适配函数。 | 静态定义不导入 Playwright，不读取用户文件。 |
| `RenderPlan` | 内容或输入引用、软件与视图、外框、组合关系、客户端及终端环境、样式、引擎、边界规则、输出目标和可选语句号 | 只读，页数和实际像素留给测量阶段。不要让每个引擎重新猜参数。 |
| `RenderSession` | 本次调用共享的已写路径、可替换时钟、按需启动的浏览器 | 生命周期只覆盖一次调用。不同清单之间不共享页面、光标和已写路径。 |
| `Page` | 可选页号、按需绘制本页的方法 | 先查重，再调用 `draw()` 取得 Pillow 图像。绘制函数不拼文件名、不打印成功信息。 |

下面是 V2 入口和调度器的交接顺序，省略错误处理。对外接口为 CLI 和清单。现行实现见[渲染命令](../scripts/commands/render.py)与[调度器](../scripts/core/session.py)。

```python
with RenderSession() as session:
    for request in read_requests(argv, parser):
        for plan in make_plans(request):
            with closing(session._pages(plan)) as pages:
                for page in pages:
                    session.output.save(plan, page)
```

`make_plans` 校验请求，识别输入并按语句生成计划。Pillow 用 `layout_pages` 确定分页。GUI 默认每份计划一页，模板可通过 `paginate` 按完整单元格生成多页。浏览器启动、测量和截图延后到 `draw()`。`Output.save` 先计算文件名并查重，写入成功才记录路径和打印成功提示。迭代提前终止或写入失败也会关闭生成器、页图和页面。

计划生成器按软件和视图查表。调度器调用 `template.configure` 将计划转换为所选视图的参数。绘制代码读取已解析的计划。新增模板时要同时核对批量继承规则，尤其是可共享的宽度、会话来源和模拟命令。

### Windows 工作区如何接入

| 位置 | 共享内容 | 留给软件自己决定的内容 |
| --- | --- | --- |
| Python 适配 | 窗口宽度、缩放、客户端、主题、数据类型校验 | 将会话、标签、目录、选中项等真实数据转换成可序列化的配置。只发送当前视图需要的字段。 |
| 浏览器运行 | 离线页面、资源地址、错误转换、等待就绪、尺寸检查、截图、清理 | 模板入口、异步渲染函数和截图根节点由本地定义表指定。Xshell 继续使用 `renderXshell` 和 `#workspace`。 |
| HTML、CSS | 平台基础字体、控件尺寸、颜色等有实际共性的样式变量 | 应用内的按钮、标签、菜单、间距和图标布局。按目标版本记录参考依据，避免把 Xshell 标签样式强加给其他软件。 |
| 视图组件 | [Python 高亮片段](../scripts/apps/editor.py)、[浏览器文本节点](../gui/components/editor.js)与[终端重放](../gui/components/terminal.js#L84) | IDEA、Eclipse 与 Navicat 共用源码行。Xshell 与 VMware 共享 xterm.js 测量和标注，各自设置字体、光标和配色。 |

整张图由一个引擎负责最终布局。普通 `query-result` 保留 Pillow 的上下组合。Navicat 查询、IDEA 和 Eclipse 工作区由浏览器统一排版源码、树、工具栏和底部面板，再截取 `#workspace`。参考版本、界面语言和选用风格见[架构与用法](architecture-v2.md)。

### 两条任务如何贯穿这些模块

| 步骤 | `xshell + frame:none + right_input` | `sql_file + query-result + split_lines:20` |
| --- | --- | --- |
| 请求 | 读取两个日志来源，保留左、右标注和各自标签 | 读取 SQL 文件路径、按序排列的导出文件和输出基名 |
| 计划 | 一个 `terminal` 视图，双窗格，无标签，使用浏览器和视口边界 | 拆为每语句一个计划。上方编辑区，下方默认结果网格，Pillow 绘制 |
| 测量 | xterm.js 写入原始终端流，按真实字格计算折行和终端高度 | 每条语句的 SQL 图绘制一次，结果整表定列宽，按 20 条记录分页 |
| 输出 | 直接截取 `#workspace`。保留分屏槽和焦点光标，不裁掉空的终端格 | 第一条语句若有 21 条记录，生成 `q-001-001.png`、`q-001-002.png`。第二条从 `q-002-001.png` 开始 |

两个引擎只共用能无损复用的数据。Pillow 使用带样式片段和真实字体测量。xterm.js 需要原始控制序列及光标状态。网格保留字段、空值和数值对齐信息。消息保留文本和状态。先不要把所有输入强制转换成 HTML、像素坐标或带颜色的字符串。

<a id="runtime"></a>
## 5. 渲染与资源约束

### 零外边距的四种边界

| 图像 | 最终有效边界 | 需要防止的回归 |
| --- | --- | --- |
| 代码、文字、普通 ANSI、独立消息 | [实际墨迹和装饰](../scripts/renderer.py#L90) | 负字距、斜体、下划线、删除线、彩色空格和回退字形都算内容。无墨迹时 1×1，有行号时保留行号。 |
| 网格与表结构 | [最外侧网格线](../scripts/grid.py#L92) | 内部单元格留白保留，外侧无空白。每页列宽一致、重复表头、全局记录号连续。 |
| 查询组合 | [上下两块的并集](../scripts/sql_output.py#L15) | 左对齐，较窄的网格拉宽到 SQL 宽度。保留内部间隔，消息增加分隔线。禁止对成品再次裁边。 |
| GUI 会话 | [工作区节点](../scripts/engines/browser.py#L45) | 保留会话宽度和空行。Xshell 的[终端内距](../gui/xshell/index.html#L10)和[分屏槽](../gui/xshell/shell.css#L18)、Navicat 的[滚动条](../gui/navicat/console.css#L22)属于内容。1 倍下隐藏控件分别减少 26 和 58 像素，主体不变。 |

### 内容与分页

- 按字形簇处理中文、组合字符、宽字符、emoji 和跨样式的 Tab。共享显示列运算，文本等宽网格与比例字体表格分别测量像素。保留 Fontconfig 字体集索引、逐簇回退、缺字提示和跨颜色字形缓存。明确指定的字体不可用时给出诊断。
- 普通终端保留单行回车、退格、清行及 ANSI 样式。Python 不提前重放 Xshell 日志。PyCharm 和 Keil 的诊断规则只对相应的未着色日志生效。普通文本显式指定颜色时不叠加诊断着色。
- [导出数据](../scripts/grid_data.py) 保留小数精度、前导零、指数写法和空串。CSV、TSV 的 `NULL`、`\N` 与 JSON 的 `null` 是空值，JSON 字符串 `"NULL"` 是文本。校验表头、矩形行、带引号换行、对象字段顺序及无记录结果。
- 表结构接受中英文字段和 `SHOW FULL COLUMNS`。保留主键、可空性、长度和精度的推导，避免拆坏 `enum`、`set`。消息保留原始日志、错误或成功、影响行数和时间已有的互斥约束。不补造成功记录、运行结果或耗时。
- [SQL 拆分](../scripts/sql_split.py) 保持引号、转义、注释、MySQL `DELIMITER`、PostgreSQL 美元引用与错误位置。普通 SQL 的末句可以省略分号。自定义终止符缺失、引号未闭合、语句数与结果数不一致，都在该文件首张出图前失败。后续语句的结果读取失败时，已完成的图保留。

| 类型 | `max_columns` 的单位 | `split_lines` 的单位 | 行号和选中规则 |
| --- | --- | --- | --- |
| 文本、普通日志、独立消息 | 整行显示列 | 折行后显示行 | 跨页连续，行号宽度按总行数预留。 |
| 网格、表结构 | 单元格显示列 | 数据记录 | 固定记录号，旧 `line_numbers` 接受但无额外效果。选中只出现在目标页。 |
| MySQL 字符表 | 单元格显示列 | 数据记录 | 每页重复表头和边框，仅末页给行数或 `Empty set`。可选行号按实际文字行累计。 |
| SQL 组合 | SQL 整行及下方相应内容 | 只分页下方结果 | 每页重复 SQL，行号只加在 SQL。下方是消息时禁止选中单元格。 |
| Xshell 和 VMware 文本控制台 | 按窗格宽度测实际字符格 | `rows` 指定物理末屏，VMware 自动高度至少 24 行 | 不接受普通折行、分页、行号、纯文本或词法分析器。显式 `ansi` 继续可用。 |
| VMware 图片控制台 | 本地 PNG/JPEG 按可用宽度等比显示 | 保留完整画面 | 仅嵌入静态截图，禁止叠加日志、提示符、红框或指定末屏。 |
| Wireshark | 依可用宽度每行显示 16、8、4、2 或 1 字节 | 以选中项为中心截取可见区域 | 三窗格列表和详情各显示最多 18 行，单独渲染各最多 56 行。长字段用省略号。 |
| Navicat 命令列 | 按视口宽度及实测字符格折行 | 整段会话一张图 | 纯文本保留内部空行、Tab 和已有提示符，去掉一次末尾换行。 |
| Navicat 查询 | 按编辑区宽度折行，超宽表按列分组 | 一个工作区一张图 | 行列以活动结果表的原始坐标为准。没有结果时省略底部面板。 |
| IDEA 编辑器、Run、Debug | 源码与控制台各自折行 | 一个工作区一张图 | 断点与当前行跟随源码逻辑行，控制台换行和 ANSI 不影响它们。 |
| IDEA 独立项目树 | 按目录层级缩进，每个可见节点一行 | 根据可见节点数定高 | 默认选中根，折叠目录隐藏其后代。明确选中隐藏节点会报错。 |
| Eclipse 工作区 | 源码行号、选中范围和调试标记均基于逻辑行 | 一次展示一个编辑区和当前面板 | `run` 和 `debug` 分别展示运行输出和暂停前日志。项目树也可独立输出。 |

### 浏览器边界

- 按需导入 Playwright。一个批次最多启动一个 Chromium，每张图使用独立离线页面，异常也关闭。使用打包的 HTML、CSS、脚本和本机已装字体，保留 [CSP](../gui/xshell/index.html#L5)、文本节点写入以及 [xterm.js 版本和许可证](../gui/vendor/xterm/README.md)。不连接远端、不执行命令或 SQL。依赖缺失时提示 `requirements-gui.txt` 与 `python3 -m playwright install chromium`。
- 保留 [Xshell 与 VMware 共用的测量顺序](../gui/components/terminal.js#L84)。等待字体、终端写入回调和刷新后的两帧，再按可见逻辑行定位红框。中文软折行算一条，行号从 1 开始，区分大小写。找不到目标报错。Xshell 时间模式可注入固定时钟做测试。右侧实际会话永远优先按其原文展示。
- 单屏默认宽 1024、字号 16，双屏默认宽 1440、字号 20、左侧 72%、焦点在右。宽度 240–8192，分屏比例 20–80，字号 6–96，额外行距 0–96。自动高度最多 512 行，固定 `rows` 为 1–512 并提示发生截尾。缩放后任一边不超过 16384 像素，面积不超过 6400 万像素。
- [Navicat 命令列](../gui/navicat/console.js#L44)默认宽 600、字号 13，按字形簇处理宽字符、换行与制表符。其 `session` 外框显示菜单与工具栏。
- [Navicat 查询](../gui/navicat/query/query.js)默认宽 1160，最小宽 640，默认 `workspace`。`session` 保留查询标签与查询工具栏，隐藏主菜单、主工具栏和树。`none` 只保留 SQL 与已有结果。
- [IDEA 编辑与运行工作区](../gui/idea/idea.js)默认宽 1080，最小宽 480，Run 和 Debug 默认 `session`。`workspace` 增加工具窗口边栏，有源码时增加项目树。`none` 隐藏工具栏。IDEA 工作区和 Navicat 查询默认字号均为 14，宽度按缩放前的 CSS 像素计。
- [IDEA 项目树](../scripts/apps/idea_project.py)使用 Windows 路径规则，按层合并 `--tabs` 与 `--project-tree`。文件夹优先，同类条目保持输入顺序。仅有文件名且未指定目录时沿用平铺样式。输入项目绝对路径时，根节点旁显示完整路径。标签同名时给出可区分的父目录，侧栏按完整路径选中。项目树较长时将选中项滚动到可见区域。
- [Eclipse 工作区](../gui/eclipse/eclipse.js)默认宽 1920，最小宽 480，字号 16。独立包浏览器默认宽 480，最小宽 240。宽度小于 1120 时普通工作区隐藏 Outline，调试时把 Variables 放到左侧下方。有源码时默认用 `workspace`，独立包浏览器与纯日志默认用 `session`。
- [Jupyter 工作区](../gui/jupyter/notebook.js)默认宽 1120，最小宽 360，字号 14。原始 HTML 表格仅保留允许的结构和文本，Markdown 图片保留说明文字，静态输出图片只接受校验后的内嵌 PNG、JPEG。截图前等待图片解码。不会运行单元格、外部脚本或交互组件。
- [Eclipse 大纲与调试信息](../scripts/apps/eclipse.py)按 Java 词法片段和行号识别常见声明，复杂语法可能与 Eclipse 的完整语义分析有差异。[包浏览器](../scripts/apps/eclipse_project.py)按源目录和包名平铺。渲染器不读取本机 JRE、工程元数据或调试进程，示例的 JavaSE-21 和主线程用于界面模拟。
- 独立 `project` 只接受 `frame=none`，默认宽 472、字号 13。`java` 或 `kotlin` 下连续无分支的中间包合并为点分名称。用 `module` 标注模块别名，`expanded` 控制展开，`selected` 指定唯一选中项，`status` 控制文件颜色。只解析提供的[节点数据](../examples/finance-tree.json)，不扫描工程目录或查询 Git。

### 资源、写入和失败语义

网格单页、组合成品和所有 GUI 均有 6400 万像素限制。普通文字沿用原有行为。GUI 超限时可降低缩放或拆分输入，长表可选 Pillow 分页。分页只控制图片内存，整份源文本、完整表格测宽和终端流仍可能占用较多内存。

输出路径按 `Path.resolve()` 跨引擎查重。逐页检查，第一次冲突即停止，保留此前成功页。沿用可覆盖批次开始前已有文件的行为。保留 `.PNG` 等扩展名大小写，语句号在前、页码在后，每段至少三位。即使只分一页，显式分页仍有 `-001`。保存成功才向标准输出打印 `Rendered <path>`。警告与错误走标准错误，保留参数及可预期输入错误的退出码 2。诊断增加清单项、语句、页或窗格位置，不回显整份输入。

批量按顺序执行。图片按页释放，字体及测量结果只在需要时缓存。跨任务缓存要有上限，先验证字体、字号、样式和缩放不串图。保留单次渲染的字形复用。当前不引入常驻服务、并行浏览器池、插件安装机制或在线资源下载。

<a id="release"></a>
## 6. 分阶段验收与回退

| 阶段 | 必做检查 | 可核对的交付物 |
| --- | --- | --- |
| P0 | 记录 Python、依赖、字体文件及集合索引、Chromium、xterm.js、区域设置。以同一环境运行旧代码，冻结命令成功与失败输入。 | 旧入口可恢复副本、基线清单、图片、标准输出和错误、测试通过和跳过数。 |
| P1 | 对照旧入口和新计划。测试直接执行与包导入、单条与批量、纯 Pillow 与完整 GUI 环境、旧参数和无版本清单。 | 每项的计划摘要、输出文件清单、尺寸、DPI、像素差异及错误对照。 |
| P2 | 按软件表生成有效和冲突组合。验证下列关键案例，确认 V2 清单无跨项污染。 | 新旧写法等价表、跨系统样图、混合批次报告，以及明确标为不支持的组合。 |
| P3 | 对照 Windows 界面，检查会话、菜单、树、编辑器与结果标签、调试工具栏、中文对齐和缩放。 | 参考图来源、样例输入、复现命令、实测截图和版本差异说明。 |

**P1 拆分顺序。** 每步可单独对照旧版并回退，不同时改绘制算法和参数含义。

1. 收拢[分页命名](../scripts/core/output.py#L28)、普通图片和 Xshell 的输出处理，统一查重和成功提示。
2. 把[浏览器启动与截图](../scripts/engines/browser.py#L15)从[窗格配置](../scripts/apps/xshell.py#L28)中分离。保留模板、浏览器默认参数和图片边界，验证普通任务无需浏览器。
3. 建立只读请求和计划。先用同一批旧请求同时生成旧参数摘要和新计划，比较推断差异。一次只让一个执行路径写文件。按普通文本、数据库、Xshell 的顺序替换调用。
4. 清单直接转换为请求。先复现旧的类型转换、别名和异常顺序，再删除回拼命令行和原来的重复分支。确认新旧输出一致后，才能开始 P2 的新规则。

**P0 基线。** 旧版 105 项测试全部通过。[三系统](../examples/terminals.json)、[数据库及控制台](../examples/database.json)、[Xshell](../examples/xshell.json) 共 14 项，实际重建 15 张 PNG。另有 6 张编辑器、网格和 Navicat 样图没有对应清单，仅作目测参考。

**V2 初版。** 134 项测试全部通过，无跳过。独立安装目录和全局技能均重建了这 15 张旧图和 [Windows 混合清单](../examples/windows.json)的 5 张新图。旧图与基线、新图与项目样图逐字节一致。测试环境为 macOS、Python 3.14.10、Pillow 13.0.0、Playwright 1.65.2、Chromium 159.0.8154.6。Windows 指模拟的界面风格，未在原生 Windows 客户端实测。

**工作区扩展。** 148 项测试全部通过，无跳过。[工作区清单](../examples/workspaces.json)新增 5 张图。独立副本和全局入口分别从空图片目录重建 25 张 300 DPI 的 PNG，两组逐字节一致。20 张旧图也与扩展前逐字节一致。示例另用 Java 21 运行源码核对日志，用内存 SQLite 核对两份查询数据。渲染入口只读取输入，未连接数据库或调试器。

**IDEA 项目树扩展。** 163 项测试全部通过，无跳过。[项目树清单](../examples/idea-projects.json)增加独立项目树、Run 和 Debug 三张图。财务系统示例含项目根在内共 26 行，按两倍缩放输出 944 × 1254 像素。独立安装和全局入口分别从空图片目录重建 28 张 300 DPI 的 PNG，两组逐字节一致，原有 25 张图与本次扩展前一致。

**Eclipse 扩展。** 175 项测试全部通过，无跳过。[Eclipse 清单](../examples/eclipse.json)新增 5 张图。Windows 实机用 Java 21 运行示例并在第 18 行暂停，核对 `sum=357.0`，继续后平均分为 `89.25`。运行和调试两张模拟图均为 1920 × 990。独立安装和全局入口从空图片目录各重建 33 张 300 DPI 的 PNG，逐字节一致，旧版 28 张图保持不变。

**负载复测。** 同机各运行两次，表中为复测耗时，单位为秒。首次测试的日志和表格耗时波动较大。两轮所有成图的 SHA-256 都与旧版一致。耗时受机器负载、字体、日志内容和实际图像尺寸影响。

| 任务 | 旧版 | V2 |
| --- | --- | --- |
| 万行日志，100 页 | 10.52、10.35 | 10.48、10.21 |
| 千行查询结果，20 页 | 1.83、1.84 | 1.90、1.87 |
| Xshell 双屏，4 张 | 6.68、6.54 | 6.61、6.37 |

**Jupyter 扩展。** 195 项测试全部通过，无跳过。示例 [scores.ipynb](../examples/scores.ipynb) 单独用 Python 内核运行并通过 nbformat 校验。重建图像只需读取保存的数据。[示例清单](../examples/jupyter.json)覆盖四种输出。独立安装和全局入口各重建 37 张 300 DPI 的 PNG，逐字节一致。

**中文创作界面。** 205 项测试全部通过，无跳过。[创作清单](../examples/creative.json)覆盖豆包新对话和图文消息、即梦图片和视频记录、海绵自定义和 Agent 写歌。6 张新增样图仅使用示例数据和本地插画。复验时保留 `examples/creative/` 下的输入图片，只清空副本 `examples/` 顶层的输出图片。独立安装重建的 43 张 PNG 均为 300 DPI，其中 37 张旧图与更新前逐字节一致。

**对话与扣子低代码。** 214 项测试全部通过，无跳过。[新增清单](../examples/assistants.json)共 10 张样图。离线 Chromium 验证了三款对话模板共用附件和 Markdown，扣子编排可切换到独立预览。工作流测试覆盖 480 和 1440 像素下的分支、汇合、节点边界和试运行面板。数据测试另查缺失端点、重复标识、环路和冲突状态。

**七款平台的离线界面。** 222 项测试全部通过，无跳过。[平台清单](../examples/platforms.json)覆盖 18 张图。浏览器检查包含千问的附件与思考摘要、元宝的引用卡片、文心的智能体与图片记录、星火的知识库。百炼使用 480 和 1680 像素的画布检查分支节点边界与重叠，另行核对节点配置和试运行结果。万相与可灵使用同一组参考图，逐条核对文生与图生标识。所有试运行、引用和作品记录均来自示例输入。

**Wireshark 三窗格。** 231 项测试全部通过，无跳过。[示例清单](../examples/wireshark.json)中的第 7 包选取域名，偏移 54 到 66 的 13 个字节在十六进制和 ASCII 两侧跨行高亮。第 8 包选取 `dns.a` 时自动展开 Answers，定位到最后 4 个字节。另测 480 像素宽的独立窗格、CSV 非连续包号和英文过滤栏。纯展示模式不连接网络、不解释过滤表达式、不解析抓包文件。

**VMware Workstation。** 242 项测试全部通过，无跳过。[九张样图](../examples/vmware.json)覆盖两个摘要、Ubuntu 桌面、带红框的终端和五个硬件设置页。[配置测试](../tests/test_vmware.py)检查虚拟机状态、设备数据、文件路径和清单切换。离线浏览器另查 480 像素窄窗、开机箭头、双光驱、软盘、ANSI 和屏幕图片比例。

**复现。** 在独立副本中运行以下命令。示例清单会把图写回各自的 `examples/`，不要用同一目录覆盖对照图。最后十份清单使用版本 2。

```sh
python3 -B -m unittest discover -s tests -v
python3 -B scripts/render_snippet.py --batch examples/terminals.json
python3 -B scripts/render_snippet.py --batch examples/database.json
python3 -B scripts/render_snippet.py --batch examples/xshell.json
python3 -B scripts/render_snippet.py --batch examples/windows.json
python3 -B scripts/render_snippet.py --batch examples/workspaces.json
python3 -B scripts/render_snippet.py --batch examples/idea-projects.json
python3 -B scripts/render_snippet.py --batch examples/eclipse.json
python3 -B scripts/render_snippet.py --batch examples/jupyter.json
python3 -B scripts/render_snippet.py --batch examples/creative.json
python3 -B scripts/render_snippet.py --batch examples/assistants.json
python3 -B scripts/render_snippet.py --batch examples/platforms.json
python3 -B scripts/render_snippet.py --batch examples/wireshark.json
python3 -B scripts/render_snippet.py --batch examples/vmware.json
```

**后续版本的回归标准。** 同一环境逐像素比较 RGB、尺寸及 DPI，动态时间固定。跨环境验证字形、对齐、标注和边界，记录字体差异。PNG 压缩字节不同但像素相同单列说明。基础依赖环境允许 GUI 测试跳过，完整验收环境需要查明每个跳过项。

- 验证 72 个公开选项、原有缩写、13 个 Pillow 预设、Xshell、Eclipse、Jupyter、Wireshark、VMware、7 个主题和所有 CLI 入口。覆盖 `--batch=file`、`--u student`、`--u=student`、`--pro Demo`、`--v debug`、无效参数返回 2、成功提示顺序和首错停止。单图与清单同参得到等价计划。
- 分别用普通终端和 Xshell 渲染同一份会话。覆盖真实 ESC 与字面转义、Windows 路径、裸回车、多行光标移动、末尾换行、中文、组合字符、emoji、跨颜色 Tab、缺字提示以及 1 倍与 2 倍缩放。
- 对 `frame=none` 的四种边界做像素检查。Xshell 隐藏标签、Navicat 隐藏工具栏后，主体均应逐像素一致。另测 Xshell 单屏双屏、焦点、显式字体、红框、固定时钟、末屏和超限错误。
- 用 Windows 风格的 Xshell 显示 Linux 会话，用 Pillow 的 macOS 字体配置显示 Windows 提示符。分别只换一侧，验证字体、提示符和目录互不误改。对 GUI 显式指定非 Windows 客户端时应报错。
- Navicat 检查树、活动查询、切换结果后的选区、空值和小数精度。IDEA 检查独立控制台、空日志、源码标签、单步工具栏、断点和当前行。两者都检查窄窗和输入中的 HTML 文本。
- [IDEA 项目树测试](../tests/test_idea_project.py)覆盖路径合并、重名定位、切换视图及无效节点。浏览器中复核 Maven 模块与包图标、文件颜色、折叠、选中项滚动、长路径裁切和独立截图尺寸。
- [Eclipse 测试](../tests/test_eclipse.py)覆盖默认包、Maven 源目录、注解、多类与多字段声明、日志标题和变量继承。浏览器中复查工作区分栏、独立编辑器与 Console、窄窗断点和变量值。
- 逐个执行批量反例。再测列表替换、空值清除、同组冲突、相对路径、跨引擎同名、语句编号叠加分页、999 之后的编号、第二条语句读取失败。确保已完成文件仍在。
- 导出数据覆盖空值、精度、空表、畸形输入、选中跨页和表结构。组合图覆盖表格、消息、结构三种下半区。SQL 语句数不匹配时当前项不生成文件。
- 缺少 Playwright 时普通任务仍成功。无效 GUI 参数不启动 Chromium。混合批次只启动一次浏览器，无网络请求、HTML 注入、跨图焦点残留或异常后页面泄漏。
- 同机比较万行文本分页、千行表格和多张分屏批次的耗时、峰值内存和浏览器启动次数。用旧版的多次测量结果判断波动范围，出现可复现的性能退化时定位原因。

[预设测试](../tests/test_presets.py#L12)锁定名称集合，[工作流检查](../tests/test_workflows.py#L141)会把每个 Pillow 预设用于 Python 高亮。[架构测试](../tests/test_architecture.py)、[清单测试](../tests/test_batch.py)和[工作区配置测试](../tests/test_workspaces.py)检查路由及参数。[笔记本测试](../tests/test_jupyter.py)与[富文本测试](../tests/test_notebook_rich.py)校验单元格和输出。[创作场景测试](../tests/test_creative.py)检查图片路径、角色、作品、歌曲和工作流字段。[数据包测试](../tests/test_wireshark.py)检查非连续包号、字段选择与字节边界。[命令列测试](../tests/test_navicat_gui.py)、[Xshell 测试](../tests/test_xshell.py)与[工作区浏览器测试](../tests/test_workspace_gui.py)共同覆盖 21 套模板的边界和资源释放。

**发布与回退。** 通过验收后同步更新 `SKILL.md`、`references/renderer-selection.md`、`agents/openai.yaml`、项目 `AGENTS.md`、示例清单及依赖说明。基础包检查 `requirements.txt`，GUI 另含 `requirements-gui.txt`、模板、离线资源及许可证。先在独立安装目录复跑，再根据发布要求同步全局和远端。回退时一并恢复代码、模板和依赖清单，旧清单可原样继续使用。V2 清单交给旧版会报未知字段，迁移期间保留原清单副本。
