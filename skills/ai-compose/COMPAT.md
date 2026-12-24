# Illustrator 兼容性回归

2026-12-24 的本地基准包含 **3 份 Illustrator 保存的原件和 10 份 M1 历史输入**。13 份均通过本地结构核对，其中一份中文原版曾在 Illustrator Web 导入失败。`local-passed` 只表示当前读取结果与固定期望一致。**尚无编辑器写回文件，另存重开、重开后再编辑、桌面版和新版生成稿的 Adobe 验收均待测。**

## 离线运行

使用项目已安装的 Node.js 24 以上环境、npm 依赖、qpdf 和 Poppler 的 `pdfinfo`、`pdftotext`。命令只读取本地文件，JSON 报告写到标准输出。既不调用 Illustrator，也不下载样本、上传文件或更新基准。

```sh
node --test test/compat.test.mjs
node scripts/compat.mjs
node scripts/compat.mjs --root out/references
node scripts/compat.mjs --root out/references --web-root out
```

- 普通 `npm test` 包含定向测试。若 `out/references/` 整体缺席，测试核对固定期望和缺样失败行为。若该目录存在，三份原件必须齐全。无样本时测试通过不计作原件实测。
- 显式运行脚本始终要求三份原件。默认根目录是项目的 `out/`。`--root` 接受自定义目录，既可指向含 `references/` 的目录，也可直接指向含 `inkscape/`、`ai2svelte/` 的原件目录。相对参数从当前工作目录解析。
- 默认在根目录下查找历史 `m1-*/` 输入。缺少的历史文件逐项记作 `skipped`，存在但不匹配会失败。显式传 `--web-root` 时，从该目录读取全部十份历史输入并要求齐全。只核对原件时可直接指定 `out/references`，不会回到上级查找历史样本。
- 退出 `0` 表示必需项及在场的可选项均通过，`1` 表示缺样、摘要不符、解析或比对失败，`2` 表示命令参数错误。`offline.adobe` 与 `offline.web` 分别列出两组本地结果，`actual` 来自本次读取。核对 `passed`、`failed`、`skipped` 后再引用样本数。`history` 单列历史观察，用输入摘要关联，缺样时也保留原记录。

## 原件与来源

独立包仅收录[固定期望](test/fixtures/illustrator.json)、[脚本](scripts/compat.mjs)、[测试](test/compat.test.mjs)和说明。外来原件、诊断输入、历史报告和截图均留在包外。按下表放置已有原件，保留各自许可。表中摘要为 SHA-256 前 12 位，完整值见固定期望。

| 相对原件目录的文件 | 摘要 | PDF Creator | 主要检查 |
| --- | --- | --- | --- |
| `inkscape/layers_and_sublayers.ai`（D） | `b8064e9da8f3` | Illustrator 27.3 Windows | 12 个私有块，两个顶层、四个子层。`Sublayer 1_2` 隐藏且为空，组内有两条闭合路径 |
| `ai2svelte/multi-export.ai` | `a099405c0d0f` | Illustrator 31.0 Macintosh | 单画板、五层、四条路径、四条 Myriad Pro 点文字，兼容页能提取文字 |
| `ai2svelte/layers.ai` | `617b15b83e3a` | Illustrator 31.0 Macintosh | 原生两画板、七层、22 条路径，其中两条隐藏，六条 Arial 点文字。PDF 只有一页未保存兼容内容的提示 |

D 来自 Inkscape `extras/extension-ai` 的 `tests/data/ai`，提交 `1a5f42a0b0407fc869e032420570682048810108`，Jonathan Neuhauser，GPL-2.0-or-later。其余两份来自 `reuters-graphics/ai2svelte` 的 `ai2svelte/scripts/visual-test/fixtures`，提交 `e5400642060aa22366eb08b392291ab9acbb368e`，项目许可为 MIT。它们是第三方项目中由 Illustrator 保存的文件。仅 D 有历史 Web 导入观察。

### 比对口径

整份文件 SHA-256 匹配后才解析。qpdf 检查 PDF 和私有块，解压出的 PGF 与 `ai-file` 读出的流逐字节比较，另核对 PGF 及首页 PDF 内容流摘要。所有固定输入均只有一页 PDF。`pdf.text` 去除空白以容纳提取器的分词差异，提示页记作 `placeholder: true`。原生正文保留空格。这里没有重新渲染像素，也没有验证本机字体替换。

`native` 为 `null` 表示无私有块。`boards` 每项依次是名称、左、上、右、下。`layers` 按原生读取顺序保留层名、可见性、子对象，`group` 保留分组，`path` 依次记录段数、曲线数、闭合状态和首锚点 x、y，`text` 指向 `stories` 的下标。检查点文字的对象与框引用、段尾回车、字形及字位数量、字体、字号、锚点、平移和段尾空格字形与字宽。画板与首锚点坐标、段尾字宽取五位小数。合成稿的 `creatorVersion` 是容器字段，不能据此认定 Adobe 保存过该文件。

## 历史 Web 观察

来源为研发目录中的 `M1.md`、`WEB.md` 和各轮 `report.json`。平台为 macOS 上的 Illustrator Web Beta，具体构建号未知。固定期望中的 `evidence` 相对历史根目录，指向当时截图，脚本不复演操作。每条记录只适用于对应文件摘要。

| 批次与输入 | 当时观察 |
| --- | --- |
| `m1-SYF1a0` 的 D、C、中文原版 | D 读到隐藏子层。C 只有纯 PDF 蓝矩形，能选中路径。中文原版提示 `Can't open file` |
| `m1-f1DsVG` 的 A、B、两份位移稿 | A、B 首开只见红圆，可显示隐藏星形，标题星号待复核。A 已移动锚点和改色。位移稿保留组与两条路径 |
| `m1-7l2YzB` 的空白、英文、中文修正版、混排 | 四份均能打开。中文改为“山海之间 2027”，再改混排并撤销，始终处于同一会话。混排文件初开有方框，重新导入原件并等待后完整显示 |

B 仅供诊断，禁止交付。A、B 的 PGF 相同，B、C 的 PDF 内容流相同，C 没有 PGF。中文原版与修正版也有相同的 PDF 内容流，PGF 和首次导入结果却不同。这两组对照说明为什么需要分别记录 PDF、私有结构和实际导入。

A 的保存与导出、中文修正版的导出均进入试用引导，记作 `trial-prompt`。取得新证据时应另记软件版本、原件和副本摘要、修复及字体提示、首次操作与截图。将编辑结果另存为新 `.ai`，关闭后从磁盘打开副本，核对原修改并再次独立编辑。网页与桌面分开记证。保留旧输入与失败记录，新增样本须独立核对期望，避免用当前解析结果自动覆盖基准。
