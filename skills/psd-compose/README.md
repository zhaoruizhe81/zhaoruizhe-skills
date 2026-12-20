# psd-compose

用 JSON 声明图层，从下往上装配成 RGB 8 位 PSD。Agent 或设计者负责准备图片、插画与抠图。`psq` 写入并回读校验富文本、矢量形状、组、蒙版、样式、调整层及智能对象。多个透视实例可以共享同一份嵌入式 PSD，并各自设置智能滤镜。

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

本地预览与内嵌合成图不渲染图层样式。独立复验需要联网和 `playwright-cli`，文件会交由 Photopea 网页代码在浏览器中处理。保密项目先确认是否允许。运行 `node scripts/verify-photopea.mjs out.psd --out rendered.png` 后检查渲染图及图层面板。字体替代和 Photoshop 原生编辑需在交付环境复查。

装有 Photoshop 的 macOS 或 Windows 可试用 `node scripts/verify-photoshop.mjs out.psd --out native.png`。此流程尚待真机验证。两种验证器都可在报告中对比本地预览和独立渲染的像素差异，结构检查通过后仍需目检。

[Agent 工作流与能力范围](SKILL.md) · [清单字段](references/manifest.md) · [分层与交付](references/delivery.md) · [MIT 许可](LICENSE)
