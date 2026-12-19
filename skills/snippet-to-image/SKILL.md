---
name: snippet-to-image
description: 将代码、中文文本、ANSI 终端日志、SQL 或 CSV、TSV、JSON 查询结果渲染为无标题栏、零边距 PNG。支持 Navicat 查询编辑区和结果表格、IDEA、VS Code、Windows、Linux、macOS 终端风格。适用于代码转图片、数据库截图、实验报告和 Word/PDF 插图。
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
- `--theme` 支持 `light`（默认）、`dark`、`ubuntu`、`bw`、`navy`、`paper`、`graphite`。也可单独用 `--preset vscode-dark|vscode-light|cmd|powershell|ubuntu|mysql|python-idle|idea|navicat|navicat-dark` 近似常用软件的配色、字体和间距。
- Navicat 查询编辑区用 `--preset navicat`（经典白底）或 `--preset navicat-dark`（深色）。两者默认按 MySQL 高亮文件和内联 SQL，可用 `--lexer` 指定其他方言。MySQL 命令行仍用 `--preset mysql`。
- Navicat 查询结果表格加 `--grid`，使用已导出的 CSV、TSV 或 JSON 数据，不执行 SQL。默认白底，自带行号。可加 `--select-cell 2,5` 选中第 2 条记录的第 5 列。见[结果网格](references/renderer-selection.md#结果网格)。
- IntelliJ IDEA 深色终端用 `--preset idea --ansi`，采用经典 Darcula 配色，优先使用 JetBrains Mono。普通日志保留原色，彩色输出需带 ANSI 色码。
- `--font`、`--font-size`、`--line-gap` 可覆盖预设。默认字号 18、额外行距 4 像素、`--tab-size 4`。报告建议 `--scale 2`，`--dpi` 默认 300，仅写入元数据。
- 长日志用 `--max-columns 100 --split-lines 35 --line-numbers` 按显示列折行，每 35 个显示行输出一张 `名称-001.png`、`名称-002.png`，行号跨图连续。按需单独使用任一参数。
- 多图用 `python3 scripts/render_snippet.py --batch manifest.json`，见[批量示例](references/renderer-selection.md#批量)。

## 匹配客户环境

优先按客户指定的系统和软件选择 `--os windows|linux|macos` 与 `--preset`。有参考图时匹配字体、颜色、提示符和间距。系统未指定时结合路径、命令和上下文判断，线索不足就沿用原样。不要根据渲染机的系统猜测客户环境。

已有日志直接用 `--input`，保留其中的命令、路径和提示符。只在明确要求模拟命令行时用 `--command`，将命令与输出分开传入。它只排版文字，不执行命令。需要目标系统实测时另行运行并采集输出。

```sh
python3 scripts/render_snippet.py --os windows --preset idea --input run.log --output log.png
python3 scripts/render_snippet.py --os linux --preset idea --username student --cwd /home/student/demo --command 'java Main' --text '录入成功！' --output demo.png
```

系统默认值、Shell 和批量用法见[环境选项](references/renderer-selection.md#终端环境)。输出始终为无标题栏、四边贴合内容的 PNG。若插入文档后边缘看似缺笔画，检查最终页面的缩放和间距。
