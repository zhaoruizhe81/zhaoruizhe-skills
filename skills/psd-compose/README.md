# psd-compose

用 JSON 声明图层，从下往上装配成 RGB 8 位 PSD。Agent 或设计者负责准备图片、插画与抠图。`psq` 写入并回读校验画板、参考线、图层锁定与标签、富文本、矢量形状、组、蒙版、样式、调整层及智能对象。多个透视实例可以共享同一份嵌入式 PSD，并各自设置智能滤镜。

[项目目标](GOAL.md) · [清单字段与示例](references/manifest.md) · [工作流与能力范围](SKILL.md) · [开发记录与待验证项](TODO.md)

## 快速开始

推荐 Node.js 22 或更新版本。进入本目录执行 `npm ci`。把下面的清单保存为 `manifest.json`，无需额外素材。

```json
{
  "width": 800, "height": 480, "background": "#fff5db",
  "layers": [
    {"type":"text", "name":"标题", "text":"Hello PSD", "fontSize":72,
     "left":400, "top":180, "align":"center", "fill":{"r":28,"g":88,"b":78}}
  ]
}
```

```sh
node psq.js compose manifest.json -o out.psd
npm test
```

成功后检查 `out.psd` 和 `out.preview.png`。图片路径相对清单所在目录解析。需要全局命令时在本目录执行 `npm link`，随后可用 `psq compose manifest.json -o out.psd`。

想试双画板，可直接使用[画板与参考线](references/manifest.md#画板与参考线)里的清单。这个示例也无需外部素材。两块画板各为 200 × 160 px，中间留有 20 px 的透明间隙。右页的圆使用文档坐标。

## 验收与回归

本地预览与内嵌合成图不渲染图层样式。独立复验需要联网和 `playwright-cli`，文件交由 Photopea 网页代码在浏览器中处理。涉及保密素材时按项目要求限制第三方网页访问。以下两条命令分别检查原稿，以及将上例的标题改为 `Hello again` 后保存重开的结果。

```sh
node scripts/verify-photopea.mjs out.psd --out rendered.png > report.json
node scripts/verify-photopea.mjs out.psd --edit-layer 标题 --edit-text 'Hello again' --out edited.png > edit-report.json
```

报告分别给出结构 `structurePass`、画面 `visualStatus` 和编辑 `editabilityStatus`。未执行编辑时最后一项为 `untested`。退出码 0 表示请求的自动检查通过，1 表示检查失败，2 表示执行异常，3 表示待目检。改字示例没有指定修改后的参考图，需目检字形。对照[视觉复验](references/visual-review.md)查看本轮导出图、图层面板、差异热图和文字警告。换图、切换蒙版和调整高斯半径的复验命令见 [Skill](SKILL.md)。

| 检查 | 从本目录执行 | 适用范围 |
| --- | --- | --- |
| 离线回归 | `npm test` | 运行 `test/*.test.js`，包括清单示例、结构回读和错误输入。 |
| 分组与蒙版 | `node test/editor-fixtures.mjs ./groups` | 生成 `masked`、`unmasked`、`hidden` 三组清单、PSD 和预览，供编辑器对照。 |
| 内存采样 | `node test/memory-sample.mjs 800` | 比较预估内存与峰值 RSS。可用 `PSQ_MEMORY_MB` 按 MiB 指定预算。 |
| Photoshop | `node scripts/verify-photoshop.mjs out.psd --out native.png` | 需要 macOS 或 Windows 桌面 Photoshop。仅验证过模拟宿主及缺少应用时的失败路径，原生编辑仍待真机复验。 |

[分层与交付](references/delivery.md) · [开发约定](AGENTS.md) · [MIT 许可](LICENSE)
