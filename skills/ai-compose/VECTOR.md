# 清单 v1 的矢量与外观扩展

[《潮汐轨道》](examples/vector.json) 只用路径，保留 `version: 1`。画板 480 × 320 pt。无需字体。按 [README](README.md) 安装依赖后，在项目根目录执行以下命令。

```sh
node bin/aiq.mjs compose examples/vector.json -o work/vector.ai
node bin/aiq.mjs verify work/vector.ai --manifest examples/vector.json
qpdf --check work/vector.ai
node --test test/appearance.test.mjs
```

本地记录为 22 个节点、2 个图层、2 个嵌套剪切组、18 条原生路径、3 个渐变，零警告。复合环计一个节点、两条轮廓。Poppler 26.11.0 的 144 dpi 预览为 960 × 640 px，目检可见纸色圆角边框、带孔星环、虚线轨道、落日和被二次裁切的水纹。测试另以 72 dpi 对产物按固定坐标采样。Adobe Web 与桌面版的首次打开、修改色标、另存重开和再次编辑均待实测。

## 几何与堆叠

沿用 [v1 坐标和变换](MANIFEST.md)。对象从上到下排列。所有输入长度都使用 pt，填充与描边跟随所属对象及父组的等比缩放和旋转。

| 输入 | 约定 |
| --- | --- |
| `rect.radius` | 单一数值沿用原行为。四项数组按左上、右上、右下、左下排列。各项非负，每条边两端的半径之和至多等于边长。圆角以三次曲线写入，零半径保留尖角 |
| `group.clipGroup: true` | `children[0]` 是有独立 `id`、可见、闭合、无填充描边的蒙版，其余至少一个对象。内容可以继续分组或剪切。蒙版和内容可各自变换。用组的 `visible` 控制整体显隐。越界预警仍检查裁切前的完整轮廓 |
| `compound.subpaths` | 至少两个闭合轮廓，按输入顺序保留曲线和绕向。所有轮廓共用外观及外层对象标识 |
| `boolean.operation` 与 `boolean.operands` | 取 `union`、`intersection`、`difference` 或 `xor`。`difference` 从第一项减去其余项。输入为 2 至 64 个闭合轮廓。完全相消、仅相切的交集等空结果在 `.operands` 报错 |
| `fillRule` | 路径默认 `nonzero`，内环反向可挖孔。`evenodd` 按穿越次数的奇偶填充，同向内环也可挖孔。剪切路径同步使用此规则 |

`subpaths` 和 `operands` 的每项可直接写 `M/L/C/Z` 指令数组，或用只含 `type`、几何字段和可选 `transform` 的 `rect`、`ellipse` 或 `path` 对象。子轮廓没有独立的 `id` 或外观。举例见下方的挖孔矩形。

```json
{
  "id": "tag", "type": "boolean", "operation": "difference", "fill": "#26415A",
  "operands": [
    {"type":"rect","x":10,"y":10,"width":80,"height":60},
    [["M",20,20],["L",30,20],["L",30,30],["L",20,30],["Z"]]
  ]
}
```

布尔运算使用 `polygon-clipping@0.15.7`。每个输入轮廓按非零规则解释。先变换到画板坐标，再递归细分曲线，直到两个控制点距当前弦段均在 0.01 pt 内。含曲线时发出警告。该阈值约束单段近似，极窄缝隙、近切曲线仍可能改变拓扑。一次运算最多 2048 个展开顶点，输入和结果均计入全文指令预算。`.ai` 只保留运算后的直线轮廓。若要修改运算顺序或原始曲线，请更改清单并重建。实时复合形状和可拖动的圆角控件未实现。

## 颜色和描边

路径 `fill` 仍可为 `null` 或 `#RRGGBB`。线性渐变使用 `type: "linear"` 配 `from` 和 `to` 两个不同的 `[x,y]`。圆形径向渐变使用 `type: "radial"` 配 `center: [x,y]` 和正数 `radius`。坐标在所属对象的局部坐标系中给出。2 至 64 个色标的 `offset` 从 0 严格递增到 1，颜色为不透明 RGB，相邻色标以 50% 为中点。两端延用端点色。下面是一个形状的外观字段。

```json
{
  "fill": {
    "type":"linear", "from":[10,20], "to":[90,20],
    "stops":[{"offset":0,"color":"#132942"},{"offset":0.35,"color":"#167583"},{"offset":1,"color":"#FFE7A1"}]
  },
  "opacity":0.8,
  "stroke":{"color":"#31425C","width":2,"dash":[8,4,2,4],"dashOffset":1,"cap":"round","join":"bevel"}
}
```

`opacity` 是有填充或描边的路径整体不透明度，范围 0 至 1，默认 1。填色与描边并存时，PDF 使用隔离透明组一次合成。独立的半透明对象依次叠加。组级透明度、色标透明度、渐变描边和偏心径向渐变未开放。

`stroke` 仍须指定纯色和正线宽。`cap` 可取默认 `butt`、`round`、`square`。`join` 可取默认 `miter`、`round`、`bevel`，斜接限制为 10。省略 `dash` 使用实线，提供时接受 1 至 6 个非负长度，至少一个为正。长度交替表示实段与间隔。`dashOffset` 默认 0，要求非负且同时设置 `dash`。线宽、实段、间隔和偏移都乘以累计缩放。

## 双份数据的核对方式

| 项目 | 原生流与 `ai-file@0.1.0` 回读 | PDF 兼容页 |
| --- | --- | --- |
| 剪切 | 归一化时为首项加 `clip: true`。`q … Q` 组内按绘制顺序最后写蒙版 `h W n`。回读 `group.clipGroup`、末项 `path.clip`。复合蒙版的每个子轮廓都带标记 | 保存状态后先绘蒙版，执行 `W n` 或 `W* n`，再逆序画其余项，退出组时恢复状态 |
| 复合与布尔结果 | 归一化为 `type: 'path'`。`commands` 是首条轮廓，多轮廓另含全部 `subpaths`。PGF 的 `*u … *U` 回读为 `type: 'compound'`，名称与标识在父对象，`children[i].segments` 和 `style` 对应同序轮廓。`XR` 控制填充规则 | 同一当前路径含多次移动，整体执行填充或填描操作，孔洞处可见下层 |
| 渐变 | `Bd/Bs/BD` 定义色标，`Bb/Bg/Xm/BB` 引用。用 `doc.gradients.get(path.style.fill.name)` 取 `type` 与升序 `stops`。局部变换完成后，起点 `(x,y)`、向量 `(dx,dy)` 对应 `style.fill.matrix` 为 `[dx,-dy,dy,dx,x,-y]`。径向取中心及 `(radius,0)` | 裁切后使用轴向或径向着色，多个区间按色标位置拼接插值函数 |
| 外观 | `style.fillRule`、`style.blend.opacity`、`style.strokeStyle` 的 `width/cap/join/dash/dashOffset`。检查后续对象恢复默认填充规则与不透明度 | 对比内外描边、虚段间隙、端点、交叠区及蒙版外部的像素 |

独立改稿可分别给 `frame` 和 `waves` 增加 8 pt 横向平移，分别重建，与原稿比较。移动 `frame` 时天空和水纹的原生锚点不变。移动 `waves` 时 `ripples` 蒙版和外框不变。另取副本修改 `sky.fill.stops[1].color`，检查该渐变的色标与预览。目标编辑器验收还需直接在编辑器执行这些修改，另存副本、关闭、重新打开并再次编辑。

## P3 研究边界

对 M1 的 `ai2svelte/multi-export.ai` 做只读检查。其 `ai-file` 模型含 2 个图案和 13 项图形样式。需要平铺可显式使用[展开图案](PATTERN.md)。实时滤镜未开放写入。

| 效果 | 已观察到的记录 | 放开前需要的证据 |
| --- | --- | --- |
| 混合模式 | 路径 `blendMode` 可选 `normal`、`multiply`、`screen`、`darken`、`lighten`。分别写 `Xy` 0、1、2、8、9 和 PDF 的 `BM`，已采样重叠区 | 组隔离、挖空和 Adobe 回存待验 |
| 图案 | `doc.patterns` 中有 `Alyssa` 与 `Jive`。`ai-file` 的 SVG 输出对图案返回灰色占位 | 测量图块边界、步距、局部矩阵与接缝，改动图块后检查所有实例和 PDF 平铺资源 |
| 投影、外发光 | `/BasicFilter` 中出现 `Adobe Drop Shadow` 与 `Adobe Outer Glow`。预设存在不能证明某对象已应用滤镜 | 保留源对象、效果字典和展开结果的关联，修改位移、颜色、半径后验证缓存更新及效果边界 |
| 模糊 | 找到 `feGaussianBlur` 的 XML 节点记录，尚缺已应用原生高斯模糊的单对象对照 | 核对半径、文档栅格化分辨率、裁边和透明通道，重开修改后再次比较结果 |

复杂外观可能同时包含展开画稿和仅供 Illustrator 使用的源对象。`ai-file` 的 `art.source`、`art.sourceStyle` 及样式字典可用于核查关联，读取已有展开结果无法证明参数重算。以上各项均需原始对象可选、参数修改生效、保存重开后再次修改有效，才能记录为通过。
