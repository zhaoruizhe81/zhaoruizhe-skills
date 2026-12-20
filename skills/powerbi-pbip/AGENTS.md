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

## 生成与补丁

- `_load_spec()` 以 spec 所在目录解析相对 CSV 路径，将 M 中的 `{DATA}` 展开为同级 `data/` 的绝对路径。跨机刷新前核对生成的 TMDL 中的 `File.Contents`。
- 新增视觉类型时核对 `VTYPE`、`ROLES`、`ROLE_KEY` 和 `AGG_ROLES`。图例角色写 `Series`，标题写 `visual.visualContainerObjects.title`。
- `patch in.pbix out.pbix patch.json` 与 `title in.pbix spec.json out.pbix` 的输出参数位置不同。两者拒绝同文件，校验临时 ZIP 后原子替换。跨页重名时 `patch` 用 `页面名/视觉名`，`title` 按页面及视觉名匹配。
- `gen` 新建模型，`patch` 只处理视觉格式和排序。保留现有 PBIX 模型并改 DAX 见 `references/modeling-mcp.md`，用 Desktop 刷新和导出见 `references/export-pipeline.md`。`inspect` 只看结构，财务数字按 `references/data-integrity.md` 核验。
