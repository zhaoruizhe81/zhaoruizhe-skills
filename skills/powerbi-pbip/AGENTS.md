# powerbi-pbip

本目录是独立的 Python 标准库技能。`scripts/pbipgen.py` 保留命令行和旧导入接口，实现在 `scripts/pbip/`。只修改和验证仓库内副本。

## 本地验证

在仓库根目录执行。`--validate-only` 也会检查模型、数据源和视觉绑定，`--strict` 把警告视为失败。

```sh
python3 -B -m unittest discover -s tests
python3 scripts/pbipgen.py gen examples/multitable/spec.json --strict --out build/multitable
python3 scripts/check.py build/multitable/MultiTableDemo
python3 scripts/check_reject.py
```

- `gen` 输出目录优先级为 `--out`、spec 的 `out`、项目名，均以工作目录为基准。重建会清理同名工程中已删除的页面、视觉与表文件。`check.py` 接收 `<输出目录>/<spec.name>`，省略 `.pbip` 后缀。
- 改单表兼容逻辑时，用同样的 `gen` 命令分别将 `examples/finance/spec.json` 和 `examples/sales/spec.json` 生成到 `build/finance` 和 `build/sales`，再运行 `python3 scripts/check.py`。无参数时只检查这两个项目。
- `check_reject.py` 逐例匹配退出码和预期诊断。新增缺陷用例放在 `tests/`，用临时目录验证文件副作用。
- Windows 上用 `pwsh -NoProfile -MTA -File tests/test_refresh.ps1` 验证刷新和重试分支。该测试不打开 Desktop，实机验收另见 `references/export-pipeline.md`。
- 新增 spec 字段时同步 `scripts/pbip/fields.py` 和对应的生成逻辑。`--strict` 不执行 M 或 DAX。Windows 上用 `python scripts/pbipgen.py verify build/sales/SalesDemo.pbix examples/sales/checks.json` 验收销售示例的缓存数据。

## 生成与补丁

- `_load_spec()` 以 spec 所在目录解析相对 CSV 路径，将 M 中的 `{DATA}` 展开为同级 `data/` 的绝对路径。跨机刷新前核对生成的 TMDL 中的 `File.Contents`。
- 新增视觉类型时核对 `VTYPE`、`ROLES`、`ROLE_KEY` 和 `AGG_ROLES`。图例角色写 `Series`，标题写 `visual.visualContainerObjects.title`。
- `patch in.pbix out.pbix patch.json` 与 `title in.pbix spec.json out.pbix` 的输出参数位置不同。两者拒绝同文件。原生 PBIX 发生修改时，需在 Windows 交互桌面用 PowerShell 7 调用 Desktop 另存、回读并重开。无变化时按原字节复制。跨页重名时 `patch` 用 `页面名/视觉名`，`title` 按页面及视觉名匹配。
- `tableEx` 的 `Values.projections` 每项都要显式 `active: true`。首次刷新只点击数据不完整提示旁的按钮，加载中不重复提交。仅在首次加载明确因循环引用失败并关闭弹窗后重试一次。重开 PBIX，刷新前查行数与关键度量值，不按 `DataModel` 大小判断。
- `gen` 新建模型，`patch` 只处理视觉格式和排序。保留现有 PBIX 模型并改 DAX 见 `references/modeling-mcp.md`，用 Desktop 刷新和导出见 `references/export-pipeline.md`。`inspect` 只看结构，财务数字按 `references/data-integrity.md` 核验。
