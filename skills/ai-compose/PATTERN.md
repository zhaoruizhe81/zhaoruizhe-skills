# M6 P3 · 用剪切组平铺图形

[郁金香样张](examples/pattern.json)把 4 个图形排成 6 列、4 行。修改清单里的 `stepX`、`stepY` 或 `tile`，重新编译即可重排。生成的 `.ai` 包含一个剪切组、一个蒙版、24 个普通实例组和 96 个独立路径。**不会创建 Illustrator 实时效果、图案色板或关联符号。** 单独编辑一份副本不会联动其他副本。请保留清单作为重建依据。

```json
{
  "type": "pattern", "id": "dots",
  "x": 10, "y": 10, "width": 90, "height": 40,
  "stepX": 20, "stepY": 20,
  "tile": [{"type":"ellipse","id":"dot","cx":10,"cy":10,"rx":6,"ry":6,"fill":"#103C41"}]
}
```

将节点放在图层或组的 `children` 中，经 `lib/scene.mjs` 的 `compile` 编译。`lib/pattern.mjs` 的 `expandPattern(node)` 直接接收 pt 数值，仅展开当前 `pattern` 节点，其他值原样返回。`normalize` 处理展开后的普通对象。`fill: {"type":"pattern"}` 仍为无效填色。

- `x`、`y` 是蒙版左上角和首格原点。`width`、`height`、`stepX`、`stepY` 必填且为正。可选 `radius` 沿用矩形规则。`name`、`visible`、`locked` 和 `transform` 作用于整个剪切组。
- `tile` 是非空数组，按从上到下的顺序放置 `rect`、`ellipse`、`line`、`path`。每项有格内唯一的 `id`，使用格内局部坐标和普通形状外观。禁止嵌套组、组件、图案或其他带 `children` 的节点。
- 列数和行数分别是宽高除以对应步距后向上取整。先行后列，从零编号。`dots/mask` 是首项可见、闭合、无填充和描边的蒙版，`dots/r0c1/dot` 是首行第二格的圆。生成的标识也受全局唯一和 256 码元限制。
- 仅外框裁切。格间可以重叠，先列出的组在上方。末行末列保留完整路径，框外部分仍可能触发画板越界告警。左侧和上方不补额外格子。
- 每个图案最多 4096 格，节点数为 `2 + 格数 × (1 + tile.length)`，上限 20000。复制前检查显式路径指令合计不超过 200000 条，`JSON.stringify(tile).length × 格数` 不超过 8388608 个 UTF-16 码元。展开后仍受全篇节点、指令和层级预算限制，图案组与格子组各占一级。

## 本地 `ai-file` 0.1.0 能做什么

以下路径相对 `node_modules/ai-file/`。依据为随包格式说明和实现，未做 Adobe 端重开或实时编辑验收。

| 项目 | 本地证据与边界 |
| --- | --- |
| 图案 | `dist/parse/document.js:89–94,835–840` 读取 `p/P` 和图案定义，`dist/write/stream.js:109–114` 回写原始操作数。`dist/render/svg.js:75` 与 `dist/write/rendition.js:135–136` 用中灰占位。因此本项目显式展开为路径。 |
| 混合模式 | `dist/model/types.js:6–9` 列出 16 种模式。`dist/parse/document.js:55–63` 与 `dist/write/stream.js:115–118` 读写 `Xy` 的模式、不透明度、隔离、挖空和形状标记。库的 PDF 写入器映射 `/BM`，见 `dist/write/rendition.js:62–63,128–129`。本项目的 `lib/native.mjs` 与 `lib/appearance.mjs` 分别写 `Xy` 和 `/BM`。路径 `blendMode` 已接入 `normal`、`multiply`、`screen`、`darken`、`lighten`，可设在 `tile` 中的图形上，图案组本身不接受此字段。 |
| 投影、模糊、外发光 | `docs/FORMAT.md:135–149` 说明已有外观分成可见结果和隐藏原稿。`dist/parse/document.js:192–197,853–871` 保存 `source`、`sourceStyle` 和 `KnownStyle` 字典，仅专门展开 `SimpleStyle`。`dist/write/stream.js:219–222` 回写原稿和 `XW` 引用。`dist/render/svg.d.ts:6–7` 明示选用原稿时不应用效果。本版未找到按偏移量、模糊半径或发光颜色生成并重算这三类效果的实现。清单不接受 `shadow`、`blur`、`outerGlow`。 |

运行 `node --test test/pattern.test.mjs test/appearance.test.mjs` 可复查对象层级、参数重排、原生流一致性、PDF 裁切像素和未支持字段的报错。
