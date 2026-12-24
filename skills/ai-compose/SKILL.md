---
name: ai-compose
description: 用 JSON 清单从零离线生成、复查带 Illustrator 原生图层、可编辑路径和单行中文点文字的 .ai 文件。适用于 AI 源文件、矢量活动卡、分组海报、改标题后重建、aiq 报错及 PDF 预览与私有数据不一致的排查。
compatibility: Node.js 24+、qpdf、Poppler、Netpbm。文字使用本地思源黑体 CN Regular OTF。
---

# ai-compose

将本文件所在目录记为 `SKILL`。若该目录有 `package.json`，它就是 `ROOT`。项目内使用时，`ROOT` 是 `SKILL` 向上三级的项目根目录。所有资料相对 `ROOT`，执行命令时使用实际绝对路径。将本次订单的清单和结果放入单独的工作目录，保留输入原件。禁止用诊断样本交付。

1. 阅读 `MANIFEST.md`。对照 `examples/minimal.json`、`path.json`、`title.json` 或 `poster.json` 选结构。先确定将来要独立修改的对象，为每个对象分配稳定、唯一的 `id`，用 `name` 表示中文显示名。图层和子对象均从上到下。画板原点在左上，单位为 pt，文字坐标是基线起点。修改时更新原清单并生成新版。
2. 使用一个 RGB 画板。文本只接受本地 SourceHanSansCN-Regular、单行、单字体、一字一形。用 `AI_FONT` 指向对应 OTF。缺字时定位对象及字符，保留原文。遇到图片、渐变、区域文字、蒙版或其他未支持的功能，说明具体缺口，先取得用户对替代方案的同意。不要静默简化、栅格化或将普通 PDF 改名。
3. 确认 `ROOT` 内已按 `README.md` 安装依赖。仅使用下面的生成入口与磁盘复查。清单和输出均指向工作目录。

```sh
node "$ROOT/bin/aiq.mjs" compose "$JOB/design.json" -o "$JOB/design.ai"
node "$ROOT/bin/aiq.mjs" verify "$JOB/design.ai" --manifest "$JOB/design.json"
```

4. 逐条处理 `warnings`。核对本轮 `runId`、`artifacts.ai.sha256` 和三个本地检查项。失败时读取本轮 `*.failed-*.json` 或标准错误，不交付同名旧文件。退出码 1 表示内容或结构问题，2 表示运行异常，3 表示要求的 Adobe 验收仍待核实。
5. 打开本轮 `.preview.png`，检查整幅、阅读尺寸、画板边缘、文字、遮挡和显隐。报告中的 `visualReview` 留给独立复核，目检结论单独说明。交付清单、`.ai`、预览和生成报告，说明未核实的项目。
6. `.ai` 的 PDF 画面和原生数据需要分开核对。`local-passed` 只说明本地检查通过。用户要求原生验收时，按 `README.md` 的编辑动作在指定 Adobe 版本中导出副本、关闭、从磁盘重开并再次编辑。使用网页或云端前确认该文件的上传授权，保留原始输出和编辑副本。禁止默认开通付费试用或宣称未测版本已通过。
