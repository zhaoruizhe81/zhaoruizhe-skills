# Axure 技能开发

- 在根目录执行 `npm ci`，使用 Node ≥ 20。Python 依赖见 `scripts/zee-rp/requirements.txt`。`npm run doctor` 检查 RP9，`npm run doctor -- 11` 检查 RP11。
- `scripts/zee-rp/` 是项目内的运行时快照。只在根安装依赖，直接运行 `.mjs`。更新快照时核对 README 中的本地修复，勿直接覆盖或重新编译。
- `scripts/` 保留命令入口。对象图和写入保护在 `src/core/`，规则在 `src/audit/`、`src/quality/`，变换在 `src/repair/`，MCP 在 `src/generate/`。
- 默认生成 RP9，RP11 要显式指定。模板须由相应版本原生保存，单页 `Page 1`，空画布。`legacy/` 和 `tests/fixtures/` 的示例不可作模板。
- `mcp_call.mjs` 相对 `scripts/` 找参数文件。建议参数文件、源码、输出、结果均给绝对路径。用新文件名，检查退出码与本次结果，勿读历史结果。
- 客户原件只读。页面增改走 Axure GUI 操作副本。修复 CLI 走 `transformFile`，多记录通过 `replaceRecords` 一次提交。不得将生成页注入已有工程。
- tag 3 是记录内对象编号，tag 0x16 先按记录内槽位解析 GUID，再跨记录查声明。删除前核对入边，未知依赖中止。RP11 原生 `Error` 字段保留。
- `npm test` 跑回归，`npm run test:integration` 在临时目录真实生成两个版本。修改规则时为失败样本和正常对照同时加测试。测试里勿写客户文件或系统模板。
- 交付前检查 spec、审计 `.rp`、目标版本实开并本地发布，核对 `files/*/data.js` 和浏览器交互。记录未验证项。工作流见 `SKILL.md`，参数见 `README.md`。
- 使用 `scripts/axure_open.mjs <file.rp> --publish-local` 隔离打开与发布。保留原实例的恢复、保存和升级提示。按本次生成时间和页面 ID 核对结果。
- 通用交互分析、场景和运行环境分别在 `src/interaction/`、`src/verification/`、`src/runtime/`。业务预期写在场景 JSON，领域静态提示放 `src/quality/profiles/`。`npm run verify -- spec.json scenario.json --html /abs/html` 同时验证模拟及真实发布页。
