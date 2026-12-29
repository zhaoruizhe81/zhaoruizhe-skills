# powerbi-compose

## 每次开始前必读

先读 [GOAL.md](GOAL.md)，再读 [TODO.md](TODO.md)。对照用户本次要求确定要解决的问题和验收判据。完成后按实际验证结果更新对应待办。保持 `GOAL.md` 只有一句话，项目目标变更由用户决定。

离线命令使用 Python 标准库，读取 Excel 工作簿另需 `openpyxl==3.1.5`。Windows 页面采集另需 `pbidriver==0.3.1`。`scripts/pbipgen.py` 保留命令行和旧导入接口，实现在 `scripts/pbip/`。只修改和验证仓库内副本。

## 本地验证

改已有工程、模型诊断或页面证据时跑 `tests/test_native.py`，再用普通权限 Windows 按[已有工程与缓存](references/export-pipeline.md#native-run)做正反例。`build/retail-20261229/` 为只读实战材料，另用新目录验收。工作簿、客户工程、截图和采集结果仅在本机留存，不提交到 Git。

在仓库根目录执行。`--validate-only` 也会检查模型、数据源和视觉绑定，`--strict` 把警告视为失败。

```sh
python3 -B -m unittest discover -s tests
python3 scripts/pbipgen.py gen examples/multitable/spec.json --strict --out build/multitable
python3 scripts/check.py build/multitable/MultiTableDemo --strict --spec examples/multitable/spec.json
python3 scripts/check_reject.py
```

- 改入口、参数或别名时同步 `scripts/pbip/cli.py` 的 `COMMANDS`、[技能入口](SKILL.md#quickstart)和[规格参考](references/spec-reference.md)。`python3 -B -m unittest discover -s tests -p test_documentation.py` 在临时目录执行文档示例，核对帮助、映射及本地链接。Windows 示例需另行实机验证。
- `run` 每轮需要独立的 `--out`，默认严格生成并回读。改流程时跑 `tests/test_pipeline.py`，核对 `run.json` 中首个失败阶段、后续未执行原因和原件保留情况。实机命令见[统一运行](references/export-pipeline.md#run)。
- `pack`、`unpack`、`audit` 改动后跑 `tests/test_delivery.py`。移走原目录后复判原 PBIX，在包外 `--local` 新副本中检查 CSV 路径。更换报表要重新采集，旧证据应在指纹检查时失败。见[跨机交付](references/export-pipeline.md#delivery)。
- `capture` 与 `run --page-plan` 仅在临时 PBIX 副本上操作。改动时跑 `tests/test_pages.py`、`tests/test_pipeline.py`，再用普通权限 Windows 实测[页面取证](references/export-pipeline.md#pages)。多表移去 `002.png` 后 `recheck` 应保留 6 项通过、8 项需人工确认并返回 1。离线复判不依赖驱动。
- `inspect --json` 和 `diff` 只读 PBIP、PBIR 格式 PBIX。改结构解析时跑 `tests/test_inspection.py`，保留 PBIX 文本检查。区分生成标识、定义差异和二进制指纹，模型不可对照时要提示复核。见[两版差异](references/export-pipeline.md#diff)。
- `recalc` 从 Excel 映射、CSV 或内联行复算，修改时跑 `tests/test_recalc.py`、`tests/test_integrity.py` 和 `tests/test_readback.py`。验证 Excel 时确认工作簿用例没有跳过。分别比对预期和 Desktop 采集行，保留漏配、重复和原始行号，切勿用模型输出填充复算结果。见[复算规则](references/data-integrity.md#recalc)。
- `gen` 输出目录优先级为 `--out`、spec 的 `out`、项目名，均以工作目录为基准。`check.py` 接收工程入口路径，可省略 `.pbip`。不带 `--spec` 只做基础检查。逐个工程用原始规格核对页面、视觉和模型，见[静态回读](SKILL.md#readback)。
- `gen`、`check.py` 和 `inspect` 共用 `scripts/pbip/layout.py`。回读时用 `--spec` 传入成对的 `allowOverlapWith` 例外。`gen` 和 `check.py` 的 `--strict` 会拦截布局警告。静态预检不替代 Desktop 看图。
- `gen` 使用 `scripts/pbip/quality.py` 检查 CSV 和内联行。改列规则时同时复验关系键、两种 `rows` 和 CSV 行号。`[待验]` 需在 Desktop 刷新后核对。`tests/fixtures/reversed-m.json` 应静态通过、刷新失败并报告 `财务年报表` 缺 `TotalAssets`。
- 重建只替换或清理 `.<项目名>.pbipgen.json` 已登记且字节未改的文件。缺清单的旧工程用全新 `--out` 对照迁移。发现 `.pbipgen-<项目名>.work` 时先确认没有发布进程，保全 `previous/` 及现场，切勿直接删除。详见 [安全重建](SKILL.md#rebuild)。
- 改单表兼容逻辑时，用同样的 `gen` 命令分别将 `examples/finance/spec.json` 和 `examples/sales/spec.json` 生成到 `build/finance` 和 `build/sales`，再运行 `python3 scripts/check.py`。无参数时只检查这两个项目。
- `check_reject.py` 逐例匹配退出码和预期诊断。新增缺陷用例放在 `tests/`，用临时目录验证文件副作用。
- Windows 上用 `pwsh -NoProfile -MTA -File tests/test_refresh.ps1` 验证刷新和重试分支。该测试不打开 Desktop，实机验收另见 `references/export-pipeline.md`。
- 另存为使用 `scripts/pbip/desktop.ps1` 和同目录 `SaveDialog.cs`，按主窗口子树和宿主 PID 定位。`pwsh -NoProfile -MTA -File tests/test_save_as.ps1` 用真实 Windows 文件对话框测试类型与路径校验。避免依赖当前焦点、按键或固定坐标。
- 新增 spec 字段时同步 `scripts/pbip/fields.py` 和对应的生成逻辑。`--strict` 不执行 M 或 DAX。三个示例都需要操作记录。Windows 上用 `tests/observe_examples.ps1` 采集后再 `verify --observations`，具体见[示例对照](references/export-pipeline.md#examples)。`tests/test_examples.py` 独立复算 CSV，`tests/example_controls.py` 仅在新目录生成错误工程。
- 改 `verify` 或 `recheck` 时同时跑 `tests/test_verify.py` 和 `tests/test_requirements.py`。采集操作时记下 `pbixSha256`。多表缺交互证据必须非零，删去「清除」记录重新验收应列出 `I7` 和 `I8`。离线复判只接受原始采集报告，不能调用 Desktop 或沿用旧 `passed`。见[证据复判](references/export-pipeline.md#recheck)。

## 生成与补丁

- `_load_spec()` 以 spec 所在目录解析相对 CSV 路径，将 M 中的 `{DATA}` 展开为同级 `data/` 的绝对路径。跨机刷新前核对生成的 TMDL 中的 `File.Contents`。
- 新增视觉类型时核对 `VTYPE`、`ROLES`、`REQUIRED_ROLE`、`ROLE_KEY` 和 `AGG_ROLES`。用 `check.py --bindings` 和 `pbipgen.py inspect` 分别查看 PBIP 和 PBIX 的真实投影，两者均可加 `--spec` 核对。图例角色写 `Series`，标题写 `visual.visualContainerObjects.title`。
- `patch in.pbix out.pbix patch.json` 与 `title in.pbix spec.json out.pbix` 都先加 `--preview`。按 `页面名/视觉名` 定位，执行时用 `--expect-sha256` 锁定原件，成品及变更记录须用新路径。原生 PBIX 有改动时需 Windows 交互桌面、PowerShell 7 和 Desktop。改动后跑 `tests/test_repair.py` 与 `tests/test_pbix.py`，核对其他页、手工属性、图片、重复执行及失败撤回。见[局部返修](references/export-pipeline.md#repair)。
- `tableEx` 的 `Values.projections` 每项都要显式 `active: true`。首次刷新只点击数据不完整提示旁的按钮，加载中不重复提交。仅在首次加载明确因循环引用失败并关闭弹窗后重试一次。重开 PBIX，刷新前查行数与关键度量值，不按 `DataModel` 大小判断。
- `gen` 新建模型，`patch` 处理视觉格式、位置、轴和排序。保留现有 PBIX 模型并改 DAX 见 `references/modeling-mcp.md`，用 Desktop 刷新和导出见 `references/export-pipeline.md`。`inspect` 只看结构，财务数字按 `references/data-integrity.md` 核验。
