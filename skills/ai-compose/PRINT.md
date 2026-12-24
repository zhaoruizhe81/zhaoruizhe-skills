# M11 矢量 PDF 与文字转曲副本

在项目根目录用同一份清单分别导出两份新 PDF。包含文字时需按项目说明配置 `AI_FONT` 和用到的 `AI_FONTS`。目录须已存在并支持硬链接。已有文件、符号链接和并发抢先生成的同名文件均会保留。每次导出只写 `-o` 指定的一份副本，原始清单、字体和 `.ai` 原稿保持原样。

```sh
node bin/aiq.mjs export examples/poster.json -o poster-print.pdf --inks examples/print.json --bleed 9
node bin/aiq.mjs export examples/poster.json -o poster-curves.pdf --inks examples/print.json --outline --bleed 9
```

第一份保留文字和嵌入字体子集。第二份将字形写成独立的矢量轮廓，保留字距、基线位置和旋转，空格只占位置。转曲后无法搜索或改字，修改时回到原稿。两种 PDF 都不含 Illustrator 私有数据。

## 分色与 ICC

`--inks` 读取按 `#RRGGBB` 索引的独立 JSON 对象。键忽略大小写，同色只能出现一次。每一项使用下列一种写法。

```json
{
  "#000000": [0, 0, 0, 1],
  "#113F44": {"cmyk": [0.87, 0.4, 0.45, 0.5]},
  "#F05A34": {"spot": "Coast Orange", "cmyk": [0, 0.8, 0.95, 0]},
  "#FE8554": {"spot": "Coast Orange", "cmyk": [0, 0.8, 0.95, 0], "tint": 0.72}
}
```

`cmyk` 按青、品红、黄、黑排列，每项 0–1。普通色直接写入 `DeviceCMYK`。专色使用 `Separation`，同名共用一个色版，须指定相同的满版替代 CMYK。`tint` 范围为 0–1，默认 1。替代色用线性函数从零油墨插值到满版，供不支持该专色的设备预览。专色名区分大小写，排除 `All`、`None` 和四色保留名。交付前应向印厂核对名称和网点值。

[完整示例色表](examples/print.json) 覆盖 `minimal.json`、`path.json`、`title.json` 和 `poster.json`。数值仅为示例，未校色。指定 `--inks` 后，所有可见填色、描边和文字都须有映射。缺色报错并指出对象。省略色表和配置文件时保留 RGB，报告含警告，不执行自动 RGB 转 CMYK。

将印厂提供的 CMYK 输出设备配置文件路径传给 `--profile`，同时指定 `--inks`。例如在 macOS 用系统配置文件做嵌入测试。

```sh
node bin/aiq.mjs export examples/poster.json -o poster-icc.pdf --inks examples/print.json --profile '/System/Library/ColorSync/Profiles/Generic CMYK Profile.icc' --bleed 9
```

导出器检查 ICC v2/v4 文件头、长度、标签范围和双向 `A2B0`、`B2A0` 表的存在，按原字节嵌入 `OutputIntents` 的 `DestOutputProfile`，保留显式分色值。它不执行 ICC 颜色转换，也不验证转换表内容、油墨总量或印厂适配性。`/S /GTS_PDFX` 表示输出意图类型，文件未经 PDF/X 合规认证。

## 成品尺寸、出血与支持范围

每个画板生成一页。`--bleed` 单位为 pt，四边等宽，默认为 0。3 mm 约为 8.504 pt。`TrimBox` 对应成品，`MediaBox` 和 `BleedBox` 均含出血。示例成品 720 × 480 pt，加 9 pt 出血后整页 738 × 498 pt，`TrimBox` 为 `[9 9 729 489]`。出血使用画板外已有的画稿，不扩图、不镜像、不生成裁切线。示例海报底色只到成品边缘，实际满版输出时须先把背景和贴边图形延伸到出血线。相邻画板要留足间距。各页共用场景内容流，页面外的对象仍在文件中，裁边不能用于隐去敏感内容。

支持可见图层和组中的纯色路径、三次曲线、复合路径、奇偶填充、虚线与已排版点文字。支持预检通过的静态 CFF1 和 TrueType 轮廓。可见位图、透明度小于 1、渐变、剪切组、蒙版和未知对象会中止导出。隐藏内容跳过。含出血每边最多 14400 pt，未压缩共享绘制流和 ICC 文件各限 32 MiB。没有位图有效 DPI、叠印、陷印或目标印刷机验证。

## 回读与验收

```sh
node --test test/print.test.mjs
qpdf --check poster-curves.pdf
pdfinfo -box poster-curves.pdf
pdffonts poster-curves.pdf
pdftotext -raw poster-print.pdf -
```

测试用 pdf-lib 解压回读内容流和 ICC，用 qpdf 检查文件结构，用 Poppler 检查字体、文字提取和渲染。完整海报回归会在临时目录实跑两种 CLI 导出并检查间隔号。真实 ICC 测试默认用上面的系统文件，其他环境可设置 `AI_PRINT_TEST_ICC`。缺少系统 ICC 且未指定路径时跳过该项，缺少系统 Arial.ttf 时跳过混合字体用例。

CLI 在发布 PDF 前按 `TrimBox` 渲染临时校样。仅出血区有颜色的页面仍会报空白，明确留白请在对应画板设置 `allowBlank: true`。`preflight.pages` 列出每张裁切后画面的非白像素数，`preflight.issues` 列出画板和文字问题。检查出血区相邻图案是否误入仍需查看原尺寸 PDF。

导出结果含文件大小、SHA-256、页数、色彩空间、专色名、ICC 摘要和警告。`press: "untested"` 表示仍需在目标环境检查分色预览、专色版、实际尺寸、出血覆盖和打样色差。
