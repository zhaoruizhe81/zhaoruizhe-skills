# 沿线排字与中文竖排

[江上春色](examples/lettering.json) 用一条三次曲线排诗句，用一列直立汉字排标题。只有显式声明 `type: "pathText"` 或 `type: "verticalText"` 才会逐字展开。普通 `text` 沿用原有排版。

**输出是一个组，每个非空白字符各有一个可编辑的横排点文字框。** 这两种布局都不使用 Illustrator 原生沿路径文字或原生竖排文字，也不转曲或栅格化。编辑一个字不会带动其他字。要改整句、改路径或重排，请修改 JSON 后重新生成。PDF 可以提取文字，独立字框的提取顺序可能与阅读顺序不同。

在项目根目录按 [README](README.md) 配好本地字体和工具后运行以下命令。

```sh
node bin/aiq.mjs compose examples/lettering.json -o work/lettering.ai
node bin/aiq.mjs verify work/lettering.ai --manifest examples/lettering.json
node --test test/text-path.test.mjs
```

## 沿线排字

```json
{
  "type": "pathText", "id": "bend", "text": "山海之间", "size": 20,
  "commands": [["M", 20, 90], ["L", 75, 90], ["C", 125, 90, 145, 45, 205, 45]],
  "align": "center", "tracking": 100, "fill": "#26716C"
}
```

- `commands` 使用局部绝对坐标。首条为 `M`，后续为 `L` 或三次贝塞尔 `C`，末尾可用 `Z` 闭合。只排一遍，按指令方向前进。基线本身不绘制，需要可见的线时另建 `path`。
- `align` 取 `left`（默认，贴起点）、`center`（沿弧长居中）或 `right`（贴终点）。`tracking` 为字号的千分数，默认 0，范围为 −1000 到 10000 的整数。示例中相邻字符额外间隔 2 pt。路径太短、总长为零或字距导致负推进量时会报错。
- 以实测推进宽度的中点确定每个字的基线位置和切线角度。折点取下一段方向。急弯或回折可能让字相叠、倒置，需目检。不会自动翻正或避让。
- 三次曲线自适应二分。用弦长和控制多边形长度的均值估计每小段弧长，在段内插值取点和切线。长度与角度均为近似值。每个对象最多 65,536 条指令、65,536 个非零采样段，细分深度上限为 24。

## 中文直立单列

```json
{
  "type": "verticalText", "id": "title", "text": "江上春色",
  "x": 110, "y": 45, "size": 24, "leading": 32
}
```

`x` 是列中心，`y` 是首字基线。每个字按实际横向推进宽度居中。`leading` 为正的基线间距，默认是字号的 1.2 倍。文字从上向下排列，英数、标点也保持直立，使用横排字形，不应用竖排标点替换、纵中横或自动分栏。多列请使用多个对象。

## 输入和验证范围

两种对象均需 `id`、`text` 和正数 `size`，可选 `font`（默认 `SourceHanSansCN-Regular`）和纯色 `fill`（默认黑色，可引用色板）。使用单一已配置字体，限单行 BMP、一字一形、最多 4096 个码元。不接受纯空白、换行、`runs` 或 `weight`。空格仍占位并保留原文，开头的空格并入首个非空白字框，其余并入前一个字框。

`compile` 在解析单位和色板后调用 `expandLettering(node)`，然后递归处理子对象。直接调用时传入 pt 数值和解析后的颜色。组保留原 `id`、`name`、`visible`、`locked` 和 `transform`。子对象按原字符位置从 1 起编号，如 `title~G1`，超长标识使用摘要作前缀。展开后的节点仍计入场景总预算。

聚焦测试用项目 API 在内存中合成示例，复查私有数据中的点文字框、字符、基线、旋转及 PDF 字符覆盖。Adobe 客户端内改字、另存和重开需另行实测。
