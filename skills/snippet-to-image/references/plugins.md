# 本地插件管理与开发

V9.8.3 用 `snip plugin` 管理插件，旧命令的替换方式见 [V8 迁移](cli.md#v8-迁移)。内置软件默认启用。`snip plugin list` 显示实际安装状态，`snip list` 列出可用的 `--app` 名称。管理命令使用完整插件 ID，如 `snip plugin test jianying`。渲染时可用别名 `--app jy`。[能力清单](capabilities.md)记录发布时的内置配置。

## 创建、预览和打包

```sh
snip plugin create matlab
snip plugin manifest matlab --check
snip plugin validate matlab
snip plugin build matlab
snip plugin pack matlab
snip plugin install matlab.zip
snip plugin test matlab
```

`matlab` 是示例 ID，初始内容为记录列表。默认生成 `plugin.json`、`plugin.py`、`surface.py` 和 `index.html`。`create` 可用 `-o DIR` 指定新目录，已有目录会保留。修改注册、区域或资源后运行 `snip plugin manifest matlab`。`--check` 仅检查差异，适合在提交前运行。`manifest` 处理开发目录，`validate`、`build`、`pack` 都可读取本地目录或 ZIP，无需先安装。生成清单、检查和试绘会以当前用户权限执行 Python 入口，只使用可信来源。

`build` 读取 `sample` 并在当前目录输出 `matlab-preview.png`，多页只预览第一页。`pack` 默认生成 `matlab.zip`。两者都可用 `-o` 指定源目录外的输出路径。安装后可在 `snip render` 中用 `--app matlab` 选择该插件。

## 试装一个新软件

附带的 `lab-log` 将时间和记录排成两列。在技能根目录执行括号内的整组命令，临时安装只影响当前子 Shell 的插件配置。输出图留在当前目录。

```sh
(
  set -e
  export SNIPPET_PLUGIN_HOME="$(mktemp -d)"
  snip plugin install references/lab-log
  snip plugin test lab-log
  snip render --app lab-log --log-caption '实验一' \
    --text '09:12:01 校准传感器\n09:12:05 温度 23.4 °C' --decode-escapes \
    --width 480 --scale 2 --output lab-log.png
  snip plugin uninstall lab-log
)
```

日常安装时，在技能根目录执行 `snip plugin install references/lab-log`。之后用 `snip info lab-log` 查看软件信息，`snip options lab-log` 查看参数。插件入口是有当前用户权限的 Python 代码，安装检查也会导入入口。**仅安装信任的本地插件**。Chromium 离线绘图，Python 子进程仍可访问用户有权访问的文件和服务。

## 管理命令

| 在 `snip plugin` 后追加 | 效果 |
|---|---|
| `list` | 列出内置和外接插件的 ID、版本、来源与启用状态。 |
| `info keil --json` | 查看安装位置、视图、模板、选项、依赖和试绘输入。 |
| `check` 或 `check keil` | 检查启用集合和 Python 入口。省略 ID 时遍历全部已启用插件。 |
| `test keil` | 用插件的 `sample` 实际渲染第一页，返回像素尺寸。默认只在内存中试绘，加 `-o keil.png` 可保存图片。 |
| `install ./lab-log.zip` | 从本地 ZIP 或目录预检、安装、同版本重装或升级外接插件。 |
| `disable lab-log` | 保留安装目录，下次启动移除该插件的路由和独占选项。 |
| `enable lab-log` | 复核依赖、选项冲突和入口后重新启用。 |
| `uninstall lab-log` | 将外接插件移到备份目录并移除其禁用记录。 |

各命令均可加 `--json`。成功退出码为 `0`，错误为 `2`。内置插件随技能升级，支持启用和禁用。外接插件可独立升级，保留原有启用状态。旧版本覆盖新版本会报错。升级和卸载成功后，命令会打印原目录的备份位置。需要恢复较低版本时，先卸载当前外接版本，再安装指定的备份目录。

默认用户目录为 `~/.config/snippet-to-image/`。`plugins/<id>/` 保存外接插件，`disabled.json` 记录禁用列表，`backups/` 保存被替换的版本。`SNIPPET_PLUGIN_HOME` 可指向另一套完整配置，适合项目或测试隔离。更新全局技能会保留用户目录。常驻 Python 程序可用 `PluginRegistry` 管理不同目录并按需刷新，见下文。

## 故障诊断与恢复

发现清单损坏、入口文件缺失、声明冲突或依赖异常时，`snip` 会暂时移除出错插件和依赖它的插件。其余软件和普通文字仍可出图。隔离不写入 `disabled.json`。修好文件或补齐依赖后，下次运行命令会重新检查。手动禁用的插件则需主动启用。

| 命令 | 适合排查的问题 |
|---|---|
| `snip doctor --json` | 只读检查环境、插件声明和前端资源。`plugins` 下列出 `healthy`、`quarantined`、`disabled`。`issues` 逐项给出故障路径和建议。`component_issues` 按共享组件和原因汇总 `affected` 插件。发现故障时退出码为 `1`。 |
| `snip plugin list --json` | `enabled` 记录启用开关，`status` 区分可用 `active`、已隔离 `quarantined` 和已禁用 `disabled`。 |
| `snip plugin check --json` | 逐项核对声明和 Python 入口，汇总所有检查结果。外接入口由独立子进程检查。有失败时 `ok` 为 `false`，退出码为 `2`。加完整 ID 可单查一个插件。 |
| `snip doctor --gui` | 另行试绘代表性的内置窗口、文字和网格。用 `snip plugin test jianying` 可指定插件实际试绘。 |

普通启动按需加载 Python 代码。若清单正常而入口在导入时出错，用 `snip plugin check` 定位。`snip render` 和 `snip batch` 成功时会提示发现的插件故障，`--json` 输出附带 `issues`。明确选择已隔离的软件会返回错误，批量命令也会报告对应项目。

假设外接插件 `lab-log` 的清单已经损坏。可用目录名查询和禁用，再从可信副本重装。下面的 `references/lab-log` 位于技能根目录。

```sh
snip plugin info lab-log --json
snip plugin disable lab-log
snip plugin install references/lab-log
snip plugin enable lab-log
snip plugin check lab-log
snip plugin test lab-log
```

重装会备份旧目录并保留禁用状态。若无需保留这个插件，可直接用 `snip plugin uninstall lab-log` 将它移到备份目录。影响其他可用插件依赖的管理操作会报错。若故障来自同名内置插件和外接目录，内置插件优先，请按诊断中的路径移走外接副本或修正其 ID 和目录名。

若 `issues` 包含 `@state`，先备份并修复用户目录中的 `disabled.json`。它应为插件 ID 的 JSON 数组，如 `["lab-log"]`。状态文件损坏时会暂停加载外接插件并阻止管理命令改写状态。恢复原有禁用列表后，重新运行 `snip doctor --json` 核对。

## 统一注册接口

默认的 `registry` 插件与内置窗口共用 API 1。入口 `register(registry)` 先用 `registry.add(ViewSpec(...))` 声明各个视图，再用 `registry.application(...)` 声明默认视图和别名。`Template` 指定窗口目录、JavaScript 函数、配置函数和尺寸默认值。`surface.py` 的 `SURFACES` 指定模板目录对应的版本、语言和截图选择器。视图可声明独立输入校验、二进制输入识别、选项约束、查询拆分、继承和分页。外接插件只能注册自己的窗口，文档样式和全局路由由宿主管理。

在 `plugin.json` 中维护 ID、版本、依赖、参数组和试绘输入。用 `snip plugin manifest 目录` 从代码和静态文件生成视图、区域和资源清单。发布前运行 `manifest 目录 --check` 和 `build 目录`。修改已安装的插件时，在源码目录完成修改和验证后重新安装。

### 资源和共享组件

`resources` 使用插件相对路径，涵盖页面、脚本、样式、图片和数据等静态文件。`components` 记录直接使用的公共文件。`component_versions` 给出完整依赖链中每项所需的整数接口版本，须与 `gui/components/manifest.json` 一致。例如声明 `../components/terminal.js` 后，加载器会先引入它依赖的字体和终端组件。页面使用普通或 `defer` 脚本。新依赖须在清单中声明，动态拼接的资源路径也须指向已登记文件。

发现阶段核对静态引用、版本、缺失文件和循环依赖。共享组件故障时按 `component_issues` 中的路径修复文件，再运行 `snip doctor --json`。实际脚本执行和控件是否可见用 `snip plugin test ID` 或针对相应视图的 `snip render` 验证。

### 场景图片声明

本地 `.json` 场景引用的 PNG 和 JPEG 用 `ViewSpec.assets` 声明。字段名用点分隔，省略数组下标。例如字幕项 `captions[0].image` 需要 `assets=('captions.image',)`。使用三文件插件时，在对应视图的 JSON 中写 `"assets": ["captions.image"]`。这些字段由批量预检读取，与页面自带的静态 `resources` 分开登记。

默认按原文匹配图片路径，包括文件名前的空格。如果插件解析某个字段时会调用 `strip()`，请同时把它列入 `trim_assets`。例如 `assets=('cover', 'screen'), trim_assets=('cover',)` 只对 `cover` 去除首尾空白。`trim_assets` 只能包含该视图已声明的图片字段。预检和读取核对都使用这份规则，直接传入的图片路径始终保留原名。

```python
from scripts.content.scene import local_image

def caption_image(plan, caption, index):
    return local_image(caption['image'], plan.request.input.parent,
                       f'captions[{index}].image', field='captions.image')
```

`local_image` 在打开文件或复用缓存前检查字段与路径。字段须在本视图声明，且原场景中该字段确实引用了这张图。若报错包含 `ViewSpec.assets`，核对字段和相对路径，更新注册代码后重新生成清单。内置和外接插件的配置及分页都使用这项检查。插件直接调用 Python 文件接口的读取不在检查范围内。

### 超时与恢复

外接 Python 入口及每次钩子调用各用一个子进程。`SNIPPET_PLUGIN_TIMEOUT` 指定每次调用的上限，默认 10 秒，限正的有限秒数。外接网页单步等待上限为该值与 5 秒中的较小值。超时或崩溃时本次调用失败，下一次调用使用新进程。POSIX 会清理同进程组的辅助进程，Windows 只终止直接子进程。插件仍以当前用户身份运行。

配置及分页结果须能转成 JSON。每次响应最多 64 MiB，分页结果整批回传，超大任务请分开输入。各次调用之间避免依赖模块变量。传入的 `clock` 在单次调用中使用同一个时间快照。

### 常驻进程刷新

从技能根目录运行 Python 时，可为每个配置目录创建实例。`registry.run()` 返回命令退出码。调用 `registry.run(["plugin", "check", "--help"])` 会打印帮助并返回 `0`，宿主可继续调用下一条命令。与帮助无关的 `SystemExit` 和程序错误仍向上传播。通过这个实例完成安装、启停或卸载会自动刷新。若另一个进程改变了插件目录，在下一次调用前执行 `refresh()`。

```python
from scripts.plugins import PluginRegistry

registry = PluginRegistry(home=".snip-local")
registry.run(["list", "--json"])
registry.refresh()
with registry.use():
    from scripts.core.request import request_type
    request_class = request_type()
```

进入 `use()` 或渲染会话时便固定注册表快照，即使尚未首次查询插件也会沿用这份声明。刷新后重新进入 `use()` 取得新版请求类、路由和组件索引。插件文件仍在磁盘上，运行中请避免直接替换正在使用的代码和素材。

同进程并发调用 `registry.run()` 时，`--json` 的每份响应会完整写入标准输出，渲染进度写入标准错误，命令不会重定向宿主的标准流。多个响应按完成时的写入顺序出现，带缩进的 JSON 可能跨多行。需要分别收集每条命令的输出时，可用独立子进程。

`registry.run()` 只接受公开命令。外接插件的工作进程由渲染器单独启动。`doctor` 的严格缺字检查只作用于诊断用的字体实例，不会修改宿主的警告过滤规则。每次调用都会重新匹配字体并读取字体度量，包括 `--gui` 试绘。

若 Fontconfig 没有匹配到字体，或匹配到的文件缺失、损坏，修复配置后可在同一进程中直接重试渲染，无需先运行 `doctor` 或调用 `registry.refresh()`。已有的可用匹配会继续复用。要检查当前配置，运行 `snip doctor --json`。

## 三个文件接入新软件

只需要配置函数的单页窗口可用 `snip plugin create lab-demo --provider configure`，也可从 [plugin.json](lab-log/plugin.json)、[plugin.py](lab-log/plugin.py) 和 [index.html](lab-log/index.html) 起步。该形式直接维护清单，省略 `provider` 时沿用 `configure`。检查时使用 `snip plugin validate 目录`。

1. 在清单中指定 `id`、`name`、`version`、`api_version`、`entry`、`default` 和 `views`。ID 以小写英文字母开头，后续可使用小写字母、数字、短横线和下划线，共 1 至 64 个字符。`version` 采用 `1.0.0` 这样的三段数字，`api_version` 为整数 `1`。`entry` 是插件根目录的 Python 文件名。`default` 必须指向已声明的视图。
2. 在 Python 中定义 `configure(plan, clock=None)`，使用 `plan.raw` 读取输入文本，`plan.request` 读取类型转换后的参数，`plan.spec.view` 区分视图。返回可序列化的字典。核心依据缩放和窗口限制设置 `width`。如有辅助模块，用包内相对导入。
3. 在页面中创建可见的 `#workspace`。默认入口为 `window.renderWorkspace(data)`，可以异步完成排版，返回空值或警告字符串数组。把用户内容写入 `textContent`。外边距设为零。核心负责截图、标注、缩放和写入 PNG。把页面脚本、样式和图标随包分发。

### 声明字段

| 字段 | 用法 |
|---|---|
| `requires` | 如 `{"base-charts":"1.2.0"}`，要求相应插件已启用且版本达到下限。缺失依赖、版本过低、循环依赖以及禁用后会破坏依赖的操作均会报错。 |
| `platforms`、`locales`、`ui_versions` | 默认分别为 `["windows"]`、`["zh-CN"]`、`["default"]`。平台还可选 `linux`、`macos`，界面语言还可选 `en-US`。 |
| `views` | 每项用 `view` 命名。`frames` 默认 `["workspace"]`。`options` 列出当前视图接收的专属字段及需要的窗口参数，如 `width`。`template.function` 可重命名页面入口，`template.min_width` 默认 `240`。 |
| `option_groups` | 组名首字母大写。`fields` 里声明字段名、`type` 和 `help`，可设置 `choices` 或数字的 `bounds`。支持 `str`、`int`、`float`、`bool`、`path`、`strings`。字段须在至少一个视图的 `options` 中使用。请为专属字段选择可辨识的前缀。 |
| `components` | 如 `["components/ui.js"]`。在根页面用 `../components/ui.js` 引用。外接页面只能加载包内文件及清单列出的共享资源。 |
| `targets` | 如 `{"events":"#events"}`。声明的控件可通过 `--region events` 截取，也可用于 `--annotations`。`workspace` 固定对应 `#workspace`。 |
| `sample` | 一个 V2 项目，省略时使用文本 `OK`。试绘应选择本插件的窗口。文件路径相对 `plugin.json`，输出由核心接管。 |

### 批量与发布

`log_caption` 在终端中可写成 `--lab-log.log-caption`，在 V2 中写 `lab-log.log_caption`。已选定插件时也可用短名。两款外接插件可以声明同名字段并使用不同类型。完整前缀只能指向当前插件，宿主和内置保留字段仍受保护。`path` 字段随清单目录解析并参与输出覆盖检查。旧插件若声明了 `app` 或 `json` 专属参数，可继续使用 `--plugin.app` 或 `--plugin.json`，在 V2 中写 `plugin.app` 或 `plugin.json`。命令行的 `--app` 选择软件，`--json` 控制结果格式。

安装 `lab-log` 后，用 `snip batch manifest.json` 读取下面的 V2 清单，生成完整图和记录区域图各一张。

```json
{
  "version": 2,
  "defaults": {
    "app": "lab-log", "width": 480, "log_caption": "实验一",
    "text": "09:12:01 校准传感器\n09:12:05 温度 23.4 °C"
  },
  "items": [
    {"output": "log-full.png"},
    {"region": "events", "output": "log-events.png"}
  ]
}
```

发布前先用 `snip plugin check lab-log` 检查注册，再用 `snip plugin test lab-log` 验证试绘。ZIP 根目录应直接包含 `plugin.json` 或仅有一个插件文件夹。包内容最多 4096 项，解包总量和 ZIP 文件各至多 64 MiB，清单最多 1 MiB。使用普通文件和目录，去掉软链接、加密条目和重复路径。安装时会跳过 Python 字节码缓存。
