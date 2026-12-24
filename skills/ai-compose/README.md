# ai-compose 0.3.0-dev.2 · 离线开发版

从一份 [JSON 清单](MANIFEST.md) 生成带 Illustrator 私有数据和 PDF 兼容页面的 RGB `.ai`。生成、回读和渲染全在本地完成，无需安装 Illustrator。支持多画板、文字排版、矢量和图片，可单独导出分色 PDF。**新版的 Adobe 编辑、另存重开和目标印厂打样均待验。**

## 运行一次

从项目根目录或解压后的 `ai-compose/` 目录运行。使用 Node.js 24 以上、npm、qpdf、Poppler、Netpbm 和 librsvg。macOS 可用 `brew install qpdf poppler netpbm librsvg` 准备系统工具。首次安装 npm 依赖可能联网。已有完整缓存时用 `npm ci --offline --ignore-scripts --no-audit --no-fund`。

```sh
npm ci --ignore-scripts --no-audit --no-fund
node bin/aiq.mjs compose examples/minimal.json -o work/sun.ai
node bin/aiq.mjs verify work/sun.ai --manifest examples/minimal.json
```

纯路径无需字体。海报使用静态 `SourceHanSansCN-Regular.otf`。默认路径如下，附加字体文件通过 `AI_FONTS` 配置。`doctor` 检查完整环境，包括默认字体。接收方要安装同版字体才能可靠地改字。PDF 内嵌的子集只服务显示。

```sh
export AI_FONT="$HOME/Library/Fonts/SourceHanSansCN-Regular.otf"
node bin/aiq.mjs doctor
node bin/aiq.mjs fonts
node bin/aiq.mjs compose examples/poster.json -o work/poster.ai
node bin/aiq.mjs verify work/poster.ai --manifest examples/poster.json
```

生成 `poster.ai`、`poster.preview.png` 和 `poster.report.json`。复查从磁盘重读 `.ai`，另写 `poster.verify.json`。`build` 是 `compose` 的别名。省略 `-o` 会在清单旁写同名产物。若已配置 npm 命令入口，可直接用 `ai-compose build design.json` 和 `aiq verify design.ai --manifest design.json`。项目内无需全局安装。

## 怎么改稿

从 [日轮](examples/minimal.json)、[曲线](examples/path.json)、[中文标题](examples/title.json) 或 [完整活动卡](examples/poster.json) 复制一份清单到工作目录。改标题时只改 `id` 为 `title` 的文字内容。移动日轮时只改 `sun` 的 `cx`。保留原稿并指定新版文件名。用与生成时相同的清单、工具版本和字体复查。命令按本工具的写入格式严格比对，Adobe 重存、第三方制作或来自其他版本的文件应单独验收。

| 内容 | 本版离线新建、回读及预览 | Adobe 实测范围 |
| --- | --- | --- |
| 单画板、中文图层、嵌套组、显隐、锁定 | 支持。隐藏内容仅存于原生数据 | M1 Web 读到中文图层和组，可显示隐藏层。综合稿的锁定与嵌套待验 |
| 矩形、圆角矩形、椭圆、直线、开放或闭合贝塞尔、填色与描边 | 支持。图形写成带锚点的路径 | M1 Web 可拖动星形锚点和改色。未验证全部路径组合和实时形状控件 |
| [文字排版](TYPE.md)、[沿路径和竖排](LETTERING.md) | 字体、字距、换行、局部样式、对齐。按行和样式拆成点文字，沿路径及竖排按字拆开，自动重排需改清单 | M1 单对象 Web 可改字并保留字号。新版待验 |
| [渐变、透明、复合路径、剪切和布尔运算](VECTOR.md)、[图案](PATTERN.md) | 布尔结果为轮廓，图案展开为剪切组。无实时阴影、模糊和外发光 | 待验 |
| [图片](examples/images.json)、[SVG](SVG.md)、[多画板与组件](examples/boards.json) | 本地 PNG、JPEG 和 SVG 子集。参考线仅在清单和报告中保留，组件展开成组 | 待验 |
| [印刷副本](PRINT.md) | 纯色矢量与文字可指定 CMYK、专色、ICC、出血及转曲。原始 AI 保持 RGB | 未经印厂打样或 PDF/X 认证 |
| 另存、重开、再编辑 | 本地可重复生成并从磁盘复查原稿 | 全部对象的 Adobe 往返和桌面版均未验证 |

## 常用命令

以下命令假定已运行前面的海报示例，目标副本名称及改稿、打包目录未占用。`inspect` 只读查看外部文件。`patch` 只接受可追溯到本版清单和生成报告的受支持单画板稿，细节见[改稿限制](PATCH.md)。

```sh
node bin/aiq.mjs inspect work/poster.ai
node bin/aiq.mjs patch work/poster.ai --manifest examples/poster.json --changes examples/changes.json -o work/revision/poster.ai
node bin/aiq.mjs diff work/poster.ai work/revision/poster.ai -o work/changes.png
node bin/aiq.mjs compose examples/boards.json -o work/card.ai
node bin/aiq.mjs render work/card.ai -p 2 -o work/back.png
node bin/aiq.mjs import examples/icon.svg -o work/icon.json
node bin/aiq.mjs compose work/icon.json
node bin/aiq.mjs compose examples/images.json -o work/images.ai
node bin/aiq.mjs package work/images.ai --manifest examples/images.json --assets -o work/delivery
node bin/aiq.mjs export examples/poster.json --inks examples/print.json --outline -o work/curves.pdf
```

`package` 默认省略素材原件，只有确认可分发时才加 `--assets`。交付目录含 `design.ai`、`design.json`、`preview.png` 和带文件摘要、缺失字体及省略清单的 `package.json`，不附带字体。搬迁后可独立复查，需备齐清单引用的素材和字体。`diff` 退出 0 表示已生成热图，合格与否由差异统计和人工复核决定，见[视觉基准](VISUAL.md)。

清单上限 8 MiB，文件和私有数据解压各 32 MiB。每页预览从 144 dpi 向下选择档位，最多 8,388,608 像素，长边最多 8,192 px。页面实物尺寸保持不变。`.preview.png` 保留第一页，多画板另有带页码的 `.overview.png`。`verify` 重算总览并核对同批次摘要，`package` 带上 `overview.png`。用 `render -p` 查看单页细节。

## 看报告和处理失败

- `structure` 按对象核对层次、开闭、锚点、手柄、文字等，几何容差 0.01 pt。`privateData` 通过 qpdf 和独立解压核对私有块、记录和清单重建的原生流。
- `checks.pdfRender.pages` 按画板顺序记录页面框、分辨率、像素尺寸、RGB 摘要和非白像素数。Poppler 逐页比较产物和重建 PDF 的像素与文字。二者共用绘制逻辑，仍需查看阅读尺寸下的画面。多页中的单页差异会标明页码并继续核对后续页。
- `preflight.issues` 定位画板、对象和可能造成遮挡的来源。指定画板的对象串页、可见对象完全在板外、意外全白、缺字体、缺字和排版框放不下会停止生成。需要空白页时仅在对应画板声明 `allowBlank: true`。边界局部外伸、疑似文字重叠和遮挡请逐条查看 `warnings`，详见[画板归属](MANIFEST.md)及[文字检查原理与限制](TEXT-CHECK.md)。
- `visualReview`、`webEdit` 和 `desktopEdit` 默认 `untested`，独立记录目检和外部证据。`verify` 加 `--require-adobe` 可在本地通过后返回 `review`，不会自动打开或上传文件。

退出码 `0` 为本地通过，`1` 为内容或结构失败，`2` 为命令或运行异常，`3` 为请求的 Adobe 证据尚缺。以本次命令输出的 `runId`、报告及 SHA-256 为准。PDF 日期可能使文件摘要随运行变化，比较复现性时看 `pgfSha256` 和 `pixelSha256`。

同名生成和复查共用发布锁。成功重建会移除旧 `.verify.json`。复查报告用 `generation.runId` 关联生成批次，`runId` 另记本次复查。仅有文件和清单时标注 `unlinked`。同名生成会替换原有产物，另存请换文件名。失败时查标准错误和本轮 `*.failed-*.json`。普通异常自动尝试回滚。强制退出后若留下锁，执行 `node bin/aiq.mjs recover work/poster.ai`。程序核验进程、备份和摘要，证据不足时保留现场。不要直接删除锁或把旧报告当作新结果。

## Adobe 复核与 Skill

首次打开记录版本、修复提示、图层和字体。M1 Web 曾在首次打开时显示文件名星号，混排字体加载时短暂出现方框。等字体加载后再核对，持续缺字或发生字体替换应记录并检查本地字体版本。仅在已获上传许可时用网页端。当前实测账号的保存和导出触发试用引导，尚未取得回存文件。

在活动卡副本上切换装饰组，恢复后只把日轮右移 20 pt，移动潮线一个锚点，检查底色仍锁定。将标题改成“山海之间 2027”，另存新 `.ai`，关闭后从磁盘重开，再次编辑并留存截图及文件。逐项核对非目标对象和样式，网页和桌面分开记录。

源码项目技能位于 `.opencode/skills/ai-compose/`。独立包解压后保留 `ai-compose/` 整个目录，在包内运行 `shasum -a 256 -c SHA256SUMS`，安装依赖后用 `npm test` 验证。完整字体测试另需思源黑体 CN Bold 与 Ubuntu Mono Regular，见 [TYPE.md](TYPE.md)。固定基准对应的字体和工具版本见 [v1.json](test/baselines/v1.json)。

技能包包含 MIT 许可、锁文件、测试、固定基准和示例，不含字体、用户资料、第三方原件或开发日志。研发目录独有 `npm run probe` 和 `npm run skill`，后者使用 zip 和 unzip。独立包提供 `aiq`、`test` 和 `compat`。按[兼容性测试集](COMPAT.md)准备本地原件后，运行 `npm run compat -- --root 原件目录`。检查报告中的实际样本数，普通测试通过不等于已核对真实原件。
