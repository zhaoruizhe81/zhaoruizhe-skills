---
name: html-to-sketch
description: 将本地 HTML 网页转成带可编辑文字图层的 .sketch 文件，供 Sketch、Figma 或即时设计（js.design）导入。适用于 HTML 转 Sketch、网页转设计稿、多页画板、HTML to Sketch、Figma 设计交付，以及用 Photopea 验证导出的画板、图层和文字能否编辑。
---

# HTML 转 Sketch

直接转换和清单构建任选一种。生成后执行[交付前验证](#交付前验证)，用 `playwright-cli` 在 Photopea 中自动导入本次交付的 `.sketch`、改字并撤销，再对照原网页复核截图。

在技能目录运行命令，输入和输出可以使用绝对路径。需要 Node.js 20 以上和近期版本的 Chrome 或 Chromium。首次使用运行 `npm ci`。脚本在 macOS 和 Linux 常见位置查找浏览器，也可以通过 `CHROME_PATH` 或 `--chrome` 指定可执行文件。

## 直接转换

```sh
node scripts/convert.cjs site/p1.html -o out/p1.sketch --width 1440 --height 900
node scripts/convert.cjs site -o out/all.sketch --width 390 --height 844 --scale 2
```

目录模式按文件名排序读取第一层的 `.html` 和 `.htm` 文件。用 `01-`、`02-` 等前缀固定顺序。所有画板放在一个 Sketch 页面上，按从左到右排列，间隔 160。每个文件只加载一次，测量可见文字后隐藏已提取的部分，再截取当前视口。

| 参数 | 用途 |
| --- | --- |
| `--width`、`--height` | 画板和浏览器视口的 CSS 像素尺寸，默认 1440×900。兼容 `--w`、`--h`。长页需要自行设定高度。 |
| `--scale` | 浏览器设备像素比，默认 1。设为 2 时背景像素数为原来的四倍，画板尺寸不变。 |
| `--root` | 本地静态资源根目录。默认取输入目录或单文件的父目录。页面引用 `/assets/` 时应指定包含 `assets` 的站点根目录。 |
| `--root-sel` | 只提取匹配的第一个元素及其后代，默认整个 `body`。根外文字保留在背景中，坐标始终相对视口左上角。 |
| `--wait-for` | 等待指定元素可见，如 `--wait-for '#ready'`。批量导出时每页都需满足条件。 |
| `--wait-ms`、`--timeout` | 额外等待毫秒数和单项操作超时，默认 0 和 30000。优先等待表示内容已加载的元素。 |
| `--allow-remote` | 允许页面加载远程资源。默认拦截外部网络请求。输入仍须为本地文件。 |

使用可信的本地页面，把站点资源单独放进 `--root`。页面脚本会在浏览器里执行。日志若提示资源加载失败或被拦截，核实字体、图片和样式表后再交付。导出成功时标准输出包含文件路径、字节数、画板数和总图层数。

## 使用清单控制画板和字体

需要自定义画板位置、调整字体映射或检查中间结果时，使用分步命令。两次提取会分别加载页面，动态页面建议直接转换。

```sh
node scripts/extract.cjs shot --root site --page p1.html --out out/bg-p1.png
node scripts/extract.cjs text --root site --page p1.html --out out/p1.json
```

在 `out/manifest.json` 中配置画板。`text` 和 `bg` 路径相对清单所在目录。省略 `bg` 可生成纯文字画板。指定的文件缺失时构建会报错。

```json
{
  "pageName": "页面设计",
  "canvas": { "w": 1440, "h": 900, "bg": "#ffffff" },
  "gap": 160,
  "font": { "cjk": "PingFangSC", "mono": "Menlo" },
  "splitMinSize": 28,
  "splitMaxChars": 6,
  "pages": [
    { "name": "01 首页", "text": "p1.json", "bg": "bg-p1.png" }
  ]
}
```

```sh
node scripts/build-sketch.cjs out/manifest.json out/p1.sketch
```

每页可以指定 `x`、`y` 和 `bgColor`。画板尺寸应与提取时的视口一致。旧版不含 `canvas` 字段的文字 JSON 仍可使用。若旧数据以偏移的 `.frame` 为原点，请重新提取。

## 交付前验证

确认构建成功，核对警告、输出路径、`pages`（画板数）和 `layers`（直属图层总数）。失败时原路径可能仍有旧文件，修复并重新生成后再验。

用户指定目标编辑器时优先实测该工具。默认使用 [Photopea](https://www.photopea.com/)。脚本联网加载第三方编辑器和公开字体，将独立浏览器会话切到离线后才打开文件副本。保密稿或要求离线时跳过此命令，只用获准的本地工具。

```sh
playwright-cli --version
npm run verify:photopea -- out/all.sketch
```

需要 Chrome 和支持 `--json`、`run-code --filename` 的 `playwright-cli`（已测 0.1.25，缺少时可用 `npm install -g @playwright/cli@0.1.25`）。也可直接运行 `node scripts/verify-photopea.cjs out/all.sketch --out out/checks`。每次在指定目录或原稿旁新建 `photopea-*` 子目录，不覆盖旧证据。

1. **读报告。** 检查退出码和 `report.json`。脚本将原稿与编辑器返回的画板、图层顺序、名称、背景数量和文字逐项核对，优先挑选中文文字层改字，回读所有层，撤销并复核。`pixels.edited` 应大于零，`pixels.restored` 应为零。只有设计明确为纯图片时才加 `--allow-no-text`，此时改字标为不适用。
2. **看截图。** 打开 `import.png`、`edit.png` 和 `restored.png`，对照同尺寸、同加载状态的原网页，检查异步内容、重影、缺字、换行、标题字距、竖排、颜色和透明度。确认改字位置正确、没有残字。脚本只验证导入和编辑往返，`visualReview` 留给执行技能的 Agent 判断。
3. **报告结果。** 给出原稿、报告和截图路径，说明实测编辑器、画板与图层数、改字前后内容、字体替换、视觉差异及未验证项。非零退出时按 `stage` 和 `error` 排查，修复后重验。编辑器不可用时写明原因，将未完成项标为「未验证」。

Photopea 会将文件解析为内部 PSD 文档。只在 Photopea 测过时，明确说明 Sketch、Figma 或即时设计的导入效果仍未验证。遇到字体替换、加载卡住或透明度差异，见[排查指南](references/pitfalls.md#photopea-导入验证)。

## 判断哪些内容应当可编辑

每个画板的直属图层包括背景 PNG 和可编辑文字。图片、控件值、伪元素、SVG、Canvas、内嵌页面及未提取区域保留在背景里。CSS 盒子和图形不会重建为矢量。遇到旋转、缩放、复杂裁剪或图标字体，脚本会提示哪些内容留在背景里。省略背景会丢失这些内容。

普通文字保留下划线、删除线及透明度。渐变文字以单色近似。文字阴影、首行缩进、复杂遮挡和局部裁剪可能与浏览器不同。

短标题和竖排可能逐字拆层，统计时按实际文字层数核对。常见问题见[排查指南](references/pitfalls.md)。
