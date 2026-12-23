# JSON 清单

按 UTF-8 保存 `manifest.json`，使用严格 JSON，字段名区分大小写。先看[主文档能力表](../SKILL.md)确认目标编辑器及渲染限制。

## 可运行示例

把一张主体可见的 `photo.png` 和一张 800 × 600 的不透明灰度 `mask.png` 放在清单旁。蒙版可先用纯白测试。运行 `psq compose manifest.json -o out.psd`，检查 `out.psd` 和 `out.preview.png`。本例的描边与投影须在独立渲染中查看。

```json
{
  "width": 800, "height": 600, "ppi": 300, "background": "#f7f2ea",
  "layers": [
    {"name":"照片", "src":"photo.png", "fit":"cover", "mask":{"src":"mask.png"}},
    {"name":"文案", "type":"group", "layers":[
      {"name":"主标题", "type":"text", "text":"春日来信", "fontSize":64,
       "left":400, "top":80, "align":"center", "fill":{"r":20,"g":30,"b":40},
       "effects":{
         "stroke":[{"size":{"units":"Pixels","value":6},"color":{"r":255,"g":255,"b":255}}],
         "dropShadow":[{"angle":120,"opacity":0.45,"distance":{"units":"Pixels","value":10}}]
       }}
    ]}
  ]
}
```

## 文档与通用字段

| 位置 | 字段与默认值 |
| --- | --- |
| 顶层 | 必填 `width` 和 `height`，各为 1 到 30000 的整数像素。必填 `layers`，非空数组，从底到顶。可选 `background` 为 `#RGB` 或 `#RRGGBB`，指定时增加真实 `Background` 底层，省略时不加底层。 |
| 顶层分辨率 | `ppi` 可选，1 到 32767 的整数。省略时不写分辨率资源。填写时 PSD 横纵像素密度相同，像素尺寸不变。订单写「300 DPI」时先确认成品尺寸，例如 6 × 4 英寸按 300 PPI 需 1800 × 1200 像素。预览 PNG 只供看图。 |
| 文档参考线 | 顶层 `guides` 默认为空数组。每条需给 `direction` 和 `location`。`vertical` 从左算 x，`horizontal` 从上算 y。位置在文档边界内，含边界，以 1/32 px 为步长。 |
| 所有层 | 必填非空字符串 `name`。`type` 默认为 `image`，另可选 `text`、`group`、`artboard`、`shape`、`fill`、`adjustment`。`opacity` 和 `fillOpacity` 均默认 1，范围 0 到 1。后者独立控制填充，做空心描边字时可设为 0。布尔值 `hidden` 默认为 false。`blend` 默认为 `normal`。省略 `effects` 和 `mask` 时无样式及灰度蒙版。 |
| 标签和锁定 | `label` 默认 `none`，可选 `red`、`orange`、`yellow`、`green`、`blue`、`violet`、`gray`、`seafoam`、`indigo`、`magenta`、`fuchsia`。`lock` 省略时不锁。指定时为非空对象，`all`、`position`、`pixels`、`transparency`、`artboards` 分别表示全锁、位置、图像像素、透明像素和画板相关保护，值均为布尔，未列出的项默认 false。 |
| 蒙版 | `mask` 必填 `src`，`disabled` 默认 false，`density` 取 0 到 1，默认 1，`feather` 为非负像素，默认 0。用与文档同尺寸的不透明灰度 PNG 或 JPEG，RGB 三通道相等。白显黑隐，浓度为 0 时全部显示。蒙版使用画布坐标，图片偏移不会带动蒙版。 |

`blend` 接受 `normal`、`darken`、`multiply`、`color-burn`、`lighten`、`screen`、`color-dodge`、`overlay`、`soft-light`、`hard-light`、`difference`、`exclusion`、`hue`、`saturation`、`color`、`luminosity`、`linear-dodge`、`linear-burn`、`pass-through`。后三者在本地近似，按主文档检查警告。

## 画板与参考线

`type: "artboard"` 只放在文档顶层，必填正整数 `width`、`height` 和非空 `layers`。`left`、`top` 默认 0，使用整数像素，整个矩形须在文档内。子层和参考线统一使用文档坐标。下例右画板从 x = 220 开始，圆的左缘在画板内 60 px 处，所以写 280。

```json
{
  "width":420, "height":160,
  "guides":[{"direction":"vertical","location":210},{"direction":"horizontal","location":80}],
  "layers":[
    {"type":"artboard","name":"左页","width":200,"height":160,"layers":[
      {"type":"fill","name":"底色","fill":"#ffecd3","lock":{"position":true}}
    ]},
    {"type":"artboard","name":"右页","left":220,"width":200,"height":160,"layers":[
      {"type":"shape","name":"圆","label":"blue","shape":"ellipse","left":280,"top":40,"width":80,"height":80,"fill":"#082b4d"}
    ]}
  ]
}
```

画板本身透明。合成时裁到各自矩形，子层在文档内的出血仍可编辑。需要各画板独立底色时，在各自 `layers` 最底部放 `fill`。顶层 `background` 会覆盖整幅文档，含画板间隙。

## 原生形状与矢量蒙版

用 `type: "shape"` 生成可编辑路径。图标、分隔线、色块等需要单独改色或调节点时，每个对象独立一层。同色且共同编辑的孔洞和轮廓可以合在一层。

```json
{
  "width":320, "height":160, "background":"#fff5dc",
  "layers":[
    {"name":"圆孔卡片","type":"shape","fill":"#27756a",
     "paths":[
       {"shape":"rect","left":12,"top":12,"width":296,"height":136,"radius":20},
       {"shape":"ellipse","left":40,"top":40,"width":80,"height":80,"operation":"subtract"}
     ]},
    {"name":"弧线","type":"shape","shape":"path","path":"M150 95 C180 20 240 130 275 55",
     "fill":null,"stroke":{"width":6,"color":"#fff5dc","cap":"round"}}
  ]
}
```

坐标均为画布像素。单个图形直接写几何字段，复合路径改用非空 `paths` 数组。每项使用下列一种几何结构。

| `shape` | 参数 |
| --- | --- |
| `rect`、`ellipse` | `left`、`top` 默认 0，外框 `width`、`height` 必须为正。矩形可用 `radius` 指定圆角，默认 0，最大为短边的一半。 |
| `line` | 起点 `left`、`top` 默认 0，终点 `x2`、`y2` 必填。写 `fill:null` 和 `stroke`。 |
| `path` | `path` 写 SVG 的 d 字符串，支持相对和绝对坐标、直线、二次与三次贝塞尔、平滑曲线、弧线和闭合。圆弧转三次曲线。坐标写入路径本身，勿再加 `left`、`top`。 |

- `paths` 依次作用于之前的结果。首项 `operation` 必须为默认值 `combine`（联合）。后续可选 `subtract`（减去当前项）、`intersect`（交集）、`exclude`（异或）。同一 d 的多个子路径共享运算，按该项 `fillRule` 处理，默认 `non-zero`，可选 `even-odd`。独立开放线条放在闭合运算之后，仅用 `combine`，纯描边时关闭填充。
- 形状 `fill` 默认为 `"#000000"`，支持 `#RRGGBB`、渐变或 `null` 关闭。独立填充层如 `{"name":"纸色","type":"fill","fill":"#faf4e3"}` 覆盖整幅，必填纯色或渐变。默认没有路径，可附加 `vectorMask`。
- 渐变可写 `"fill":{"type":"linear","angle":0,"stops":[{"at":0,"color":"#005566"},{"at":1,"color":"#ff7733","opacity":0.6}]}`。`type` 可选 `linear` 线性、`radial` 径向、`angle` 角度、`reflected` 对称、`diamond` 菱形。`angle` 默认 0° 朝右，90° 朝上。至少两个色标，`at` 从 0 严格递增到 1，PSD 位置精度为 1/4096。色标 `opacity` 为 0 到 1，默认 1。预览按路径外框近似计算，复验渐变方向、范围和透明度。
- 形状 `stroke` 默认关闭。开启时必填 `width`（正像素），在 `color`（`#RRGGBB`）与 `fill`（渐变对象）中二选一。`align` 默认 `center`，闭合路径还支持 `inside` 和 `outside`。`cap` 可取 `butt`（默认）、`round`、`square`，`join` 可取 `miter`（默认）、`round`、`bevel`，`dash` 为非负虚实长度数组，默认实线。原生 `stroke` 参与本地预览，`effects.stroke` 仍需独立渲染。
- 图片、文字或组可写 `"vectorMask":{"shape":"ellipse","left":20,"top":20,"width":100,"height":100}`，也接受 `paths`。只用闭合轮廓，`disabled` 默认 false。可与 `mask` 共存。形状层自身已占用矢量蒙版，额外裁切请放进带 `vectorMask` 的组。清单通过几何、`fill` 和 `stroke` 生成 PSD 的 `vectorMask`、`vectorFill` 和 `vectorStroke`，无需手填底层描述符。

## 分类型字段

- **图片**必填 `src`。图片与蒙版的路径相对清单目录解析，也可用本地绝对路径。`fit` 默认 `exact`，按原尺寸从左上角绘制。`cover` 等比居中铺满，`contain` 等比居中完整显示，`stretch` 拉伸至画布大小。`left`、`top` 默认 0，在拟合后偏移，可为负数。默认裁掉画布外像素。
- **保留画布外内容**。图片层声明 `"preserveOutside": true` 时保留拟合后的完整位图，移回后可见。缩放后的像素已重采样。可见层完全移出画布仍会触发空白检查。文档大小的蒙版会隐藏其范围外的像素，检查移回效果时可先禁用蒙版。
- **嵌入式智能对象**。图片层声明 `"smartObject": true`，嵌入 PNG、JPEG 或分层 PSD 原件，同时保留画布外内容。默认独立嵌入。`rotate` 绕拟合后图片中心顺时针旋转，默认 0。与 `"preserveOutside": false` 冲突。检查子文档的隐藏层、元数据与未显示区域，防止交付无关内容。
- **剪贴蒙版**。图片、文字或形状层声明 `"clipping": true`，按同组下方最近的非剪贴层的透明度显示。连续剪贴层共用同一底层。组本身不参与剪贴，组内第一层和顶层数组第一层必须有独立内容，自动生成的 `Background` 不充当剪贴底层。三个布尔开关省略时均默认关闭，智能对象自动保留外部像素。
- **组**必填非空 `layers`，可嵌套，顺序与顶层相同。位置写在具体图片或文字层。
- **文字**必填非空 `text`，换行使用 `\n`。`fontSize` 默认 48，`lineHeight` 默认字号的 1.2 倍，两者均为正数像素。`font` 可填字体名，省略时本地以 sans-serif 渲染，不保证编辑器用同一字体。`fill` 默认为黑色，使用 `r`、`g`、`b` 三个 0 到 255 的整数，透明度写在层上。
- **文字位置** `align` 默认 `left`，也可选 `center` 或 `right`。`left` 为该对齐方式的横向锚点，第一行基线位于 `top + fontSize`。两项坐标默认 0。`rotate` 默认 0，绕第一行基线锚点顺时针旋转，单位为度。

### 富文本与段落框

同一文字层可写 `"tracking":30` 和 `"runs":[{"start":1,"length":1,"fontSize":72,"baselineShift":-3,"fill":{"r":224,"g":83,"b":36}}]`。`tracking` 单位为千分之一 em，默认 0。`runs` 为非空数组，按起点升序排列且互不重叠。先把 CRLF、CR 统一成 LF，再按 UTF-16 计数，`start` 从 0 开始，`length` 为正整数，禁止拆开字素。每段可覆盖 `font`、`fontSize`、`fill`、`tracking` 和 `baselineShift`（像素，正值上移）。其余部分沿用层样式。局部指定字体时建议同时指定基础字体。

写入 `"box":{"width":400,"height":154}` 后，`left,top` 指框左上角，`align` 在框内生效。宽高均为正像素。本地按词换行，超宽的词按字素拆分。软换行不写入原文。出现 `text box overflow` 时调整字号、行距或框尺寸。编辑器可能重新断行。

### 统一变换

图片、文字、形状可写 `"transform":{"origin":"center","scaleX":-1,"scaleY":1,"skewX":5,"rotate":15,"x":20,"y":0}`。原点取局部位图中心 `center` 或左上角 `top-left`，默认中心。按顺序执行非零倍率缩放（默认 1，负值翻转）、同时沿两轴斜切（`skewX`、`skewY` 均在 −90° 和 90° 之间）、顺时针旋转、沿画布轴平移（像素）。角度和平移默认 0。

与层级 `rotate`、`preserveOutside:false` 互斥。图片变换前保留完整拟合结果。文字和形状先在画布内排完整再变换。形状的渐变填充或渐变描边仅支持平移，纯色描边要求保持等比与正交。灰度蒙版和独立矢量蒙版使用变换后的画布坐标。普通图片会重采样，需要保留原件时启用智能对象。

## 智能对象与滤镜

PSD 源文件要求标准 PSD v1、RGB 8 位、3 或 4 通道、单边不超过 30000 px，且有有效合成图。子文档合成图用于预览，内含样式时核对原件与缓存。要联动换图，在同一清单给多层填写相同非空 `instance` 和相同 `src`。各自的定位与滤镜仍独立。

```json
{"name":"封面","src":"封面.psd","smartObject":true,"instance":"同一本书",
 "quad":[30,25,345,65,345,355,30,395],"filters":[{"type":"gaussianBlur","radius":2}]}
```

`quad` 按源图左上、右上、右下、左下给出四对目标画布坐标，必须严格凸，允许翻转。与 `left/top/fit/rotate/transform` 互斥。`filters` 为非空数组，逐项可设 `enabled`，默认 true。`gaussianBlur` 的 `radius` 为 0.1 到 1000 px，`motionBlur` 的 `angle` 为 −90 到 90 整数度、`distance` 为 1 到 2000 整数像素，`sharpen` 无额外参数。本地按数组顺序近似处理，边界不扩展。独立验收时核对滤镜栈及智能对象是否都保留。

## 原生调整层

例如 `{"name":"曲线","type":"adjustment","adjustment":{"type":"curves","points":[[0,0],[112,137],[255,255]]}}`。放在同组待调图层上方。只接受 normal 混合，不参与剪贴，不挂图层样式。局部调整用蒙版。下表字段放进 `adjustment` 对象。

| type | 参数 |
| --- | --- |
| `brightnessContrast` | `brightness` −150 到 150，`contrast` −50 到 100。均为整数，默认 0。 |
| `hueSaturation` | `hue` ±180，`saturation` 和 `lightness` ±100。均为整数，默认 0。 |
| `levels` | `input`、`output` 默认 `[0,255]`，端点为 0 到 255 整数，输入递增。`gamma` 0.10 到 9.99，最多两位小数，默认 1。`red/green/blue` 可各带一个同结构对象。 |
| `curves` | `points`、`red`、`green`、`blue` 至少一组，每组 2 到 16 个 `[输入,输出]`，坐标为 0 到 255 整数，输入递增。 |
| `blackWhite` | `reds/yellows/greens/cyans/blues/magentas` 为 −200 到 300 整数，依次默认 40、60、40、60、20、80。 |
| `gradientMap` | `stops` 至少两个 `{"at":0,"color":"#16283a"}`，首尾位置为 0 和 1，按 1/4096 量化后严格递增。`reverse` 和 `dither` 默认 false。 |

## 样式与排错

`effects` 采用 ag-psd 的 `LayerEffectsInfo`。`stroke`、`dropShadow`、`innerShadow`、`solidFill`、`gradientOverlay` 使用非空对象数组。`outerGlow`、`innerGlow`、`satin`、`bevel`、`patternOverlay` 使用非空对象。可选 `disabled` 为布尔值，`scale` 为数值。字段被接受只说明结构合法，验证范围见能力表。

- 数组类样式可重复，按声明顺序写入。各项默认 `enabled`、`present` 为 true。描边默认 `normal`、不透明度 1、黑色 3 px 外描边。内外发光默认白色滤色，斜面默认内斜面，光泽默认正片叠底。
- `gradientOverlay` 每项需 `gradient`，如 `{"gradient":{"colorStops":[{"location":0,"color":{"r":0,"g":0,"b":0}},{"location":1,"color":{"r":255,"g":255,"b":255}}]}}`。`patternOverlay` 需 `pattern` 的 `name` 和 `id`，只写引用，目标编辑器需具备相同图案。部分百分比会舍入到整数百分比。
- 投影默认黑色 `multiply`，不透明度 0.75，角度 120°，大小及距离各 5 px。默认独立光源，`useGlobalLight` 和 `antialiased` 为 false，`layerConceals` 为 true，轮廓为 Linear。装配器补齐 `choke` 为 0 px、`noise` 为 0，避免部分编辑器导出超时。
- 图层混合用 `blend`，样式内部用 `blendMode`。角度写数字，尺寸、距离用示例中的单位对象。拼错字段、使用空样式对象或给普通图片加 `rotate` 都会失败。
- 找不到文件时从清单所在目录检查路径。整层空白时检查原图透明度、偏移和文字基线。蒙版尺寸错误时按最终画布坐标重制。输出使用独立 `.psd` 文件名，避免与输入或预览冲突。失败后保留的旧文件不代表本轮成功。
