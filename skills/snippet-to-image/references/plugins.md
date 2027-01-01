# 本地插件管理与开发

安装 [snip](cli.md) 后可在任意工作目录运行 `snip plugin`。在技能根目录也可用 `python3 scripts/plugin.py`。内置软件默认启用，已有的 `--preset`、`--view` 和批量清单可以继续使用。`snip plugin list` 显示实际安装状态，[能力清单](capabilities.md)记录发布时的内置配置。

## 创建、预览和打包

```sh
snip plugin create matlab
snip plugin validate matlab
snip plugin build matlab
snip plugin pack matlab
snip plugin install matlab.zip
snip plugin test matlab
```

`matlab` 是示例 ID。创建命令生成 `plugin.json`、`plugin.py` 和 `index.html`，初始内容为记录列表。按需修改这三个文件后再试绘。`create` 可用 `-o DIR` 指定新目录，已有目录会保留。`validate`、`build`、`pack` 都可读取本地目录或 ZIP，无需先安装。检查和试绘会以当前用户权限执行 Python 入口，只使用可信来源。

`build` 读取 `sample` 并在当前目录输出 `matlab-preview.png`，多页只预览第一页。`pack` 默认生成 `matlab.zip`。两者都可用 `-o` 指定源目录外的输出路径。打包后仍需 `install` 才能通过 `snip render --app matlab` 使用该插件。

## 试装一个新软件

附带的 `lab-log` 将时间和记录排成两列。下面在临时目录里安装，命令只影响当前子 Shell 的插件配置。将括号内的命令放在一起执行。输出图留在当前目录。

```sh
(
  set -e
  export SNIPPET_PLUGIN_HOME="$(mktemp -d)"
  python3 scripts/plugin.py install references/lab-log
  python3 scripts/plugin.py test lab-log
  python3 scripts/render_snippet.py --preset lab-log --log-caption '实验一' \
    --text '09:12:01 校准传感器\n09:12:05 温度 23.4 °C' --decode-escapes \
    --width 480 --scale 2 --output lab-log.png
  python3 scripts/plugin.py uninstall lab-log
)
```

日常安装时，在常用环境里直接执行 `python3 scripts/plugin.py install references/lab-log`。以后启动渲染器就能使用这个预设。插件入口是有当前用户权限的 Python 代码，安装检查也会导入入口。**仅安装信任的本地插件**。Chromium 离线绘图，Python 子进程仍可访问用户有权访问的文件和服务。

## 管理命令

| 在 `snip plugin` 后追加 | 效果 |
|---|---|
| `list` | 列出内置和外接插件的 ID、版本、来源与启用状态。 |
| `info keil --json` | 查看安装位置、视图、模板、选项、依赖和试绘输入。 |
| `check` 或 `check keil` | 检查启用集合和 Python 入口。省略 ID 时遍历全部已启用插件。 |
| `test keil` | 用插件的 `sample` 实际渲染第一页，返回像素尺寸，图片留在内存中。 |
| `install ./lab-log.zip` | 从本地 ZIP 或目录预检、安装、同版本重装或升级外接插件。 |
| `disable lab-log` | 保留安装目录，下次启动移除该插件的路由和独占选项。 |
| `enable lab-log` | 复核依赖、选项冲突和入口后重新启用。 |
| `uninstall lab-log` | 将外接插件移到备份目录并移除其禁用记录。 |

各命令均可加 `--json`。成功退出码为 `0`，错误为 `2`。内置插件随技能升级，支持启用和禁用。外接插件可独立升级，保留原有启用状态。旧版本覆盖新版本会报错。升级和卸载成功后，命令会打印原目录的备份位置。需要恢复较低版本时，先卸载当前外接版本，再安装指定的备份目录。

默认用户目录为 `~/.config/snippet-to-image/`。`plugins/<id>/` 保存外接插件，`disabled.json` 记录禁用列表，`backups/` 保存被替换的版本。`SNIPPET_PLUGIN_HOME` 可指向另一套完整配置，适合项目或测试隔离。每个 Python 进程在首次发现时固定插件集合，管理命令生效后重新启动常驻进程。更新全局技能会保留用户目录。

## 三个文件接入新软件

以 [plugin.json](lab-log/plugin.json)、[plugin.py](lab-log/plugin.py) 和 [index.html](lab-log/index.html) 为起点。换一个唯一的 ID、显示名和专属参数名，即可在自己的目录开发。新窗口默认使用 `configure` 接口，核心会自动注册预设、命令行参数、V2 字段、截图区域和自测。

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

`log_caption` 在终端中写成 `--log-caption`，在 V2 中保留下划线。`path` 字段随清单目录解析并参与输出覆盖检查。安装 `lab-log` 后，可用这份清单各输出一张完整图和一张记录区域图。

```json
{
  "version": 2,
  "defaults": {
    "preset": "lab-log", "width": 480, "log_caption": "实验一",
    "text": "09:12:01 校准传感器\n09:12:05 温度 23.4 °C"
  },
  "items": [
    {"output": "log-full.png"},
    {"region": "events", "output": "log-events.png"}
  ]
}
```

发布前先用 `check` 检查注册，再用 `test` 验证试绘。ZIP 根目录应直接包含 `plugin.json` 或仅有一个插件文件夹。包内容最多 4096 项，解包总量和 ZIP 文件各至多 64 MiB，清单最多 1 MiB。使用普通文件和目录，去掉软链接、加密条目和重复路径。安装时会跳过 Python 字节码缓存。
