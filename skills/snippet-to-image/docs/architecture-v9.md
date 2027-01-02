# V9 插件架构与迁移

`snip` 从 38 个内置插件生成 173 条视图声明、39 套模板和 90 个公开参数。CLI、V2 清单、软件查询和插件自测共用当前注册表的声明。日常用法见[命令指南](../references/cli.md)，开发和故障恢复见[插件指南](../references/plugins.md)。

## 一次渲染经历哪些步骤

以 `snip render --jianying.playhead 3.2 -o frame.png` 为例，参数前缀确定剪映为目标插件。等价写法是 `snip render --app jy --playhead 3.2 -o frame.png`。V2 项目可以使用 `{"app":"jy","jianying.playhead":3.2,"output":"frame.png"}`。

1. [注册表](../scripts/plugins/lifecycle.py)为本次调用固定一份快照。[发现器](../scripts/plugins/discovery.py)读取插件清单，校验依赖、参数和前端资源。查询软件列表无需导入窗口的 Python 实现。
2. [命名空间](../scripts/plugins/namespaces.py)按目标插件解析字段。[路由](../scripts/capabilities/routing.py)根据应用、视图和模式决定使用哪个 `ViewSpec`。[校验器](../scripts/core/validation.py)仅放行通用字段和当前视图声明的选项。
3. [运行时](../scripts/plugins/runtime.py)按需加载[剪映入口](../gui/jianying/plugin.py)，对照 [plugin.json](../gui/jianying/plugin.json) 核验注册结果。[计划和会话](../scripts/core/session.py)按页交付配置，浏览器在离线页面中调用 `renderJianying`。
4. [输出模块](../scripts/core/output.py)保护输入与素材，按页原子写入 PNG。旧分页仅在整批成功后归档。批次中显式选择了故障插件会返回错误，之前已成功写出的页面仍在原处。

## 版本与职责

| 版本 | 实现 | 可以验证的行为 |
| --- | --- | --- |
| 8.3 | [参数归属](../scripts/plugins/options.py)与[批量继承](../scripts/core/inheritance.py) | 不同外接插件可以把同名字段分别定义为路径和字符串。禁用 Access 后剪映仍拒绝 `--record`。从 IDEA 切到剪映时，默认项目名不会覆盖场景名。 |
| 8.4 | [资源检查](../scripts/plugins/assets.py)与[诊断](../scripts/diagnostics.py) | 缺少 `gui/jianying/app.js` 时在发现阶段报告剪映故障。共享文件故障在 `plugins.component_issues` 中列出原因和受影响的软件。 |
| 8.5 | [领域能力](../scripts/capabilities/) | 数据库处理语句拆分、配对结果和分页，IDE 处理源码与日志配对，终端处理提示符和日志流，媒体处理二进制输入和场景图片依赖。核心负责调度、输入保护与输出。 |
| 8.6 | [公共组件接口](../gui/components/manifest.json)与[页面加载](../scripts/engines/browser.py) | 内外窗口使用相同的资源解析和离线加载规则。版本不符、缺少文件和循环引用均有诊断。 |
| 8.7 | [PluginRegistry](../scripts/plugins/lifecycle.py) | 不同插件目录可在同一进程中共存。刷新时整体切换声明与缓存，已进入的会话保留原有快照。 |
| 8.8 | [外接进程](../scripts/plugins/worker.py)与[数据协议](../scripts/plugins/_protocol.py) | 外接入口和钩子在独立进程中运行，结果用 JSON 回传。某次调用崩溃或超时，下一次调用可重新启动。 |
| 9.0 | [注册接口](../scripts/apps/registry.py)与[脚手架](../scripts/plugins/scaffold.py) | 内置和外接窗口使用 API 1 的 `register(registry)`。`snip plugin manifest` 根据开发目录重新生成声明，`--check` 只比较差异。 |
| 9.1 | [批量预检](../scripts/batch.py)与[素材索引](../scripts/core/resources.py) | 后项从 CMD 切换到剪映时，即使有无效参数，也会保留可识别的预览图和字幕图片，避免前项覆盖它们。 |
| 9.2 | [命令输出](../scripts/commands/streams.py)与[会话快照](../scripts/plugins/lifecycle.py) | 并发命令逐份写出完整 JSON。进入会话时固定声明，首次查询的时机不再改变结果。 |
| 9.3 | [图片读取检查](../scripts/capabilities/media.py) | 配置和分页阶段通过 `local_image` 读取 JSON 场景图片时，核对字段、路径和声明，命中缓存也要核对。 |
| 9.4 | [输入依赖索引](../scripts/core/dependency_index.py) | 按注册表快照索引可读清单，保护已禁用或隔离插件的输入。异常项中能识别的多个文件名分别参与预检。 |
| 9.5 | [直接图片路径](../scripts/capabilities/media.py) | 直接输入保留原文件名，按完整路径校验。场景字符串继续相对 JSON 所在目录解析。 |
| 9.6 | [宿主调用](../scripts/plugins/lifecycle.py)与[错误输出](../scripts/commands/streams.py) | `PluginRegistry.run()` 将解析器的帮助退出转换为返回码。无版本清单的非法类型也能定位到条目和字段。 |
| 9.7 | [批量完整性](../tests/test_batch_integrity.py)与[宿主回归](../tests/test_host_errors.py) | 交叉验证插件状态、选择器类型、多个候选输入、报错顺序、原图字节和 JSON 响应。 |
| 9.8 | [素材路径](../tests/test_media_paths.py)、[参数前缀](../tests/test_namespaces.py)与[并发诊断](../tests/test_command_streams.py) | 错误视图和混用插件前缀时仍保护输入。按字段保留文件名或去除首尾空白。工作进程与宿主分开启动，字体诊断只调整本次检查的行为。 |
| 9.8.1 | [批量输入保护](../tests/test_batch_integrity.py)与[宿主字体诊断](../tests/test_host_errors.py) | 混用插件前缀时检查候选软件的场景图片。无效视图保留继承的 VMware 截图。常驻进程每次诊断都重新检测字体。 |
| 9.8.2 | [主题与插件参数](../tests/test_namespaces.py)和[字体匹配](../tests/test_command_streams.py) | `theme` 与继承软件的专属参数冲突时，预检仍保护场景图片和路径参数。字体查询结果为空时，下一次渲染会重新查询。 |
| 9.8.3 | [主题与视图冲突](../tests/test_batch_integrity.py)、[视图切换](../tests/test_dependency_index.py)和[字体加载](../tests/test_command_streams.py) | 错误项的主题或模式与插件视图冲突时，预检仍保护原视图使用的图片。字体文件打不开时，修复配置后可在同一进程重试。 |
| 9.8.4 | [分页记录](../scripts/core/artifacts.py)与[输出测试](../tests/test_output.py) | 归档失败的旧页在下次成功出图后重新核验。文件名仅大小写不同时，按输出目录的实际行为区分或合并记录。 |

### 分页归档

绘制前记录原名和小写名对应的缓存状态。如果两份记录都不存在，程序会从第一张编号页（`-001` 或 `-001-001`）查出目录里实际使用的文件名，再按这个名字查找旧版缓存。这样，升级后首次出图就改了文件名大小写时，也能沿用原有记录。若旧版已丢弃某页的记录，新版会把该页留在原处。

第一张 PNG 写入后，通过文件标识判断小写名是否指向同一张图。同批中共用记录的单图和分页输出一起提交。归档前还会核对旧页名与本次拼出的编号页名，避免误移另一组文件。

整批成功后，先排除本批输入、输出和被修改的文件，再把当前页及已核实的待归档页一起写入缓存。缓存提交失败时不移动文件。移动失败的页仍有原始指纹，重跑时会重新检查。已移走的页在下一次核对时自然退出记录。缺少可信记录的历史文件留在原处。

### 批量写入与素材读取

预检先解析每项实际使用的输入。某个参数格式错误时，仍逐字段恢复可用的值，按正常继承规则选择软件和视图。软件已知但视图无效时，只合并该软件声明的素材字段。输出若与保留的输入冲突，写入该页前即停止。若没有冲突，仍按清单顺序报告原始错误，已写完的页面会保留。

可执行的视图和需要保护的输入分开索引。即使插件已禁用或入口缺失，只要发现器仍能读取其声明，预检就能识别对应的别名、私有路径参数和场景图片字段，无需加载入口。软件名未知或选择器冲突时，回退到当前快照中已知的素材字段集合。有效视图仍只检查自己的声明。无法读取的插件清单没有可用的专属字段信息。见[索引测试](../tests/test_dependency_index.py)。

预检与运行期共用点分字段名和本地路径解析规则。`captions[0].image` 对应 `captions.image`，与 `tracks.clips.image` 分开声明。配置钩子和分页迭代器各自绑定读取检查，首次读取时从计划中的 JSON 建立字段与路径索引。检查覆盖内置插件及外接进程使用的[共享图片接口](../scripts/content/scene.py)，插件自行打开的文件不经过这一接口。

图片字段默认保留文件名原文。VMware 的 `screen` 引用 ` photo.png` 时，同目录的 `photo.png` 仍可用作输出。剪映解析场景时会去掉路径两端的空白，因此在 `trim_assets` 中列出对应字段。直接传入的文件名始终保留原文。软件名不明确时，预检保留各候选声明中同一字段的不同路径规则。

`view` 误填数组、对象、空字符串或未知视图名时，预检覆盖该软件所有视图的素材，并跳过切换视图时的输入清理。VMware 因此保留从 `defaults` 继承的截图。合法切换到 `summary` 仍会清除原控制台的非 JSON 输入。V2 的 `view: null` 清除默认视图，`input: null` 清除默认输入。

混用不同软件的限定参数时，预检分别保护各前缀声明的路径。若没有明确指定或继承软件，预检还会合并这些插件声明的场景字段。即使只有一个插件的参数是文件路径，其他候选插件的场景图片也受保护。执行到该项时仍按原顺序报告参数错误。

V2 的 `layer()` 会先按默认软件解析专属参数，再由 `inherit()` 用 `theme` 清除默认样式。若 `theme` 与显式插件视图或专属参数冲突，预检用原软件和视图识别合并后的输入。例如默认软件为剪映时，`view: timeline`、`playhead` 和 `jianying.playhead` 都能帮助识别剪映场景。使用 `theme` 正常切换到通用 `editor` 或 `terminal` 视图时，不会保留剪映图片。

如果模式或布局使继承的视图失效，`inherit()` 会在执行切换钩子前记录原视图和当时的输入。只有该项解析或校验失败时，预检才会把原视图的素材声明加入检查。同一输入合并两边的字段及空白处理规则，切换后丢弃的截图单独保护。已被 `text` 替换或用 `input: null` 清除的默认场景不会重新加入。

[场景回归](../tests/test_scene_assets.py)用真实 PNG 逐视图比对预检结果与读取记录，覆盖 15 款软件的 28 个视图。另见[输出冲突测试](../tests/test_output.py)和[命令并发测试](../tests/test_command_streams.py)。

### 参数隔离的边界

同名短参数先按软件确定类型、别名、取值范围和默认值。未选择软件且短名有歧义时，命令给出可用前缀。明确指定 `--app` 后，其他软件的前缀会报错。宿主保留的选项仍由宿主定义。

跨软件切换时，通用格式参数按[可继承字段](../scripts/capabilities/fields.py)传递，专属值在调用目标插件的继承钩子前剔除。需要显式清空的文件输入只有在两个视图共享同一声明时才可沿用，否则须用 `null` 清除。显式写在当前项目里的非法参数会指出项目和字段。

### 组件、文件和版本

38 份包清单共列出 191 个本地静态资源。公共组件目录声明了 29 个带接口版本的文件。`resources` 记录包内路径，`components` 记录直接引用，`component_versions` 固定直接和间接依赖所需的接口版本。以 Windows Terminal 为例，`windows-terminal.js` 引用 `terminal.js`，后者需要 `font.js` 和 xterm.js，xterm.js 又依赖其 CSS。

静态检查覆盖可识别的 HTML、CSS 和 JavaScript 引用。运行时拼出的路径仍需在可用资源中。页面请求由 Playwright 拦截，`https://snippet.invalid/` 仅用于本地寻址。未登记的路径和其他站点的请求会被拦截。`snip plugin test ID` 试绘样例的第一页，其他视图仍需单独验证。

共享依赖故障可能同时影响多个插件。当前 `font.js` 供 38 个插件使用，`rich.js` 供 9 个插件使用。诊断保留各插件的错误，同时按公共文件及原因汇总。修复后重新运行 CLI，或在常驻进程中调用 `refresh()`。

### 注册表与外接进程

`PluginRegistry(home=...)` 可独立选择插件目录。`use()` 固定当前快照，`run()` 直接执行一条命令。管理命令成功后刷新所属实例。另一个进程改动安装目录时，调用方应主动刷新。正在运行的会话保留旧声明，但磁盘上的源码和图片没有版本副本，应避开渲染期间的原地替换。切换实例后重新取得 `request_type()` 和参数解析器。

外接 Python 钩子逐次启动，默认上限为 10 秒，可通过 `SNIPPET_PLUGIN_TIMEOUT` 设置正的有限秒数。外接页面每步等待上限取该值和 5 秒中的较小值。单次响应最多 64 MiB，分页结果整批返回。进程之间不保留模块变量。POSIX 超时或退出时清理同一进程组，Windows 仅结束直接子进程。**外接代码保有当前用户的文件和系统权限，仅安装可信插件。**

宿主只分发公开命令。插件工作进程通过独立的 Python 模块启动，在子进程中恢复调用者的工作目录。软件查询命令仅在 `--` 之前识别帮助和 JSON 开关。

`doctor` 在自己的字体实例上执行严格缺字检查，保持宿主的警告设置。每次诊断用 `ContextVar` 隔离字体匹配与 OpenType 度量缓存，同次 `--gui` 试绘复用这份缓存。诊断结束或报错后恢复原上下文，普通渲染缓存保持不变。`fc-match` 或 `fc-list` 异常退出，或没有可用字体时，`doctor --json` 返回诊断及退出码 1。

普通渲染在选出可用字体后才共享该次匹配结果。读取字体度量时会核对字体族、字符映射和每 em 单位数。Fontconfig 返回空列表、字体文件缺失或损坏、字体族不符时，修复后可直接重试。单次排版会复用查询结果并跳过已读取失败的文件，下一次排版重新尝试。共享缓存最多保留 128 项匹配和 16 项度量，并发失败不会清除其他线程的成功结果。

## 从 V8.2 迁移

- 旧 CLI 短名、V2 `app`、旧 JSON 的 `preset` 和无版本清单继续可用。外接插件如有同名选项，可写 `--插件ID.参数名` 和 `插件ID.字段名`。完整示例见[参数与批量](../references/plugins.md#批量与发布)。
- 新建窗口默认使用四文件注册模式，原有三文件 `configure` 入口继续可用。外接插件可以声明自己的窗口和钩子。通用文档样式、全局自动路由和宿主内置模式仍由宿主管理。
- 移除 `scripts/apps/` 和 `scripts/content/` 下 32 个历史转发模块。直接导入旧内部模块的代码需要更新。专属实现位于 `gui/<插件ID>/`，通用接口在 `scripts/apps/registry.py`，共享业务规则在 `scripts/capabilities/`。例如 `scripts/apps/idea_project.py` 对应 `gui/idea/project.py`，`scripts/content/ssms.py` 对应 `gui/ssms/content.py`。

## 验证方法

开发目录执行 `python3 -B tools/ci.py` 检查注册声明、能力表、基准摘要、离线 Chromium 和测试集。`snip verify --strict-bytes` 在安装版按随附摘要复验。指定 `--baseline` 可直接对照旧版本的 `examples` 目录。字体或 Chromium 版本变化可能改变像素。

[V9.8.4 回归报告](verification-v9.8.4.json)记录了独立安装版按 27 份清单重绘的 300 张 PNG。所有图片均与 V9.8.3 原图逐字节一致。历史对比见 [V9.8.3 报告](verification-v9.8.3.json)、[V9.8.2 报告](verification-v9.8.2.json)、[V9.8.1 报告](verification-v9.8.1.json)、[V9.8 报告](verification-v9.8.json)、[V9.7 报告](verification-v9.7.json)、[V9.3 报告](verification-v9.3.json)和 [V9.0 报告](verification-v9.json)。

接口回归见[参数命名空间](../tests/test_namespaces.py)、[跨软件继承](../tests/test_capability_scopes.py)、[前端资源](../tests/test_plugin_assets.py)、[注册表生命周期](../tests/test_registry_lifecycle.py)、[外接进程](../tests/test_plugin_worker.py)和[插件开发流程](../tests/test_plugin_scaffold.py)。
