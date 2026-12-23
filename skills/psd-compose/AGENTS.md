# psd-compose 开发约定

- 项目目标和取舍见 [GOAL.md](GOAL.md)，阶段记录与待验证项见 [TODO.md](TODO.md)。技能目录复制到其他环境后，文档与链接应能独立使用。
- 以下命令从 `skills/psd-compose/` 目录运行。验证源码用 `node psq.js compose manifest.json -o out.psd`，全局 `psq` 可能指向其他版本。
- 保持 `compose` 单一入口。清单负责 PSD 结构，调色、抠图和素材生成留在订单目录。`src` 相对清单目录解析，图层数组从底到顶排列。
- 新增字段时同时检查 `lib/preflight.js`（文档字段与内存预算）、`lib/assemble.js`（分层字段白名单与写入）、`lib/gate.js`（回读）和 `scripts/photopea-structure.mjs`（独立比较）。ag-psd 会静默忽略部分错误字段，测试要断言回读值。
- 字段和默认值维护在 [清单说明](references/manifest.md)，首个 JSON 示例由测试直接执行。已验证范围维护在 [Skill 能力表](SKILL.md#机制能力边界)。实验结果单独记录。

## 验证

- 首次安装或锁文件变化后执行 `npm ci`。离线全套用 `npm test`。单测示例 `node --test test/native.test.js`。`test/*.mjs` 不在套件内，内存采样和编辑器样例命令见 [README](README.md)。
- `lib/publish.js` 先回读暂存 PSD，再发布 PSD 和预览。失败后旧成品可能仍在，以本次退出码为准。
- 本地预览和 PSD 内嵌合成图不渲染图层样式。需独立复验时运行 `node scripts/verify-photopea.mjs out.psd --out rendered.png`，需联网和 `playwright-cli`。分别检查结构、画面和编辑状态。退出码 3 表示待目检，`untested` 表示未执行对应操作。根据[验收指引](references/visual-review.md)检查导出图及图层面板，只清理验证器自己的 `psq-*` 会话，禁止 `close-all`。
