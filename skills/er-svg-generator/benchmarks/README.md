# ER 布局基准与 SVG 验收

从项目根目录运行，依赖仅限 Python 标准库和本项目。单独验收 SVG 时无需加载 `er`。

```sh
python3 -B -m unittest discover -s tests -p test_svg_audit.py -v
out=$(mktemp -d)
python3 -B -m benchmarks.run --family tree nary --size 6 --seed 1 --output-dir "$out"
python3 -B -m benchmarks.svg_audit --strict "$out/tree-6-1.svg" "$out/nary-6-1.svg"
```

`benchmarks.run` 默认只跑 `tree-6-1`。`--family`、`--size`、`--seed` 都可跟多个值，实体数最少为 4。同一 Python 版本下，样例名决定随机种子，单独重跑和批量选跑产生同一份输入。基准生成的 JSON 无手工布局提示。`--output-dir` 保留输入 JSON 和最终 SVG，建议每次使用新目录。

完整矩阵为 8 类 × 5 档实体数（6、8、12、16、24）× 7 个种子（1 至 7），共 280 例。`--all` 采用完整矩阵，各筛选参数替换对应维度。按实体数、种子、拓扑依次枚举，`--limit` 截取前几例。

```sh
python3 -B -m benchmarks.run --all --limit 2
python3 -B -m benchmarks.run --all --generate-only --output-dir "$out/inputs"
```

第二条命令只生成输入。`tree` 为随机树，`star` 为单中心星形，`ring` 为环，`modular` 为用单桥连接的多个稠密子图，`dense` 为加弦环，`self` 包含同一实体以两种基数参与的自关联，`nary` 包含带属性的三元关系，`long_attributes` 为长中文属性树。

## 如何读结果

每行输出一个 JSON 对象。`render_seconds` 计入解析、布局、后处理及 SVG 序列化。`solver_stats` 来自 `er.stats.route_stats`，用于追踪求解器。`svg_audit` 只读取最终 SVG 的坐标，按文档顺序从 1 给边编号。基准另用输入中的参与者和属性数量核对两类输出边数。

- `crossing_pairs` 统计所有不同边之间的内部穿越，包括共享节点的边、关系线与属性线、两条属性线。折点处按四条射线是否交替区分穿越与相切。单纯端点接触不计。`crossing_types` 给出分类，`crossing_indices` 给出冲突边号。
- `overlap_pairs` 统计正长度的共线重叠，包含反向线段和重复路径。`overlap_indices` 给出边号。同一对边在各指标中至多各计一次，可能同时重叠并在别处交叉。
- `max_detour` 为折线欧氏长度减端点直距的最大值，单位为 SVG 用户单位。`max_detour_ratio` 为长度与直距之比的最大值。两项各自记录最坏边号。端点重合的折线列在 `closed_edges`，不参与倍数计算。

两个入口默认报告冲突并正常退出。加 `--strict` 后，交叉、重叠或闭合边会令退出码为 1。绕行仅报告数值。独立验收针对渲染器当前输出的绝对 `M`、`L` 命令及最多两位小数坐标，遇到变换、未知路径、空图或零长度边会报错。节点遮挡、文字、领地和单条边自交不属于这三个几何指标。
