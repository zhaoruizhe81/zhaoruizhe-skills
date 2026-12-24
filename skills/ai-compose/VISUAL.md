# 画面差异与 v1 固定基准

`node --test test/visual.test.mjs` 只跑画面回归。测试从 [test/baselines](test/baselines/) 读取四张固定 PNG，把本次生成的 AI 渲染结果和独立 SVG 分别与它们比较。临时文件在测试结束后清理，测试不会更新基准。

## 生成热图

保留 0.2.0 活动卡的原始基准。该版本漏绘了「青岚湾 · 潮汐草坪」中的间隔号，原因是思源黑体 CFF 的 FDSelect 区间首字形用了错误的局部字典。新测试严格限定修复区域为左上角 `(731,825)` 的 8 × 7 px 矩形，恰有 44 个像素变化，并校验修复后的整幅 RGB 摘要。其他三个基准要求零差异。

在项目根目录运行，输出路径须尚未占用。以下命令分别检查新文档与固定画面的像素差异、文档与清单的跨渲染器差异。

```sh
job=$(mktemp -d)
node bin/aiq.mjs compose examples/title.json -o "$job/title.ai"
node bin/aiq.mjs diff "$job/title.ai" test/baselines/title.preview.png -o "$job/fixed.png"
node bin/aiq.mjs diff "$job/title.ai" examples/title.json -o "$job/svg.png"
```

`lib/visual.mjs` 导出同步函数 `diff(left, right, output)`，三个参数都是路径。命令将返回对象写入标准输出，成功生成热图即退出 0，是否接受差异由调用方判断。热图先写入输出目录下的临时目录，再通过硬链接发布。已有文件、软硬链接和并发创建的同名目标均保留。

| 输入 | 处理方法 | 限制 |
| --- | --- | --- |
| 两侧 `.ai` / `.pdf` | Poppler `pdfinfo` 预检，`pdftoppm` 按 CropBox 渲染，最高 144 dpi，大稿自动降档 | 单页、32 MiB，AI 须含 PDF 兼容页面 |
| 两侧 `.png` | Netpbm `pngtopam` 铺白，必要时用 `ppmtoppm`、`pamdepth` 转 8 位 RGB | 原像素尺寸、128 MiB |
| 仅右侧 `.json` | 清单独立绘制 SVG，`rsvg-convert` 栅格化 | 原始 v1、8 MiB，1 pt 对应 2 px，字形轮廓合计最多 32 MiB |

热图由 `pnmtopng` 编码。每幅输入和合并画布均限 1600 万像素。macOS 的系统工具可用 `brew install poppler netpbm librsvg` 安装。文字沿用 `AI_FONT` 或默认的 `~/Library/Fonts/SourceHanSansCN-Regular.otf`。

### 读数

`left`、`right` 记录文件、渲染器、宽高、原文件和 RGB 像素的 SHA-256。使用文字轮廓时另有 `fontSha256`。顶层 `output`、`sha256` 指向热图。`width`、`height` 取两图各方向的最大值，左上角对齐，保留原尺寸。坐标从零开始，向右、向下为正。

| 颜色 | 字段 | 含义 |
| --- | --- | --- |
| 黑 | 无 | 同色，或两图都未覆盖的画布区域 |
| 蓝 | `antialiasPixels`、`antialiasBbox` | 疑似抗锯齿差异 |
| 红 | 计入 `significantPixels`、`bbox` | 重叠区域内的其余 RGB 差异 |
| 品红 | `sizeMismatchPixels`，也计入 `significantPixels`、`bbox` | 只有一侧覆盖的区域，包括纯白裁边 |

`changedPixels = significantPixels + antialiasPixels`。两个框均为 `{x, y, width, height}`，无对应差异时为 `null`。红蓝亮度随 RGB 三通道最大绝对差增加。每处不同像素都参与统计。若双方各自的 3 × 3 邻域都有至少一个通道跨度达到 8，彼此的中心色均落入对方逐通道范围内（容差 2），且至少一侧的中心像素在某通道取邻域中间值，则标蓝。这个判据可能把细小位移归为抗锯齿，也可能将细线栅格化差异标红。严格回归看 `changedPixels`，跨渲染器检查需结合热图。

SVG 路径只借用 `normalize` 做输入校验，丢弃其输出。直接用原清单生成矩形、椭圆、直线、路径和嵌套组，逐层反向绘制，通过 SVG 变换在局部坐标系中处理绕点旋转、缩放和平移。可见文字由 fontkit 读取完整字体，按实际字宽定位轮廓，使用独立 SVG 字形定义。它与生成端共享字体文件和字体解析器，未调用 PDF 写入器、原生数据写入器或生成端排版函数。`version: 2` 和沿用版本号 1 的扩展特性（如独立圆角、剪切、渐变、虚线、字距、混合字体、图片及多画板）会报错。画面比较不验证隐藏内容、原生可编辑性和 Adobe 重开行为。

## 固定基准与测量

四张图直接取自已目检的 `out/trial/*.preview.png`，原生成报告的 `visualReview` 仍为 `untested`。逐张核验原报告里的清单、PNG 和解码后 RGB 摘要。[v1.json](test/baselines/v1.json) 保留原始 `runId`、各项摘要、尺寸及实测取样点 `[x, y, RGB十六进制]`。更换基准时需单独复核整图、局部及遮挡关系，并保留新的来源记录。

原环境为 ai-compose 0.2.0、macOS arm64、Node v26.13.1、Poppler 26.11.0、144 dpi。标题和活动卡使用 SourceHanSansCN-Regular `Version 2.005;addfeatures 5.0.0b21`。以下独立对照用 librsvg 2.63.4、Cairo 1.18.6 和 Netpbm 10.86.51，活动卡已计入间隔号修复。

| 图 | 尺寸 px | 关键点 | SVG 疑似抗锯齿 | SVG 显著 |
| --- | --- | --- | ---: | ---: |
| 日轮 | 480 × 320 | 圆心 (240,160) `#EF4822` | 714 | 0 |
| 曲线 | 480 × 320 | 中点 (240,160) `#085553`，底色 (80,80) `#EBEEE5` | 1914 | 0 |
| 中文标题 | 480 × 320 | 基线起点 (28,180)，墨迹 (91,164) `#000000` | 1261 | 0 |
| 活动卡 | 1440 × 960 | 落日 (1112,358) `#F05A34`，海面 (600,510) `#74B7A9` | 36463 | 3009 |

活动卡中 2560 个显著像素位于页眉 0.8 pt 横线的两行 `y=109,110`，每行 1280 个。测试对这份 SVG 的显著差异设 3200 像素上限，其他三份为 0。此上限仅适用于这组基准。字体或渲染器变化可能触发回归，需先确认版本和热图位置。

### 故障注入结果

测试固定左图，在右侧注入单项错误，断言显著差异框和像素数量。裁切用纯 PDF，其余用清单。

| 故障 | 注入方式 | 显著框 `(x,y,width,height)` | 显著像素 |
| --- | --- | --- | ---: |
| 整体平移 | 日轮右移 12 pt、下移 6 pt | `(144,64,216,204)` | 10864 |
| 错色 | 日轮填充改成 `#1199AF` | `(144,64,192,192)` | 29194 |
| 漏字 | 从标题移除末尾的 `6` | `(201,147,21,34)` | 370 |
| 层序反转 | 曲线与底色分层后交换上下顺序 | `(40,110,400,100)` | 4128 |
| 裁切 | 日轮 PDF 的 CropBox 宽度从 240 缩至 211 pt | `(422,0,58,320)` | 18560 |
