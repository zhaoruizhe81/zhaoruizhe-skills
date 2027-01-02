# snip 命令指南 · V9.8.4

```sh
snip render main.py -o code.png
snip render main.py --app vscode --view editor -o workspace.png
snip render --text 'print("你好")' --lexer python --scale 2 -o hello.png
snip batch manifest.json
```

`snip` 从当前目录读取文件。省略 `-o` 时，在输入文件旁生成同名 `.png`。输入本身是 PNG 时，默认输出名带 `-snippet.png` 后缀。内联文本要指定输出文件。已有的同名输出会在新图片写好后替换。

## 安装和检查

在含 `requirements.txt` 和 `tools/install.py` 的项目根目录准备 Python 3.10+ 和 Fontconfig（`fc-match`、`fc-list`），然后运行以下命令。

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

## V8 迁移

V8.0.0 统一使用 `snip`，这是一次不兼容的命令行入口变更。升级后请更新脚本和自动化任务。表中旧写法只用于定位待替换的命令。

| 旧写法 | V8 写法 |
|---|---|
| `python3 scripts/render_snippet.py` | 单图用 `snip render` |
| `--preset APP` | 在 `snip render` 后用 `--app APP` |
| `--batch FILE` | 整条批量命令换成 `snip batch FILE` |
| `python3 scripts/plugin.py` | `snip plugin` 后接原管理操作 |
| `python3 scripts/doctor.py` | 环境检查用 `snip doctor`，软件查询用 `snip list`、`snip info APP` 等命令 |

迁移单图命令时，原来只输出源码或日志的同名视图要加 `--frame none`。旧清单中的 `preset` 键仍可读取，保留原来的选图方式。新建 V2 清单用 `app`，从旧清单转换时也要核对 `frame`。

## 按软件查用法

```sh
snip list
snip info keil
snip views keil
snip regions keil --view debug
snip options keil --view debug --frame workspace --json
```

`snip list` 只列可用软件。`snip info` 接受软件 ID 或样式名。`snip regions` 和 `snip options` 可加 `--view` 和 `--frame` 缩小范围。区域名来自模板，截图时控件还需要实际可见。要查看已隔离或手动禁用的插件，用 `snip plugin list`。

发现损坏的插件时，`snip list`、`snip render` 和 `snip batch` 仍能处理可用软件。成功时返回 `0`，加 `--json` 可从可选的 `issues` 数组读取异常。显式指定已隔离的软件会报错，批量处理也不会跳过该项。`snip doctor --json` 发现故障返回 `1`，`snip plugin check --json` 检查未通过返回 `2`。两者的检查范围和恢复步骤见[故障诊断与恢复](plugins.md#故障诊断与恢复)。

## 选择窗口、内容和输出

| 目的 | 命令 |
|---|---|
| 深色 VS Code 工作区 | `snip render main.py --app vscode --view editor -o editor.png` |
| 浅色代码片段 | `snip render main.py --app vscode-light --frame none -o code.png` |
| 只截工作区中的编辑器 | `snip render main.py --app vscode --view editor --region editor -o crop.png` |
| 按显示行分页 | `snip render run.log --ansi --max-columns 100 --split-lines 40 -o page.png` |
| 用导出数据绘制网格 | `snip render result.csv --grid -o grid.png` |
| 绘制 Keil 调试现场 | `snip render main.c --app keil --view debug --current-line 2 --register R0=0x10 -o debug.png` |

`--app` 接受软件 ID 或样式名，`vscode` 默认取 `vscode-dark`。`--app` 与 `--theme` 互斥。位置参数 `FILE`、`--input`、`--text` 和 `--sql-file` 每次只选一种。`--command` 仅绘制命令文本。

文档和窗口共用同一个视图名时，`--app` 优先显示 `workspace`。要纯内容请显式用 `--frame none`，要精简窗口用 `--frame session`。下表列出共用名称的视图，其他视图的默认外框见 `snip views APP`。

| 软件 ID | 文档和窗口共用的视图 |
|---|---|
| `idea`、`navicat` | `editor` |
| `vscode`、`python-idle` | `editor`、`terminal` |
| `pycharm` | `editor`、`terminal`、`run` |
| `devcpp` | `run` |
| `keil` | `build` |
| `cmd`、`powershell`、`mysql`、`ubuntu` | `terminal` |

`--grid`、`--structure`、`--layout`、`--messages`、`--sql-file` 沿用原来的选图和分图规则。例如 `snip render result.csv --app navicat --grid -o grid.png` 仍只绘制结果表格。

## 批量出图

用 `snip batch manifest.json` 读取 V2 清单。路径相对清单文件，`app` 与单图的 `--app` 选择规则相同。下面两项共用源码，第一项默认生成工作区，第二项只保留代码。

```json
{
  "version": 2,
  "defaults": {"input": "main.py", "app": "vscode", "view": "editor"},
  "items": [
    {"output": "workspace.png"},
    {"frame": "none", "output": "code.png"}
  ]
}
```

出图前会检查整批输入和场景图片，包括已禁用插件在可读清单中声明的素材。`input` 和 `view` 各接受一个字符串。后项误填视图时，默认输入仍受保护。混用插件前缀且没有指定或继承软件时，会检查各候选插件声明的场景图片。例如同一项混用 `jianying.playhead` 和 `vmware.vm_device`，预检会同时检查场景中的 `preview` 和 `screen`。

V2 清单中，`theme` 会替换默认的软件样式。如果默认软件是剪映，某项同时填写 `theme` 和 `"view": "timeline"` 或 `jianying.playhead`，该项会报错，预检仍会保护场景中的预览图。要绘制剪映界面，去掉该项的 `theme`。要把 JSON 当普通文本绘制，去掉该项的剪映视图和专属参数。

遇到 `output would overwrite an input file` 时，先给输出换名，再修正后项。已经写出的页面保留。更多示例见[批量](renderer-selection.md#批量)和[输出与恢复](renderer-selection.md#输出和恢复)。

## 插件、自动化和回归

插件专属参数可加完整 ID。`snip render --jianying.playhead 3.2 -o frame.png` 等价于 `snip render --app jy --playhead 3.2 -o frame.png`。V2 清单使用 `"jianying.playhead": 3.2`。`snip options jy --json` 中的 `qualified_flag` 和 `qualified_name` 给出两种拼写。多款软件声明同名字段时，按当前软件的类型和范围转换。未选软件也未加前缀时，有歧义的参数会提示可用拼写。

旧插件若有名为 `app` 或 `json` 的专属参数，在 `snip render` 中分别用 `--plugin.app`、`--plugin.json`。`--app` 选择软件，`--json` 控制命令输出格式。

`snip plugin create matlab` 创建一个能出图的示例目录。修改注册、截图区域或静态资源后，用 `snip plugin manifest matlab` 更新清单。`validate` 校验清单和入口，`build` 生成预览，`pack` 制作 ZIP。确认预览后再运行 `snip plugin install matlab.zip`。示例只演示插件接口，具体软件界面需要自行实现。完整命令见[插件管理与开发](plugins.md)。

```sh
snip render main.py -o code.png --json
snip batch manifest.json --json
snip verify --suite terminals --strict-bytes --report ./report
snip benchmark --case text --text-count 10 --repeat 3
```

`--json` 让调用方从标准输出读取 JSON。渲染成功时 `count` 和 `outputs` 给出数量及绝对路径，进度写入标准错误。返回码 `0` 表示成功，检查未通过时可返回 `1`，参数或输入错误通常返回 `2`。`verify` 和 `benchmark` 默认输出 JSON。

查询命令只在第一个 `--` 之前识别选项。例如 `snip info --json -- --help` 会把 `--help` 当作软件名，返回未知软件的 JSON 错误。`snip info vscode -- --json` 会报告多余参数，输出格式仍为普通文本。

`snip doctor --json` 每次都会调用 `fc-match` 和 `fc-list`。任一命令异常退出时，检查结果会列出命令名和退出码。修复 Fontconfig 配置后，在同一宿主进程中重新运行诊断即可。

`snip batch manifest.json --json` 遇到字段类型错误时返回一份带 `ok`、`command` 和 `error` 的 JSON。比如无版本清单把 `preset` 写成 `["jy"]`，`error` 会指出 `item 1: preset requires a string`。`snip plugin check --json` 还会保留逐项的 `checks`，可按插件查具体原因。`--help` 输出帮助文本。

省略 `--suite` 时，`snip verify` 在临时目录重绘内置的 27 套 300 张样图。只检查[剪映专业版](renderer-selection.md#剪映专业版)用 `snip verify --suite jianying`。安装版用像素摘要和尺寸、DPI 核对，`--strict-bytes` 还比较 PNG 文件摘要。提供 `--baseline DIR` 时可用原图比较并生成差异图。不同字体和 Chromium 版本可能改变像素，请在相同环境中作严格比较。插件外接样例用 `snip plugin test ID` 单独验证。
