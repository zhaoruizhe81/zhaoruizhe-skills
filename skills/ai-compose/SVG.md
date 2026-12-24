# 离线导入 SVG

用 `aiq import` 把 [日晷图标](examples/icon.svg) 转成可编辑的 [v1 清单](MANIFEST.md)，输出路径需为新文件。导入过程只打开指定的本地 SVG，不解析资源链接，不联网。

```sh
node bin/aiq.mjs import examples/icon.svg -o icon.json
node bin/aiq.mjs compose icon.json -o icon.ai
node --test test/svg.test.mjs
```

示例画板为 192 × 192 pt。面板顶部是“表盘”组，下面是“底色”。“表盘”从上到下有“刻度”“指针”“外环”。外环的两条轮廓绕向相同，使用 `evenodd` 挖孔。预览时，圆心右侧 40 pt 处应露出深青色底，右侧 64 pt 处应为金色圆环。

## 几何和层序

- 单个根 `svg` 对应一个图层。保留嵌套 `g`，逐层把绘制顺序反转成面板顺序。保留源 `id`，缺失时按文档顺序生成 `svg-1` 等标识，跳过已有名称。根 `id` 同时用作画板名和图层名，省略时名称为 `SVG`。`title`、`desc` 可含纯文本，导入时略过。
- 本工具将无单位长度和 `px` 按 1∶1 映射到 pt，不作物理尺寸换算。根宽高缺省时分别取 `viewBox` 的宽高。未指定 `viewBox` 时，缺失的宽高分别取 300 和 150。支持 `preserveAspectRatio` 的 `none`、九种对齐方式与 `meet`、`slice`，默认 `xMidYMid meet`。画板以外的坐标原样保留，不添加剪切组。
- `matrix`、`translate`、`scale`、`rotate`（可带中心）、`skewX`、`skewY` 按 SVG 顺序叠加。根变换在视口映射之外。变换结果直接写入锚点与手柄，组仍可单独选择。拒绝退化矩阵。带描边的对象要求最终变换为等比缩放、旋转、镜像或平移的组合。
- 支持 `path`、`rect`（含 `rx`、`ry`）、`circle`、`ellipse`、`line`、`polygon`、`polyline`。路径支持 `M L H V C S Q T A Z` 的绝对、相对写法和隐式重复，统一输出绝对 `M L C Z`。二次曲线精确升阶。圆、椭圆和弧使用三次贝塞尔近似，保留弧的原始终点。拒绝退化为一点的轮廓。
- 清单中单条路径使用 `type: 'path'` 和 `commands`。多个闭合轮廓存为一个 `type: 'compound'` 对象，`subpaths` 按原顺序包含所有轮廓，`fillRule` 为 `evenodd` 或默认的 `nonzero`。复合对象每条轮廓都须以 `Z` 结束，独立的开放描边请分成多个 `path` 元素。

在代码中调用 `lib/svg.mjs` 导出的同步函数 `importSvg(file)`，传入本地文件路径或 `file:` URL，返回含 `version: 1`、`board`、`layers` 的对象。此时多轮廓对象使用内部表示 `type: 'path'`，`commands` 为首条，`subpaths` 含全部轮廓。CLI 在交给 `normalize` 前将此类对象转换为 `compound` 并移除重复的 `commands`。

## 色彩和拒绝条件

支持表现属性与内联 `style` 的 `color`、`fill`、`fill-rule`、`stroke`、`stroke-width`、`stroke-linecap` 和 `stroke-linejoin`。内联声明优先，支持继承、`inherit` 和 `currentColor`。默认黑色填充、无描边，默认线宽 1。线帽支持 `butt`、`round`、`square`，连接支持 `miter`、`round`、`bevel`。颜色接受 `#RGB`、`#RRGGBB`、三分量 `rgb()`（数值或百分比）、CSS 基本 16 色及 `grey`、`orange`、`cyan`、`magenta`，填充和描边可设 `none`。

遇到第一个错误即终止。元素或样式错误会列出 XML 行列、标签、已有的 `id` 和原因。解析器拒绝 DTD、处理指令、脚本、事件属性、外部资源和文档内引用。`image`、`use`、`defs`、文本对象、嵌套 `svg`、样式表、类选择器、`url(...)`、渐变、透明度、滤镜、剪切、蒙版、虚线及其他未列入支持范围的属性均报错。部分导出器附带私有属性，需先导出为精简 SVG。

## 资源预算

| 项目 | 上限 |
| --- | --- |
| UTF-8 普通文件、紧凑 JSON 的 UTF-8 大小 | 各 8 MiB |
| 单个元素的 XML 属性数、变换数 | 64、128 |
| 元素总数（含根与元数据）、嵌套组深度 | 20,000、32 |
| `id`、普通属性、`d` 或 `points` | 分别为 256、8,192、262,144 个 UTF-16 码元 |
| 单图形生成的路径数据、单条指令的连续参数文本 | 262,144、8,192 个 UTF-16 码元 |
| 单图形子路径、全文展开后的路径指令 | 20,000、200,000 |
| 画板单边、数值及变换后坐标绝对值 | 16,383 pt、10,000,000 |
| 生成时的画板预览 | 每页最多 8,388,608 像素，长边不超过 8,192 px，最高 144 dpi |

测试覆盖清单数据、坐标和拒绝条件。导入阶段不运行 Illustrator，不验证 Adobe 另存重开。文件生成和预览仍受下游清单与渲染预算限制。
