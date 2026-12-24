# ai-compose 清单 v1

CLI 的完整入口是 `await compile(input, 清单所在目录)`，见 `lib/scene.mjs`。它展开组件、画板、字体与图片，再用 `lib/manifest.mjs` 的 `normalize(input)` 处理基础几何和层级。错误中的 `$.layers[0].children[1].stroke.width` 指向顶层第一个图层里的第二个对象的线宽。

## 三份可运行的清单

在项目或独立包根目录运行 `node --test test/manifest.test.mjs`，测试会直接读取并校验下面三份 JSON。使用下列命令检查完整清单。

```sh
node --input-type=module -e 'import {readFileSync} from "node:fs"; import {dirname} from "node:path"; import {compile} from "./lib/scene.mjs"; const f=process.argv[1]; console.log((await compile(JSON.parse(readFileSync(f)),dirname(f))).warnings)' manifest.json
```

### 最小文档

```json
{
  "version": 1,
  "board": { "name": "正面", "width": 240, "height": 160 },
  "layers": [{ "id": "art", "name": "图形", "children": [] }]
}
```

### 带描边的开放曲线

```json
{
  "version": 1,
  "board": { "name": "正面", "width": 240, "height": 160 },
  "layers": [{
    "id": "decor", "name": "装饰",
    "children": [{
      "type": "path", "id": "wave", "name": "水纹",
      "commands": [["M", 20, 80], ["C", 60, 10, 140, 150, 180, 80], ["L", 220, 80]],
      "fill": null, "stroke": { "color": "#254a83", "width": 2 }
    }]
  }]
}
```

### 中文点文字

```json
{
  "version": 1,
  "board": { "name": "正面", "width": 240, "height": 160 },
  "layers": [{
    "id": "titles", "name": "标题",
    "children": [{
      "type": "text", "id": "heading", "text": "山海 2026",
      "x": 14, "y": 90, "size": 22
    }]
  }]
}
```

## 扩展字段

- [双面名片](examples/boards.json) 使用 `boards` 替代 `board`。1–32 个画板按数组顺序从左向右排，顶部对齐，`gap` 默认 20 pt。图层直接子对象可用从零开始的 `boardIndex` 指定局部原点。省略时用整幅坐标，可跨板。`render -p` 页码从 1 开始。
- 局部对象及其组内后代继承所属画板。可见对象完全落在板外或间隙会报 `off-board`，指定归属却伸入另一板会报 `cross-board`。有意共享时省略 `boardIndex` 并给出全局坐标，报告将列出 `shared` 涉及的板。局部出血可延伸到间隙，注意保留足够的 `gap`。预检用曲线极值、描边、图片、字形和剪切范围的轴对齐边界估算，斜线、孔洞和异形剪切可能需要目检。
- `board` 或 `boards` 中每项可单独设置 `allowBlank: true`。默认逐页检查白底渲染，完全白色的页面会报 `blank-page`，包括隐藏全部内容或只画白色。仅在有意留白时开启。该项仍保留跨板、字体和其他检查。
- 数值长度默认 pt。画板、坐标、宽高、字号、行距和路径坐标也可写带单位的字符串，如 `"90mm"`、`"5.4cm"`、`"1in"`、`"12pt"` 或 `"96px"`。换算按 72 pt/in，顶层 `ppi` 默认 96。`guides.x` 和 `guides.y` 是坐标数组，`grid`、`safe`、`bleed` 是非负长度，仅记入报告。印刷出血单独设 `--bleed`。
- 顶层 `swatches` 以名称保存 RGB 色值，用 `$名称` 引用。`components` 以名称保存对象数组。`type: "instance"` 通过 `component` 引用，`overrides` 按组件内 ID 覆盖 `fill, text, size, stroke, visible, src`。子 ID 加实例前缀。组件和色板在重新生成时联动。
- `group.layout` 可排列无变换的矩形或图片，从组内原点开始。`axis` 取 `x` 或 `y`，`align` 取 `start`、`center`、`end`，`gap` 为固定间距，指定 `span` 时按总长度分配剩余间距。用组变换整体定位。
- [图片样稿](examples/images.json) 的 `image` 使用 `src,x,y,width,height`。`src` 是清单目录下 PNG 或 JPEG 的相对路径，每份最多 12 MiB、400 万像素，累计引用 550 万像素。`fit` 取等比容纳 `contain`、等比填满并剪切 `cover`、非等比 `stretch`。`align` 为两个 0–1 的比例，默认居中。`linked` 默认假，设为真时写相对链接和图像数据。换素材或重定位时改 `src` 重建。报告给出两个方向的有效 DPI，低于 150 时告警。Adobe 链接面板重定位待验。
- [矢量规范](VECTOR.md) 说明 `compound`、布尔运算、剪切、渐变、透明度、混合及描边。[图案](PATTERN.md) 展开为路径组。[文字](TYPE.md) 支持 `runs` 和换行，[沿路径与竖排](LETTERING.md) 展开为逐字点文字。[SVG 导入](SVG.md) 单独转换成清单。

## 基础文档和对象

下表描述展开后的基础字段。画板左上角为 `(0, 0)`，向右为正 x，向下为正 y。`layers` 和每个 `children` 都按图层面板**从上到下**排列，索引 0 在最上方。

| 位置 | 必填 | 可选及默认值 |
| --- | --- | --- |
| 文档 | `version` 固定为数字 `1`，`board` 为单个画板，`layers` 至少有一层 | 画板接受布尔值 `allowBlank`，多个画板使用 `boards` 替代 `board` |
| 画板 | `name`、正数 `width` 和 `height` | 无 |
| 图层 | `id`、`name`、`children` 数组，可为空 | `visible` 默认 `true`，`locked` 默认 `false` |
| 每个子对象 | `id`、`type` 及下表对应的必填字段 | `name` 默认取 `id`，`visible` 和 `locked` 同图层，`transform` 默认恒等变换 |

`id` 是全清单唯一的字符串，图层、组和叶子对象共用同一命名空间，区分大小写。`name` 可重复。名称、标识和文字须为非空、非纯空白的单行字符串，排除控制字符和孤立的 UTF-16 代理项。显隐和锁定均为布尔值，保留每个节点自己的设置。隐藏父组不会覆盖子对象的 `visible`。编辑器重开时应按层级、类型及几何定位对象，清单 `id` 只用于本地关联。

| `type` | 类型专属必填字段 | 说明 |
| --- | --- | --- |
| `group` | `children` 数组 | 可以为空或嵌套其他组，无组级填色或描边 |
| `rect` | `x`、`y`、`width`、`height` | 左上角及正宽高。可选 `radius` 默认 0，范围为 0 至短边的一半，含端点 |
| `ellipse` | `cx`、`cy`、`rx`、`ry` | 圆心及两个正半径 |
| `line` | `x1`、`y1`、`x2`、`y2` | 起点与终点须不同 |
| `path` | `commands` 数组 | 只支持一条连续路径 |
| `text` | `x`、`y`、`text`、正数 `size` | 单行横排点文字，`x, y` 是基线起点。`font` 默认 `SourceHanSansCN-Regular`，可用已配置的 PostScript 名。`fill` 默认 `#000000`，须为纯色，禁止 `stroke` |

四种形状均可选 `fill` 和 `stroke`。`fill` 接受 `#RRGGBB` 或 `null`。`stroke` 一旦指定，必须同时提供 `color` 和正数 `width`，例如 `{"color":"#3366cc","width":1.5}`。颜色接受大小写混写，输出统一为大写。省略的填充和描边分别输出 `null`。**无填充的开放路径须有描边**。仅靠填充无法显示面积为零的直线，绘制直线请指定描边。

路径指令使用绝对局部坐标。开头恰好一个 `["M",x,y]`，随后至少一个 `["L",x,y]` 或 `["C",x1,y1,x2,y2,x,y]`。`C` 依次给出两个控制点和终点。闭合时在末尾加 `["Z"]`。全部锚点和控制点重合的路径无效。归一化保留已有回边，不强制插入额外的 `L`。椭圆从最右端顺时针绘制，椭圆和圆角均用三次曲线近似，每四分之一弧使用 `4(√2 − 1)/3` 倍半径的切线手柄。

## 局部坐标和输出

`transform` 只用于子对象。`x`、`y` 是平移量，默认 0。`scale` 为正的等比缩放系数，默认 1。`rotate` 使用度数，顺时针为正，默认 0。`origin` 是局部坐标中的变换中心，默认 `[0,0]`。每个点先绕中心缩放和旋转，再平移，之后依次应用由内向外的父组变换。比如 `(12,10)` 绕 `[10,10]` 放大两倍、顺时针旋转 90°，再右移 3 pt，得到 `(13,14)`。

输出保留 `board` 和树形层级。图层含 `id, name, visible, locked, children`，组在此基础上有 `type: 'group'`。叶子对象保留 `id, name, visible, locked`，另有以下字段。

| 输出类型 | 字段及变换 |
| --- | --- |
| `type: 'path'` | `commands, fill, stroke`。锚点和手柄均为画板坐标，线宽乘以累积缩放系数 |
| `type: 'text'` | `x, y, text, font, size, rotate, fill`。基线起点为画板坐标，字号乘以累积缩放系数，旋转角为各级度数之和 |

输出不再含 `transform` 和 `version`，写入端只需处理各自的坐标方向与层序。`warnings` 为字符串数组，默认空。路径越界时保留原坐标，包括负值，每条路径告警一次，列出对象路径和 `id`。检查覆盖隐藏对象，计算变换后的曲线极值，按半线宽外扩，容差为 `1e-8` pt。线帽和尖角连接的实际轮廓可能与估算不同。字体文件、字形覆盖、文字排版及文字越界由后续文字处理阶段检查。

## 预检预算

| 项目 | 上限（含） |
| --- | --- |
| 画板每边 | 16,383 pt |
| 其他输入数值绝对值、累积缩放、输出坐标绝对值、线宽及字号 | 10,000,000 |
| 图层、嵌套组深度 | 1,024 个图层，每条分支最多 32 级组 |
| 全部图层、组及叶子对象合计 | 20,000 个节点 |
| 全部形状展开后的指令合计 | 200,000 条，包含 `M` 和 `Z` |
| `id`、`name`、单条文字及全篇文字 | 分别为 256、256、4,096、100,000 个 UTF-16 码元 |

超出预算会中止预检，不截断对象。预算约束的是清单解析后的对象树，生成文件的大小、私有数据分块及渲染内存需由写入和复查阶段另行核验。
