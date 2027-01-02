---
name: snippet-to-image
description: 离线渲染无标题栏、零外边距 PNG，适用于软件界面模拟、对话截图、代码转图片、中文及 ANSI 日志、实验报告和 Word/PDF 插图。支持剪映专业版草稿首页、剪辑工作区、字幕列表、多轨时间线和导出窗口，可读 SRT 和明文 draft_content.json。支持 VS Code 深浅色编辑、调试与问题面板，PyCharm 项目树、Run、解释器和变量，Dev-C++ 编译定位，Keil µVision 寄存器、Watch 和 Memory，Python IDLE 编辑器与 Shell，Windows Terminal、CMD、PowerShell ISE、Ubuntu GNOME 桌面、终端、文件和设置，MySQL Workbench、连接配置与命令行。另有 Eclipse、IntelliJ IDEA、Xshell 分屏与红框、Jupyter Notebook（.ipynb）、Markdown、pandas 表格和 Matplotlib 图。支持 Microsoft Access 2019（.accdb、.mdb）导航、数据表、表设计、关系、查询、主子窗体和报表，SQL Server Management Studio（SSMS 18/19）对象资源管理器、T-SQL、多结果集、.sqlplan 执行计划、权限和备份还原，Navicat SQL、表结构和消息。支持 Windows 10/11 桌面、登录、加域、网络、共享权限、Edge、设备、磁盘、服务、注册表、事件、组策略和任务管理器，Windows Server 2019 服务器管理器、角色、DNS、DHCP、IIS、Active Directory。思科 Cisco Packet Tracer（PT、.pkt）、华为 eNSP（.topo）拓扑和设备配置、IOS CLI、VRP 控制台，Hadoop HDFS、YARN、Spark 作业与 SQL、VMware Workstation、Wireshark 三窗格。支持通义千问、腾讯元宝、文心一言、讯飞星火、DeepSeek、Kimi、豆包、Coze（扣子）对话与智能体，阿里云百炼和扣子工作流，通义万相、可灵 AI、即梦、海绵音乐创作记录。
---

# 文本转图片

V9.8.4 用 `snip render main.py -o code.png` 出图，`snip batch manifest.json` 批量处理。旧命令入口的替换方法见 [V8 迁移](references/cli.md#v8-迁移)。尚未安装命令时，在技能目录用 `python3 scripts/snip.py` 替换 `snip`。安装步骤见 [snip 命令指南](references/cli.md)。

所有图片都在本机离线 Chromium 中绘制。首次使用时，准备 Python 3.10+ 和 Fontconfig（`fc-match`、`fc-list`），运行 `python3 -m pip install -r requirements.txt` 和 `python3 -m playwright install chromium`。中文表格建议安装 Sarasa Mono SC。

用 `snip version` 查看版本，`snip doctor` 检查插件清单、依赖和字体，`snip doctor --gui` 实测离线浏览器。`snip list` 列出可用软件，`snip info vm` 显示 VMware 的视图、版本和语言。需要程序读取时加 `--json`。离线查阅可打开[能力清单](references/capabilities.md)或[完整 JSON](references/capabilities.json)。

内置 38 个软件插件。用 `snip views keil`、`snip options keil --view debug` 和 `snip regions keil --view debug` 查看视图、参数和区域。`snip plugin list` 区分启用、隔离和禁用。遇到插件清单损坏时，其他软件仍可出图。用 `snip doctor --json` 查看故障路径和修复建议，修复后重新运行命令即可。见[故障诊断与恢复](references/plugins.md#故障诊断与恢复)。

插件专属参数可带软件 ID，例如 `snip render --jianying.playhead 3.2 -o frame.png`。V2 清单中对应 `"jianying.playhead": 3.2`。切换软件会清除上一个软件的专属设置，需显式清除的输入用 `null` 取消。

`snip plugin check` 逐项检查入口，`snip plugin test keil` 实际试绘。外接 Python 代码在独立进程中运行，仍有当前用户权限。仅对可信本地插件执行这些操作。添加新软件见[插件管理与开发](references/plugins.md)和[三文件示例](references/lab-log/plugin.json)。

## 按内容选择模式

```sh
snip render --input main.py --scale 2 --output code.png
snip render --text 'print("你好")' --lexer python --output hello.png
snip render --input log.txt --plain-text --theme dark --output log.png
snip render --text '\033[32mOK\033[0m done' --ansi --theme dark --output terminal.png
snip render --grid --input result.csv --app navicat --scale 2 --output result.png
```

- 源文件按文件名推断语言。自动识别真实 ANSI 颜色、清行、回车覆盖和退格。内联代码用 `--lexer`，原样显示转义示例用 `--plain-text`，强制终端解析用 `--ansi`。
- 文件和内联输入默认保留路径中的反斜杠。只有需要把字面 `\n`、`\t` 等转换为控制字符时才加 `--decode-escapes`。混合输入见 [选择示例](references/renderer-selection.md)。
- `--theme` 支持 `light`（默认）、`dark`、`ubuntu`、`bw`、`navy`、`paper`、`graphite`。要使用软件配色、字体和间距，可选 `--app vscode-light --frame none` 等组合。`--theme` 与 `--app` 互斥。
- Dev-C++ 运行日志用 `--app devcpp --view run --frame none`，PyCharm 用 `--app pycharm --view run --frame none`，Keil 用 `--app keil --view build --frame none`。后两者自动标色常见回溯或编译诊断，已有 ANSI 颜色优先。需保留无色日志时加 `--plain-text`。
- Navicat 查询编辑区用 `--app navicat`（经典白底）或 `--app navicat-dark`（深色）。只画 SQL 用 `--view editor --frame none`，默认按 MySQL 高亮，可用 `--lexer` 指定其他方言。MySQL 命令行用 `--app mysql --view terminal`。
- Navicat 查询结果表格加 `--grid`，使用已导出的 CSV、TSV 或 JSON 数据，不执行 SQL。默认白底，自带行号。可加 `--select-cell 2,5` 选中第 2 条记录的第 5 列。见[结果网格](references/renderer-selection.md#结果网格)。
- IntelliJ IDEA 深色终端用 `--app idea --view terminal --frame none --ansi`，采用经典 Darcula 配色，优先使用 JetBrains Mono。普通日志保留原色，彩色输出需带 ANSI 色码。
- `--font`、`--font-size`、`--line-gap` 可覆盖预设。默认字号 18、额外行距 4 像素、`--tab-size 4`。报告建议 `--scale 2`，`--dpi` 默认 300，仅写入元数据。
- 长日志用 `--max-columns 100 --split-lines 35 --line-numbers` 按显示列折行，每 35 个显示行输出一张 `名称-001.png`、`名称-002.png`，行号跨图连续。按需单独使用任一参数。
- 多图用 `snip batch manifest.json`，整批只启动一次浏览器。新清单顶层写 `"version": 2`，用 `app` 选软件，纯内容图加 `"frame": "none"`。已有清单仍按原规则选图，见[批量示例](references/renderer-selection.md#批量)。
- 用 `--region line-2` 单独截取本页第 2 个显示行。给代码或日志加框可用 `--annotations '[{"target":"line-2"}]'`。SQL 组合图可截 `query`、`grid` 或 `messages`，行号指上方查询。
- 输出路径与输入和素材分开。批量任务会预先保护可识别的输入和场景图片，包括后项引用的剪映字幕图片。即使插件已禁用或后项填错了参数，也可能先提示输出冲突。更换输出名后再修正清单。直接传入图片时保留文件名中的空格。分页变少时，整批成功后会把已核实且未被改动的多余页移到 `.snippet-to-image-archive/`。详见[输出和恢复](references/renderer-selection.md#输出和恢复)。

## 软件界面

`--app` 选软件，`--view` 选视图，`--frame` 控制标签、工具栏和侧边栏。文档和窗口同名时，`--app` 优先显示工作区。只要内容时显式加 `--frame none`。`--grid`、`--structure`、`--layout`、`--messages`、`--sql-file` 沿用原规则。Ubuntu 窗口使用 Linux GNOME 外观，其余窗口使用 Windows 外观，通常省略 `--ui-os`。源码、日志和导出结果均由调用方提供。

### 剪映专业版

`--app jianying` 可简写为 `--app jy`。默认显示剪辑工作区。另可选择 `home` 草稿首页、`captions` 字幕列表、`timeline` 时间线或 `export` 导出窗口。`--playhead` 按秒定位，`--node` 按片段 ID 选中。无输入时显示内置海岸样例，空工程用 `--text '{}'`。

```sh
snip render --app jy -o editor.png
snip render examples/jianying/coast.srt --app jy --view captions --playhead 3.2 -o captions.png
snip render examples/jianying/draft_content.json --app jy --view timeline --node title -o tracks.png
snip render --app jy --view export --frame session -o export.png
```

仅绘制静态界面。明文草稿只取轨道和素材信息，预览静帧可通过[剪映场景 JSON](references/renderer-selection.md#剪映专业版)指定。不会打开草稿引用的音视频或执行导出。

### 开发工具、终端和 MySQL

`snip render main.py --app vscode` 默认显示深色工作区。`--frame session` 可精简外围控件。详见[开发工具与终端窗口](references/renderer-selection.md#开发工具与终端窗口)。

```sh
snip render main.py --app vscode --view editor --project Demo --tabs src/main.py,README.md -o vscode.png
snip render main.py --app vscode --view editor --frame none -o code.png
snip render --app pycharm --view debug --input main.py --current-line 2 --variable count=4 --interpreter 'Python 3.12 (Demo)' --output debug.png
snip render --app devcpp --view build --editor-input main.cpp --input build.log --output compile.png
snip render --app keil --view debug --input main.c --register R0=42 --variable count=2 --memory '0x20000000: 41 42 00' --output keil.png
snip render --app python-idle --view run --editor-input main.py --run-name main.py --input shell.log --output idle.png
snip render --app cmd --view windows-terminal --tabs 'CMD,PowerShell' --input cmd.log --output tabs.png
snip render --app powershell --view ise --editor-input report.ps1 --input report.log --output ise.png
snip render --app ubuntu --view terminal --frame workspace --input session.log --output ubuntu.png
snip render --app mysql --view client --database school --input query.sql --result result.csv --output workbench.png
```

- VS Code 用 `vscode-dark` 或 `vscode-light`，问题面板选 `problems`。PyCharm 用 `interpreter` 展示解释器和包列表。Dev-C++ 用 `build` 展示编译信息。Keil µVision 的 `registers`、`watch`、`memory` 可独立截图。调试值只取自给定的快照。
- Python IDLE 可独立画 `editor`、`shell` 和带 `RESTART` 的 `run`。CMD 和 PowerShell 用 `console` 显示传统控制台，`windows-terminal` 加 `--right-input` 可分屏。Ubuntu 的 `desktop`、`files`、`settings` 展示桌面、文件管理器和系统设置。
- MySQL 的 `connection` 展示连接参数，`client` 展示 Workbench，`terminal` 加 `--frame workspace` 展示命令行交互状态。请传入已脱敏的会话和导出数据。渲染器不发起连接，也不运行脚本、编译器或调试器。

### 其他软件和区域标注

用 `--region` 截取可见控件，`--annotations` 加框、箭头和短标签。例子见[局部截图和标注](references/renderer-selection.md#局部截图和标注)。`--ui-scale 1.25` 在同一窗口宽度内放大界面并重新排版，`--scale 2` 提高导出分辨率。只在已支持的模板上指定 `--ui-version` 和 `--locale`。

```sh
snip render --app vm --view summary --vm-name 'Ubuntu 64 位' --output summary.png
snip render --app vmware --input guest.png --vm-name 'Ubuntu 22.04' --output vm.png
snip render --app vm --view settings --vm-device network --output adapter.png
snip render --app access --input school.accdb --node 学生 --select-cell 2,2 --output table.png
snip render --app access --view relationships --input school.mdb --output relations.png
snip render --app access --view form --catalog-file school.json --node 学生档案 --record 2 --output form.png
snip render --app ssms --database GradeBook --input query.sql --line-numbers --result grades.csv --result summary.tsv --active-result 2 --select-cell 1,3 --output query.png
snip render --app ssms --view designer --catalog-file gradebook.json --node dbo.Student --output student.png
snip render --app ssms --view plan --input lookup.sqlplan --query-id 1 --node 0 --output plan.png
snip render --app win11 --view ipv4 --panel details --input client.json --output details.png
snip render --app win10 --view explorer --panel map --input client.json --output map.png
snip render --app win11 --view terminal --panel powershell --input policy.txt --output policy.png
snip render --app server --view dns --input school.json --node www --output dns.png
snip render --app server --view dhcp --panel pool --input school.json --output pool.png
snip render --app server --panel events --input events.csv --output events.png
snip render --app pt --input lab.pkt --show-ports --output logical.png
snip render --app pt --view config --input plan.json --node PC0 --output ip.png
snip render --app pt --view console --input R1.log --output ios.png
snip render --app ensp --input Lab.topo --show-ports --output topology.png
snip render --app ensp --view config --input plan.json --node PC1 --output pc.png
snip render --app ensp --view console --input AR1.log --output vrp.png
snip render --app hadoop --view datanode --input hadoop.json --node worker02 --output node.png
snip render --app spark --view stage --input spark.json --stage-id 2 --output tasks.png
snip render --app wireshark --input packets.json --packet-number 8 --packet-field dns.id --output packet.png
snip render --app wireshark --view list --input summary.csv --output list.png
snip render --app qwen --input chat.json --output qwen.png
snip render --app yuanbao --input sources.json --output yuanbao.png
snip render --app bailian --input workflow.json --output workflow.png
snip render --app xinghuo --view knowledge --input library.json --output library.png
snip render --app deepseek --input chat.json --output deepseek.png
snip render --app kimi --text '给画展起一个名字' --output kimi.png
snip render --app coze --view agent --input agent.json --output agent.png
snip render --app coze --view workflow --input flow.json --output flow.png
snip render --app doubao --input chat.json --output chat.png
snip render --app jimeng --view video --input video.json --output preview.png
snip render --app haimian --view agent --text '给海边的插画展写首歌' --output agent.png
snip render --input analysis.ipynb --output notebook.png
snip render --app jupyter --input analysis.ipynb --cells 2,4-6 --frame none --output cells.png
snip render --app navicat --view query --input query.sql --result result.csv \
  --connection localhost --database school --tables students,scores --output query.png
snip render --app eclipse --view run --project GradeBook \
  --editor-input Main.java --input run.log --output eclipse.png
snip render --app idea --view run --input run.log --run-name Main --output run.png
snip render --app idea --view project --project Demo --input tree.json --scale 2 --output tree.png
snip render --app idea --view debug --frame workspace --project Demo \
  --editor-input Main.java --tabs src/demo/Util.java,src/demo/Main.java --active-tab 2 \
  --project-tree out/ --project-tree README.md --current-line 3 --breakpoints 3 --input debug.log --output debug.png
```

- [中文对话和创作](references/renderer-selection.md#中文创作界面)中 `qwen`、`yuanbao`、`wenxin`、`xinghuo`、`deepseek`、`kimi`、`coze`、`doubao` 默认 `chat`。省略输入显示首页，纯文本显示一条提问。附件、思考摘要、元宝引用来源用 JSON。文心和星火支持 `agent`，星火知识库用 `knowledge`，百炼用 `bailian` 展示工作流节点配置与试运行记录。
- 文心图片记录用 `--app wenxin --view image`。通义万相 `wanxiang`、即梦 `jimeng` 默认 `image`，可灵 `kling` 默认 `video`。海绵 `haimian` 默认 `custom`。图片路径相对场景 JSON 文件，视频用静态封面。只模拟页面，不登录、不发消息、不生成或播放媒体。
- [扣子低代码界面](references/renderer-selection.md#扣子智能体和工作流)用 `--app coze --view agent` 展示人设、技能和预览，单独显示预览加 `--frame session`。`--view workflow` 按节点和连线自动排版，`trial` 只展示给定的试运行记录。渲染器不运行或发布智能体和工作流。
- [Navicat 查询](references/renderer-selection.md#navicat-查询)默认显示菜单、主工具栏、数据库树和 SQL。多份 `--result` 生成多个结果标签，`--active-result 2` 显示第二份数据。`--frame session` 只保留查询区域及其工具栏。
- [Jupyter Notebook](references/renderer-selection.md#jupyter-notebook) 自动识别 `.ipynb`，保留原执行编号、Markdown、代码和已保存的输出，不运行单元格。`--cells` 按文档位置选取，`--split-cells 3` 每三个单元格一张图。只有代码片段时用 `--app jupyter --text 'print(42)' --cell-output '42'`，仅填写已知输出。
- [Eclipse Java 工作区](references/renderer-selection.md#eclipse-java-工作区)用 `--app eclipse`。默认显示浅色编辑器、包浏览器和大纲。`--view run` 只给日志时单独显示 Console，加 `--editor-input` 后与源码同屏。`--view debug` 可用 `--current-line`、`--breakpoints` 和可重复的 `--variable sum=357.0` 标明暂停现场。单独画 Package Explorer 用 `--view project`。
- [IDEA 运行和调试](references/renderer-selection.md#idea-运行和调试)默认显示工具窗口。`--input` 是输出日志，另加 `--editor-input` 在上方显示源码和文件标签。`--frame workspace` 配合源码显示项目树。仅画带标签的编辑器用 `--view editor --frame session --input Main.java`。
- 只截 [IDEA 项目树](references/renderer-selection.md#idea-项目树)用 `--app idea --view project`。输入每行一条路径的文本或嵌套 JSON，可设模块别名、展开与选中状态、文件颜色。省略源码和日志。`--project` 可显示项目根路径，渲染器不会扫描该目录。
- Java 源码同屏时，`--tabs` 指定打开文件的项目相对路径。用可重复的 `--project-tree` 或 V2 清单的 `project_tree` 数组补充未打开的条目，目录以 `/` 结尾。只传文件名时 IDEA 默认平铺，Eclipse 按当前 Java 源码的包声明放置文件。
- 用 `--active-tab` 指定活动标签。标签、结果、单元格、断点和当前行均从 1 开始编号。输出是静态图，不连接数据库，也不启动程序或调试器。

```sh
snip render --app navicat --view terminal --frame none --input mysql.log --output console.png
snip render --app navicat --view terminal --frame session --input mysql.log --output toolbar.png
snip render --app xshell --input run.log --tabs master --output session.png
snip render --app xshell --ui-os windows --os linux --cwd /home/student/data --username student --command pwd --text /home/student/data --output pwd.png
snip render --app xshell --input hive.log --right-input date.log \
  --tabs master,slave1,slave2 --box 'hive> load data..Time taken:' --right-box '# date..星期' --output pair.png
```

- [Microsoft Access 2019](references/renderer-selection.md#microsoft-access-2019) 用 `--app access`。默认展示数据表，另有导航窗格、表设计、关系、查询、窗体和报表。CSV、TSV 或 JSON 可直接绘制，读取 `.accdb`、`.mdb` 需另装 MDB Tools。`--node` 选对象，`--record` 切换主窗体记录。查询结果取自已保存的数据，窗体和报表按数据源重绘，不运行 SQL 或宏。
- Navicat 命令列接收完整纯文本会话，保留 `mysql>`、表格和空行。默认 `none` 只显示会话，`session` 加中文菜单与工具栏。仅有导出数据时用 `--mysql-table`。见[视图选择](references/renderer-selection.md#软件和视图)。
- [VMware Workstation](references/renderer-selection.md#vmware-workstation) 用 `--app vmware` 或 `vm`。默认 `console` 接收终端日志或本地 PNG/JPEG 客户机截图。`summary` 显示虚拟机摘要，`settings` 展示硬件设置。使用 JSON 可配置开机箭头、设备、标签及 Ubuntu 桌面。只模拟画面，不启动虚拟机。
- [SQL Server Management Studio](references/renderer-selection.md#sql-server-management-studio) 用 `--app ssms`，默认中文 19，另有 `ssms18` 和英文界面。`--catalog-file` 在多张图中复用库表、主外键和用户信息。`query` 展示 T-SQL、选区与导出结果，`--panel messages` 配合 `--result` 显示消息。`--input` 保留整段 SQL，`--sql-file` 按 `GO` 分批出图。可单独绘制关系图、执行计划、权限及备份还原窗口。只读本地文件，不连接 SQL Server 或执行脚本。
- [Windows 10 和 11](references/renderer-selection.md#windows-10-和-11) 用 `--app win10` 或 `win11`，默认中文桌面。`domain` 显示加域过程，`explorer` 显示文件、磁盘与映射，`ipv4` 和 `sharing` 显示网卡与权限。管理工具可选 `control`、`settings`、`devices`、`disks`、`services`、`registry`、`events`、`policy` 和 `tasks`。用 `terminal` 重放 CMD 或 PowerShell 日志，`browser` 展示给定的页面文字或本地图片。工具只绘图，不登录系统或访问网站。
- [Windows Server 2019](references/renderer-selection.md#windows-server-2019) 用 `--app server`，默认中文仪表板。`roles` 显示添加角色和功能向导，`dns`、`dhcp`、`iis`、`ad`、`gpo`、`ipv4`、`sharing` 共用本地 JSON。用 `--panel` 切换子页，`--node` 选中具体条目。仪表板的 `--panel events` 读取导出的 CSV、TSV 或 JSON 事件列表。只绘制静态界面，不连接服务器。
- [Cisco Packet Tracer](references/renderer-selection.md#cisco-packet-tracer) 用 `--app pt`，默认英文逻辑工作区，中文加 `--locale zh-CN`。带坐标的 JSON 可独立画图，读取 `.pkt` 或展开规划需 `packet-compose`。`desktop` 显示 PC 桌面，`config` 和 `setup` 用 `--node` 选终端或 WRT300N。PC 日志用 `terminal`，IOS 日志用 `console`，网页文字用 `browser`。串口线固定画成红色折线，端口三角按给定状态着色。静态图不证明通信结果。
- [华为 eNSP](references/renderer-selection.md#华为-ensp) 默认从 `.topo` 或 `ensp-compose` 的 `plan.json` 画拓扑。`--frame none` 只留画布，`--icon-color orange` 换橙色图标，`--show-ports` 显示接口名。`config` 用 `--node` 选终端。PC 命令行用 `terminal`，路由器或交换机的 VRP 日志用 `console`，HTTP 响应用 `client`。只重绘给定内容，设备运行和连通性实测另用 `ensp-compose`。
- [Wireshark 三窗格](references/renderer-selection.md#wireshark-三窗格)默认同时显示列表、协议树和字节区。`--view list` 可直接读导出 CSV 或 TSV，`details` 单独显示协议树，`bytes` 可直接读十六进制文本。完整联动需要含字段位置的场景 JSON。只展示给定数据，不采集流量或读取 pcap 文件。
- [Hadoop 和 Spark](references/renderer-selection.md#hadoop-和-spark) 按本地 JSON 出图。Hadoop 的 `namenode`、`datanodes`、`datanode` 和 `yarn` 共用集群数据。Spark 的 `jobs`、`job`、`stages`、`stage`、`executors` 和 `sql` 共用应用数据。详情按 `--node`、`--job-id`、`--stage-id` 或 `--query-id` 选取，数字 ID 可为 0。实测报告使用实际采集值，渲染器不连接集群。
- Xshell 5 默认 `session` 显示标签，`none` 隐藏标签。实测报告请传入两份原始日志。`--clock` 仅模拟本机出图时刻。分屏、红框和末屏见 [Xshell 选项](references/renderer-selection.md#xshell-会话)。

## 数据库实验插图

```sh
snip render --input query.sql --layout query-result --result result.csv --output pair.png
snip render --messages --text '{"status":"success","affected_rows":2,"elapsed":"0.008 s"}' --output status.png
snip render --structure --input fields.csv --output fields.png
snip render --mysql-table --input result.csv --output mysql.png
snip render --sql-file experiment.sql --output-dir screenshots
```

`--input` 保留整段 SQL，`--sql-file` 按语句拆图。组合图上方为 SQL，下方默认是结果网格，可加 `--messages` 或 `--structure` 切换。多条语句按顺序各传一个 `--result`。脚本不执行 SQL，行数、耗时和状态请使用实际导出的数据。字段格式及分页规则见[数据库插图](references/renderer-selection.md#数据库插图)。

## 匹配客户环境

`--ui-os` 指客户看到的界面或文字风格，`--os windows|linux|macos` 指运行命令的系统。两者可以不同。普通内容图未写 `--ui-os` 时沿用 `--os` 选择字体和默认配色。有参考图时匹配字体、颜色、提示符和间距。不要根据渲染机的系统猜测客户环境。

已有日志直接用 `--input`，保留其中的命令、路径和提示符。只在明确要求模拟命令行时用 `--command`，将命令与输出分开传入。它只排版文字，不执行命令。需要目标系统实测时另行运行并采集输出。

```sh
snip render run.log --os windows --app idea --view terminal --frame none -o log.png
snip render --os linux --app idea --view terminal --frame none --username student --cwd /home/student/demo --command 'java Main' --text '录入成功！' -o demo.png
```

系统默认值、Shell 和批量用法见[环境选项](references/renderer-selection.md#终端环境)。输出始终为无标题栏、四边贴合内容的 PNG。若插入文档后边缘看似缺笔画，检查最终页面的缩放和间距。
