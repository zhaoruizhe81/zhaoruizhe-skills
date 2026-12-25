---
name: snippet-to-image
description: 将 Jupyter Notebook（.ipynb）单元格与输出、代码、项目目录、中文文本、ANSI 日志和数据库导出数据渲染为无标题栏、零外边距 PNG。支持 Jupyter 的 Markdown、pandas 表格和 Matplotlib 图，Windows 风格 Eclipse、IntelliJ IDEA 项目树和运行调试，Navicat 查询编辑器、多结果标签与命令列，Xshell 分屏和红框。也可生成 SQL 组合图、执行消息、表结构、MySQL 表格、Dev-C++、PyCharm Run、Keil、VS Code 和三系统终端文字图。适用于代码转图片、笔记本截图、软件界面模拟、终端与数据库截图、实验报告和 Word/PDF 插图。
---

# 文本转图片

在技能目录运行 `python3 scripts/render_snippet.py`。首次使用需 Python 3.10+、Fontconfig（`fc-match`、`fc-list`）和 `python3 -m pip install -r requirements.txt`。中文表格建议安装 Sarasa Mono SC。

## 按内容选择模式

```sh
python3 scripts/render_snippet.py --input main.py --scale 2 --output code.png
python3 scripts/render_snippet.py --text 'print("你好")' --lexer python --output hello.png
python3 scripts/render_snippet.py --input log.txt --plain-text --theme dark --output log.png
python3 scripts/render_snippet.py --text '\033[32mOK\033[0m done' --ansi --theme dark --output terminal.png
python3 scripts/render_snippet.py --grid --input result.csv --preset navicat --scale 2 --output result.png
```

- 源文件按文件名推断语言。自动识别真实 ANSI 颜色、清行、回车覆盖和退格。内联代码用 `--lexer`，原样显示转义示例用 `--plain-text`，强制终端解析用 `--ansi`。
- 文件和内联输入默认保留路径中的反斜杠。只有需要把字面 `\n`、`\t` 等转换为控制字符时才加 `--decode-escapes`。混合输入见 [选择示例](references/renderer-selection.md)。
- `--theme` 支持 `light`（默认）、`dark`、`ubuntu`、`bw`、`navy`、`paper`、`graphite`。也可单独用 `--preset vscode-dark|vscode-light|cmd|powershell|ubuntu|mysql|python-idle|idea|devcpp|pycharm|keil|navicat|navicat-dark` 近似常用软件的配色、字体和间距。
- Dev-C++ 运行窗口用 `--preset devcpp`，PyCharm Run 用 `--preset pycharm`，Keil Build Output 用 `--preset keil`。后两者自动标色常见回溯或编译诊断，已有 ANSI 颜色优先。需保留无色日志时加 `--plain-text`。
- Navicat 查询编辑区用 `--preset navicat`（经典白底）或 `--preset navicat-dark`（深色）。两者默认按 MySQL 高亮文件和内联 SQL，可用 `--lexer` 指定其他方言。MySQL 命令行仍用 `--preset mysql`。
- Navicat 查询结果表格加 `--grid`，使用已导出的 CSV、TSV 或 JSON 数据，不执行 SQL。默认白底，自带行号。可加 `--select-cell 2,5` 选中第 2 条记录的第 5 列。见[结果网格](references/renderer-selection.md#结果网格)。
- IntelliJ IDEA 深色终端用 `--preset idea --ansi`，采用经典 Darcula 配色，优先使用 JetBrains Mono。普通日志保留原色，彩色输出需带 ANSI 色码。
- `--font`、`--font-size`、`--line-gap` 可覆盖预设。默认字号 18、额外行距 4 像素、`--tab-size 4`。报告建议 `--scale 2`，`--dpi` 默认 300，仅写入元数据。
- 长日志用 `--max-columns 100 --split-lines 35 --line-numbers` 按显示列折行，每 35 个显示行输出一张 `名称-001.png`、`名称-002.png`，行号跨图连续。按需单独使用任一参数。
- 多图用 `python3 scripts/render_snippet.py --batch manifest.json`。混合不同软件或使用 `view`、`ui_os` 时在清单顶层写 `"version": 2`，见[批量示例](references/renderer-selection.md#批量)。

## Windows 软件界面

`--preset` 选软件，`--view` 选区域，`--frame` 控制标签、工具栏和侧边栏。GUI 只模拟 Windows 外观，可省略 `--ui-os windows`。首次使用需 `python3 -m pip install -r requirements-gui.txt` 和 `python3 -m playwright install chromium`。出图时离线运行，源码、日志和导出结果均由调用方提供。省略 `--view` 保留原来的自动识别。普通文字、SQL 和结果图只需基础依赖。

```sh
python3 scripts/render_snippet.py --input analysis.ipynb --output notebook.png
python3 scripts/render_snippet.py --preset jupyter --input analysis.ipynb --cells 2,4-6 --frame none --output cells.png
python3 scripts/render_snippet.py --preset navicat --view query --input query.sql --result result.csv \
  --connection localhost --database school --tables students,scores --output query.png
python3 scripts/render_snippet.py --preset eclipse --view run --project GradeBook \
  --editor-input Main.java --input run.log --output eclipse.png
python3 scripts/render_snippet.py --preset idea --view run --input run.log --run-name Main --output run.png
python3 scripts/render_snippet.py --preset idea --view project --project Demo --input tree.json --scale 2 --output tree.png
python3 scripts/render_snippet.py --preset idea --view debug --frame workspace --project Demo \
  --editor-input Main.java --tabs src/demo/Util.java,src/demo/Main.java --active-tab 2 \
  --project-tree out/ --project-tree README.md --current-line 3 --breakpoints 3 --input debug.log --output debug.png
```

- [Navicat 查询](references/renderer-selection.md#navicat-查询)默认显示菜单、主工具栏、数据库树和 SQL。多份 `--result` 生成多个结果标签，`--active-result 2` 显示第二份数据。`--frame session` 只保留查询区域及其工具栏。
- [Jupyter Notebook](references/renderer-selection.md#jupyter-notebook) 自动识别 `.ipynb`，保留原执行编号、Markdown、代码和已保存的输出，不运行单元格。`--cells` 按文档位置选取，`--split-cells 3` 每三个单元格一张图。只有代码片段时用 `--preset jupyter --text 'print(42)' --cell-output '42'`，仅填写已知输出。
- [Eclipse Java 工作区](references/renderer-selection.md#eclipse-java-工作区)用 `--preset eclipse`。默认显示浅色编辑器、包浏览器和大纲。`--view run` 只给日志时单独显示 Console，加 `--editor-input` 后与源码同屏。`--view debug` 可用 `--current-line`、`--breakpoints` 和可重复的 `--variable sum=357.0` 标明暂停现场。单独画 Package Explorer 用 `--view project`。
- [IDEA 运行和调试](references/renderer-selection.md#idea-运行和调试)默认显示工具窗口。`--input` 是输出日志，另加 `--editor-input` 在上方显示源码和文件标签。`--frame workspace` 配合源码显示项目树。仅画带标签的编辑器用 `--view editor --frame session --input Main.java`。
- 只截 [IDEA 项目树](references/renderer-selection.md#idea-项目树)用 `--preset idea --view project`。输入每行一条路径的文本或嵌套 JSON，可设模块别名、展开与选中状态、文件颜色。省略源码和日志。`--project` 可显示项目根路径，渲染器不会扫描该目录。
- Java 源码同屏时，`--tabs` 指定打开文件的项目相对路径。用可重复的 `--project-tree` 或 V2 清单的 `project_tree` 数组补充未打开的条目，目录以 `/` 结尾。只传文件名时 IDEA 默认平铺，Eclipse 按当前 Java 源码的包声明放置文件。
- 用 `--active-tab` 指定活动标签。标签、结果、单元格、断点和当前行均从 1 开始编号。输出是静态图，不连接数据库，也不启动程序或调试器。

```sh
python3 scripts/render_snippet.py --preset navicat --view terminal --frame none --input mysql.log --output console.png
python3 scripts/render_snippet.py --preset navicat --view terminal --frame session --input mysql.log --output toolbar.png
python3 scripts/render_snippet.py --preset xshell --input run.log --tabs master --output session.png
python3 scripts/render_snippet.py --preset xshell --ui-os windows --os linux --cwd /home/student/data --username student --command pwd --text /home/student/data --output pwd.png
python3 scripts/render_snippet.py --preset xshell --input hive.log --right-input date.log \
  --tabs master,slave1,slave2 --box 'hive> load data..Time taken:' --right-box '# date..星期' --output pair.png
```

- Navicat 命令列接收完整纯文本会话，保留 `mysql>`、表格和空行。默认 `none` 只显示会话，`session` 加中文菜单与工具栏。仅有导出数据时用 `--mysql-table`。见[视图选择](references/renderer-selection.md#软件和视图)。
- Xshell 5 默认 `session` 显示标签，`none` 隐藏标签。实测报告请传入两份原始日志。`--clock` 仅模拟本机出图时刻。分屏、红框和末屏见 [Xshell 选项](references/renderer-selection.md#xshell-会话)。

## 数据库实验插图

```sh
python3 scripts/render_snippet.py --input query.sql --layout query-result --result result.csv --output pair.png
python3 scripts/render_snippet.py --messages --text '{"status":"success","affected_rows":2,"elapsed":"0.008 s"}' --output status.png
python3 scripts/render_snippet.py --structure --input fields.csv --output fields.png
python3 scripts/render_snippet.py --mysql-table --input result.csv --output mysql.png
python3 scripts/render_snippet.py --sql-file experiment.sql --output-dir screenshots
```

`--input` 保留整段 SQL，`--sql-file` 按语句拆图。组合图上方为 SQL，下方默认是结果网格，可加 `--messages` 或 `--structure` 切换。多条语句按顺序各传一个 `--result`。脚本不执行 SQL，行数、耗时和状态请使用实际导出的数据。字段格式及分页规则见[数据库插图](references/renderer-selection.md#数据库插图)。

## 匹配客户环境

`--ui-os` 指客户看到的界面或文字风格，`--os windows|linux|macos` 指运行命令的系统。两者可以不同。普通内容图未写 `--ui-os` 时沿用 `--os` 选择字体和默认配色。有参考图时匹配字体、颜色、提示符和间距。不要根据渲染机的系统猜测客户环境。

已有日志直接用 `--input`，保留其中的命令、路径和提示符。只在明确要求模拟命令行时用 `--command`，将命令与输出分开传入。它只排版文字，不执行命令。需要目标系统实测时另行运行并采集输出。

```sh
python3 scripts/render_snippet.py --os windows --preset idea --input run.log --output log.png
python3 scripts/render_snippet.py --os linux --preset idea --username student --cwd /home/student/demo --command 'java Main' --text '录入成功！' --output demo.png
```

系统默认值、Shell 和批量用法见[环境选项](references/renderer-selection.md#终端环境)。输出始终为无标题栏、四边贴合内容的 PNG。若插入文档后边缘看似缺笔画，检查最终页面的缩放和间距。
