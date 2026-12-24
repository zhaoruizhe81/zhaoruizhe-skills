---
name: ai-compose
description: 用 JSON 清单离线生成和复查带 Illustrator 私有数据的 .ai 源文件。适用于海报、名片、多画板排版、矢量渐变与剪切、SVG 导入、图片嵌入、可编辑中文点文字、分色或转曲 PDF、已有 AI 只读检查、本工具原稿改版、差异热图及 aiq 排错。
compatibility: Node.js 24+、qpdf、Poppler、Netpbm、librsvg。文字使用本地静态 OTF 或 TTF。
---

# ai-compose

将本文件所在目录记为 `SKILL`。若该目录有 `package.json`，它就是 `ROOT`。项目内使用时，`ROOT` 是 `SKILL` 向上三级的项目根目录。所有资料相对 `ROOT`，执行命令时使用实际绝对路径。将本次订单的清单和结果放入单独的工作目录，保留输入原件。禁止用诊断样本交付。

1. 阅读 `MANIFEST.md`。对照 `examples/minimal.json`、`path.json`、`title.json` 或 `poster.json` 选结构。先确定将来要独立修改的对象，为每个对象分配稳定、唯一的 `id`，用 `name` 表示中文显示名。图层和子对象均从上到下。画板原点在左上，单位为 pt，文字坐标是基线起点。修改时更新原清单并生成新版。
2. 多板参考 `examples/boards.json`，图片参考 `images.json`，矢量见 `VECTOR.md`、`PATTERN.md`，SVG 先按 `SVG.md` 导入。文字按 `TYPE.md` 和 `LETTERING.md` 配置字体。多行和局部样式按行和样式拆分为点文字，路径与竖排逐字拆分，自动回流需重建。若需求超出能力，先说明缺口并取得对替代方案的同意。不要静默简化、栅格化或将普通 PDF 改名。
3. 按 `README.md` 准备依赖，用 `doctor`、`fonts` 查环境和字体。清单和输出均指向工作目录，图片放在清单目录下，保持相对路径。

```sh
node "$ROOT/bin/aiq.mjs" compose "$JOB/design.json" -o "$JOB/design.ai"
node "$ROOT/bin/aiq.mjs" verify "$JOB/design.ai" --manifest "$JOB/design.json"
```

4. 逐条处理 `warnings`。核对生成 `runId` 与复查 `generation.runId`、`artifacts.ai.sha256` 和三个本地检查项。失败时读取本轮 `*.failed-*.json` 或标准错误，不交付同名旧文件。中断恢复见 `README.md`。外部文件先 `inspect`，仅对符合 `PATCH.md` 的本版原稿用 `patch` 另存，并按 `VISUAL.md` 复核热图。
5. 打开本轮 `.preview.png`，多画板先看 `.overview.png` 的顺序和留白，再用 `render -p` 逐页看细节。核对 `checks.pdfRender.pages` 和 `preflight.issues`，按 `TEXT-CHECK.md` 定位文字重叠、溢出和遮挡。不为消除错误随意开启 `allowBlank` 或移除 `boardIndex`。目检结论单独说明。交付清单、`.ai`、预览、多板总览和报告。`package --assets` 只复制许可分发的素材。印刷副本按 `PRINT.md` 检查裁切框和出血，区分 RGB 原稿和印刷 PDF。
6. `.ai` 的 PDF 画面和原生数据需要分开核对。`local-passed` 只说明本地检查通过。用户要求原生验收时，按 `README.md` 的编辑动作在指定 Adobe 版本中导出副本、关闭、从磁盘重开并再次编辑。使用网页或云端前确认该文件的上传授权，保留原始输出和编辑副本。禁止默认开通付费试用或宣称未测版本已通过。
