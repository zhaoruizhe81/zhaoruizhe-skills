# snippet-to-image · V4 架构与验收

> 本文记录 V4 的行为和命令。当前版本请看 [snip 使用指南与迁移表](../references/cli.md)。

4.2.0 把四阶段改动合在一次升级中。已有命令、无版本清单和 V2 清单继续使用，渲染入口仍为 `scripts/render_snippet.py`。软件、视图、版本和局部截图名称以[自动生成的能力表](../references/capabilities.md)为准。脚本可读取 [JSON 清单](../references/capabilities.json)。[上一版记录](architecture-v3.md)保留了历史测量和各模板的样图。

## 升级时要注意的行为

| 阶段 | 变化 | 对已有任务的影响 |
|---|---|---|
| V3.7.1 | 检查输出文件身份，按视图保护素材，修正 SSMS 的结果继承和格式识别 | 同批里两个名称指向同一份已输出的文件时，第二次写入报错。已成功写出的页面保留。 |
| V4.0 | 命令行和 V2 清单共用字段校验与视图选择 | SSMS 查询使用 `--sql-file` 时，纯文本与转义解码选项在两种入口下都可用。无版本清单仍按旧顺序合并。 |
| V4.1 | 软件参数按组定义，视图声明输入类型、拆分器、附加输入和图片路径 | 新增软件时可在应用模块描述限制。普通 JSON 里的 `cover` 字符串不会锁定同名输出。 |
| V4.2 | MySQL 表格按页格式化，浏览器测试按应用拆分，能力清单随注册项生成 | 沿用原有分页编号和列宽。发布检查会指出尚未更新的清单。 |

SSMS 的 `result` 在结果面板中指向数据表，在消息面板中指向回显文本。V2 从这两个面板之一切换到另一个时，如果默认项带有结果文件，需在当前项重给 `result`，或用 `null` 清除。这样可以避免把 CSV 内容显示为执行消息。直接读取结果或数据表时保留文件后缀，像 `[id],[label]` 这种 CSV 表头也能按表格处理。可运行示例见[输入和批量规则](../references/renderer-selection.md)。

## 从参数到 PNG

| 步骤 | 实现 | 约束 |
|---|---|---|
| 定义参数 | `scripts/core/options.py`、`scripts/apps/*_options.py`、`scripts/core/request.py` | 通用和专属字段一起构成只读 `Request`。选项声明提供类型、互斥组、序号范围和解析函数。 |
| 读取任务 | `scripts/cli.py`、`scripts/batch.py`、`scripts/core/manifest.py` | CLI 和 V2 共用类型转换与字段检查。批量路径以清单目录为基准。无版本清单保留原有转换规则。 |
| 合并与校验 | `scripts/core/inheritance.py`、`scripts/core/validation.py` | 只有 V2 合并阶段可以去掉不再适用的默认值。显式冲突报告字段来源。切换视图时，真实的第二份日志或编辑器源码需要明确清除。 |
| 选择视图 | `scripts/apps/registry.py`、`scripts/apps/catalog.py` | `Registry.application` 管理别名、默认视图、固定版本、后缀和隐式视图。`ViewSpec` 描述帧、选项、模式、输入、校验器和渲染模板。 |
| 读取内容 | `scripts/core/plan.py`、`scripts/content/source.py`、`scripts/content/` | `QueryInput` 指定拆分规则以及是否接受多份结果或目录输入。普通 SQL 按语句拆分，SSMS 的 T-SQL 按独立的 `GO` 批次拆分。软件专属解析留在各自模块。 |
| 排版与绘制 | `scripts/core/session.py`、`scripts/engines/` | 文本与表格通过 Pillow 绘制。GUI 使用离线 Chromium，一批共用浏览器，每张图使用独立页面。 |
| 写入与归档 | `scripts/core/resources.py`、`scripts/core/output.py`、`scripts/core/artifacts.py` | 先登记有效输入，再按页检查目标，单个 PNG 原子替换。只有整批成功才归档有来源记录且未被修改的多余旧页。 |

### 文件保护

预扫从合并后的任务收集路径，跳过被其他输入替换的默认源。后续任务即使有字段错误，仍尽量保留其中可识别的输入路径，错误按任务顺序报告。图片引用只沿当前视图的 `assets` 字段读取，例如 `messages.images` 和 `songs.cover`。读取相对图片路径时以场景文件所在目录为基准。

输出检查同时比较解析后的路径和文件系统返回的设备号、文件编号。每页绘制前和写入前都检查，原子替换后记录新文件的身份。大小写敏感卷可以区分 `Notes.png` 和 `notes.png`，大小写不敏感卷上第二个名称命中首张图时会报错。批量处理没有整批回滚，后续条目失败不会撤销前面成功的输出。

### MySQL 分页

`scripts/sql_tables.py` 的 `MySQLPages` 先遍历记录，计算全表列宽和显示行数。`scripts/engines/pillow.py` 再逐页格式化、解析和绘制，避免在首张图前构建所有页的文本和高亮片段。原始记录仍在内存中。整表列宽、行号宽度和跨页编号保持一致。

## 扩展与检查

1. 在 `scripts/apps/` 声明应用的参数组和视图。需要新字段时把参数组接入 `Request` 和 CLI 分组。复用已有字段时只声明适用范围。用 `registry.add` 注册视图，用 `registry.application` 登记路由，在 `catalog.py` 汇总。
2. 在应用的 `ViewSpec` 上声明二进制识别、查询拆分、替代输入、表格条件、图片字段和额外限制。新增图片字段时加入输入覆盖测试，尤其检查清单后续项使用的素材。
3. GUI 的版本、语言和局部区域在 `scripts/apps/surfaces.py` 登记。实现离线模板后，补充应用测试、样例清单和 `tools/suites.json`。浏览器用例放在 `tests/test_gui_*.py`，共享 `tests/workspace_case.py`，由 `tests/test_workspace_gui.py` 统一发现。
4. 执行下列命令重建能力清单、核对变更并运行测试。能力表由 `scripts/doctor.py` 的注册信息和命令行字段生成，生成器不启动浏览器。

```sh
python3 -B tools/capabilities.py
python3 -B tools/capabilities.py --check
python3 -B scripts/doctor.py --preset ssms --json
python3 -B -m unittest discover -s tests -p test_workspace_gui.py -k ssms -v
python3 -B tools/ci.py
```

同机回归用 `python3 -B tools/verify.py --skill "$SKILL" --baseline "$BASELINE" --strict-bytes --report "$REPORT"`。`SKILL` 是待测安装目录，`BASELINE` 是升级前的 PNG 目录，`REPORT` 指向独立的报告目录。固定字体、浏览器、Python 与 Pillow 版本后再比较字节。全局安装前可通过 `tools/install.py --expect` 校验安装目录与升级前副本，执行 `--apply` 会保留备份，随后用 `--check` 复核。

## 4.2.0 本机测量

同机对照 3.7.0，运行环境为 macOS arm64、Python 3.14.10 和 Pillow 13.0.0。对 7,030 组命令行与 V2 输入比较是否接受及最终路由，4.2.0 两个入口在这些组合中结果一致。旧版命令行的准入和路由保持一致，V2 修复了其中 11 组误拒。此项只检查任务计划，PNG 另行验收。

### 注册表、命令与安装

`python3 -B tools/ci.py` 退出码为 0，469 项测试通过，无跳过。Playwright 1.65.2 使用 Chromium 159.0.8154.6 完成浏览器自检。能力清单覆盖 130 种软件与视图组合、2 种带框变体、29 套 GUI 模板和 87 个公开参数。更换 Python 哈希种子后，`tools/capabilities.py --check` 仍通过。

入口对照覆盖登记视图、预设及别名的默认视图和隐式入口。每种入口分别传入内联文本或 SQL 文件，再套用 19 组参数。逐项比较接受或报错、应用、视图、窗口模式和配色预设。单独验证了 SSMS 的 `GO` 分批、结果与消息面板切换、后续任务的文件保护，以及大小写不同的输出名称。

3.7.0 的 449 个测试标识在新版仍可发现，另增 20 项测试。拆分前的 79 个 GUI 用例均保留，测试入口继续共用一个浏览器。两版 `argparse` 对 493 种长选项和可识别前缀的解析目标一致。

独立安装目录与本机全局目录均通过 `tools/install.py --check`。升级前的全局副本与安装器备份逐文件一致，比较时排除了 Python 字节码缓存。全局安装版的注册信息与生成的 JSON 一致，逐个核对了 51 个预设及别名。

### 样图回归

使用升级前保存的 3.7.0 样图作为基线。21 份清单产生的 250 个渲染计划在两个版本中的应用、视图、引擎、窗口模式、配色、输出名称、字号、行距和窗口宽度一致。

独立安装版和本机全局版各自重建 250 张 300 DPI PNG，均通过 `--strict-bytes` 检查。两版均无缺图或多图，每张图与 3.7.0 基线逐字节一致。两份报告也逐字节相同，归档的[逐图报告](verification-v4.2.json)记录了每张图的尺寸、DPI 和比对结果。

### 分页内存与耗时

排版测量使用四列 CSV，表头为 `id,group,score,status`，第 `i` 行从 0 开始计数，内容为 `f'{i+1},group-{i%8},{i%101},ok'`。开启行号，每页 25 条记录，先用 50 条预热。生成 `RenderPlan` 后回收垃圾，启动 `tracemalloc`，遍历 `layout_pages` 并收集页码，读取 Python 分配峰值，省略 PNG 绘制与编码。另将 1,000 条记录实际绘制为 40 张 PNG，两个版本的文件名和图像字节均一致。

| 记录数 | 页数 | 3.7.0 峰值（字节） | 4.2.0 峰值（字节） | 降幅 |
|---:|---:|---:|---:|---:|
| 1,000 | 40 | 770,027 | 360,212 | 53.2% |
| 10,000 | 400 | 7,652,186 | 3,482,110 | 54.5% |

完整进程测量使用 `python3 -B tools/benchmark.py --case mysql --rows 10000 --memory`，对照版加 `--skill` 指向旧目录。每页 50 条，计时覆盖 CLI 启动至退出。下表的峰值来自 `wait4.ru_maxrss`，只统计该进程。每种配置各运行一次。

| 记录数 | PNG 数量 | 旧版耗时 | 新版耗时 | 旧版峰值（字节） | 新版峰值（字节） |
|---:|---:|---:|---:|---:|---:|
| 1,000 | 20 | 2.500 秒 | 2.586 秒 | 107,479,040 | 110,362,624 |
| 10,000 | 200 | 13.459 秒 | 13.549 秒 | 100,040,704 | 100,188,160 |

本次测量显示排版阶段的 Python 分配峰值下降。包含字体、绘图和 PNG 编码的完整进程峰值未见下降，也未观察到提速。不同输入、字体与系统负载会影响结果。

另以 675 组表格输入交叉检查换行和分页。覆盖空表、空值、中文、内嵌换行、制表符、组合字符、不同列宽和每页记录数，共 4,455 页。逐页文本及显示行数与 3.7.0 一致。
