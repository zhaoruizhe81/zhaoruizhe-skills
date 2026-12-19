# 混合输入

| 输入 | 参数 | 结果 |
| --- | --- | --- |
| `.txt` 中的 Python 源码 | `--lexer python` | 按 Python 着色，保留字符串里的 `\n` |
| 带命令和输出的普通日志 | `--plain-text --theme dark` | 保留原文与相对缩进 |
| `\033[32mC:\new\test.txt\033[0m` | `--ansi` | 绿色路径，保持一行 |
| `姓名\t分数\n张三\t100` | `--plain-text --decode-escapes --tab-size 8` | 两行，分数从下一制表位开始 |

`--ansi` 接受真实 ESC 和字面 `\033[`、`\x1b[`、`\u001b[`、`\e[` 开头的样式与清行序列。支持前景色、背景色、反显、粗体、斜体、下划线、删除线，以及单行回车覆盖、退格与 CSI K 清行。显式解码时用 `\\` 表示一个反斜杠。多行光标移动、全屏终端程序不在模拟范围内。

## 终端环境

| `--os` | 默认外观 | 首选系统字体 | 默认命令行示例 |
| --- | --- | --- | --- |
| `windows` | PowerShell 蓝底，选 `--shell cmd` 时为黑底 | Consolas | `PS C:\Users\admin> java Main` |
| `linux` | Ubuntu 紫底 | Ubuntu Mono | `admin@ubuntu:~$ java Main` |
| `macos` | 浅色 | Menlo | `admin@Mac ~ % java Main` |

`--preset` 或 `--theme` 覆盖系统配色。字体优先级从高到低为 `--font`、IDEA 的 JetBrains Mono、目标系统字体、自动回退。未指定系统也未模拟命令时沿用原有预设。不同机器安装的字体会影响字形和宽度。

`--command` 可单独成图，也可在 `--input` 或 `--text` 的输出前插入一行。配套参数有 `--shell cmd|powershell|bash|zsh`、`--username`、`--hostname` 和 `--cwd`。目录只用于显示，无需在本机存在。命令按字面显示，`--decode-escapes` 只处理输出。多条命令请直接传完整会话文本。

生成提示符时依次按 `--os`、`--cwd`（盘符或 UNC、`/home`、`/Users`）、Shell、预设（`cmd`、`powershell`、`ubuntu`）判断系统。判断不出时需指定 `--os`。Windows 使用 CMD 或 PowerShell，目录统一用反斜杠，主机名不显示。Linux 和 macOS 可选 Bash 或 Zsh，家目录缩写为 `~`，root 使用 `#`。路径或 Shell 与目标系统明显冲突时会报错。

```sh
python3 scripts/render_snippet.py --os windows --preset vscode-dark --shell powershell --cwd 'D:\JavaProject\demo' --command 'java Main' --text 'OK' --output win.png
python3 scripts/render_snippet.py --os linux --preset mysql --username dev --hostname lab --command 'mysql -u dev -p' --text 'Enter password:' --output db.png
python3 scripts/render_snippet.py --os macos --preset idea --shell zsh --command './gradlew test' --text 'BUILD SUCCESSFUL' --output mac.png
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

## 批量

```json
{
  "defaults": {"scale": 2, "line_gap": 3},
  "items": [
    {"input": "main.py", "preset": "vscode-dark", "line_numbers": true, "output": "out/code.png"},
    {"input": "run.log", "preset": "cmd", "split_lines": 40, "output": "out/run.png"},
    {"input": "result.csv", "mode": "grid", "preset": "navicat", "output": "out/grid.png"},
    {"text": "实验结束", "mode": "plain", "output": "out/note.png"}
  ]
}
```

路径相对清单目录。选项名用下划线，开关用布尔值。每项覆盖 `defaults`，用 `lexer` 指定代码语言。默认自动识别文本模式，结果表格显式使用 `"mode": "grid"` 或 `"grid": true`。批次按顺序执行，出错停止，已生成的文件保留。同一批次重复输出路径报错。
