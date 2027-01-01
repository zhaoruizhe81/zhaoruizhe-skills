# snippet-to-image 5.5.0 · 离线 Chromium 渲染与验收

> 本文记录 V5 的行为和命令。当前版本请看 [snip 使用指南与迁移表](../references/cli.md)。

代码、终端、数据库结果和软件窗口共用一个离线 Chromium 会话。132 条视图注册中有 111 条窗口视图、21 条文档视图，沿用 87 个公开参数。完整列表见[能力表](../references/capabilities.md)和 [JSON](../references/capabilities.json)。

## 从 4.2 升级

补装 Chromium 后即可沿用单图命令、旧清单和 V2 清单。环境需 Python 3.10+ 和 Fontconfig 的 `fc-match`、`fc-list`。在技能根目录执行以下命令。

```sh
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
python3 -B scripts/doctor.py --gui --json
```

`requirements-gui.txt` 继续引用统一的依赖清单。`doctor.py --gui` 会实际渲染窗口、文字和表格。浏览器和字体就绪后，出图过程离线运行。缺少 Playwright 或 Chromium 时，连普通文字也会提示安装步骤。Pillow 仍负责本地图片读取、分片拼接与 PNG 编码，旧的文字栅格化、表格绘制和 SQL 拼图代码已移除。

**视觉差异**集中在字体栅格化、基线和行距。与 [4.2.0](architecture-v4.md) 的同机样图比较，236 张窗口 PNG 逐字节相同。14 张文档图更新了基线，包括 `terminals.json` 的 3 张、`database.json` 的 10 张和 `windows.json` 的 `navicat-result.png`。例如 [MySQL 文本表](../examples/mysql-table.png) 的高度从 345 变为 323 像素，[查询和结果](../examples/query-result.png) 仍为 909 × 407 像素。需要复刻旧版字形时应保留旧环境和对应样图。

## 一个请求怎样生成多张图

| 环节 | 入口 | 约定 |
| --- | --- | --- |
| 参数和视图 | `scripts/core/manifest.py`、`validation.py`、`plan.py` | CLI 和 V2 共用类型转换与校验，保留旧清单的继承语义。`ViewSpec.template` 决定输入是否需要窗口配置。 |
| 页面准备 | `scripts/core/session.py`、`scripts/engines/document.py` | `RenderSession` 逐页产生 `RenderPage(number, template, config, request)`。窗口使用本软件的配置和分页函数。文档使用 `text`、`grid` 或 `query-result` 数据块。 |
| 排版和截图 | `scripts/engines/browser.py` | `Browser.render()` 按需启动 Chromium，禁止网络并阻止 Service Worker。软件窗口每张图使用独立页面，普通文档复用 `gui/components/document.html`。 |
| 输出 | `scripts/core/output.py`、`artifacts.py` | `Output.save()` 校验路径和文件身份，调用绘制函数后原子写入 PNG。整批成功才归档可确认来源且未被修改的多余旧分页。 |

文档每页开始时移除旧标注并清空工作区。连续的 SQL 结果页可复用同一查询对象及其裁切结果，表格按查询实际宽度扩展末列。换查询、换裁切方式或切换到普通文档会使复用失效。输入经过结构化数据传递，程序不运行用户代码、SQL、终端命令或笔记本单元格。

### 软件目录和公共组件

`scripts/apps/_plugins.py` 明确列出 28 个窗口软件目录和 11 个文档预设目录。IDEA 与 Navicat 各自共用一个目录，合计 37 个软件目录。Navicat 的命令列与查询工作区使用独立模板，全部窗口共 29 套模板。请求里的预设名称只在注册表中选择应用。

- 窗口在 `gui/<软件>/plugin.py` 注册视图，`surface.py` 声明版本、语言和区域。专属解析器、参数、图标和样式与模板同目录。`document.py` 负责普通文字预设。原先 `scripts/apps/` 和 `scripts/content/` 下的迁移模块保留导入别名。
- `gui/components/ui.js`、`ui.css` 和 `themes.css` 提供工作区、字体、翻译、工具栏、按钮、标签、树节点和主题变量。Access、SSMS、Windows 客户端与 Server 共用这些组件，各自保留尺寸、图标和区域选择器。其他模板按需复用终端、编辑器和富文本组件。
- 扩展软件时在固定清单中登记模块。读本地图片的字段还要登记到 `ViewSpec.assets`，覆盖输入路径冲突测试。运行 `python3 -B tools/capabilities.py` 重新生成能力表。

### 文字、网格和高清截图

`scripts/pages.py` 按显示列折行。`scripts/renderer.py` 处理跨颜色片段的 Tab、字簇与行号，`scripts/fonts.py` 读取 Fontconfig 和 OpenType 度量，`gui/components/lines.js` 用 Canvas 2D 绘制字形。终端保留 ANSI 样式、回车覆盖与退格。分页日志固定字号和行号宽度。MySQL 先确定整表列宽，再按页生成文本表格。

`scripts/grid.py` 按记录分页。多页网格只将去重的测宽样本送到 Chromium 测量一次，每页沿用相同列宽并重复表头。`datagrid.js` 用文本节点显示单元格。常规多页表格可在 Chromium 内将内置表格 DOM 和本地 CSS 经 SVG 转到 Canvas，省去每页请求合成器截图的等待。此路径限已测宽、单边不超过 4096、面积不超过 400 万像素、没有标注或区域选择且未使用动态加载字体的独立网格。XML 解码失败时回到页面截图。

`--scale` 提高输出分辨率。窗口使用设备像素比，文档直接计算物理像素并将设备像素比固定为 1。`--ui-scale` 仅用于窗口内的界面重排。`--dpi` 只写 PNG 元数据。文字分带扫描墨迹并裁掉四边空白，全空时输出 1 × 1 像素。网格保留四条外框，组合图保留分隔和下半部边界。

长文字按完整显示行分段绘制，超出视口的文档可按最大 4096 × 4096 像素分片截图，拼回同一 PNG。分片不会增加输出文件数。单页预算为 6400 万像素，软件窗口缩放后单边最多 16384 像素，文字画布含内部留白的宽度最多 32767 像素。过宽可用 `--max-columns`，过长可用 `--split-lines`，Notebook 用 `--split-cells`。单个输入文件仍以 64 MiB 为限。

窗口和文档共用 `gui/components/capture.js`，仅标注可见区域。文档支持 `workspace`、`text`、`grid`、`query`、`messages` 和 `line-N`，具体取决于页面内容。`line-N` 从当前页第 1 个显示行开始计数，组合图指上方查询。页内没有对应可见内容时会报告错误。更多示例见[局部截图和标注](../references/renderer-selection.md#局部截图和标注)。

```sh
python3 -B scripts/render_snippet.py --text 'a = 3\nprint(a)' --decode-escapes --lexer python \
  --annotations '[{"target":"line-2","type":"box"}]' --scale 2 --output marked.png
python3 -B scripts/render_snippet.py --grid --text '[{"name":"Li","score":95}]' \
  --region grid --output scores.png
```

## 实测成本

下表为 macOS arm64、Python 3.14.10、Playwright 1.65.2、Chromium 159.0.8154.6、Pillow 13.0.0 上的三次运行中位数。每次新开 CLI 进程，从启动计时到退出，含浏览器启动和写盘。千行任务每页 50 行或记录。单位为秒和 MiB，RSS 为同一采样时刻的 Python 主进程与全部子进程之和的峰值。

| 任务 | 4.2 用时 | 5.5 用时 | 4.2 进程树 RSS | 5.5 进程树 RSS |
| --- | ---: | ---: | ---: | ---: |
| 一张短文本 | 0.789 | 1.648 | 44.1 | 337.6 |
| 同批 20 张短文本 | 1.290 | 1.942 | 47.5 | 475.8 |
| 1000 行 ANSI 日志 | 1.559 | 2.952 | 95.4 | 653.1 |
| 1000 条网格记录 | 1.496 | 3.196 | 56.7 | 621.4 |
| 1000 条 MySQL 文本记录 | 2.178 | 2.805 | 106.0 | 631.8 |
| 同批 5 张 Xshell | 7.673 | 7.235 | 516.4 | 516.6 |

普通文档增加了浏览器启动和内存开销。多张短文本适合一次 `--batch` 提交，20 张合计只比单图多约 0.29 秒。网格快速导出把 V5 初版的 7.498 秒降到 3.196 秒，耗时减少 57.4%，采样进程树峰值从 564.8 增至 621.4 MiB。窗口任务原本已用 Chromium，三次测量的耗时差异不足以推断普遍提速。

[原始样本与中位数](benchmark-v5.5.json)保留主进程、子进程和进程树三个口径。`--tree-memory` 需要可选的 `psutil`，本次使用 7.2.2。每次扫描后间隔 10 ms，短峰值可能漏采，共享内存页可能重复统计。主进程与子进程的各自峰值可能发生在不同时刻。复测旧版时用同一份测量脚本加 `--skill` 指向旧版目录。

```sh
python3 -B tools/benchmark.py --case text --case log --case grid --case mysql --case gui \
  --lines 1000 --rows 1000 --gui-count 5 --repeat 3 --memory --tree-memory
python3 -B tools/benchmark.py --case text --text-count 20 --repeat 3 --memory --tree-memory
```

## 发布检查

```sh
python3 -B tools/ci.py
python3 -B tools/install.py --target "$PWD/../snippet-check" --apply
python3 -B tools/install.py --target "$PWD/../snippet-check" --check
python3 -B tools/verify.py --skill "$PWD/../snippet-check" --baseline examples --strict-bytes
```

`ci.py` 核对能力清单、浏览器自检和测试。安装器只复制运行文件，替换已有版本前保留备份。`verify.py` 按 `tools/suites.json` 将输入复制到隔离目录，逐套重新出图，核对缺图、多图、尺寸、像素和 PNG 字节。可用 `--suite database` 复查单套。完整基线含 21 套清单、250 张 PNG，见[逐图报告](verification-v5.5.json)。严格字节比较适合同机同字体环境。跨平台复核时还需检查 Chromium、字体版本及抗锯齿差异。
