# ai-compose 0.2.0 · 离线开发版

从一份 [JSON 清单](MANIFEST.md) 新建单画板 RGB `.ai`。同一棵对象树写出 Illustrator 私有数据和 PDF 兼容页面。生成、回读和渲染全在本地完成，无需安装 Illustrator。**综合样本的 Adobe 编辑和另存重开仍待实测。**

## 运行一次

从项目根目录或解压后的 `ai-compose/` 目录运行。使用 Node.js 24 以上、npm、qpdf、Poppler 的 `pdftoppm` 和 `pdftotext`、Netpbm 的 `pnmtopng`。macOS 可用 `brew install qpdf poppler netpbm` 准备系统工具。首次安装 npm 依赖可能联网。已有完整缓存时用 `npm ci --offline --ignore-scripts --no-audit --no-fund`。

```sh
npm ci --ignore-scripts --no-audit --no-fund
node bin/aiq.mjs compose examples/minimal.json -o work/sun.ai
node bin/aiq.mjs verify work/sun.ai --manifest examples/minimal.json
```

纯路径无需字体。包含文字时请准备有嵌入及子集化许可的静态 `SourceHanSansCN-Regular.otf`。默认路径如下，其他目录可设置 `AI_FONT`。接收方要安装同版字体才能可靠地改字。PDF 内嵌的子集只服务显示。

```sh
export AI_FONT="$HOME/Library/Fonts/SourceHanSansCN-Regular.otf"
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
| 单行中文、英文、数字、标点 | 同字体多对象、字号、纯色、平移、旋转、等比缩放。限 BMP 内一字一形、无需额外定位的字符 | M1 单对象 Web 可改字并保留字号。综合稿的多段文字、颜色及变换待验 |
| 另存、重开、再编辑 | 本地可重复生成并从磁盘复查原稿 | 全部对象的 Adobe 往返和桌面版均未验证 |

未支持多画板、区域或路径文字、混合字体、渐变、蒙版、图片、透明度、复合路径和印刷 CMYK。遇到不支持的字段、缺字或字体授权标志不符会报错。清单限制见规范，CLI 另限制清单 8 MiB、文件和私有数据解压各 32 MiB、144 dpi 预览 1600 万像素。勿用任意外部文件作为复查输入。

## 看报告和处理失败

- `structure` 按对象核对层次、开闭、锚点、手柄、文字等，几何容差 0.01 pt。`privateData` 通过 qpdf 和独立解压核对私有块、记录和清单重建的原生流。
- `pdfRender` 用 Poppler 以 144 dpi 读取产物，对照同一绘制器重建的 PDF 像素与文字。共用绘制逻辑可能共享错误，仍需目检预览的整图和阅读尺寸。逐条核对 `warnings`，包括描边外伸和文字越界。
- `visualReview`、`webEdit` 和 `desktopEdit` 默认 `untested`，独立记录目检和外部证据。`verify` 加 `--require-adobe` 可在本地通过后返回 `review`，不会自动打开或上传文件。

退出码 `0` 为本地通过，`1` 为内容或结构失败，`2` 为命令或运行异常，`3` 为请求的 Adobe 证据尚缺。以本次命令输出的 `runId`、报告及 SHA-256 为准。PDF 日期可能使文件摘要随运行变化，比较复现性时看 `pgfSha256` 和 `pixelSha256`。

命令在目标目录暂存，依靠硬链接备份和逐个重命名发布，报告最后写入。重用同名路径会替换上次产物，另存版本时请换文件名。失败时看标准错误及本轮 `*.failed-*.json`，目录不可写时只看标准错误。普通异常会尝试回滚。强制终止可能留下 `.aiq-lock` 目录，先检查 `owner.json` 中的进程是否仍在运行。确认已停止后，保留现场，按 `targets` 的零起始序号核对 `N.previous` 旧文件和 `N.absent` 原先不存在标记，先恢复到单独目录核验摘要。无法确认整组一致时，换目录从原清单重建。

## Adobe 复核与 Skill

首次打开记录版本、修复提示、图层和字体。M1 Web 曾在首次打开时显示文件名星号，混排字体加载时短暂出现方框。等字体加载后再核对，持续缺字或发生字体替换应记录并检查本地字体版本。仅在已获上传许可时用网页端。当前实测账号的保存和导出触发试用引导，尚未取得回存文件。

在活动卡副本上切换装饰组，恢复后只把日轮右移 20 pt，移动潮线一个锚点，检查底色仍锁定。将标题改成“山海之间 2027”，另存新 `.ai`，关闭后从磁盘重开，再次编辑并留存截图及文件。逐项核对非目标对象和样式，网页和桌面分开记录。

## 安装到 OpenCode

从仓库根目录把完整的 `skills/ai-compose/` 目录放入 `~/.config/opencode/skills/`。仅在单个项目使用时，放入该项目的 `.opencode/skills/`。在安装后的 `ai-compose/` 内按上文安装依赖。可用 `@ai-compose` 指定技能，或直接请求生成可编辑的 Illustrator 文件。此目录不附带字体和系统工具。

配置好字体和工具后，在本目录执行 `npm test` 可验证示例、清单校验、原生结构、预览、损坏检测和发布回滚。测试只使用本地文件，不访问 Adobe 服务。

本技能采用 [MIT 许可](LICENSE)。主要依赖包括 [ai-file](https://github.com/goncalveslucasv/ai-file)、[pdf-lib](https://github.com/Hopding/pdf-lib) 和 [@pdf-lib/fontkit](https://github.com/Hopding/fontkit)。各依赖和[思源黑体](https://github.com/adobe-fonts/source-han-sans)保留各自的许可。
