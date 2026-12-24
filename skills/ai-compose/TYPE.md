# M7 字体与点文字排版

[`examples/typography.json`](examples/typography.json) 是一张 420 × 300 pt 的观察手记。标题中「潮水」「退去之后」「  06:10」分别使用粗体、常规和小号彩色粗体。正文按 335 pt 行宽换行，第二段前空一行。日期右对齐，页脚居中。

**可编辑单位是单行、连续同样式的点文字。** 示例写入 9 个点文字，各有独立的 AI11Text、Txt2 story、点文字框、样式和字形位置表。每个点文字内保留完整字符串，字距也保存在原生样式内。多段或多行共享一个组，原对象的 `id`、名称、变换、显隐和锁定保留在组上。空行只占基线距离。单个排版结果直接沿用原 ID。

改稿时编辑原清单的 `text` 或 `runs[i].text` 再生成，后续文字的位置、样式范围和字形缓存随之重算。Illustrator 中直接改一个点文字时，其他点文字不会自动移动。这种布局没有串接文字框、活段落或原生区域文字的自动回流。保留原清单才能恢复换行符、空行、段界与排版参数。M7 尚未在 Adobe 中实测修改、另存和重开。

## 运行示例

在项目根目录下执行，常规版和粗体版均需本地静态字体。

```sh
export AI_FONT="$HOME/Library/Fonts/SourceHanSansCN-Regular.otf"
export AI_FONTS="$HOME/Library/Fonts/SourceHanSansCN-Bold.otf"
node bin/aiq.mjs fonts
node bin/aiq.mjs compose examples/typography.json -o work/typography.ai
node bin/aiq.mjs verify work/typography.ai --manifest examples/typography.json
pdffonts work/typography.ai
pdftotext -layout work/typography.ai -
```

`AI_FONT` 指定默认的 `SourceHanSansCN-Regular`，省略时使用上面的默认路径。`AI_FONTS` 是附加字体**文件路径**列表，macOS 和 Linux 用 `:` 分隔，Windows 用 `;`。相对路径以进程工作目录为准。使用绝对路径便于同一清单在不同目录反复验证。工具只检查这些配置项，不扫描系统字体目录。仅使用附加字体时无需默认字体文件。

`fonts` 输出每个文件的 `available` 和可读取的名称、版本、SHA-256、字重、格式与 `flags`。`coverage` 中 `glyphs` 是字体字形总数，`bmp` 是有映射的 BMP 码位数，`ascii` 统计 U+0020 至 U+007E，`han` 统计 U+4E00 至 U+9FFF。映射计数不保证复杂文本整形成功。无效条目带 `error`。使用 `postScriptName` 精确引用字体，同名的不同附加文件会报冲突。

支持有版本、有效空格和行高度量的静态 CFF1 OTF、TrueType 字体。字体集合、可变字体、CFF2、缺字、权限位禁止嵌入或子集化都会报错。请确认字体许可，并给需要改字的接收方安装相同版本。PDF 中每种可见字体嵌入一个子集。隐藏文字也做预检并保留在原生数据中。

## 清单字段

沿用 v1 `type: "text"` 的 `id`、`x`、`y` 和 `size`。`y` 始终是首行基线，单位为 pt。下例占两行，首行的两段文字共享基线。

```json
{
  "type": "text", "id": "caption", "x": 28, "y": 60, "size": 16,
  "width": 240, "height": 64, "leading": 28, "maxLines": 2, "align": "center",
  "runs": [
    { "text": "潮间带", "weight": 700, "tracking": 60 },
    { "text": "  07", "fill": "#B64929", "size": 12 },
    { "text": "\n青岚湾东侧礁滩" }
  ]
}
```

| 字段 | 约定 |
| --- | --- |
| `text` 或 `runs` | 二选一。`text` 接受 LF、CR、CRLF、U+2028 和 U+2029。`runs` 是非空样式段数组，每段包含非空 `text`，可独立覆盖 `font`、`weight`、`size`、`fill`、`tracking`。同一行相邻同样式文字合并。 |
| `font` 和 `weight` | 默认字体为 `SourceHanSansCN-Regular`。数字字重 1–1000 按同字族、同倾角和实际字重精确匹配，例如 400 和 700。缺失或匹配多个文件时报错。样式段显式指定 `font` 时，默认使用该文件本身的字重。 |
| `tracking` | 整数，−1000 至 10000，以千分之一 em 计。20 pt 字号下 `50` 表示字间增加 1 pt。字间使用前一个字的设置，行末不额外加宽。单字推进量不得为负。 |
| `leading` | 正数，表示相邻基线间距。默认取整个对象最大实际字号的 1.5 倍。显式设置过小可能导致上下行重叠。 |
| `align` | `left`（默认）、`center` 或 `right`。无 `width` 时用 `x` 作为对齐锚点。有 `width` 时在 `[x, x + width]` 内对齐。 |
| `width` | 正数，按字形推进量和字距贪心换行。优先保留 ASCII 字母数字词，尽量避开常用中文行首行尾标点，长词可逐字分行。单字放不下时报错。 |
| `height` | 正数，限制所有行的度量框总高度，按各行实际字体的上升与下降量计算，包括空行。`y` 的含义仍为首行基线。 |
| `maxLines` | 正整数，包括首尾空行。超过行数或高度时报对象 ID、限制字段和溢出行，整次生成失败，原文不截断。 |

仅支持 BMP 内一字一形且无需额外定位的横排文本。关闭自动字偶距和常见合字。单对象最多 4096 个 UTF-16 码元，包含各样式段和换行符，全文最多 100000。纯空白点文字不符合 v1 规范，请把空格并入相邻文字，空行使用换行符。分组子 ID 形如 `caption~L2R1`，行号和段号从 1 开始，超长父 ID 使用摘要前缀。全局重名按清单规范报错。组深度和对象数量在展开后仍受 v1 预算约束。

## 写入与定向复查

`lib/typography.mjs` 中的 `expandText(input, baseDir)` 同步返回清单。先做单位换算，再调用 `normalize(expandText(input, baseDir))`。`prepareFonts(scene)` 给文字写入度量和字形，越界提示进入 `scene.warnings`。无文字返回 `null`，有文字时保留首字体 `bytes`、`info`，并提供 `byName` 和 `infos`。`embedFonts(pdf, page, font, texts)` 接收按绘制顺序排列的可见文字，返回按字体名索引的 `{key, subset}` 映射，空列表返回 `null`。`drawText(page, node, height, embedded)` 核对子集与预检字形。画完所有页后调用一次 `await normalizeCff(pdf)`，再复制私有块并保存。

`lib/resources.mjs` 修正了 fontkit 1.1.1 的 CFF 字典区间边界。旧版活动卡「青岚湾 · 潮汐草坪」中的中点在 PDF 预览中缺失，修正后在 144 dpi 下恢复。相对旧版 0.2.0 基准，差异限于 `(731,825)` 起的 8 × 7 像素区域，共 44 个像素。M1 中文标题的像素摘要保持不变。

```sh
AI_FONTS="$HOME/Library/Fonts/SourceHanSansCN-Bold.otf:$HOME/Library/Fonts/UbuntuMono-Regular.ttf" node --test --test-concurrency=1 test/typography.test.mjs test/point-text.test.mjs
node --test --test-concurrency=1 --test-name-pattern='文字|字体|逐字|CFF' test/pdf.test.mjs test/manifest.test.mjs test/native.test.mjs
```

附加字体测试会查找 `AI_FONTS` 里的对应文件名，也会检查默认字体所在目录。缺文件时该项标为跳过。示例的本地验收应得到两个字体资源、两个 PDF 子集、9 个点文字和 15 个节点。检查预览中粗细切换、正文空行、日期右边缘和页脚居中，再单独记录目标编辑器的编辑结果。
