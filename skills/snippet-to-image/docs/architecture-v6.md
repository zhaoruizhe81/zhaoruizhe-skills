# V6.6 插件架构与验证

> 本文记录 V6 的行为和命令。当前版本请看 [snip 使用指南与迁移表](../references/cli.md)及[插件指南](../references/plugins.md)。

V6.6 将 37 款软件拆成可独立启停的内置插件。未指定插件时，核心仍可生成普通代码和文本图。使用原有软件时，继续用 `--preset`、`--view`、`--frame` 和原来的批量清单。新增软件可以从本地目录或 ZIP 安装，无需修改核心的注册表或参数类。

## 一张图如何生成

| 层 | 负责的工作 | 主要入口 |
|---|---|---|
| 核心 | 发现插件、组装参数、校验输入、制定计划、调度分页、截图、标注、保护输入文件并写入 PNG | [`scripts/plugins/`](../scripts/plugins/)、[`scripts/core/`](../scripts/core/)、[`scripts/engines/`](../scripts/engines/) |
| 共享代码 | 处理编辑器、终端、表格和网络数据，提供窗口主题、控件、图标和可见区域计算 | [`scripts/shared/`](../scripts/shared/)、[`scripts/apps/`](../scripts/apps/)、[`gui/components/`](../gui/components/) |
| 软件插件 | 声明视图、参数、版本、依赖和试绘输入，准备软件专属数据并排版 | 例如 [`gui/keil/`](../gui/keil/) 和 [`gui/navicat/`](../gui/navicat/) |

1. 进程首次使用插件时，`discovery.py` 扫描 `gui/*/plugin.json` 与用户插件目录，读取禁用列表，核对 ID、接口版本、依赖下限和循环依赖。`schema.py` 检查启用插件的模板、组件、参数与路由声明。
2. `options.py` 生成参数组。`core/request.py`、命令行和 V2 清单使用同一组字段。`apps/catalog.py` 根据清单中的别名、后缀、默认视图和输入选项选择视图。此时无需导入每个软件的 Python 实现。
3. 选中软件并需要它的校验、样式或页面配置时，运行时才加载对应实现。一个进程内缓存已加载的实现。更改启用状态后，下一次启动会根据新集合重新生成参数和路由。
4. 核心将文档或窗口的数据交给同一个离线 Chromium 会话。窗口使用独立页面。文档共用页面并在下一次绘图前清空内容和标注。尺寸检查、裁切、分页文件名和输出保护沿用 [V5 渲染流程](architecture-v5.md)。

## 开发与维护

**新增一个窗口插件**可参考 [lab-log 三文件示例](../references/lab-log/) 和[安装、开发及批量用法](../references/plugins.md)。清单声明 `log_caption` 和 `events` 区域，`plugin.py` 将输入转换为时间和记录，`index.html` 调用共享组件排版。下图来自该插件的两行输入，导出倍率为 2。

![实验记录窗口，显示校准传感器和温度两条记录](lab-log.png)

外接插件使用 `configure(plan, clock=None)` 接口。页面只可加载包内资源和清单声明的共享组件。安装检查和渲染会执行 Python 入口，权限与当前用户相同，安装前需要确认来源可信。用户插件、禁用记录和升级备份与技能目录分开保存。内置插件随技能更新，外接插件可独立升级和卸载。

**维护内置插件**时，在软件目录修改 `plugin.py` 的注册声明、`surface.py` 的界面区域或 `options.py` 的专属参数。支持普通文档的插件还有 `document.py`。`tools/plugin_manifest.py` 将这些声明编译到各自的 `plugin.json`，保留 ID、版本、依赖与试绘输入等手写信息。`--check` 会报告清单与源声明间的差异。旧模块导入路径保留兼容入口。

在开发目录运行以下命令，使用临时配置排除个人安装和禁用记录对内置能力表的影响。

```sh
(
  set -e
  export SNIPPET_PLUGIN_HOME="$(mktemp -d)"
  python3 -B tools/plugin_manifest.py
  python3 -B tools/capabilities.py
  python3 -B scripts/plugin.py check
  python3 -B scripts/plugin.py test keil
  python3 -B tools/ci.py
)
```

## 兼容性与视觉回归

[内置能力表](../references/capabilities.md)保留 90 个公开参数、38 套窗口模板与 168 条视图注册。37 个插件提供 166 条，核心保留通用编辑器和终端两条。按渲染内容统计，147 条为窗口，21 条为文档。按软件和视图去重后有 153 种组合，另外 15 条用于同名视图的窗口形式。

`check` 核对入口与声明。`test` 将清单中的 `sample` 按 V2 规则转换，渲染该插件的第一页并报告尺寸。单插件试绘用于定位加载或排版问题。

6.6.0 的 593 项自动化测试全部通过。37 个内置插件逐个试绘成功，分别只启用一个插件时也都能加载自身配置。独立安装版和全局版各重绘 26 份清单，均生成 292 张 PNG，与 5.6.0 在同机的参考图逐字节一致。两份[逐图报告](verification-v6.6.json)内容相同。测试环境使用 Playwright 1.65.2 和 Chromium 159.0.8154.6。

以下命令可在同机对安装副本复验。`--skill` 指向包含 `scripts/render_snippet.py` 的目录。跨机器比较时字体和 Chromium 版本都会影响结果。

```sh
python3 -B tools/verify.py --skill "$HOME/.config/opencode/skills/snippet-to-image" \
  --baseline examples --strict-bytes
```

## 命令行初始化测量

在同一台 macOS arm64 机器上使用 Python 3.14.10 和空的用户插件配置，交替启动两个版本的独立 Python 进程。每版运行 13 次，去掉各自首轮，统计其余 12 次的中位数。计时包含进程启动、导入、创建参数解析器和退出，未启动 Chromium 或生成图片。

| 版本 | 进程耗时中位数 | 已导入的 `gui.*` 模块数 |
|---|---:|---:|
| 5.6.0 | 659.69 ms | 107 |
| 6.6.0 | 434.60 ms | 0 |

本机初始化耗时下降 34.1%。实际出图还需加载选中的插件、启动浏览器、排版和编码。可查看[各次测量值](startup-v6.6.json)，或在两个版本的根目录分别计时运行下列命令。

```sh
python3 -B -c 'from scripts.cli import make_parser; import sys; make_parser(); print(len([n for n in sys.modules if n.startswith("gui.")]))'
```
