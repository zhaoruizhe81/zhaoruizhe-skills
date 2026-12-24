# 按稳定 ID 改稿 · v1

`patch` 读取本工具同版本生成的单画板 AI、原始 v1 清单、同名 `.report.json` 和 `.preview.png`。在生成时的路径保留 AI 和两份配套文件。清单可以从别处读取，字节须与生成时相同。准备与原稿一致的字体、依赖和本地渲染工具，见 [README](README.md)。

## 活动卡示例

在项目根目录运行。第一条命令会按 `compose` 的规则发布同名文件，请为示例选择未使用的工作路径。第二条命令要求 `work/revision-1` 尚未存在，空目录也会被拒绝。

```sh
node bin/aiq.mjs compose examples/poster.json -o work/original/poster.ai
node bin/aiq.mjs patch work/original/poster.ai --manifest examples/poster.json --changes examples/changes.json -o work/revision-1/poster.ai
```

[示例变更](examples/changes.json) 改标题文字、位置、字号和颜色，移动并缩小日轮，再调整潮线描边色。下一轮使用 `work/revision-1/poster.ai` 和 `work/revision-1/poster.json`，指定另一份变更和新的输出目录。

也可直接导入 `lib/patch.mjs` 的 `await patch(file, manifest, changes, output)`。四个参数均为文件路径，`output` 指向新目录内的 `.ai`。成功返回与 `.patch.json` 一致的对象，出错抛出异常。

## 变更格式

```json
{
  "version": 1,
  "changes": [
    { "id": "title", "set": { "text": "山海 2027" } },
    { "id": "wave", "set": { "transform": { "y": -3 }, "stroke": { "color": "#FFEDD1" } } }
  ]
}
```

`changes` 至少一项。按清单中区分大小写的 `id` 定位，支持嵌套组中的叶子。同一 ID 的变更合并到一项中。每个目标都须在回读报告中产生实际变化。未知 ID、重复目标、空变更和未列出的字段都会中止整批改稿。

| 目标类型 | 可写字段 |
| --- | --- |
| `text` | `text`、`x`、`y`、`size`、`fill`、`transform` |
| `rect` | `x`、`y`、`width`、`height`、`radius`、`fill`、`stroke`、`transform` |
| `ellipse` | `cx`、`cy`、`rx`、`ry`、`fill`、`stroke`、`transform` |
| `line` | `x1`、`y1`、`x2`、`y2`、`fill`、`stroke`、`transform` |
| `path` | `fill`、`stroke`、`transform` |

数值按 [清单规范](MANIFEST.md) 的局部坐标和 pt 填写，文字位置为基线起点。`set` 直接设置新值。`fill` 仅接受 `#RRGGBB`。`stroke` 可设 `color`、`width`，新增描边须同时给出两者。`transform` 可设 `x`、`y`、`scale`，例如 `y: -3` 将平移量设为 −3 pt。两个子对象都保留未指定的键。图层、组、锚点指令、字体和显隐锁定状态均不在可写字段中。

## 核验与产物

1. 检查原稿发布锁、工具版本、生成批次、成功状态、三项本地检查和文件摘要。用原清单在临时目录重新生成，对照画板、对象、资源、预览和整个 AI 文件。仅允许 PDF 中两处一致的 `LastModified` 时间与重建结果不同。遇到未知数据、外部重存或环境差异导致的重建不一致时停止。报告没有数字签名，此检查验证可复现性，不证明作者身份。
2. `verify` 只在临时副本上执行。原目录已有的 `.verify.json` 原样保留。按变更重建新版并再次执行 `verify`，核对生成批次、资源、对象顺序、父级及所有非目标对象记录。重排文字时同步生成原生字形、位置、范围和 PDF 字体子集。
3. `diff` 比较两版 AI 的画面，最高 144 dpi，大稿自动降档。核对输入及像素摘要，再独占创建输出目录。示例会发布 `poster.json`、`poster.ai`、`poster.preview.png`、`poster.report.json`、`poster.verify.json`、`poster.heatmap.png`，最后写 `poster.patch.json`。若进程意外终止，缺少改稿结果的目录应视为未完成，重试时请换目录。

结果中 `targets` 列出目标，`unchanged` 统计核对一致的其他节点，`checks` 记录复查批次，`artifacts` 记录发布时各文件的路径和摘要。以后单独运行 `verify` 会更新 `.verify.json`，产生新的批次和摘要。

`visual` 中有差异像素数和包围框。热图红色表示显著变化，蓝色表示疑似抗锯齿差异。隐藏对象可能没有像素变化，遮挡也可能随目标移动而变化。仍需人工对照预览、热图和 `warnings`，检查重叠、版面与裁切。`local-passed` 仅代表本地检查通过，Adobe 的编辑和重开需单独验收。

## 定向回归

```sh
node --test test/patch.test.mjs
```

测试使用真实中文字体，覆盖连续等长与变长改字、字形与位置表、文字范围、PDF 文字、活动卡非目标对象、旧输出保护和伪造摘要后的未知记录拦截。
