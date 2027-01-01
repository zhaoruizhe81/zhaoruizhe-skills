# snippet-to-image V2 架构与用法

> 本文记录 V2 的行为和命令。当前版本请看 [snip 使用指南与迁移表](../references/cli.md)。

**VMware Workstation 17 中文版** 用[示例清单](../examples/vmware.json)生成九张图。对照[带开机箭头的摘要](../examples/vmware-start.png)、[虚拟机库](../examples/vmware-summary.png)、[Ubuntu 桌面](../examples/vmware-ubuntu.png)和[终端红框](../examples/vmware-console.png)。同一份硬件配置可切换[内存](../examples/vmware-memory.png)、[处理器](../examples/vmware-cpu.png)、[硬盘](../examples/vmware-disk.png)、[光驱](../examples/vmware-cdrom.png)和[网络适配器](../examples/vmware-network.png)。参见[场景字段与输入方式](../references/renderer-selection.md#vmware-workstation)。

**Wireshark 三窗格** 用[示例清单](../examples/wireshark.json)重建[完整工作区](../examples/wireshark.png)、[跨行字段高亮](../examples/wireshark-query.png)、[数据包列表](../examples/wireshark-list.png)、[协议详情](../examples/wireshark-details.png)和[字节区](../examples/wireshark-bytes.png)。画面参考官方的[主窗口](https://www.wireshark.org/docs/wsug_html_chunked/ChUseMainWindowSection.html)、[数据包查看说明](https://www.wireshark.org/docs/wsug_html_chunked/ChapterWork.html#ChWorkViewPacketsSection)及[中文 Windows 实图](https://www.cnblogs.com/bosins/p/11321569.html)。示例使用虚构数据。参见[输入格式与选择规则](../references/renderer-selection.md#wireshark-三窗格)。

**七款平台示例** 运行 `python3 -B scripts/render_snippet.py --batch examples/platforms.json`，按[清单](../examples/platforms.json)生成 18 张图。可直接检查[千问附件与思考摘要](../examples/qwen.png)、[元宝引用来源](../examples/yuanbao.png)、[文心智能体](../examples/wenxin-agent.png)、[星火知识库](../examples/xinghuo-knowledge.png)、[百炼节点配置](../examples/bailian.png)和[试运行面板](../examples/bailian-trial.png)、[万相作品列表](../examples/wanxiang.png)、[可灵视频记录](../examples/kling.png)。

布局参考[千问](https://www.qianwen.com/)、[元宝](https://yuanbao.tencent.com/)、[文心](https://yiyan.baidu.com/)、[讯飞星火](https://xinghuo.xfyun.cn/)桌面首页及[百炼工作流文档](https://help.aliyun.com/zh/model-studio/workflow/introduction)。[通义万相](https://tongyi.aliyun.com/wanxiang/)和[可灵](https://app.klingai.com/cn/)登录后创作区参考公开图片。未见实图的内页沿用各自首页风格。所有对话和作品都由本地示例提供，操作控件、搜索、引用和试运行仅显示指定状态。

**对话与智能体** 参考 [DeepSeek](https://chat.deepseek.com/)、[Kimi](https://www.kimi.com/)、[扣子](https://www.coze.cn/)桌面首页及[扣子工作流文档](https://www.coze.cn/api/open/docs/guides/use_workflow)。[对话清单](../examples/assistants.json)一次生成 10 张图，覆盖 [DeepSeek 表格回答](../examples/deepseek.png)、[Kimi 图文消息](../examples/kimi.png)、[扣子对话](../examples/coze.png)、[智能体编排](../examples/coze-agent.png)、[独立预览](../examples/coze-preview.png)、[工作流分支](../examples/coze-workflow.png)与[试运行面板](../examples/coze-trial.png)。扣子保留原品牌和低代码界面，省略站点升级弹窗。浅色外观和参考页未展示的对话状态按同一风格模拟。字段见[扣子智能体和工作流](../references/renderer-selection.md#扣子智能体和工作流)。

**中文创作界面** 参考[豆包](https://www.doubao.com/chat/)、[即梦](https://jimeng.jianying.com/ai-tool/generate)和[海绵音乐](https://www.haimian.com/create)桌面网页。运行 `python3 -B scripts/render_snippet.py --batch examples/creative.json` 可重建[豆包新对话](../examples/doubao-home.png)、[图文问答](../examples/doubao.png)、[即梦图片组](../examples/jimeng.png)、[视频封面](../examples/jimeng-video.png)、[海绵自定义写歌](../examples/haimian.png)和 [Agent 写歌](../examples/haimian-agent.png)。示例使用原创海岸插画和虚构内容。离线渲染不访问账号，不提交生成请求。字段见[场景格式](../references/renderer-selection.md#中文创作界面)。

**Jupyter Notebook 7** 支持直接读取 [`.ipynb`](../examples/scores.ipynb) 中保存的代码、Markdown 和结果。运行 `python3 -B scripts/render_snippet.py --batch examples/jupyter.json` 可重建[完整工作区](../examples/jupyter.png)、[表格与文字](../examples/jupyter-cells.png)、[图表](../examples/jupyter-chart.png)和[单段代码](../examples/jupyter-snippet.png)。

**GUI 只模拟 Windows 界面。** Eclipse 支持浅色 Java 工作区、包浏览器、运行和断点调试，IntelliJ IDEA 支持深色编辑器、项目树、Run 和 Debug。Navicat 支持查询编辑器、数据库树、多结果标签和命令列，Xshell 可显示 Linux、Windows 或 macOS 会话。普通截图继续使用 Pillow，安装基础依赖即可生成。现有命令和无版本清单沿用原有规则。

用 `python3 -B scripts/render_snippet.py --batch examples/eclipse.json` 重建 [Eclipse 运行工作区](../examples/eclipse-run.png)、[断点与变量](../examples/eclipse-debug.png)、[编辑器](../examples/eclipse-editor.png)、[Package Explorer](../examples/eclipse-project.png) 和 [Console](../examples/eclipse-console.png)。[示例清单](../examples/eclipse.json)中的运行图与调试图使用同一份 [Java 源码](../examples/eclipse/src/demo/grades/ScoreReport.java)，分别配完整日志和断点前的输出。

在项目目录运行 `python3 -B scripts/render_snippet.py --batch examples/workspaces.json` 可重建 [Navicat 查询工作区](../examples/navicat-query.png)、[深色第二个结果标签](../examples/navicat-query-dark.png)、[IDEA 源码与 Run](../examples/idea-run.png)、[Debug 工作区](../examples/idea-debug.png)和[独立 Run 控制台](../examples/idea-run-console.png)。

[IDEA 项目树清单](../examples/idea-projects.json)覆盖三种场景。[财务系统项目树](../examples/idea-project-finance.png)独立展示模块、包和类，节点及文件状态由[嵌套 JSON](../examples/finance-tree.json)指定。[HelloWorld](../examples/idea-project.png)只打开一个标签，左侧还有未打开的类、配置文件和目录。[多级包示例](../examples/idea-project-deep.png)在两个包里各有一个 `ScoreReport.java`，顶部标签显示不同的父目录，侧栏定位到当前文件。

换用 `examples/windows.json` 可重建 [Navicat 纯会话](../examples/navicat-terminal.png)、[带菜单的会话](../examples/navicat-session.png)、[深色适配](../examples/navicat-session-dark.png)、[Xshell 连接 Linux 的模拟画面](../examples/xshell-linux.png) 和 [Pillow 查询结果](../examples/navicat-result.png)。

1. **先选软件和区域。** `--preset` 选软件，`--view` 选区域，`--frame` 控制外围，`--ui-os` 选客户端，`--os` 选终端系统。
2. **共用入口和输出。** 代码、普通终端、SQL 和表格用 Pillow。20 款软件的 21 套 GUI 模板用 Playwright 截取本地页面。Xshell 和 VMware 使用同一套 xterm.js 终端组件。
3. **命令和数据只供排版。** 程序不连接主机或数据库，不执行命令或 SQL。所有图片保持无标题栏、零外边距。

快速审阅可以先看下方用法和[架构图](architecture-v2.png)。实施细节分为[软件与视图对应表](architecture-v2-contracts.md#options)、[批量继承规则](architecture-v2-contracts.md#batch)、[目录和接口](architecture-v2-contracts.md#modules)及[验收清单](architecture-v2-contracts.md#release)。

## 1. 从想截的区域出发

下面只列影响选择的参数。完整命令需加输入和输出路径，入口为 `python3 scripts/render_snippet.py`。首次使用 GUI 时运行 `python3 -m pip install -r requirements-gui.txt` 和 `python3 -m playwright install chromium`。

| 想要的图 | 建议写法 | 预期行为 |
| --- | --- | --- |
| 只有普通终端输出 | `--preset cmd --ansi` | 现有用法。按文字裁边，走 Pillow，无浏览器依赖。 |
| 只有 Xshell 黑色终端区 | `--preset xshell --frame none` | 现有用法。保留终端格、绿色光标、ANSI 重放和标注，隐藏标签。 |
| Xshell 操作与时间同屏 | `--preset xshell --right-input date.log` | 现有用法。两组标签、分屏槽和两侧日志，可分别框选。 |
| VMware 关机摘要 | `--preset vm --view summary --input examples/vmware/start.json` | 保留菜单和标签，隐藏左侧虚拟机库，红箭头指向开启按钮。 |
| VMware 客户机画面 | `--preset vmware --input guest.png --vm-name 'Ubuntu 22.04'` | 等比显示本地截图。改传终端日志可重放字符格、ANSI 和光标。 |
| VMware 硬件设置 | `--preset vm --view settings --vm-device cpu --input examples/vmware/lab.json` | 设置框显示处理器数量与每颗的核心数。`--frame none` 只截右侧面板。 |
| Windows 上的 Xshell 连接 Linux | `--preset xshell --ui-os windows --os linux --shell bash --command pwd` | 新用法。Windows 风格的会话区，Linux 提示符。不会发起连接。 |
| macOS 上的 IDEA 只截终端 | `--preset idea --view terminal --ui-os macos --os macos --shell zsh --command ls` | 新用法。复用现有字体和终端配色，显示 Zsh 提示符，无 IDE 工具栏。 |
| Navicat 只截 SQL | `--preset navicat --view editor --frame none` | 新写法。复用现有 SQL 高亮。仅指定 `--frame none` 不会自动切到终端。 |
| Navicat 只截深色结果表 | `--preset navicat-dark --view result --input result.csv` | 新写法。与当前 `--preset navicat-dark --grid` 同图，保留外沿网格线。 |
| 上方 SQL，下方执行消息 | `--layout query-result --messages --result update.json` | 现有用法。组合属于布局，下半区可以切换为结果表或表结构。 |
| Navicat 只截软件内的命令列界面 | `--preset navicat --view terminal --frame none` | 显示会话和滚动条。省略外框参数效果相同。 |
| Navicat 命令列带工具栏 | `--preset navicat --view terminal --frame session` | 上方增加中文菜单与工具栏。1 倍缩放时增加 58 像素。 |
| Navicat 查询工作区 | `--preset navicat --view query --database school --tables scores,students` | 默认显示菜单、主工具栏、数据库树、标签和 SQL 编辑区。可用 `--connection` 指定连接名。 |
| 一份 SQL 配两个结果标签 | `--view query --input queries.sql --result detail.csv --result totals.csv --active-result 2` | 显示第二份表格。`--select-cell` 的行列相对于当前表格，从 1 开始。 |
| IDEA 仅 Run 面板 | `--preset idea --view run --input run.log --run-name Main` | 显示运行配置、工具栏及控制台。加 `--editor-input Main.java` 后上方显示源码。 |
| IDEA 暂停在断点 | `--preset idea --view debug --frame workspace --editor-input Main.java --current-line 12 --breakpoints 7,12` | 显示项目树、源码、断点和调试工具栏。未提供日志时控制台留空。 |
| IDEA 独立项目树 | `--preset idea --view project --project '~/Desktop/project/S/个人财务管理系统的设计与实现' --input examples/finance-tree.json --scale 2` | 只显示项目根和展开的节点。按可见行数定高，输出 944 × 1254 像素。 |
| IDEA 多级项目树与源码同屏 | `--preset idea --view editor --frame workspace --project Demo --tabs src/demo/Main.java --project-tree src/demo/Helper.java --project-tree out/` | 仅打开 `Main.java`，树中同级显示 `Helper`。`out/` 以收起的目录显示。 |
| Eclipse 编辑与大纲 | `--preset eclipse --project GradeBook --input examples/eclipse/src/demo/grades/ScoreReport.java` | 默认展开包浏览器，从源码提取包名、类、字段和方法。`--frame session` 只保留带标签的编辑区。 |
| Eclipse 运行工作区 | `--preset eclipse --view run --editor-input Main.java --input run.txt` | 上方源码、下方 Console。省略源码时单独显示控制台。 |
| Eclipse 断点现场 | `--preset eclipse --view debug --editor-input examples/eclipse/src/demo/grades/ScoreReport.java --current-line 18 --breakpoints 18 --variable sum=357.0` | 左侧按源码位置组织调用栈，右侧只列给定变量。控制台可另接暂停前的日志。 |
| Eclipse 独立包浏览器 | `--preset eclipse --view project --project GradeBook --project-tree src/demo/grades/ScoreReport.java` | 在 `src` 下平铺 `demo.grades`，无需打开列出的文件。 |
| Jupyter 选取单元格 | `--input examples/scores.ipynb --cells 2,4 --frame none` | 按原文位置选择，保留原始执行编号以及每段代码的输出。 |
| 豆包对话 | `--preset doubao --input examples/creative/chat.json` | 多轮对话、图片、文件名及 Markdown 回答。 |
| 通义千问 | `--preset qwen --input examples/platforms/brief.json` | 思考摘要和 PDF 附件卡。 |
| 腾讯元宝 | `--preset yuanbao --input examples/platforms/research.json` | 对比表格、联网搜索状态与来源。 |
| 文心一言 | `--preset wenxin --view image --input examples/creative/posters.json` | 图片组和创作参数。 |
| 讯飞星火 | `--preset xinghuo --view knowledge --input examples/platforms/library.json` | 知识库和文件列表。 |
| 阿里云百炼 | `--preset bailian --input examples/platforms/config.json` | 节点配置，切换到 `trial.json` 可展示分支试运行。 |
| 通义万相 | `--preset wanxiang --view video --input examples/creative/film.json` | 参考图和视频封面。 |
| 可灵 AI | `--preset kling --input examples/platforms/motion.json` | 文生视频和图生视频记录。 |
| DeepSeek | `--preset deepseek --input examples/assistants/analysis.json` | 预约数据表、附件、深度思考和搜索按钮。 |
| Kimi | `--preset kimi --input examples/creative/chat.json` | 同一组图文消息套用 Kimi 的侧栏和输入区。 |
| 扣子智能体 | `--preset coze --view agent --input examples/assistants/guide.json` | 人设、技能与调试预览。 |
| 扣子工作流 | `--preset coze --view workflow --input examples/assistants/trial.json` | 节点状态、输入和已有的试运行输出。 |
| 即梦创作 | `--preset jimeng --view video --input examples/creative/film.json` | 创作记录、参考图、静态封面和草稿。 |
| 海绵音乐 | `--preset haimian --view custom --input examples/creative/music.json` | 歌词、曲风、歌名和歌曲列表。 |
| Jupyter 按单元格分页 | `--preset jupyter --input examples/scores.ipynb --split-cells 2` | 每两个单元格一张图，表格和图表跟随所属代码。 |
| 带标签的独立编辑器 | `--preset idea --view editor --frame session --tabs App.java,Main.java --active-tab 2` | 当前源码放入第二个文件标签。Navicat 也可显示带标签的独立 SQL 编辑器。 |

### 工作区外观依据

VMware 参照 [Workstation Pro 17 窗口说明](https://techdocs.broadcom.com/cn/zh-cn/vmware-cis/desktop-hypervisors/workstation-pro/17-0/using-vmware-workstation-pro/installing-and-using-workstation-pro/using-the-workstation-pro-window/use-virtual-machines-in-the-workstation-pro-window.html)、[中文工作台示例](https://fdupcs.top/guides/vmware-usage.html)和 [Ubuntu 安装界面](https://geeksman.com/articles/ubuntu-install/)。模板模拟 Windows 客户端和 Ubuntu 桌面，客户机也可直接嵌入本地截图。开机箭头是可选的教学标注。

Jupyter 浅色模板参考 [Notebook 7 官方界面](https://jupyter-notebook.readthedocs.io/en/stable/ui_components.html)。工作区显示文件名、菜单、工具栏、内核名称和选中位置。渲染器离线读取静态内容，不启动 Jupyter 服务或内核。

Navicat 参考 [16 版 Windows 中文手册](https://www.navicat.com.cn/manual/pdf_manual/cn/navicat_16/win_manual/navicat_cs.pdf)第 27 页主窗口、[官方多结果截图](https://www.navicat.com.cn/images/knowledge_base/WinMultiQueryCN.png)及 [Windows 查询实图](https://blog.csdn.net/2301_78094435/article/details/135990377)。浅色版本沿用中文菜单和大图标工具栏。深色版本是同一布局的配色适配。用 `--input` 将整份 SQL 和多个结果放在同一张图中，用 `--sql-file` 才会逐句出图。

IntelliJ IDEA 参考 JetBrains 的[编辑器标签](https://www.jetbrains.com/help/idea/using-code-editor.html)、[Run 窗口](https://www.jetbrains.com/help/idea/run-tool-window.html)、[调试工具栏](https://www.jetbrains.com/help/idea/debugging-your-first-java-application.html)及 [Windows 工作区实图](https://blog.csdn.net/weixin_46474921/article/details/133463847)。采用深色新界面，按钮、文件标签和调试状态都作为静态图呈现。`--editor-input` 读取源码，`--input` 读取日志。断点和当前行按折行前的源码行号定位。

Navicat 命令列使用纯文本会话，保留已有的 `mysql>` 和查询结果。功能位置见 [Navicat 17 Windows 手册](https://www.navicat.com.cn/manual/pdf_manual/cn/navicat_17/win_manual/navicat_cs.pdf)。白底样式参考 [W3Cschool 示例](https://www.w3cschool.cn/article/69843553.html)和[经典 Windows 会话图](https://blog.csdn.net/hlsdbd1990/article/details/47955751)，具体版本未确认。深色沿用软件配色做适配。要保留 ANSI 颜色用 `--preset mysql --ansi`，只有导出数据时用 `--mysql-table`。

Eclipse 参考 Windows 版 Eclipse IDE for Java Developers 2026-03 的英文浅色界面。使用 1920 × 1080、125% 缩放的实机，在临时工作区运行并调试示例。去掉系统标题栏和任务栏后，运行与调试工作区均为 1920 × 990。图标用本地 SVG 绘制，字体回退和抗锯齿会随渲染机变化。Java 大纲和调用栈按源码及行号近似生成，变量由输入提供，渲染时不启动 JVM 或调试器。

## 2. 旧版冲突与处理方式

| 已核对的现象 | 继续扩展的风险 | 这次怎么处理 |
| --- | --- | --- |
| 入口用 `preset == 'xshell'` 切换引擎，又在后面推断预设、字体、语言并修改参数 | 每加一个软件，单图、批量和参数校验都要再改一次 | [计划生成](../scripts/core/plan.py) 统一选择视图和样式。入口只做请求转换和调度，现行实现见[渲染命令](../scripts/commands/render.py)。 |
| Xshell 把 `frame` 当作专属参数，Navicat 连 `--frame none` 都会失败 | 隐藏标签、切换终端和选择引擎容易混为一谈 | `frame` 成为通用选项，由[每个视图](../scripts/apps/catalog.py#L53)声明支持的外框。 |
| [预设字体](../scripts/presets.py#L126) 和 [提示符](../scripts/prompts.py#L26) 都读 `--os` | 远程系统会影响本地外观，宿主机也容易被误当作客户系统 | 客户端环境、终端环境、实际渲染环境分别判断。旧命令保留原先的字体选择。 |
| 批量合并把 JSON 拼回命令行，再靠删除特例处理继承 | 默认 `cmd + split_lines` 切到 Xshell 会报错，反过来却可以。关掉右侧时也可能留下右侧标签。 | [V2 合并](../scripts/batch.py#L202)记录字段来源，按互斥组覆盖，再按最终视图判断是否继承。显式矛盾报错。 |
| MySQL 字符表从 Pillow 网格模块导入折行函数，两条引擎路径又分别处理 PNG 文件 | 纯数据转换依赖绘图库，重名、保存和清理规则容易分叉 | 提取[显示列计算](../scripts/content/display.py)和[统一 PNG 输出](../scripts/core/output.py)，保留各自的测量与裁边逻辑。 |

## 3. 运行结构

![从命令或批量清单生成渲染计划，再交给两种引擎输出 PNG](architecture-v2.png)

[可编辑图源](architecture-v2.dot) · [技术附录与迁移验收](architecture-v2-contracts.md)

**关键分界在生成渲染计划时。** 相同的 SQL 文件，用 `--sql-file` 时为每条语句生成独立计划，用 `--view query --input` 时生成一份带多个结果标签的计划。Pillow 可按页出图。浏览器模板默认每份计划截取一张，Jupyter 可按完整单元格分页。输出模块负责编号。批量按项推进，不预先把整批日志、图片和浏览器页面留在内存里。

| 分工 | 负责的决定 | 交接内容 |
| --- | --- | --- |
| 入口 | 单图和 JSON 的参数来源、路径、类型、别名 | 同一种请求，区分未填写、显式关闭和继承值 |
| 内容处理 | 编码、转义、代码识别、原始终端流、数据库导出、SQL 与结果配对 | 文本、终端流、表格或消息，保留原始数据语义 |
| 软件定义与计划生成 | 视图、环境、样式、外框、组合方式、引擎、尺寸及输出约束 | 一份只读计划，能解释每个关键选择 |
| Pillow 或浏览器 | 真实字体和尺寸测量、换行、分页或末屏、绘制、标注 | 依次交出已确定边界的图像和页号 |
| 输出 | 文件名、跨引擎重名、DPI、保存、资源释放 | PNG 文件及现有成功提示 |

### 视图、外框、布局各管一件事

- `--preset` 继续接受原名。内部将 `navicat-dark` 拆成 Navicat 和深色样式。`--theme` 保留为通用配色入口，与 `--preset` 继续互斥。先不引入第二个软件名参数。
- `--view` 指定应用中的区域。可用的 25 种视图按[软件和视图](../references/renderer-selection.md#软件和视图)组合选择。八款对话平台默认 `chat`，即梦与万相默认 `image`，可灵默认 `video`，海绵默认 `custom`，百炼默认 `workflow`，Wireshark 默认 `packets`。`--plain-text`、`--ansi` 和 `--lexer` 描述普通内容的解析方式。
- `--frame` 控制外围。Pillow 内容图与 Navicat 命令列默认 `none`，Xshell、IDEA Run 和 Debug 默认 `session`，Navicat 查询默认 `workspace`。IDEA 和 Navicat 的独立 `editor` 默认或 `none` 沿用 Pillow，`session` 或 `workspace` 才使用带标签的浏览器模板。
- Eclipse 始终用浏览器。默认视图为 `editor`。有源码时默认展示 `workspace`，只有控制台日志或独立包浏览器时默认 `session`。`none` 隐藏外围控件。
- VMware 默认 `console`，与 `summary` 一样默认显示 `workspace`。`settings` 默认 `session`，只显示设置窗口。三个视图共用虚拟机与硬件数据，配置文件和磁盘路径只作文字展示。
- `--layout query-result` 用于上下组合。普通图的 `--view` 指下半区，支持结果、消息或表结构。显式 `--view query` 时由 Navicat 工作区显示结果表，传入 `--result` 即可省略布局选项。Xshell 通过右侧数据源触发左右分屏。
- 引擎由已实现的组合决定。`frame=none` 的 Xshell 仍要重放光标，`query-result` 有两块内容也能用 Pillow。缺浏览器时说明安装方式，避免偷偷切换成外观和行为不同的终端。

### 三种系统信息分别处理

| 信息 | 从哪里来 | 影响什么 |
| --- | --- | --- |
| 客户端 `--ui-os` | 用户指定，或采用视图默认值 | 客户端字体候选、控件尺寸、模板。内容图只提供字体及默认配色差异。所有 GUI 都只支持 Windows。 |
| 终端 `--os` | 显式值、工作目录特征、Shell、预设，依次判断 | 模拟提示符、家目录、路径格式。仅有原始日志时不重写命令和路径。 |
| 渲染宿主 | 实际装有 Python、字体和 Chromium 的机器 | 字体是否可用、可运行哪些引擎、哪些差异能复现。宿主系统不代替客户选择。 |

只写 `--os` 时保持现状，包括 `--grid --os macos` 的字体和 `--os linux` 的默认配色。显式指定 `--ui-os` 后，字体和默认样式跟随客户端，`--os` 只影响模拟命令行。两者可以不同。`--cwd` 仍是提示符里显示的目录，和批量输入文件路径没有关系。

例如，在同一台 Mac 上生成两张图。两张都指定 `--preset xshell --ui-os windows`。第一张用 `--os linux --shell bash --username root --command pwd`，显示 `[root@master ~]# pwd`。第二张用 `--os windows --shell powershell --command pwd`，显示 `PS C:\Users\admin> pwd`。两张沿用同一套 Windows 标签和字号。若直接给会话日志，图里保留原有提示符。

### 以后增加一个软件，改哪些位置

| 需求 | 最小改动 |
| --- | --- |
| 给现有编辑区增加一种颜色 | 增加样式、别名和样图。复用编辑区，不新增渲染器。 |
| 增加一个数据库控制台 | 先收集软件版本、平台和参考图。确认只需文本还是依赖真实字符格，再登记 `terminal` 与对应实现。用固定日志验证，保留 `mysql-table` 原行为。 |
| 更新 Windows 控件 | 在对应的 `gui/` 子目录更新模板和样图，复用现有浏览器生命周期和截图边界。 |
| 新增完整工作区 | 先确定要显示哪些真实区域以及数据从哪来。把目录树、编辑区、底部面板组合成对应软件的工作区，再单独决定外框。保持原有内容图默认值。 |

同一款软件可以按区域使用不同引擎。IDEA 普通终端继续用 Pillow。项目树、编辑器和 Debug 同屏时，浏览器负责整体布局。IDEA、Eclipse 与 Navicat 共用高亮片段和文本节点。两个 Java 工作区共用[源码和日志处理](../scripts/apps/java_workspace.py)，各自生成项目树、工具栏和调试面板。

与此相比，全部改用浏览器会让普通日志也承担 Chromium 依赖和字体变化。按软件拆成多个技能则需要重复维护批量、编码、字体和文件命名。当前两条实际渲染路径足以支撑分工，先保留简单的 Python 定义表和明确的函数调用。

## 4. 迁移与复验

| 阶段 | 实施内容 | 复验条件 |
| --- | --- | --- |
| P0 固定基线 | 记录原命令、批量、错误行为、字体与浏览器环境。固化可重建样图和混合批次反例。 | 同一环境能复现旧结果，明确区分已知缺陷和需要保留的行为。 |
| P1 拆开调度 | 单入口、字段来源、计划生成、统一输出接入现有绘制函数。不动模板和默认像素。 | 旧命令、未改的清单、文件名、DPI 和逐页像素对照通过。没有 Playwright 也能跑全部基础功能。 |
| P2 开放视图与平台 | 增加 `--view`、`--ui-os`，扩大 `--frame none` 的适用范围，支持按视图继承的新版清单。 | 本文示例中已规划复用的组合通过。显式冲突有具体提示，未实现组合不会生成误导图片。 |
| P3 Windows 界面 | 增加 Navicat 命令列，与 Xshell 共用本机字体加载、浏览器生命周期和截图逻辑。 | 新视图有参考、固定输入、样图、离线测试和操作说明。原有 Xshell 和 Pillow 图仍通过验收。 |
| Windows 工作区扩展 | 增加 Navicat 查询和 IDEA 编辑、运行、调试界面。 | 核对菜单、树、切换结果与选区、空控制台、折行后的断点及当前行。 |
| IDEA 多级目录 | 独立项目树和工作区侧栏共用目录合并与包名压缩逻辑。 | 核对模块名、折叠、文件状态、同名类定位和长树滚动。 |
| Eclipse Java 工作区 | 支持独立编辑器、包浏览器、Console、运行和调试工作区。 | 对照实机复查分栏尺寸、包与大纲、第 18 行断点、变量和运行结果。 |

同机复验覆盖 13 份清单、85 张图。用独立安装重建全部图片，将 76 张旧图与原样图逐字节比较，另将 9 张新图与项目样图比较。全局安装使用相同输入重新出图，再逐张与独立安装比较。跨机器核对时应同时记录字体文件和浏览器版本，具体见[验收方法](architecture-v2-contracts.md#release)。
