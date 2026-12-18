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
| 所有层 | 必填非空字符串 `name`。`type` 默认为 `image`，另可选 `text`、`group`。`opacity` 默认为 1，范围 0 到 1。布尔值 `hidden` 默认为 false。`blend` 默认为 `normal`。省略 `effects` 和 `mask` 时无样式及蒙版。 |
| 蒙版 | `mask` 对象必填 `src`，`disabled` 默认为 false。用文档同尺寸的不透明灰度图，RGB 三通道相等。白显黑隐，灰色部分可见。蒙版在画布坐标系中，图片拟合和偏移不会带动蒙版。 |

`blend` 接受 `normal`、`darken`、`multiply`、`color-burn`、`lighten`、`screen`、`color-dodge`、`overlay`、`soft-light`、`hard-light`、`difference`、`exclusion`、`hue`、`saturation`、`color`、`luminosity`、`linear-dodge`、`linear-burn`、`pass-through`。后三者在本地近似，按主文档检查警告。

## 分类型字段

- **图片**必填 `src`。图片与蒙版的路径相对清单目录解析，也可用本地绝对路径。`fit` 默认 `exact`，按原尺寸从左上角绘制。`cover` 等比居中铺满，`contain` 等比居中完整显示，`stretch` 拉伸至画布大小。`left`、`top` 默认 0，在拟合后偏移，可为负数。默认裁掉画布外像素。
- **保留画布外内容**。图片层声明 `"preserveOutside": true` 时保留拟合后的完整位图，移回后可见。缩放后的像素已重采样。可见层完全移出画布仍会触发空白检查。文档大小的蒙版会隐藏其范围外的像素，检查移回效果时可先禁用蒙版。
- **嵌入式智能对象**。图片层声明 `"smartObject": true`，嵌入 PNG 或 JPEG 原文件，同时保留画布外内容。每次引用独立嵌入。可选 `rotate` 为绕拟合后图片中心顺时针旋转的角度，默认 0。与 `"preserveOutside": false` 冲突。嵌入会带上原文件的元数据与未显示区域，交付前检查隐私。
- **剪贴蒙版**。图片或文字层声明 `"clipping": true`，按同组下方最近的非剪贴层的透明度显示。连续剪贴层共用同一底层。组本身不参与剪贴，组内第一层和顶层数组第一层必须有独立内容，自动生成的 `Background` 不充当剪贴底层。三个布尔开关省略时均默认关闭，智能对象自动保留外部像素。
- **组**必填非空 `layers`，可嵌套，顺序与顶层相同。位置写在具体图片或文字层。
- **文字**必填非空 `text`，换行使用 `\n`。`fontSize` 默认 48，`lineHeight` 默认字号的 1.2 倍，两者均为正数像素。`font` 可填字体名，省略时本地以 sans-serif 渲染，不保证编辑器用同一字体。`fill` 默认为黑色，使用 `r`、`g`、`b` 三个 0 到 255 的整数，透明度写在层上。
- **文字位置** `align` 默认 `left`，也可选 `center` 或 `right`。`left` 为该对齐方式的横向锚点，第一行基线位于 `top + fontSize`。两项坐标默认 0。`rotate` 默认 0，绕第一行基线锚点顺时针旋转，单位为度。

## 样式与排错

`effects` 采用 ag-psd 的 `LayerEffectsInfo`。`stroke`、`dropShadow`、`innerShadow`、`solidFill`、`gradientOverlay` 使用非空对象数组。`outerGlow`、`innerGlow`、`satin`、`bevel`、`patternOverlay` 使用非空对象。可选 `disabled` 为布尔值，`scale` 为数值。字段被接受只说明结构合法，验证范围见能力表。

- 描边和投影默认 `enabled`、`present` 为 true。描边默认 `normal`、不透明度 1、外描边 `outside`、纯色 `color`。显式给出颜色和尺寸。
- 投影默认黑色 `multiply`，不透明度 0.75，角度 120°，大小及距离各 5 px。默认独立光源，`useGlobalLight` 和 `antialiased` 为 false，`layerConceals` 为 true，轮廓为 Linear。装配器补齐 `choke` 为 0 px、`noise` 为 0，避免部分编辑器导出超时。
- 图层混合用 `blend`，样式内部用 `blendMode`。角度写数字，尺寸、距离用示例中的单位对象。拼错字段、使用空样式对象或给普通图片加 `rotate` 都会失败。
- 找不到文件时从清单所在目录检查路径。整层空白时检查原图透明度、偏移和文字基线。蒙版尺寸错误时按最终画布坐标重制。输出使用独立 `.psd` 文件名，避免与输入或预览冲突。失败后保留的旧文件不代表本轮成功。
