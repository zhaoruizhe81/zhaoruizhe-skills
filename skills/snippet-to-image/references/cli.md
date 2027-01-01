# snip 命令指南

```sh
snip render main.py -o code.png
snip render main.py --app vscode --view editor -o workspace.png
snip render --text 'print("你好")' --lexer python --scale 2 -o hello.png
snip batch manifest.json
```

`snip` 从当前目录读取文件。省略 `-o` 时，在输入文件旁生成同名 `.png`。输入本身是 PNG 时，默认输出名带 `-snippet.png` 后缀。内联文本要指定输出文件。已有的同名输出会在新图片写好后替换。

## 安装和检查

在源码仓库的 `skills/snippet-to-image` 目录准备 Python 3.10+ 和 Fontconfig（`fc-match`、`fc-list`），然后运行以下命令。

```sh
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
python3 tools/install.py --cli --apply
python3 tools/install.py --cli --check
snip version
snip doctor --gui
```

安装器默认把技能放在 `~/.config/opencode/skills/snippet-to-image`，把启动器放在 `~/.local/bin/snip`。若终端找不到命令，可直接运行 `~/.local/bin/snip version`，或将 `~/.local/bin` 加入 `PATH`。可用 `--bin-dir DIR` 自选命令目录。只想预览变更时省略 `--apply`。更换 Python 环境后用新解释器重新安装。安装器会保留旧技能备份，遇到其他程序的同名命令会停止。

已取得技能文件时，也可以在技能目录用 `python3 scripts/snip.py` 代替 `snip`。`snip --help` 列出命令，`snip render --help` 展开全部渲染参数。

## 按软件查用法

```sh
snip list
snip info keil
snip views keil
snip regions keil --view debug
snip options keil --view debug --frame workspace --json
```

`list` 只列已启用的软件。`info` 接受软件 ID 或预设名。`regions` 和 `options` 可加 `--view` 和 `--frame` 缩小范围。区域名来自模板，截图时控件还需要实际可见。要查看已禁用的插件，用 `snip plugin list`。

## 选择窗口、内容和输出

| 目的 | 命令 |
|---|---|
| 深色 VS Code 工作区 | `snip render main.py --app vscode --view editor -o editor.png` |
| 浅色代码片段 | `snip render main.py --preset vscode-light -o code.png` |
| 只截工作区中的编辑器 | `snip render main.py --app vscode --view editor --region editor -o crop.png` |
| 按显示行分页 | `snip render run.log --ansi --max-columns 100 --split-lines 40 -o page.png` |
| 用导出数据绘制网格 | `snip render result.csv --grid -o grid.png` |
| 绘制 Keil 调试现场 | `snip render main.c --app keil --view debug --current-line 2 --register R0=0x10 -o debug.png` |

`--app` 使用软件 ID 或预设名。文档和窗口共用视图名时，它优先选择工作区，可显式指定 `--frame session` 或 `--frame none`。`vscode` 默认取 `vscode-dark`。已有的 `--preset`、`--theme` 保留原语义，三者互斥。`snip render` 也接受 `--input`、`--text` 和 `--sql-file`，每次只选一种输入。`--command` 仅绘制命令文本。

`snip batch` 沿用原有清单格式和路径规则。清单里使用 `preset`、`frame`、`output` 等原字段，路径相对 JSON 文件。以下 V2 示例生成工作区和代码片段各一张。

```json
{
  "version": 2,
  "defaults": {"input": "main.py", "preset": "vscode-dark", "view": "editor"},
  "items": [
    {"frame": "workspace", "output": "workspace.png"},
    {"frame": "none", "output": "code.png"}
  ]
}
```

原脚本 `scripts/render_snippet.py`、`scripts/plugin.py` 和 `scripts/doctor.py` 继续可用。旧插件如有 `app` 或 `json` 字段，统一渲染命令中使用 `--plugin.app`、`--plugin.json`，原脚本和清单字段不变。更多格式见[渲染选项](renderer-selection.md)。

## 插件、自动化和回归

`snip plugin create matlab` 创建一个能出图的示例目录。`validate` 校验清单和入口，`build` 生成预览，`pack` 制作 ZIP。完成这四步后再运行 `snip plugin install matlab.zip`。示例只演示插件接口，具体软件界面需要自行实现。完整命令见[插件管理与开发](plugins.md)。

```sh
snip render main.py -o code.png --json
snip batch manifest.json --json
snip verify --suite terminals --strict-bytes --report ./report
snip benchmark --case text --text-count 10 --repeat 3
```

`--json` 让调用方从标准输出读取 JSON。渲染成功时 `count` 和 `outputs` 给出数量及绝对路径，进度写入标准错误。返回码 `0` 表示成功，检查未通过时可返回 `1`，参数或输入错误通常返回 `2`。`verify` 和 `benchmark` 默认输出 JSON。

省略 `--suite` 时，`snip verify` 在临时目录重绘内置的 26 套 292 张样图。安装版用像素摘要和尺寸、DPI 核对，`--strict-bytes` 还比较 PNG 文件摘要。提供 `--baseline DIR` 时可用原图比较并生成差异图。不同字体和 Chromium 版本可能改变像素，请在相同环境中作严格比较。插件外接样例用 `snip plugin test ID` 单独验证。
