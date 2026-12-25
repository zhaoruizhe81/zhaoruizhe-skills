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
| `pycharm` | `editor`、`terminal`、`run` | Run 识别回溯和退出码。只看终端用 `terminal`。 |
| `devcpp`、`keil` | 分别为 `run`、`build` | 运行输出或编译输出。 |
| `cmd`、`powershell`、`ubuntu`、`mysql` | `terminal` | 普通终端文字。`mysql` 显式终端只接收数据库会话或 `--mysql-table`。 |
| `python-idle` | `editor`、`terminal` | Python 源码或已有交互记录。 |
| `navicat`、`navicat-dark` | `editor`、`result`、`structure`、`messages`、`query`、`terminal` | `query` 画查询界面，`terminal` 画命令列。结果、表结构和消息可单独用 Pillow 出图。 |
| `xshell` | `terminal` | Windows 会话区，支持 xterm.js 光标重放。 |

`--frame none` 隐藏外围控件。Navicat 和 IDEA 的 `--view editor` 默认用 Pillow 画源码，显式加 `--frame session` 或 `--frame workspace` 可进入带标签的 Windows 编辑器。要从 Navicat 编辑区切到命令列，指定 `--view terminal`。普通 `--layout query-result` 中的 `--view` 选择下半区，可用 `result`、`messages`、`structure`。旧的 `--grid`、`--messages`、`--structure` 继续有效。

Windows 界面由离线 Chromium 排版。宽度用 `--width`，上限 8192 CSS 像素。最小宽度为 Navicat 查询 640、IDEA 和 Eclipse 编辑与运行窗口 480、Jupyter 360、独立项目树及其余窗口 240。字号 6–96，额外行距 0–96。缩放后单边最多 16384 像素，整图最多 6400 万像素。支持 `--font` 指定本机字体、`--tab-size`、`--scale` 和 `--dpi`。GUI 自行处理行号与换行，省略 `--line-numbers`、`--max-columns` 和 `--split-lines`。`--lexer` 只指定源码语言。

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

`--ui-os` 指客户端，`--os` 指命令运行的系统。GUI 客户端仅支持 `windows`，可在装有 Chromium 的其他系统上渲染。Xshell 仍可显示远端 Linux、macOS 或 Windows 的提示符。Navicat、IDEA 和 Eclipse 的 GUI 省略 `--os`。普通文字图支持三个客户端值，仅影响字体和默认配色。下表适用于省略 `--ui-os`、`--theme` 和 `--preset` 的普通输出。

| `--os` | 默认外观 | 首选系统字体 | 默认命令行示例 |
| --- | --- | --- | --- |
| `windows` | PowerShell 蓝底，选 `--shell cmd` 时为黑底 | Consolas | `PS C:\Users\admin> java Main` |
| `linux` | Ubuntu 紫底 | Ubuntu Mono | `admin@ubuntu:~$ java Main` |
| `macos` | 浅色 | Menlo | `admin@Mac ~ % java Main` |

`--preset` 或 `--theme` 覆盖系统配色。`--font` 优先级最高。IDEA 和 PyCharm 优先用 JetBrains Mono。Dev-C++ 的 Windows 控制台依次尝试 Consolas、Lucida Console、Sarasa Mono SC、Courier New。未指定系统也未模拟命令时沿用预设。不同机器安装的字体会影响字形和宽度。

`--command` 可单独成图，也可在 `--input` 或 `--text` 的输出前插入一行。配套参数有 `--shell cmd|powershell|bash|zsh`、`--username`、`--hostname` 和 `--cwd`。目录只用于显示，无需在本机存在。命令按字面显示，`--decode-escapes` 只处理输出。多条命令请直接传完整会话文本。

生成提示符时依次按 `--os`、`--cwd`（盘符或 UNC、`/home`、`/Users`）、Shell、预设（`cmd`、`powershell`、`ubuntu`、`xshell`）判断系统。判断不出时需指定 `--os`。Windows 使用 CMD 或 PowerShell，目录统一用反斜杠，主机名不显示。Linux 和 macOS 可选 Bash 或 Zsh，家目录缩写为 `~`，root 使用 `#`。路径或 Shell 与目标系统明显冲突时会报错。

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
